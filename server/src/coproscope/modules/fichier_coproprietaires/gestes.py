from __future__ import annotations

import contextlib
import datetime
import re
import secrets
import sqlite3
import unicodedata
from dataclasses import dataclass, field

from . import identite, schema, silences
from .ecran import NATURE_NON_ETABLIE, ROLES_URGENCE, SOURCES, fr, ordre_lot, telephone, telephones
from .import_commande import ROLES
from .import_lecture import NATURE_TUE, PAR_NATURE, RAISONS
from .registre import AVEC_ORIGINE

ORIGINE = "CORRIGE_HUMAIN"
MOTIF_D_ANNULATION = "correction_par_geste"
PIECES = ("declaration", "courrier", "acte_notarie", "notification_art6", "autre")
RAISONS_DU_GESTE = {"homonyme": "une personne au fichier porte déjà ce nom",
                    "rien": "rien à écrire : le fichier le dit déjà",
                    "visee": "la ligne visée n'est pas en cours à cette date",
                    "avenir": "une pièce ne se reçoit pas après aujourd'hui",
                    "proposition": "une ligne lue par la machine ne s'annule pas : on la contredit",
                    "verdict": "une confirmation ou une contradiction porte sur cette ligne : annulez-la d'abord"}
COLONNE_DU_VERDICT = "cible"
ORIGINE_MACHINE = "EXTRAIT"
TELEPHONE = "telephone"
TYPES = (identite.TYPE_A_ACCORD, TELEPHONE, "domicile_reel", "domicile_elu")
USAGE_CONVOCATION = "convocation"
PAR_LOT = "mandataire_commun"
HERITIERS_MAX = 4
NOM_DE = {"physique": "nom", "morale": "denomination", None: NATURE_TUE[0]}
COLONNES = {t: {nom for nom, _ in schema.colonnes(defs)} for t, defs in schema.T.items()}
_PART = re.compile(r"([1-9][0-9]{0,8})/([1-9][0-9]{0,8})")
_COURRIEL = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")
_COLONNE_NOMMEE = re.compile(r"^\w+\.(\w+) :")


def liste(table, colonne):
    definition = dict(schema.colonnes(schema.T[table]))[colonne]
    return tuple(re.findall(r"'([^']*)'", re.search(rf"CHECK \({colonne} IN \(([^)]*)\)\)", definition).group(1)))


ACCORDS_CONTACT = liste("contacts_urgence", "accord")
ACCORDS_COURRIEL = liste("coordonnees", "accord_expres")
LIENS = liste("liens_personnes", "type_lien")
ROLES_CONTACT = (*ROLES_URGENCE, identite.REPLI)


class GesteRefuse(Exception):

    def __init__(self, raison, champ="", texte="", personnes=()):
        super().__init__(raison, champ)
        self.raison, self.champ, self.texte, self.personnes = raison, champ, texte, tuple(personnes)

    def __str__(self):
        return self.texte or RAISONS.get(self.raison) or RAISONS_DU_GESTE[self.raison]


@dataclass(frozen=True)
class Piece:
    nature: str
    date: str
    precision: str = ""


@dataclass
class Saisie:
    bloc: str
    pid: str = ""
    nature: str = "physique"
    champs: dict = field(default_factory=dict)
    telephone: str = ""
    courriel: str = ""
    accord: str = schema.ABSENCE
    homonyme_ecarte: bool = False
    raisons: dict = field(default_factory=dict)

    @property
    def vide(self):
        return not self.pid and not any((v or "").strip() for v in (*self.champs.values(), self.telephone, self.courriel))


def _plat(texte):
    sans = "".join(c for c in unicodedata.normalize("NFKD", texte or "") if not unicodedata.combining(c))
    return " ".join(sans.casefold().split())


def _chiffres(texte):
    return re.sub(r"\D", "", texte or "")


def _date(valeur, champ, requis=False):
    v = (valeur or "").strip()
    if not v:
        if requis:
            raise GesteRefuse("R4", champ)
        return None
    try:
        lue = datetime.date.fromisoformat(v).isoformat()
    except ValueError:
        lue = None
    if lue != v:
        raise GesteRefuse("R6", champ)
    return v


def _entier(valeur, champ):
    v = str("" if valeur is None else valeur).strip()
    if not v.isdigit() or int(v) < 1:
        raise GesteRefuse("R6", champ)
    return int(v)


def _dans(valeur, admises, champ):
    if valeur not in admises:
        raise GesteRefuse("R5", champ)
    return valeur


def _part(texte, champ):
    t = (texte or "").replace(" ", "")
    if not t:
        return None, None
    m = _PART.fullmatch(t)
    if not m or int(m.group(1)) > int(m.group(2)):
        raise GesteRefuse("R6", champ)
    return int(m.group(1)), int(m.group(2))


def intitule(piece):
    t = f"{SOURCES.get(piece.nature, piece.nature)} du {fr(piece.date)}"
    return f"{t} : {piece.precision.strip()}" if piece.precision.strip() else t


def _phrase(erreur):
    texte = str(erreur)
    m = _COLONNE_NOMMEE.match(texte)
    return (m.group(1) if m else ""), texte


@contextlib.contextmanager
def geste(R, code, auteur, piece, D):
    _dans(auteur, ROLES, "auteur")
    _dans(piece.nature, PIECES, "piece_nature")
    if _date(piece.date, "piece_date", requis=True) > D:
        raise GesteRefuse("avenir", "piece_date")
    try:
        with R.transaction(auteur, f"geste_{code}") as tx:
            yield _Geste(R, tx, D, piece)
    except sqlite3.IntegrityError as erreur:
        raise GesteRefuse("R15", *_phrase(erreur)) from None
    anomalies = R.verifier()
    if anomalies:
        raise RuntimeError(f"chaîne du registre : {len(anomalies)} anomalie(s) après le geste « {code} »")


class _Geste:

    def __init__(self, R, tx, D, piece):
        self.R, self.tx, self.D, self.K, self.date_piece = R, tx, D, tx.id, piece.date
        self.source = self.nouvel("S", "sources", "source_id")
        tx.ajouter("sources", source_id=self.source)
        tx.ajouter("sources_etats", source_id=self.source, date_piece=piece.date, nature=piece.nature, motif="creation",
                   intitule=intitule(piece))

    def nouvel(self, prefixe, table, colonne):
        while True:
            ident = f"{prefixe}-{secrets.token_hex(5)}"
            if not self.R.db.execute(f"SELECT 1 FROM {table} WHERE {colonne} = ?", (ident,)).fetchone():
                return ident

    def ecrire(self, table, champ="", causes=None, **cols):
        for c, v in (("source_id", self.source), ("date_piece", self.date_piece)):
            if c in COLONNES[table]:
                cols.setdefault(c, v)
        if table in AVEC_ORIGINE:
            cols["origine"] = ORIGINE
        try:
            return self.tx.ajouter(table, silence="geste", causes=causes, **cols)
        except sqlite3.IntegrityError as erreur:
            nommee, texte = _phrase(erreur)
            raise GesteRefuse("R15", champ or nommee, texte) from None

    def annuler(self, table, ligne):
        cle = str(ligne).strip()
        if cle.isascii() and cle.isdigit():
            for juge, vise in self._verdicts():
                if vise == table:
                    self._refuse_d_annuler(juge, table, int(cle))
        return self.ecrire("annulations", table_cible=table, ligne_cible=str(ligne), effet="annule", motif=MOTIF_D_ANNULATION)

    def _verdicts(self):
        return [(juge, vise) for juge, cols, vise, _ in self.R._cles_etrangeres() if cols == (COLONNE_DU_VERDICT,)]

    def _refuse_d_annuler(self, juge, table, ligne):
        if table in AVEC_ORIGINE:
            ecrite = self.R.db.execute(f"SELECT origine FROM {table} WHERE {schema.PK.get(table, 'ligne_id')} = ?",
                                       (ligne,)).fetchone()
            if ecrite and ecrite["origine"] == ORIGINE_MACHINE:
                raise GesteRefuse("proposition", "ligne")
        jugee = self.R.db.execute(f"SELECT 1 FROM {juge} j WHERE j.{COLONNE_DU_VERDICT} = :ligne AND {self.R._valide(juge, 'j')}",
                                  {"ligne": ligne, "K": self.K}).fetchone()
        if jugee:
            raise GesteRefuse("verdict", "ligne")

    def finir(self, table, ligne, date_fin):
        return self.ecrire("fins", "le", table_cible=table, ligne_cible=str(ligne), date_fin=date_fin)

    def attester(self, table, ligne, **dits):
        return self.ecrire("refs", ref=self.nouvel("G", "refs", "ref"), table_cible=table, ligne_cible=str(ligne),
                           ecrit_la_ligne=0, **dits)

    def en_cours(self, table, ligne, champ="ligne"):
        trouvees = self.R._ensemble(table, "x.ligne_id = :l", {"l": _entier(ligne, champ)}, self.D, self.K)
        if not trouvees:
            raise GesteRefuse("visee", champ)
        return self.R._avec_identite(table, trouvees[0])

    def personne(self, s, natures=("physique", "morale")):
        if s.pid:
            if s.pid not in self.R.personnes(self.K):
                raise GesteRefuse("R8", f"{s.bloc}.pid")
            pid = s.pid
        else:
            pid = self._nouvelle(s, natures)
        self._coordonnees(s, pid)
        return pid

    def _nouvelle(self, s, natures):
        sans = s.nature == NATURE_NON_ETABLIE and len(natures) > 1
        nature = None if sans else _dans(s.nature, [n for n in natures if n in PAR_NATURE], f"{s.bloc}.nature")
        exiges, propres = (NATURE_TUE, set(NATURE_TUE)) if sans else PAR_NATURE[nature]
        champs = {c: v.strip() for c, v in s.champs.items() if c in propres and (v or "").strip()}
        tus = {c for c in exiges if c not in champs and c in silences.TAISABLES_DE_LA_FICHE and s.raisons.get(c)}
        causes = {c: _dans(s.raisons[c], silences.CAUSES_DONNEES, f"{s.bloc}.raison_{c}") for c in tus}
        if sans:
            causes["nature"] = _dans(s.raisons.get("nature", ""), silences.CAUSES_DONNEES, f"{s.bloc}.raison_nature")
        manque = next((c for c in exiges if c not in champs and c not in tus), None)
        if manque:
            raise GesteRefuse("R4", f"{s.bloc}.{manque}")
        if not s.homonyme_ecarte:
            memes = self.homonymes(nature, champs)
            if memes:
                raise GesteRefuse("homonyme", f"{s.bloc}.{NOM_DE[nature]}", personnes=memes)
        pid = self.nouvel("P", "personnes", "personne_id")
        self.ecrire("personnes", personne_id=pid, nature=nature, causes={"nature": causes.pop("nature")} if sans else None)
        self.ecrire("personnes_etats", f"{s.bloc}.siren", causes=causes, personne_id=pid, nature=nature,
                    motif="creation", **champs)
        return pid

    def homonymes(self, nature, champs):
        cle = NOM_DE[nature]
        cherche = _plat(champs.get(cle))
        return [pid for pid in self.R.personnes(self.K)
                if (p := self.R.personne(pid, self.K)) and p["nature"] == nature and _plat(p.get(cle)) == cherche]

    def _coordonnees(self, s, pid):
        vivantes = self.R.coordonnees(pid, self.D, self.K)
        tel, courriel = s.telephone.strip(), s.courriel.strip()
        if tel and _chiffres(tel) not in {_chiffres(c.get("valeur")) for c in vivantes if telephone(c.get("valeur"))}:
            if not telephone(tel):
                raise GesteRefuse("R6", f"{s.bloc}.telephone")
            self.ecrire("coordonnees", personne_id=pid, type=TELEPHONE, valeur=tel)
        if courriel and courriel.casefold() not in {(c.get("valeur") or "").casefold() for c in vivantes
                                                     if c["type"] == identite.TYPE_A_ACCORD}:
            if not _COURRIEL.fullmatch(courriel):
                raise GesteRefuse("R6", f"{s.bloc}.courriel")
            self.ecrire("coordonnees", personne_id=pid, type=identite.TYPE_A_ACCORD, valeur=courriel,
                        accord_expres=_dans(s.accord or schema.ABSENCE, ACCORDS_COURRIEL, f"{s.bloc}.accord"))

    def a_un_telephone(self, pid):
        return any(telephone(c.get("valeur")) for c in self.R.coordonnees(pid, self.D, self.K))


def _role(role, precision):
    _dans(role, ROLES_CONTACT, "role")
    return (precision or "").strip() or None if role == identite.REPLI else None


def ajouter_contact(g, lot, s, role, precision, ordre, accord, depuis=""):
    if lot not in g.R.lots_a(g.D, g.K):
        raise GesteRefuse("R8", "lot")
    precision = _role(role, precision)
    _dans(accord, ACCORDS_CONTACT, "accord")
    rang, debut = _entier(ordre, "ordre"), _date(depuis, "depuis")
    pid = g.personne(s, natures=("physique",))
    if any(c["personne_id"] == pid for c in g.R.contacts_urgence(lot, g.D, g.K)):
        raise GesteRefuse("R9", f"{s.bloc}.pid")
    if not g.a_un_telephone(pid):
        raise GesteRefuse("R4", f"{s.bloc}.telephone")
    return g.ecrire("contacts_urgence", "precision", lot_id=lot, personne_id=pid, role=role, precision=precision,
                    ordre=rang, accord=accord, date_effet=debut)


def _contact_change(c, role, precision, rang, accord):
    if (role, precision, rang, accord) == (c["role"], c.get("precision"), c["ordre"], c["accord"]):
        raise GesteRefuse("rien")


def corriger_contact(g, ligne, role, precision, ordre, accord):
    c = g.en_cours("contacts_urgence", ligne)
    precision, rang = _role(role, precision), _entier(ordre, "ordre")
    _dans(accord, ACCORDS_CONTACT, "accord")
    _contact_change(c, role, precision, rang, accord)
    g.annuler("contacts_urgence", c["ligne_id"])
    return g.ecrire("contacts_urgence", "precision", lot_id=c["lot_id"], personne_id=c["personne_id"], role=role,
                    precision=precision, ordre=rang, accord=accord, date_effet=c["date_effet"] or c["date_piece"])


def changer_contact(g, ligne, le, role, precision, ordre, accord):
    c = g.en_cours("contacts_urgence", ligne)
    precision, rang, jour = _role(role, precision), _entier(ordre, "ordre"), _date(le, "le", requis=True)
    _dans(accord, ACCORDS_CONTACT, "accord")
    _contact_change(c, role, precision, rang, accord)
    g.finir("contacts_urgence", c["ligne_id"], jour)
    return g.ecrire("contacts_urgence", "precision", lot_id=c["lot_id"], personne_id=c["personne_id"], role=role,
                    precision=precision, ordre=rang, accord=accord, date_effet=jour)


def terminer_contact(g, ligne, le):
    c = g.en_cours("contacts_urgence", ligne)
    return g.finir("contacts_urgence", c["ligne_id"], _date(le, "le", requis=True))


def changer_telephone(g, ligne, valeur, le):
    c = g.en_cours("contacts_urgence", ligne)
    jour, valeur = _date(le, "le", requis=True), (valeur or "").strip()
    if not valeur:
        raise GesteRefuse("R4", "telephone")
    if not telephone(valeur):
        raise GesteRefuse("R6", "telephone")
    affiche = next(iter(telephones(g.R.coordonnees(c["personne_id"], g.D, g.K))), None)
    if affiche and _chiffres(affiche["valeur"]) == _chiffres(valeur):
        raise GesteRefuse("rien", "telephone")
    if affiche:
        g.finir("coordonnees", affiche["ligne_id"], jour)
    return g.ecrire("coordonnees", "telephone", personne_id=c["personne_id"], type=TELEPHONE, valeur=valeur,
                    date_effet=jour)


def ajouter_coordonnee(g, pid, type_, precision, valeur, accord=schema.ABSENCE, convocation=False):
    if pid not in g.R.personnes(g.K):
        raise GesteRefuse("R8", "personne")
    _dans(type_, (*TYPES, identite.REPLI), "type")
    valeur = (valeur or "").strip()
    if not valeur:
        raise GesteRefuse("R4", "valeur")
    courriel = type_ == identite.TYPE_A_ACCORD
    if (courriel and not _COURRIEL.fullmatch(valeur)) or (type_ == TELEPHONE and not telephone(valeur)):
        raise GesteRefuse("R6", "valeur")
    if any((c["type"], c.get("valeur")) == (type_, valeur) for c in g.R.coordonnees(pid, g.D, g.K)):
        raise GesteRefuse("rien", "valeur")
    ligne = g.ecrire("coordonnees", "precision", personne_id=pid, type=type_, valeur=valeur,
                     precision=(precision or "").strip() or None if type_ == identite.REPLI else None,
                     accord_expres=_dans(accord, ACCORDS_COURRIEL, "accord") if courriel else None)
    if convocation:
        g.ecrire("usages_coordonnees", coordonnee_id=ligne, usage=USAGE_CONVOCATION, declare_par_interesse="oui")
    return ligne


def attester_accord(g, ligne, accord):
    c = g.en_cours("coordonnees", ligne)
    if c["type"] != identite.TYPE_A_ACCORD:
        raise GesteRefuse("visee", "ligne")
    _dans(accord, tuple(a for a in ACCORDS_COURRIEL if a != schema.ABSENCE), "accord")
    dit = g.R.ce_que_dit("coordonnees", c["ligne_id"], g.K)["accord_expres"]
    if dit["valeur"] == accord:
        raise GesteRefuse("rien", "accord")
    return g.attester("coordonnees", c["ligne_id"], accord_expres=accord)


def cesser_coordonnee(g, ligne, le):
    c = g.en_cours("coordonnees", ligne)
    return g.finir("coordonnees", c["ligne_id"], _date(le, "le", requis=True))


def _mutation_de_l_hoirie(g, lignes):
    dites = [g.R.ce_que_dit("rattachements_lot", l["ligne_id"], g.K)["mutation_id"] for l in lignes]
    mids = {d["valeur"] for d in dites if d["valeur"]}
    if len(mids) > 1 or any(d["a_verifier"] for d in dites):
        raise GesteRefuse("R16", "mutation")
    mid = next(iter(mids), None)
    etat = g.R.mutation(mid, g.K) if mid else None
    if mid and (etat is None or etat["nature"] != "succession"):
        raise GesteRefuse("R8", "mutation")
    return mid, etat


def completer_succession(g, collectif, date_acte="", notifie_le="", notaire="", heritiers=(), representant=None,
                         type_lien=PAR_LOT):
    p = g.R.personne(collectif, g.K) if collectif in g.R.personnes(g.K) else None
    if not p or p.get("type_collectif") != "hoirie":
        raise GesteRefuse("R8", "collectif")
    lignes = g.R._ensemble("rattachements_lot", "x.personne_id = :p", {"p": collectif}, g.D, g.K)
    if not lignes:
        raise GesteRefuse("visee", "collectif")
    mid, avant = _mutation_de_l_hoirie(g, lignes)
    saisi = {"date_acte": _date(date_acte, "date_acte"), "notifie_syndic_le": _date(notifie_le, "notifie_syndic_le"),
             "notaire": (notaire or "").strip() or None}
    ancien = {c: (avant or {}).get(c) for c in saisi}
    nouveau = {c: saisi[c] or ancien[c] for c in saisi}
    if nouveau["notifie_syndic_le"] and nouveau["date_acte"] and nouveau["notifie_syndic_le"] < nouveau["date_acte"]:
        raise GesteRefuse("R11", "notifie_syndic_le")
    if representant is not None:
        _dans(type_lien, LIENS, "type_lien")
    ecrit = False
    if mid is None:
        mid = g.nouvel("M", "mutations", "mutation_id")
        g.ecrire("mutations", mutation_id=mid)
        g.ecrire("mutations_etats", "notaire", mutation_id=mid, nature="succession", motif="creation", **nouveau)
        for l in lignes:
            g.attester("rattachements_lot", l["ligne_id"], mutation_id=mid)
        ecrit = True
    elif nouveau != ancien:
        corrige = any(ancien[c] is not None and nouveau[c] != ancien[c] for c in saisi)
        g.ecrire("mutations_etats", "notaire", mutation_id=mid, nature="succession",
                 motif="correction" if corrige else "mise_a_jour", a_verifier=avant.get("a_verifier"), **nouveau)
        ecrit = True
    ajoutes = _heritiers(g, collectif, heritiers)
    if representant is not None:
        rep = _representant(g, collectif, representant, ajoutes)
        lots = sorted({l["lot_id"] for l in lignes}, key=ordre_lot) if type_lien == PAR_LOT else [None]
        for lot in lots:
            g.ecrire("liens_personnes", "type_lien", personne_id=collectif, lie_id=rep, type_lien=type_lien, lot_id=lot)
        ecrit = True
    if not ecrit and not ajoutes:
        raise GesteRefuse("rien")
    return mid


def _heritiers(g, collectif, heritiers):
    saisis = [(s, part) for s, part in heritiers if not s.vide]
    if len(saisis) > HERITIERS_MAX:
        raise GesteRefuse("R14", "heritiers")
    deja = {m["membre_id"] for m in g.R.composition(collectif, g.D, g.K)}
    ajoutes = []
    for s, part in saisis:
        num, den = _part(part, f"{s.bloc}.part")
        pid = g.personne(s)
        if pid == collectif or pid in deja or pid in ajoutes:
            raise GesteRefuse("R9", f"{s.bloc}.pid")
        g.ecrire("membres_collectif", collectif_id=collectif, membre_id=pid, droit="indivis", qp_num=num, qp_den=den)
        ajoutes.append(pid)
    return ajoutes


def _representant(g, collectif, representant, ajoutes):
    if isinstance(representant, int):
        if not 1 <= representant <= len(ajoutes):
            raise GesteRefuse("R8", "representant")
        return ajoutes[representant - 1]
    rep = g.personne(representant)
    if rep == collectif:
        raise GesteRefuse("R8", f"{representant.bloc}.pid")
    return rep
