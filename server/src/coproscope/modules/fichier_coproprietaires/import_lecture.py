from __future__ import annotations

import datetime
import json
import re
from collections import Counter
from dataclasses import dataclass, field

from . import identite, schema, silences

FORMAT = "fichier-coproprietaires/1"
LONGUEUR_LIGNE = 16384
LONGUEUR_TEXTE = 1000
ENTIER_MAX = 10 ** 12
CHIFFRES_MAX = 19
USAGES_MAX = 20

RAISONS = {
    "R1": "ligne illisible",
    "R2": "fait inconnu ou absent",
    "R3": "champ inconnu, ou réservé à une autre sorte de fait",
    "R4": "champ manquant",
    "R5": "valeur hors liste, ou valeur ouverte qui n'a pas la forme d'un mot",
    "R6": "date, part, nombre ou identifiant illisible",
    "R7": "valeur d'identité hors de la fiche",
    "R8": "renvoi vers une ancre ou une référence inconnue, ou d'une autre sorte",
    "R9": "déclaré deux fois",
    "R10": "fait déjà connu avec d'autres valeurs, ou état plus ancien que celui du registre",
    "R11": "notification au syndic antérieure à l'acte",
    "R12": "dates discordantes pour un même transfert",
    "R14": "forme refusée",
    "R15": "refus du registre",
    "R16": "égalité que seule une lecture départagerait",
}

SORTES = {
    "source": ("sources_etats", ("id", "nature", "date_piece", "intitule"), ("emplacement",), {}),
    "cle": ("cles_etats", ("id", "libelle", "base", "date_piece", "source"), ("date_effet", "date_debut", "base_englobante"),
            {"base": "base_tantiemes", "date_debut": "cles_repartition.date_debut"}),
    "lot": ("lots_etats", ("id", "source"), ("date_debut", "bloc", "entree", "etage", "nature", "raisons"),
            {"date_debut": "lots.date_debut"}),
    "tantiemes": ("lots_copropriete", ("lot", "cle", "tantiemes", "date_piece", "source"), ("date_effet",), {}),
    "personne": ("personnes_etats", ("id", "nature", "source"),
                 ("civilite", "nom", "prenoms", "nom_naissance", "forme", "denomination", "siege", "siren", "type_collectif",
                  "intitule", "etat_registre", "etat_constate_le", "a_verifier", "mention_syndic", "raisons"),
                 {"nature": "personnes.nature"}),
    "mutation": ("mutations_etats", ("id", "nature", "source"),
                 ("date_acte", "notifie_syndic_le", "notaire", "a_verifier", "raisons"), {}),
    "detention": ("rattachements_lot", ("ref", "lot", "personne", "droit", "part", "date_piece", "source"),
                  ("mutation", "date_effet", "compte_syndic", "a_verifier"), {}),
    "membre": ("membres_collectif", ("ref", "collectif", "membre", "droit", "date_piece", "source"),
               ("part", "date_effet", "a_verifier", "raisons"), {}),
    "lien": ("liens_personnes", ("ref", "personne", "type", "lie", "date_piece", "source"), ("lot", "date_effet"),
             {"type": "type_lien"}),
    "coordonnee": ("coordonnees", ("ref", "personne", "type", "valeur", "date_piece", "source"),
                   ("accord_expres", "communique_le", "usages", "date_effet", "precision"), {}),
    "fin": ("fins", ("ref", "date_fin", "date_piece", "source"), ("vise_ref", "vise_lot", "vise_cle", "mutation"), {}),
}
USAGE = ("usages_coordonnees", ("usage", "declare_par_interesse"), ("precision",), {})
RENVOIS = {"source": "source", "lot": "lot", "cle": "cle", "personne": "personne", "mutation": "mutation",
           "collectif": "personne", "membre": "personne", "lie": "personne", "vise_lot": "lot", "vise_cle": "cle",
           "vise_ref": "ref"}
FINISSABLES = ("detention", "membre", "coordonnee")
VISES = ("vise_ref", "vise_lot", "vise_cle")
UNE_CIBLE = "vise_ref, vise_lot ou vise_cle"
PAR_NATURE = {"physique": (("nom",), {"civilite", "nom", "prenoms", "nom_naissance"}),
              "morale": (("forme", "denomination", "siege"),
                         {"forme", "denomination", "siege", "siren", "etat_registre", "etat_constate_le"}),
              "collectif": (("type_collectif", "intitule"), {"type_collectif", "intitule"})}
TAISABLES = {("detention", "part"), ("detention", "droit"), ("personne", "nature"), ("personne", "siege"),
             ("coordonnee", "accord_expres"), ("fin", "date_fin"), ("mutation", "date_acte"), ("membre", "part")}
PROPRES = frozenset().union(*(propres for _, propres in PAR_NATURE.values()))
NATURE_TUE = ("mention_syndic",)
RAISONNABLES = {s: set(silences.TABLE.get(t, {})) | {c for c, cible in noms.items()
                                                    if cible.partition(".")[2] in silences.TABLE.get(cible.partition(".")[0], {})}
                for s, (t, _, _, noms) in SORTES.items()}
CAUSES_DU_FICHIER = silences.CAUSES_DONNEES


def _genre(table, noms, champ):
    if champ in ("id", "ref") or champ in RENVOIS:
        return ("identifiant",)
    if champ in ("part", "usages", "raisons"):
        return (champ,)
    t, _, c = noms.get(champ, champ).rpartition(".")
    t = t or table
    if c in identite.IDENTITE.get(t, ()) or c == identite.TEXTE_LIBRE_DE_TRACE:
        return ("fiche", c)
    if identite.LIBELLES_OUVERTS.get(t) == c:
        return ("mot",)
    definition = dict(schema.colonnes(schema.T[t]))[c]
    liste = re.search(rf"CHECK \({c} IN \(([^)]*)\)\)", definition)
    if liste:
        return ("liste", tuple(v.strip(" '") for v in liste.group(1).split(",")))
    if f"date({c}) IS {c}" in definition:
        return ("date",)
    return ("entier",) if definition.split()[1] == "INTEGER" else ("texte",)


GENRES = {(s, c): _genre(t, noms, c) for s, (t, oblig, facult, noms) in SORTES.items() for c in oblig + facult}
GENRES_USAGE = {c: _genre(USAGE[0], USAGE[3], c) for c in USAGE[1] + USAGE[2]}
CHAMPS_DU_CONTRAT = {c for _, c in GENRES} | set(GENRES_USAGE) | {"fait", "format"}

_IDENTIFIANT = re.compile(r"[A-Za-z0-9._-]{1,64}")
_MOT = re.compile(r"[a-z][a-z_]{1,39}")
_DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
_PART = re.compile(r"([1-9][0-9]{0,8})/([1-9][0-9]{0,8})")


@dataclass(frozen=True)
class Refus:
    ligne: int
    raison: str
    champ: str | None = None
    texte: str | None = None


@dataclass
class Fait:
    ligne: int
    sorte: str
    champs: dict
    absents: tuple = ()


@dataclass(frozen=True)
class Connu:
    ancres: dict = field(default_factory=dict)
    refs: dict = field(default_factory=dict)
    dates_acte: dict = field(default_factory=dict)
    identites: frozenset = frozenset()


@dataclass
class Lecture:
    lisible: bool
    faits: list = field(default_factory=list)
    refus: list = field(default_factory=list)
    raison: str | None = None

    def absences(self):
        return Counter((f.sorte, c) for f in self.faits for c in f.absents)


class _Illisible(ValueError):
    pass


class _Decimal(str):
    pass


def _objet(paires):
    obj = {}
    for cle, valeur in paires:
        if cle in obj:
            raise _Illisible("clé répétée")
        obj[cle] = valeur
    return obj


def _constante(_nom):
    raise _Illisible("NaN ou infini")


def _entier(texte):
    if len(texte.lstrip("-")) > CHIFFRES_MAX:
        raise _Illisible("nombre géant")
    return int(texte)


_JSON = json.JSONDecoder(object_pairs_hook=_objet, parse_constant=_constante, parse_int=_entier, parse_float=_Decimal)


def _lignes(contenu):
    if contenu.startswith(b"\xef\xbb\xbf"):
        contenu = contenu[3:]
    for n, brut in enumerate(contenu.split(b"\n"), 1):
        if not brut.strip(b" \t\r"):
            continue
        if len(brut) > LONGUEUR_LIGNE:
            yield n, None
            continue
        try:
            yield n, brut.decode("utf-8")
        except UnicodeDecodeError:
            yield n, None


def _objet_lu(texte):
    if texte is None:
        return None
    try:
        obj = _JSON.decode(texte)
    except (ValueError, RecursionError):
        return None
    return obj if type(obj) is dict else None


def _sorte(obj):
    s = obj.get("fait")
    return s if type(s) is str and s in SORTES else None


def _existe(date):
    try:
        datetime.date.fromisoformat(date)
    except ValueError:
        return False
    return True


def _forme(genre, v):
    g = genre[0]
    if g == "liste":
        return None if type(v) is str and v in genre[1] else "R5"
    if g == "mot":
        return None if type(v) is str and _MOT.fullmatch(v) else "R5"
    if g == "identifiant":
        return None if type(v) is str and _IDENTIFIANT.fullmatch(v) else "R6"
    if g == "date":
        return None if type(v) is str and _DATE.fullmatch(v) and _existe(v) else "R6"
    if g == "entier":
        return None if type(v) is int and 0 <= v <= ENTIER_MAX else "R6"
    if g == "part":
        m = _PART.fullmatch(v) if type(v) is str else None
        return None if m and int(m.group(1)) <= int(m.group(2)) else "R6"
    if g == "raisons":
        if type(v) is not dict or not v or any(type(c) is not str or type(x) is not str for c, x in v.items()):
            return "R6"
        return None if all(x in CAUSES_DU_FICHIER for x in v.values()) else "R5"
    return None if type(v) is str and v.strip() and len(v) <= LONGUEUR_TEXTE else "R6"


def _usages(v):
    if type(v) is not list or not 1 <= len(v) <= USAGES_MAX or any(type(u) is not dict for u in v):
        return "R6", "usages"
    for u in v:
        if any(c not in GENRES_USAGE for c in u):
            return "R3", "usages"
        dits = {c: x for c, x in u.items() if x is not None}
        for c in USAGE[1] + USAGE[2]:
            if c in dits and _forme(GENRES_USAGE[c], dits[c]):
                return _forme(GENRES_USAGE[c], dits[c]), f"usages.{c}"
        for c in USAGE[1]:
            if c not in dits:
                return "R4", f"usages.{c}"
    return None, None


def _controler(n, obj):
    sorte = _sorte(obj)
    if sorte is None:
        return Refus(n, "R2")
    _, oblig, facult, _ = SORTES[sorte]
    for cle in obj:
        if cle != "fait" and cle not in oblig + facult:
            return Refus(n, "R3", cle if cle in CHAMPS_DU_CONTRAT else None)
    champs = {c: v for c, v in obj.items() if c != "fait" and (v is not None or c == "lie")}
    for c in oblig + facult:
        if c in champs and not (c == "lie" and champs[c] is None):
            raison, ou = _usages(champs[c]) if c == "usages" else (_forme(GENRES[(sorte, c)], champs[c]), c)
            if raison:
                return Refus(n, raison, ou)
    exiges = ()
    if sorte == "personne" and champs.get("nature") in PAR_NATURE:
        exiges, propres = PAR_NATURE[champs["nature"]]
        autres = set().union(*(p for nature, (_, p) in PAR_NATURE.items() if nature != champs["nature"])) - propres
        for c in facult:
            if c in champs and c in autres:
                return Refus(n, "R3", c)
    raisons = champs.get("raisons", {})
    if any(c not in RAISONNABLES[sorte] for c in raisons):
        return Refus(n, "R3", "raisons")
    if any(c in champs for c in raisons):
        return Refus(n, "R14", "raisons")
    absents = []
    for c in oblig + facult:
        if c in champs:
            continue
        if (sorte, c) in TAISABLES and (c != "accord_expres" or champs.get("type") == identite.TYPE_A_ACCORD) \
                and (sorte != "personne" or c not in PROPRES or c in exiges):
            absents.append(c)
        elif c in oblig or c in exiges:
            return Refus(n, "R4", c)
    vises = sum(c in champs for c in VISES)
    if sorte == "fin" and vises != 1:
        return Refus(n, "R4" if vises == 0 else "R14", UNE_CIBLE)
    if sorte == "personne" and champs.get("type_collectif") == "demembrement":
        return Refus(n, "R14", "type_collectif")
    if sorte == "lien" and champs.get("type") == "mandataire_commun" and "lot" not in champs:
        return Refus(n, "R14", "lot")
    if sorte == "mutation" and "notifie_syndic_le" in champs and champs["notifie_syndic_le"] < champs.get("date_acte", ""):
        return Refus(n, "R11", "notifie_syndic_le")
    if "usages" in champs:
        champs["usages"] = [{c: x for c, x in u.items() if x is not None} for u in champs["usages"]]
    return Fait(n, sorte, champs, tuple(absents))


def _identites(sorte, obj):
    valeurs = [v for c, v in obj.items() if GENRES.get((sorte, c), ("",))[0] == "fiche"
               and GENRES[(sorte, c)][1] not in identite.NON_DESIGNANTS]
    if sorte == "coordonnee" and type(obj.get("usages")) is list:
        valeurs += [u.get("precision") for u in obj["usages"] if type(u) is dict]
    return {v.strip().casefold() for v in valeurs if type(v) is str and len(v.strip()) >= identite.LONGUEUR_MINIMALE}


def _dans_la_chaine(fait):
    _, oblig, facult, _ = SORTES[fait.sorte]
    for c in oblig + facult:
        v = fait.champs.get(c)
        if c == "usages" and v:
            yield from (("usages", u.get("usage"), True) for u in v)
        elif v is not None and c != "usages" and GENRES[(fait.sorte, c)][0] in ("identifiant", "texte", "mot"):
            yield c, v, GENRES[(fait.sorte, c)][0] != "identifiant"


def _declarations(lus, refus):
    vus, ancres, refs = set(), set(), {}
    for n, sorte, obj in lus:
        champ = "ref" if "ref" in SORTES[sorte][1] else ("id" if "id" in SORTES[sorte][1] else None)
        v = obj.get(champ)
        if champ is None or type(v) is not str or not _IDENTIFIANT.fullmatch(v):
            continue
        if champ == "ref":
            refs.setdefault(v, sorte)
            cle = ("ref", v)
        else:
            ancres.add((sorte, v))
            source = obj.get("source") if sorte != "source" else None
            cle = (sorte, v, source if type(source) is str else None)
        if cle in vus:
            refus.setdefault(n, Refus(n, "R9", champ))
        vus.add(cle)
    return ancres, refs


def _croiser(f, connu, ancres, refs, actes, tout, noms):
    for c, v, en_entier in _dans_la_chaine(f):
        motif = tout if en_entier else noms
        if motif is not None and type(v) is str and motif.search(v.casefold()):
            return Refus(f.ligne, "R7", c)
    for c, cible in RENVOIS.items():
        v = f.champs.get(c)
        if v is None:
            continue
        if cible == "ref":
            if (refs.get(v) or connu.refs.get(v)) not in FINISSABLES:
                return Refus(f.ligne, "R8", c)
        elif (cible, v) not in ancres and v not in connu.ancres.get(cible, ()):
            return Refus(f.ligne, "R8", c)
    mutation = f.champs.get("mutation")
    if mutation and f.sorte in ("detention", "fin"):
        c = "date_effet" if f.sorte == "detention" else "date_fin"
        dates = actes.get(mutation, set()) | ({connu.dates_acte[mutation]} if connu.dates_acte.get(mutation) else set())
        if c in f.champs and dates and f.champs[c] not in dates:
            return Refus(f.ligne, "R12", c)
    return None


def lire(contenu: bytes, connu: Connu | None = None) -> Lecture:
    connu = connu or Connu()
    lignes = list(_lignes(contenu))
    entete = _objet_lu(lignes[0][1]) if lignes else None
    if entete != {"fait": "entete", "format": FORMAT}:
        return Lecture(False, raison="en-tête absent, ou format inconnu : le fichier entier est refusé")
    refus, faits, lus = {}, [], []
    for n, texte in lignes[1:]:
        obj = _objet_lu(texte)
        if obj is None:
            refus[n] = Refus(n, "R1")
            continue
        if _sorte(obj):
            lus.append((n, _sorte(obj), obj))
        r = _controler(n, obj)
        if isinstance(r, Refus):
            refus[n] = r
        else:
            faits.append(r)
    ancres, refs = _declarations(lus, refus)
    connues = set(connu.identites).union(*(_identites(s, obj) for _, s, obj in lus))
    tout = identite._motif(connues)
    noms = identite._motif({v for v in connues if any(ch.isalpha() for ch in v)})
    actes = {}
    for f in faits:
        if f.sorte == "mutation" and "date_acte" in f.champs:
            actes.setdefault(f.champs["id"], set()).add(f.champs["date_acte"])
    gardes = []
    for f in faits:
        r = refus.get(f.ligne) or _croiser(f, connu, ancres, refs, actes, tout, noms)
        if r:
            refus[f.ligne] = r
        else:
            gardes.append(f)
    return Lecture(True, gardes, sorted(refus.values(), key=lambda r: r.ligne))
