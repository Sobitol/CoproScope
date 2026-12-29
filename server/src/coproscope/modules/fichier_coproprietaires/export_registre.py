from __future__ import annotations

import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field

from . import schema, silences
from . import import_ecriture as E
from .import_lecture import CAUSES_DU_FICHIER, FINISSABLES, PAR_NATURE, PROPRES, RAISONNABLES, RENVOIS, SORTES, VISES

CHAMPS = E.CHAMPS
SPECIAUX = ("ref", "usages", "raisons", "part", "lie", *VISES)
HISTOIRE = {"ligne_id", "tx_id", "origine", "motif", "identite_effacee"}
TABLES_A_REF = {SORTES[s][0]: s for s in FINISSABLES}
TABLES_VISEES = {E.ANCRES[RENVOIS[c]]: c for c in VISES if RENVOIS[c] != "ref"}
ETATS = [s for s in E.ANCRES if SORTES[s][0] not in schema.UNIQUES]
SORTES_A_REF = [s for s, (_, oblig, facult, _) in SORTES.items() if "ref" in oblig + facult]
A_PART = {"part": ("qp_num", "qp_den"), "vise_ref": ("table_cible", "ligne_cible")}
DEFAUT_LITTERAL = re.compile(r"\bDEFAULT\s+(?:'([^']*)'|(-?\d+(?:\.\d+)?)\b)")


def valeur_par_defaut(definition: str):
    trouve = DEFAUT_LITTERAL.search(definition)
    if trouve is None:
        return None
    if trouve.group(1) is not None:
        return trouve.group(1)
    nombre = trouve.group(2)
    return float(nombre) if "." in nombre else int(nombre)


@dataclass(eq=False)
class Noeud:
    sorte: str
    champs: dict
    table: str
    origine: str | None = None
    efface: bool = False
    ecarts: tuple = ()
    silences_perdus: int = 0
    anterieurs: int = 0
    attestation: bool = False
    cause: str | None = None
    code: str | None = None
    regles: list = field(default_factory=list)
    cite: tuple = ()
    fournit: tuple = ()
    soutient: tuple = ()

    def ligne_du_fichier(self) -> dict:
        _, oblig, facult, _ = SORTES[self.sorte]
        return {"fait": self.sorte, **{c: self.champs[c] for c in oblig + facult if c in self.champs}}


def _cles(n: Noeud):
    cite = tuple((RENVOIS[c], v) for c, v in n.champs.items() if c in RENVOIS and v is not None)
    fournit = ((n.sorte, n.champs["id"]),) if n.sorte in E.ANCRES else ()
    if "ref" in n.champs:
        fournit += (("ref", n.champs["ref"]),)
    par_sorte = {"detention": "personne", "membre": "membre", "lien": "lie"}
    return cite, fournit, ((n.champs[par_sorte[n.sorte]],) if n.champs.get(par_sorte.get(n.sorte)) else ())


class Lecteur:

    def __init__(self, R, K):
        self.R, self.K = R, K
        self.perte = defaultdict(Counter)
        self.noeuds = []
        self._valides = {}
        self.refs = defaultdict(list)
        for r in R.db.execute("SELECT * FROM refs WHERE tx_id <= ? ORDER BY tx_id, ref", (K,)):
            self.refs[(r["table_cible"], r["ligne_cible"])].append(dict(r))
        self.toutes_refs = {r["ref"] for rs in self.refs.values() for r in rs}
        self._noms = {}
        self.silences = defaultdict(dict)
        for r in self.valides("silences"):
            self.silences[(r["table_cible"], r["ligne_cible"])][r["champ"]] = r
        self.fins = {(r["table_cible"], r["ligne_cible"]) for r in self.valides("fins")}

    def valides(self, table):
        if table not in self._valides:
            cle = schema.PK.get(table, "ligne_id")
            q = f"SELECT x.* FROM {table} x WHERE {self.R._valide(table)} ORDER BY x.{cle}"
            self._valides[table] = [dict(r) for r in self.R.db.execute(q, {"K": self.K})]
        return self._valides[table]

    def lire(self):
        ancres = {s: {r[schema.PK[E.ANCRES[s]]]: r for r in self.valides(E.ANCRES[s])} for s in E.ANCRES}
        for sorte in ETATS:
            table, col = SORTES[sorte][0], schema.PK[E.ANCRES[sorte]]
            par_ancre = Counter(r[col] for r in self.valides(table))
            if orphelines := sum(n for p, n in par_ancre.items() if p not in ancres[sorte]):
                self.perte["lignes_d_ancre_annulee"][table] += orphelines
            for pid, ancre in ancres[sorte].items():
                etat = self.R._courant(table, col, pid, self.K)
                self._ajouter(sorte, etat or {}, ancre, anterieurs=max(par_ancre[pid] - 1, 0))
        for sorte in (s for s in SORTES if s not in ETATS and s != "fin"):
            table, ancre_de = SORTES[sorte][0], E.ANCRES.get(sorte)
            for ligne in self.valides(table):
                ancre = ancres[sorte].get(ligne[schema.PK[E.ANCRES[sorte]]]) if ancre_de else None
                if ancre_de and ancre is None:
                    self.perte["lignes_d_ancre_annulee"][table] += 1
                    continue
                self._ajouter(sorte, self.R._avec_identite(table, ligne), ancre)
        self._fins()
        return self.noeuds

    def _fins(self):
        for ligne in self.valides("fins"):
            cible, cle = ligne["table_cible"], ligne["ligne_cible"]
            if cible in TABLES_A_REF:
                vise = {"vise_ref": self._ref(cible, cle)}
            elif cible in TABLES_VISEES:
                vise = {TABLES_VISEES[cible]: cle}
            else:
                self.perte["fins_hors_format"][cible] += 1
                continue
            self._ajouter("fin", self.R._avec_identite("fins", ligne), None, vise=vise)

    @staticmethod
    def _valeur(sorte, champ, ligne, ancre):
        for cible, col in E._destinations(sorte, champ):
            v = (ligne if cible == "ligne" else ancre or {}).get(col)
            if v is not None:
                return v
        return None

    def _ajouter(self, sorte, ligne, ancre, anterieurs=0, vise=None):
        table = SORTES[sorte][0]
        champs = {c: v for c in CHAMPS[sorte] if c not in SPECIAUX and (v := self._valeur(sorte, c, ligne, ancre)) is not None}
        if "part" in CHAMPS[sorte] and ligne.get("qp_num") is not None:
            champs["part"] = f"{ligne['qp_num']}/{ligne['qp_den']}"
        if "lie" in CHAMPS[sorte]:
            champs["lie"] = ligne.get("lie_id")
        if sorte in SORTES_A_REF:
            champs["ref"] = self._ref(table, str(ligne["ligne_id"]))
        champs.update(vise or {})
        vivants, effacee = self._usages(ligne) if sorte == "coordonnee" else ([], False)
        pieces = {(a["source_id"], a["date_piece"], a["date_effet"]) for a in self.refs.get((table, str(ligne.get("ligne_id"))), ())
                  if not a["ecrit_la_ligne"]}
        propres = [u for u, piece in vivants if piece not in pieces]
        if propres:
            champs["usages"] = propres
        n = Noeud(sorte, champs, table, ligne.get("origine"), bool(ligne.get("identite_effacee")) or effacee,
                  anterieurs=anterieurs)
        self._exclure_les_champs_d_une_autre_nature(n)
        self._raisons(n, ligne, ancre)
        n.ecarts += self._ecarts(n, ligne)
        if sorte in E.ANCRES and ancre and ligne.get("source_id") not in (None, ancre.get("source_id")):
            self.perte["sources_d_ancre_remplacees"][sorte] += 1
        self._poser(n)
        for a in (a for a in self.refs.get((table, str(ligne.get("ligne_id"))), ()) if not a["ecrit_la_ligne"]):
            self._attestation(n, a, vivants)

    def _poser(self, n):
        n.cite, n.fournit, n.soutient = _cles(n)
        self.noeuds.append(n)

    @staticmethod
    def _exclure_les_champs_d_une_autre_nature(n):
        if n.sorte != "personne":
            return
        propres = PAR_NATURE.get(n.champs.get("nature"), ((), set()))[1]
        for c in sorted(PROPRES - propres):
            if c in n.champs:
                del n.champs[c]
                n.ecarts += (f"personnes_etats.{c}",)

    @staticmethod
    def _ecarts(n, ligne):
        portees = {col for c in CHAMPS[n.sorte] for cible, col in E._destinations(n.sorte, c) if cible == "ligne"}
        portees |= {col for c, cols in A_PART.items() if c in CHAMPS[n.sorte] or c in n.champs for col in cols}
        colonnes = schema.colonnes(schema.T[n.table])
        constantes = {nom for nom, d in colonnes if f"CHECK ({nom} = '" in d}
        defauts = {nom: valeur for nom, d in colonnes if (valeur := valeur_par_defaut(d)) is not None}
        return tuple(sorted(f"{n.table}.{col}" for col, v in ligne.items()
                            if v is not None and col not in portees | HISTOIRE | constantes
                            and not (col in defauts and v == defauts[col])))

    def _raisons(self, n, ligne, ancre):
        vus = [(n.table, ligne, None if n.efface else ligne)] if ligne else []
        if n.sorte == "personne" and ancre:
            vus.append(("personnes", ancre, ancre))
        raisons = {}
        for table, cols, contenu in vus:
            if table not in silences.TABLE:
                continue
            tus = self.silences.get((table, silences.cle_de_ligne(table, cols)), {})
            for champ in silences.absents(table, cols, contenu):
                s = tus.get(champ)
                if champ in RAISONNABLES[n.sorte] and champ not in n.champs and s and s["cause"] in CAUSES_DU_FICHIER:
                    raisons[champ] = s["cause"]
                if s and (s["ecrivain"] != "import_fichier" or s["cause"] == "non_notee"):
                    n.silences_perdus += 1
        if raisons:
            n.champs["raisons"] = raisons

    def _ref(self, table, ligne_id):
        cle = (table, str(ligne_id))
        if cle not in self._noms:
            ecrite = next((a["ref"] for a in self.refs.get(cle, ()) if a["ecrit_la_ligne"]), None)
            nom = ecrite or f"{table}.{ligne_id}"
            while ecrite is None and nom in self.toutes_refs:
                nom += ".x"
            self.toutes_refs.add(nom)
            self._noms[cle] = nom
        return self._noms[cle]

    def _attestation(self, n, a, vivants):
        champs = {c: v for c, v in n.champs.items() if c not in ("usages", "date_effet", *E.NON_GARDES.get(n.sorte, ()))}
        champs |= {"ref": a["ref"], "date_piece": a["date_piece"], "source": a["source_id"]}
        if a["date_effet"] is not None and "date_effet" in CHAMPS[n.sorte]:
            champs["date_effet"] = a["date_effet"]
        for col, champ in (("accord_expres", "accord_expres"), ("communique_le", "communique_le"), ("mutation_id", "mutation")):
            if schema.DITS[col] == n.table and champ in CHAMPS[n.sorte]:
                champs.pop(champ, None)
                if a[col] is not None:
                    champs[champ] = a[col]
        propres = [u for u, piece in vivants if piece == (a["source_id"], a["date_piece"], a["date_effet"])]
        if propres:
            champs["usages"] = propres
        self._poser(Noeud(n.sorte, champs, n.table, n.origine, n.efface, attestation=True))

    def _usages(self, ligne):
        vivants, effacee = [], False
        for u in self.valides("usages_coordonnees"):
            if u["coordonnee_id"] != ligne["ligne_id"]:
                continue
            if ("usages_coordonnees", str(u["ligne_id"])) in self.fins:
                self.perte["usages_termines"]["usages_coordonnees"] += 1
                continue
            u = self.R._avec_identite("usages_coordonnees", u)
            effacee = effacee or bool(u.get("identite_effacee"))
            fait = {"usage": u["usage"], "declare_par_interesse": u["declare_par_interesse"],
                    **({"precision": u["precision"]} if u.get("precision") is not None else {})}
            vivants.append((fait, (u["source_id"], u["date_piece"], u["date_effet"])))
        return vivants, effacee
