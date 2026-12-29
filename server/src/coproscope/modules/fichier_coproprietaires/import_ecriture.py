from __future__ import annotations

import contextlib
import hashlib
import json
import sqlite3
from collections import Counter
from fractions import Fraction
from pathlib import Path

from . import identite, schema, silences
from .import_compte_rendu import CompteRendu
from .import_controles import controler, valeurs_nouvelles
from .import_lecture import FINISSABLES, NATURE_TUE, PROPRES, RENVOIS, SORTES, UNE_CIBLE, VISES, Connu, Refus, lire
from .registre import AVEC_ORIGINE, VOTANTS, Registre

ORIGINE = "IMPORTE"
MOTIF = "import d'un fichier de faits"
ANCRES = {"source": "sources", "cle": "cles_repartition", "lot": "lots", "personne": "personnes", "mutation": "mutations"}
COLONNE = {"source": "source_id", "cle": "cle_repartition", "lot": "lot_id", "personne": "personne_id",
           "mutation": "mutation_id", "collectif": "collectif_id", "membre": "membre_id", "lie": "lie_id"}
SORTE_DE_TABLE = {table: sorte for sorte, (table, *_) in SORTES.items()}
MOTIVEES = {t for t, defs in schema.T.items() if schema.MOTIF in defs}
NON_ECRIT, INCONNU, SANS = "le fait ne s'écrit pas", "inconnu", "le fait s'écrit sans la valeur"
SILENCES = {("detention", "part"): NON_ECRIT, ("detention", "droit"): NON_ECRIT, ("personne", "nature"): SANS,
            ("fin", "date_fin"): NON_ECRIT, ("coordonnee", "accord_expres"): INCONNU,
            ("mutation", "date_acte"): SANS, ("membre", "part"): SANS, ("personne", "siege"): SANS}
TRANSFERT_SANS_DATE = ("detention", "date_effet")
ATTESTATION = ("date_effet", "date_piece", "source_id")
FAIT = {"rattachements_lot": ("lot_id", "personne_id", "droit", "part"),
        "membres_collectif": ("collectif_id", "membre_id", "droit", "part"),
        "coordonnees": ("personne_id", "type", "valeur"), "fins": ("table_cible", "ligne_cible", "date_fin")}


def _rang():
    besoins = {}
    for s, (_, oblig, facult, _) in SORTES.items():
        cibles = {RENVOIS[c] for c in oblig + facult if c in RENVOIS}
        besoins[s] = (cibles - {"ref", s}) | (set(FINISSABLES) if "ref" in cibles else set())
    ordre = []
    while len(ordre) < len(SORTES):
        ordre.append(next(s for s in SORTES if s not in ordre and besoins[s] <= set(ordre)))
    return tuple(ordre)


RANG = _rang()


def _destinations(sorte, c):
    table, _, _, noms = SORTES[sorte]
    if c in ("ref", "usages", "raisons") or c in VISES:
        return []
    if c == "id":
        k = schema.PK[ANCRES[sorte]]
        return [("ancre", k), ("ligne", k)]
    if c in COLONNE:
        return [("ligne", COLONNE[c])] + ([("ancre", "source_id")] if c == "source" and sorte in ANCRES else [])
    t, _, col = noms.get(c, c).rpartition(".")
    if not t:
        return [("ligne", col)]
    return [("ancre", col)] + ([("ligne", col)] if col in dict(schema.colonnes(schema.T[table])) else [])


CHAMPS = {s: oblig + facult for s, (_, oblig, facult, _) in SORTES.items()}
LIGNE = {s: {col: c for c in CHAMPS[s] for cible, col in _destinations(s, c) if cible == "ligne"} for s in SORTES}
LIGNE["fin"].update(dict.fromkeys(("table_cible", "ligne_cible"), UNE_CIBLE))
LIGNE["coordonnee"]["usages"] = "usages"
ATTRIBUTS = {s: {col: c for c in CHAMPS[s] for cible, col in _destinations(s, c)
                 if cible == "ancre" and col not in (schema.PK[ANCRES[s]], "source_id")} for s in ANCRES}
NON_GARDES = {s: [c for col, c in LIGNE[s].items() if col not in FAIT[t]
                  and col in identite.IDENTITE.get(t, ()) + (identite.TEXTE_LIBRE_DE_TRACE,)]
              for s, (t, *_) in SORTES.items() if t in FAIT}


def _colonnes(sorte, champs):
    ancre, ligne = {}, {}
    for c, v in champs.items():
        for cible, col in _destinations(sorte, c):
            (ancre if cible == "ancre" else ligne)[col] = v
    if "part" in ligne:
        ligne["qp_num"], ligne["qp_den"] = (int(x) for x in ligne.pop("part").split("/"))
    return ancre, ligne


def _valeurs(sorte, cols, sauf=()):
    out = {col: cols.get(col) for col in LIGNE[sorte] if col not in sauf and col != "part"}
    if "part" in LIGNE[sorte]:
        out["part"] = Fraction(cols["qp_num"], cols["qp_den"]) if cols.get("qp_num") is not None else None
    return out


def _ecart(sorte, a, b):
    return next((LIGNE[sorte].get(col, col) for col in sorted(set(a) | set(b)) if a.get(col) != b.get(col)), None)


def _garde_sa_raison(table, colonne):
    return any(colonne in (colonnes or (champ,)) for champ, colonnes in silences.TABLE.get(table, {}).items())


def _fait(sorte, table, cols):
    v = _valeurs(sorte, cols, ATTESTATION)
    return {c: v.get(c) for c in FAIT[table]} if table in FAIT else v


def _usages(usages):
    return Counter((u["usage"], u["declare_par_interesse"], u.get("precision")) for u in usages)


class _Defaire(Exception):
    pass


class _Ecriture:
    def __init__(self, R, tx, cr, faits):
        self.R, self.db, self.tx, self.cr = R, R.db, tx, cr
        self.refus = {}
        self.tombes = {}
        self.ecrit_par = {}
        self.lignes = 0
        self.pieces = {}
        self.attributs = self._attributs(faits)
        self.fins_annoncees = {}
        for g in faits:
            if g.sorte == "fin" and "vise_ref" in g.champs:
                self.fins_annoncees.setdefault(g.champs["vise_ref"], []).append(g)

    def _lignes(self, table, filtre, params, ordre="1"):
        q = f"SELECT x.* FROM {table} x WHERE {filtre} AND {self.R._valide(table)} ORDER BY {ordre}"
        return self.db.execute(q, {**params, "K": self.tx.id}).fetchall()

    def _attributs(self, faits):
        out, connues = {}, set()
        for f in faits:
            if not ATTRIBUTS.get(f.sorte):
                continue
            cle, table = (f.sorte, f.champs["id"]), ANCRES[f.sorte]
            if cle not in out:
                r = self.db.execute(f"SELECT * FROM {table} WHERE {schema.PK[table]} = ?", (cle[1],)).fetchone()
                out[cle] = {col: r[col] for col in ATTRIBUTS[f.sorte]} if r else {}
                if r:
                    connues.add(cle)
            if cle not in connues:
                for col, c in ATTRIBUTS[f.sorte].items():
                    if c in f.champs:
                        out[cle].setdefault(col, f.champs[c])
        return out

    def _piece(self, sid):
        if sid not in self.pieces:
            e = self.R._courant("sources_etats", "source_id", sid, self.tx.id)
            self.pieces[sid] = (e and e["date_piece"]) or ""
        return self.pieces[sid]

    def _date_acte(self, mid):
        e = self.R._courant("mutations_etats", "mutation_id", mid, self.tx.id) if mid else None
        return e["date_acte"] if e else None

    def _meme_depart(self, table, ligne):
        cles = schema.UNIQUES[table]
        filtre = " AND ".join(f"x.{c} IS :{c}" for c in cles) + " AND COALESCE(x.date_effet, x.date_piece) = :depart"
        r = self._lignes(table, filtre, {**{c: ligne.get(c) for c in cles},
                                         "depart": ligne.get("date_effet") or ligne["date_piece"]})
        return r[0] if r else None

    def ecrire(self, f):
        manque = self._manque(f)
        if manque:
            (self.cr.cascade if manque == "incomplet" else self.cr.apres_refus)[f.sorte] += 1
            self._tomber(f, manque)
            return
        avant, self.tus, self.perdues = self.lignes, Counter(), Counter()
        self.db.execute("SAVEPOINT ligne")
        try:
            issue = self._ecrire(f, dict(f.champs))
        except sqlite3.IntegrityError as erreur:
            issue = [Refus(f.ligne, "R15", texte=str(erreur))]
        if isinstance(issue, list):
            self.db.execute("ROLLBACK TO ligne")
            self.lignes = avant
            for r in issue:
                self.refus.setdefault(r.ligne, r)
        else:
            getattr(self.cr, issue)[f.sorte] += 1
            self.cr.absences.update(self.tus)
            self.cr.identites_non_gardees.update(self.perdues)
        self.db.execute("RELEASE ligne")

    def _manque(self, f):
        for c, sorte in RENVOIS.items():
            v = f.champs.get(c)
            if v is None:
                continue
            if sorte == "ref":
                cle, present = ("ref", v), self.db.execute("SELECT 1 FROM refs WHERE ref = ?", (v,)).fetchone()
            else:
                table = ANCRES[sorte]
                cle, present = (sorte, v), self._lignes(table, f"x.{schema.PK[table]} = :v", {"v": v})
            if not present:
                return self.tombes.get(cle, "refus")
        return None

    def _tomber(self, f, raison):
        for c, cle in (("ref", "ref"), ("id", f.sorte)):
            if c in f.champs:
                self.tombes.setdefault((cle, f.champs[c]), raison)

    def _ajouter(self, table, f, **cols):
        if table in AVEC_ORIGINE:
            cols["origine"] = ORIGINE
        causes = {c: v for c, v in f.champs.get("raisons", {}).items() if c in silences.TABLE.get(table, {})}
        rowid = self.tx.ajouter(table, silence="import_fichier", causes=causes, **cols)
        self.ecrit_par[(table, rowid)] = f.ligne
        self.lignes += 1
        return rowid

    def _ecrire_ligne(self, f, table, ligne, motif):
        self._ajouter(table, f, **ligne, **({"motif": motif} if table in MOTIVEES else {}))
        return "mises_a_jour" if motif == "mise_a_jour" and table in MOTIVEES else "ecrites"

    def _ecrire(self, f, champs):
        if not self._deriver(f, champs):
            self._tomber(f, "incomplet")
            return "incompletes"
        if f.sorte == "personne" and champs.get("nature") is None:
            propre = next((c for c in sorted(PROPRES) if c in champs), None)
            manque = next((c for c in NATURE_TUE if not champs.get(c)), None)
            if propre or manque:
                return [Refus(f.ligne, "R3", propre) if propre else Refus(f.ligne, "R4", manque)]
        if f.sorte in ANCRES:
            return self._ancre(f, champs)
        if "ref" in champs:
            return self._par_ref(f, champs)
        return self._valeur_datee(f, _colonnes(f.sorte, champs)[1])

    def _deriver(self, f, champs):
        if f.sorte == "personne" and "nature" not in champs:
            nature = self.attributs.get(("personne", champs["id"]), {}).get("nature")
            if nature:
                champs["nature"] = nature
        acte = self._date_acte(champs.get("mutation"))
        if f.sorte == "fin" and "date_fin" not in champs and acte:
            champs["date_fin"] = acte
        if f.sorte == "detention" and "date_effet" not in champs and "mutation" in champs:
            if acte:
                champs["date_effet"] = acte
            else:
                self.tus[TRANSFERT_SANS_DATE] += 1
        ecrit = True
        for c in f.absents:
            if c not in champs:
                self.tus[(f.sorte, c)] += 1
                if SILENCES[(f.sorte, c)] == INCONNU:
                    champs[c] = INCONNU
                ecrit = ecrit and SILENCES[(f.sorte, c)] != NON_ECRIT
        return ecrit

    def _egalite(self, f, table, rowid, champ):
        autre = self.ecrit_par.get((table, rowid))
        return [Refus(f.ligne, "R16", champ)] + ([Refus(autre, "R16", champ)] if autre is not None else [])

    def _autre_valeur(self, f, table, r, champ):
        return [Refus(f.ligne, "R10", champ)] if r["tx_id"] < self.tx.id else self._egalite(f, table, r["ligne_id"], champ)

    def _ancre(self, f, champs):
        table, attrs = ANCRES[f.sorte], self.attributs.get((f.sorte, champs["id"]), {})
        for col, c in ATTRIBUTS[f.sorte].items():
            if c in champs and champs[c] != attrs.get(col):
                return [Refus(f.ligne, "R10", c)]
        cols_ancre, ligne = _colonnes(f.sorte, champs)
        k = schema.PK[table]
        neuve = self.db.execute(f"SELECT 1 FROM {table} WHERE {k} = ?", (champs["id"],)).fetchone() is None
        if neuve:
            self._ajouter(table, f, **{**cols_ancre, **attrs})
        elif not self._lignes(table, f"x.{k} = :v", {"v": champs["id"]}):
            return [Refus(f.ligne, "R10", "id")]
        if SORTES[f.sorte][0] in schema.UNIQUES:
            return self._valeur_datee(f, ligne, neuve)
        return self._etat(f, ligne, neuve)

    def _etat(self, f, ligne, neuve):
        table = SORTES[f.sorte][0]
        if neuve:
            return self._ecrire_ligne(f, table, ligne, "creation")
        k = schema.PK[ANCRES[f.sorte]]
        lus = [(e, _valeurs(f.sorte, e, ("source_id",))) for e in (self.R._avec_identite(table, dict(r)) for r in
               self._lignes(table, f"x.{k} = :v", {"v": ligne[k]}, "x.tx_id, x.ligne_id"))]
        vals = _valeurs(f.sorte, ligne, ("source_id",))
        meme_piece = [v for e, v in lus if e["source_id"] == ligne["source_id"]]
        if vals in meme_piece or (lus and lus[-1][1] == vals):
            return "deja_vues"
        if meme_piece:
            return [Refus(f.ligne, "R10", _ecart(f.sorte, vals, meme_piece[-1]))]
        if lus:
            courant, valeurs_courantes = lus[-1]
            piece, piece_courante = self._piece(ligne["source_id"]), self._piece(courant["source_id"])
            if piece < piece_courante:
                return [Refus(f.ligne, "R10", "source")]
            if piece == piece_courante:
                return self._egalite(f, table, courant["ligne_id"], _ecart(f.sorte, vals, valeurs_courantes))
            tu = next((c for c in sorted(vals) if vals[c] is None and valeurs_courantes[c] is not None
                       and not _garde_sa_raison(table, c)), None)
            if tu:
                return [Refus(f.ligne, "R10", LIGNE[f.sorte].get(tu, tu))]
        return self._ecrire_ligne(f, table, ligne, "mise_a_jour")

    def _valeur_datee(self, f, ligne, neuve=False):
        table = SORTES[f.sorte][0]
        r = None if neuve else self._meme_depart(table, ligne)
        if r is not None:
            sauf = (*schema.UNIQUES[table], "date_effet", "date_piece", "source_id")
            ecart = _ecart(f.sorte, _valeurs(f.sorte, ligne, sauf),
                           _valeurs(f.sorte, self.R._avec_identite(table, dict(r)), sauf))
            return "deja_vues" if ecart is None else self._autre_valeur(f, table, r, ecart)
        return self._ecrire_ligne(f, table, ligne, "creation" if neuve else "mise_a_jour")

    def _par_ref(self, f, champs):
        table = SORTES[f.sorte][0]
        ligne = _colonnes(f.sorte, champs)[1]
        if any(c in champs for c in VISES):
            ligne.update(self._cible(champs))
        vise = self.db.execute("SELECT * FROM refs WHERE ref = ?", (champs["ref"],)).fetchone()
        if vise is not None:
            return self._ref_connue(f, champs, ligne, table, vise)
        meme = self._meme_depart(table, ligne) if table in schema.UNIQUES else self._meme_fait(f, table, ligne)
        if meme is not None:
            ecart = _ecart(f.sorte, _fait(f.sorte, table, ligne), _fait(f.sorte, table, self.R._avec_identite(table, dict(meme))))
            if ecart is not None:
                return self._autre_valeur(f, table, meme, ecart)
            self._attester(f, table, meme["ligne_id"], ligne, champs, ecrit=False)
            self.perdues.update((f.sorte, c) for c in NON_GARDES.get(f.sorte, ()) if champs.get(c) is not None)
            return "fusionnees"
        if "type_lien" in ligne:
            egalite = self._votants_a_egalite(f, table, ligne)
            if egalite:
                return egalite
        self._attester(f, table, self._ajouter(table, f, **ligne), ligne, champs, ecrit=True)
        return "ecrites"

    def _attester(self, f, table, ligne_id, ligne, champs, ecrit):
        self._ajouter("refs", f, ref=champs["ref"], table_cible=table, ligne_cible=str(ligne_id), ecrit_la_ligne=int(ecrit),
                      **{c: ligne.get(c) for c in (*ATTESTATION, *schema.DITS)})
        for u in champs.get("usages", ()):
            self._ajouter("usages_coordonnees", f, coordonnee_id=ligne_id, usage=u["usage"],
                          declare_par_interesse=u["declare_par_interesse"], precision=u.get("precision"),
                          **{c: ligne.get(c) for c in ATTESTATION})

    def _meme_fait(self, f, table, ligne):
        if table not in FAIT:
            return None
        colonnes = dict(schema.colonnes(schema.T[table]))
        cles = [c for c in FAIT[table] if c in colonnes]
        attendu, depart = _fait(f.sorte, table, ligne), ligne.get("date_effet") or ligne["date_piece"]
        for r in self._lignes(table, " AND ".join(f"x.{c} IS :{c}" for c in cles), {c: ligne.get(c) for c in cles},
                              "x.ligne_id"):
            if _fait(f.sorte, table, self.R._avec_identite(table, dict(r))) == attendu:
                fin = self._fin_de(table, r["ligne_id"])
                if fin is None or fin > depart:
                    return r
        return None

    def _fin_de(self, table, ligne_id):
        refs = [r[0] for r in self.db.execute("SELECT ref FROM refs WHERE table_cible = ? AND ligne_cible = ?",
                                              (table, str(ligne_id)))]
        dates = [g.champs.get("date_fin") or self._date_acte(g.champs.get("mutation"))
                 for ref in refs for g in self.fins_annoncees.get(ref, ())]
        dates += [r["date_fin"] for r in self._lignes("fins", "x.table_cible = :t AND x.ligne_cible = :l",
                                                      {"t": table, "l": str(ligne_id)})]
        return min((d for d in dates if d), default=None)

    def _ref_connue(self, f, champs, ligne, table, vise):
        lus = self._lignes(table, "x.ligne_id = :l", {"l": int(vise["ligne_cible"])}) if vise["table_cible"] == table else []
        if not lus:
            return [Refus(f.ligne, "R10", "ref")]
        lu = self.R._avec_identite(table, dict(lus[0]))
        a, b = ((_valeurs(f.sorte, ligne), _valeurs(f.sorte, lu)) if vise["ecrit_la_ligne"]
                else (_fait(f.sorte, table, ligne), _fait(f.sorte, table, lu)))
        a.update({c: ligne.get(c) for c in (*ATTESTATION, *schema.DITS)})
        b.update({c: vise[c] for c in (*ATTESTATION, *schema.DITS)})
        if "usages" in LIGNE[f.sorte]:
            a["usages"], b["usages"] = _usages(champs.get("usages", ())), self._usages_lus(lu["ligne_id"], vise)
        ecart = _ecart(f.sorte, a, b)
        return "deja_vues" if ecart is None else [Refus(f.ligne, "R10", ecart)]

    def _usages_lus(self, coordonnee_id, piece):
        filtre = "x.coordonnee_id = :c AND x.source_id = :s AND x.date_piece = :p AND x.date_effet IS :e"
        params = {"c": coordonnee_id, "s": piece["source_id"], "p": piece["date_piece"], "e": piece["date_effet"]}
        return _usages(self.R._avec_identite("usages_coordonnees", dict(r)) for r in
                       self._lignes("usages_coordonnees", filtre, params))

    def _cible(self, champs):
        c = next(c for c in VISES if c in champs)
        if RENVOIS[c] == "ref":
            r = self.db.execute("SELECT table_cible, ligne_cible FROM refs WHERE ref = ?", (champs[c],)).fetchone()
            return {"table_cible": r["table_cible"], "ligne_cible": r["ligne_cible"]}
        return {"table_cible": ANCRES[RENVOIS[c]], "ligne_cible": champs[c]}

    def _votants_a_egalite(self, f, table, ligne):
        nature = self.db.execute("SELECT nature FROM personnes WHERE personne_id = ?", (ligne["personne_id"],)).fetchone()[0]
        types = VOTANTS.get(nature) or tuple(sorted(set().union(*VOTANTS.values())))
        if ligne["type_lien"] not in types:
            return None
        filtre = (f"x.personne_id = :p AND x.type_lien IN ({','.join(repr(t) for t in types)}) "
                  "AND COALESCE(x.date_effet, x.date_piece) = :depart AND NOT (x.type_lien IS :t AND x.lie_id IS :l)")
        r = self._lignes(table, filtre, {"p": ligne["personne_id"], "t": ligne["type_lien"], "l": ligne.get("lie_id"),
                                         "depart": ligne.get("date_effet") or ligne["date_piece"]})
        if not r:
            return None
        return [Refus(f.ligne, "R16", "type")] if r[0]["tx_id"] < self.tx.id else self._egalite(f, table, r[0]["ligne_id"], "type")


def connu_du_registre(R, K):
    ancres = {sorte: set(R._ancres(table, K)) for sorte, table in ANCRES.items()}
    refs = {r[0]: SORTE_DE_TABLE[r[1]] for r in R.db.execute("SELECT ref, table_cible FROM refs WHERE tx_id <= ?", (K,))}
    actes = {m: e["date_acte"] for m in ancres["mutation"] if (e := R.mutation(m, K)) and e["date_acte"]}
    return Connu(ancres, refs, actes, frozenset(identite.valeurs_connues(R.db)))


def _ordonner(R, K, faits):
    pieces = {f.champs["id"]: f.champs["date_piece"] for f in faits if f.sorte == "source"}

    def piece(f):
        if "date_piece" in f.champs:
            return f.champs["date_piece"]
        sid = f.champs["source"]
        if sid not in pieces:
            e = R._courant("sources_etats", "source_id", sid, K)
            pieces[sid] = (e and e["date_piece"]) or ""
        return pieces[sid]
    return sorted(faits, key=lambda f: (RANG.index(f.sorte), piece(f), json.dumps(f.champs, sort_keys=True, ensure_ascii=False)))


def _motif(R, contenu, faits):
    comptes = Counter(f.sorte for f in faits)
    motif = f"{MOTIF} ; faits lus : " + ", ".join(f"{s} {comptes[s]}" for s in RANG if comptes[s])
    alea = R.alea_racine()
    return motif + (f" ; empreinte du fichier : {hashlib.sha256(bytes.fromhex(alea) + contenu).hexdigest()}" if alea else "")


def importer_dans(R, contenu, auteur, essai=False):
    tete = R.tete()
    K = tete["tx_id"] if tete else 0
    lu = lire(contenu, connu_du_registre(R, K))
    cr = CompteRendu(essai=essai, lisible=lu.lisible, raison=lu.raison, lues=len(lu.faits) + len(lu.refus))
    if not lu.lisible:
        return cr
    faits = _ordonner(R, K, lu.faits)
    motif, connues = _motif(R, contenu, faits), identite.valeurs_connues(R.db)
    with contextlib.suppress(_Defaire), R.transaction(auteur, motif) as tx:
        e = _Ecriture(R, tx, cr, faits)
        for f in faits:
            e.ecrire(f)
        try:
            identite.detecter_transaction(R.db, tx.id, connues)
        except sqlite3.IntegrityError as erreur:
            e.refus.setdefault(0, Refus(0, "R15", texte=str(erreur)))
        cr.refus = sorted({**{r.ligne: r for r in lu.refus}, **e.refus}.values(), key=lambda r: r.ligne)
        cr.controles, cr.valeurs_nouvelles = controler(R, tx.id), valeurs_nouvelles(R, tx.id)
        if cr.refus or essai or not e.lignes:
            raise _Defaire
        cr.tx = tx.id
    if cr.ecrit:
        cr.tete = R.tete()["empreinte"]
    cr.anomalies_de_chaine = len(R.verifier())
    return cr


def importer(chemin, contenu, auteur, *, instance_id, lieu, essai=False):
    chemin = Path(chemin)
    if chemin.exists():
        R = Registre(chemin)
        try:
            return importer_dans(R, contenu, auteur, essai)
        finally:
            R.db.close()
    cr = None
    with contextlib.suppress(_Defaire), Registre.naissance(chemin) as R:
        R.poser_racine(instance_id, lieu)
        cr = importer_dans(R, contenu, auteur, essai)
        if not cr.ecrit:
            raise _Defaire
    return cr
