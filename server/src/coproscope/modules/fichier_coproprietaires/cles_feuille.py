from __future__ import annotations

import datetime
import json
import re
from dataclasses import dataclass, field

from . import schema

FORMAT = "feuille_tantiemes/1"
LONGUEUR_MAX = 8 * 1024 * 1024
LONGUEUR_TEXTE = 1000
LONGUEUR_ATTRIBUT = 40
ENTIER_MAX = 10 ** 12
REFUS_MAX = 200

RAISONS = {
    "FORMAT": "champ inconnu, manquant ou écrit deux fois, type faux, ou version de format inconnue",
    "PIECE_DEJA_IMPORTEE_SOUS_AUTRE_SOURCE": "pièce déjà lue sous une autre source : deux exemplaires ne se confirment pas",
    "SOURCE_INCONNUE": "source absente du registre, sans demande de création",
    "COLONNE_SANS_CORRESPONDANCE": "cellule ou total dans une colonne que la feuille ne décrit pas",
    "CLE_INCONNUE": "clé absente du registre, sans demande de création",
    "BASE_NON_LUE": "base sans lieu de lecture qui la porte : ni en-tête, ni total de la clé, ni pièce du registre",
    "BASE_DISCORDANTE": "base différente de celle qu'une autre colonne ou une pièce qui définit les tantièmes porte, au "
                        "registre, pour cette clé",
    "ETAT_D_UN_TEMOIN_AU_MEME_DEPART": "état de la clé venu d'une pièce qui ne définit pas les tantièmes, au départ même "
                                       "de la feuille : le registre n'en admet qu'un par départ ; annuler cet état, "
                                       "importer, puis garder sa base par une feuille de cette pièce qui lit le total de "
                                       "la clé",
    "VALEUR_D_UN_TEMOIN_AU_MEME_DEPART": "valeur du lot venue d'une pièce qui ne définit pas les tantièmes, au départ "
                                         "même de la feuille : le registre n'en admet qu'une par départ ; annuler cette "
                                         "valeur, importer, puis garder son chiffre par une feuille de cette pièce qui "
                                         "lit la cellule",
    "DENOMINATEUR_DISCORDANT": "lecture lisible qui imprime un dénominateur autre que la base de sa clé",
    "PART_NON_LUE": "base englobante sans part du syndicat lue dans un total ou une pièce",
    "LOT_INCONNU": "lot absent du registre et non déclaré dans lots_a_creer",
    "CELLULE_EN_DOUBLE": "deux cellules pour un même lot et une même clé",
    "ETAT_MANQUANT": "cellule ou total sans état de lecture",
    "ILLISIBLE_AVEC_VALEUR": "lecture illisible avec une valeur, ou autre lecture sans valeur",
    "NORMALISATION_NON_REPRODUITE": "les chiffres du texte lu, après les substitutions déclarées, ne redonnent pas la valeur",
    "VALEUR_NON_ENTIERE": "poids décimal ou fractionnaire, attendu par le lot K1 bis",
    "PORTEE_VIDE": "total de portée lots sans aucun lot, ou avec un lot hors de sa clé",
    "MODIFICATIF_HORS_K2": "feuille d'un modificatif : un changement de tantièmes attend le lot K2 bis (loi.11) ; pour "
                           "que le registre le voie, déclarer la pièce seule par un fait source de l'entrée d'import du fichier",
    "CREATION_PAR_UN_TEMOIN": "pièce qui ne définit pas les tantièmes : elle ne crée ni clé, ni lot ; elle confirme ou contredit",
    "NATURE_DISCORDANTE": "nature de pièce autre que celle que le registre porte pour cette source",
    "REGISTRE": "refus du registre",
}

_ID = re.compile(r"[A-Za-z0-9._-]{1,64}")
_MOT = re.compile(r"[a-z][a-z_]{1,39}")
_EMPREINTE = re.compile(r"[0-9a-f]{64}")
_DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
_CHIFFRES = "0123456789"


def _liste(table, colonne):
    definition = dict(schema.colonnes(schema.T[table]))[colonne]
    trouve = re.search(rf"CHECK \({colonne} IN \(([^)]*)\)\)", definition)
    return tuple(v.strip(" '") for v in trouve.group(1).split(","))


NATURES = _liste("sources_etats", "nature")
ETATS = _liste("lectures_cles", "etat_lecture")
LISIBLES = ("lue", "corrigee")

CHAMPS = {
    "feuille": ({"format", "piece", "colonnes", "lignes"}, {"lots_a_creer", "totaux"}),
    "piece": ({"source_id", "creer_source", "nature", "date_piece", "valent_depuis", "empreinte_piece", "modificatif"},
              {"intitule"}),
    "colonne": ({"colonne"}, {"entete_lu", "cle", "cles", "motif_non_importee", "base", "base_lue", "base_englobante",
                              "creer_cle"}),
    "cle": ({"cle", "base", "base_lue"}, {"base_englobante", "creer_cle"}),
    "creer_cle": ({"libelle"}, set()),
    "lot": ({"lot"}, {"bloc", "entree", "etage", "nature"}),
    "ligne": ({"lot", "cellules"}, {"designation_lue", "page"}),
    "cellule": (set(), {"etat", "cle", "texte_lu", "valeur", "normalisation", "denominateur"}),
    "total": ({"colonne", "portee"}, {"etat", "cle", "texte_lu", "valeur", "page", "normalisation", "denominateur"}),
}
_DE_LA_CLE = ("base", "base_lue", "base_englobante", "creer_cle")


@dataclass(frozen=True)
class Refus:
    code: str
    position: str
    champ: str | None = None
    texte: str | None = None
    en_place: tuple = ()


@dataclass(frozen=True)
class Cle:
    cle: str
    base: int
    base_lue: str
    base_englobante: int | None
    libelle: str | None
    position: str


@dataclass(frozen=True)
class Lecture:
    position: str
    nature: str
    cle: str
    lot: str | None
    portee: str | None
    lots: tuple
    valeur: int | None
    etat: str
    page: int | None
    textes: dict

    @property
    def lisible(self):
        return self.etat in LISIBLES


@dataclass
class Feuille:
    canon: bytes
    piece: dict
    cles: dict
    lots_a_creer: dict
    lectures: list
    non_importees: list


@dataclass
class Lu:
    feuille: Feuille | None
    refus: list = field(default_factory=list)
    lisible: bool = True
    raison: str | None = None


class _Double(ValueError):
    pass


def _objet(paires):
    out = {}
    for cle, valeur in paires:
        if cle in out:
            raise _Double
        out[cle] = valeur
    return out


def _constante(_nom):
    raise ValueError("NaN et Infinity ne sont pas des nombres du format")


def chiffres(texte, normalisation=()):
    for de, vers in normalisation:
        texte = texte.replace(de, vers)
    return "".join(c for c in texte if c in _CHIFFRES)


def lire(contenu):
    if len(contenu) > LONGUEUR_MAX:
        return Lu(None, lisible=False, raison="feuille trop longue")
    try:
        doc = json.loads(contenu.decode("utf-8-sig"), object_pairs_hook=_objet, parse_constant=_constante)
    except _Double:
        return Lu(None, [Refus("FORMAT", "feuille")])
    except (UnicodeDecodeError, ValueError, RecursionError):
        return Lu(None, lisible=False, raison="feuille illisible : ni UTF-8, ni JSON")
    lecteur = _Lecteur()
    feuille = lecteur.feuille(doc)
    return Lu(None, lecteur.refus[:REFUS_MAX]) if lecteur.refus else Lu(feuille)


class _Lecteur:
    def __init__(self):
        self.refus = []

    def refuser(self, code, position, champ=None):
        self.refus.append(Refus(code, position, champ))

    def objet(self, x, position, sorte):
        obligatoires, facultatifs = CHAMPS[sorte]
        if not isinstance(x, dict) or set(x) - obligatoires - facultatifs:
            self.refuser("FORMAT", position)
            return None
        manque = sorted(obligatoires - set(x))
        if manque:
            self.refuser("FORMAT", position, manque[0])
            return None
        return x

    def identifiant(self, v, position, champ):
        if isinstance(v, str) and _ID.fullmatch(v):
            return v
        self.refuser("FORMAT", position, champ)
        return None

    def entier(self, v, position, champ, minimum=0, code_decimal="FORMAT"):
        if isinstance(v, float):
            self.refuser(code_decimal, position, champ)
        elif isinstance(v, bool) or not isinstance(v, int) or not minimum <= v <= ENTIER_MAX:
            self.refuser("FORMAT", position, champ)
        else:
            return v
        return None

    def date(self, v, position, champ):
        if isinstance(v, str) and _DATE.fullmatch(v):
            try:
                datetime.date.fromisoformat(v)
                return v
            except ValueError:
                pass
        self.refuser("FORMAT", position, champ)
        return None

    def texte(self, v, position, champ, longueur=LONGUEUR_TEXTE):
        if isinstance(v, str) and v.strip() and len(v) <= longueur:
            return v
        self.refuser("FORMAT", position, champ)
        return None

    def page(self, v, position):
        return None if v is None else self.entier(v, position, "page", minimum=1)

    def normalisation(self, v, position):
        ok = isinstance(v, list) and v and all(
            isinstance(p, list) and len(p) == 2 and all(isinstance(s, str) and 0 < len(s) <= 8 for s in p)
            and not any(c in _CHIFFRES for c in p[0]) and all(c in _CHIFFRES for c in p[1]) for p in v)
        if not ok:
            self.refuser("FORMAT", position, "normalisation")
            return None
        return tuple((p[0], p[1]) for p in v)

    def piece(self, x):
        p = self.objet(x, "piece", "piece")
        if p is None:
            return None
        if not isinstance(p["modificatif"], bool) or not isinstance(p["creer_source"], bool):
            self.refuser("FORMAT", "piece", "modificatif" if not isinstance(p["modificatif"], bool) else "creer_source")
            return None
        if p["modificatif"]:
            self.refuser("MODIFICATIF_HORS_K2", "piece", "modificatif")
        out = {"source_id": self.identifiant(p["source_id"], "piece", "source_id"), "creer_source": p["creer_source"],
               "date_piece": self.date(p["date_piece"], "piece", "date_piece"),
               "valent_depuis": None if p["valent_depuis"] is None else self.date(p["valent_depuis"], "piece", "valent_depuis"),
               "empreinte_piece": p["empreinte_piece"] if isinstance(p["empreinte_piece"], str)
               and _EMPREINTE.fullmatch(p["empreinte_piece"]) else self.refuser("FORMAT", "piece", "empreinte_piece"),
               "nature": p["nature"] if p["nature"] in NATURES else self.refuser("FORMAT", "piece", "nature"),
               "intitule": None}
        if p["creer_source"] or "intitule" in p:
            out["intitule"] = self.texte(p.get("intitule"), "piece", "intitule")
        if out["valent_depuis"] and out["date_piece"] and out["valent_depuis"] > out["date_piece"]:
            self.refuser("FORMAT", "piece", "valent_depuis")
        return out

    def cle(self, x, position):
        cid = self.identifiant(x.get("cle"), position, "cle")
        base = self.entier(x.get("base"), position, "base", minimum=1)
        lue = x.get("base_lue")
        if lue is None:
            self.refuser("BASE_NON_LUE", position, "base_lue")
        elif not (lue in ("entete", "total") or (isinstance(lue, str) and lue.startswith("piece:")
                                                 and _ID.fullmatch(lue[len("piece:"):]))):
            self.refuser("FORMAT", position, "base_lue")
            lue = None
        englobante = None
        if x.get("base_englobante") is not None:
            englobante = self.entier(x["base_englobante"], position, "base_englobante", minimum=1)
            if englobante is not None and base is not None and englobante <= base:
                self.refuser("FORMAT", position, "base_englobante")
            elif englobante is not None and lue == "entete":
                self.refuser("PART_NON_LUE", position, "base_lue")
        libelle = None
        if x.get("creer_cle") is not None:
            creer = self.objet(x["creer_cle"], position, "creer_cle")
            libelle = creer and self.texte(creer["libelle"], position, "creer_cle", longueur=200)
        if None in (cid, base, lue):
            return None
        return Cle(cid, base, lue, englobante, libelle, position)

    def colonnes(self, liste):
        if not isinstance(liste, list) or not liste:
            self.refuser("FORMAT", "colonnes")
            return {}
        decrites = {}
        for i, x in enumerate(liste):
            position = f"colonnes[{i}]"
            brut = x.get("colonne") if isinstance(x, dict) else None
            d = self._colonne(x, position, isinstance(brut, str) and brut in decrites)
            if d is not None:
                decrites[brut] = d
            elif isinstance(brut, str) and _ID.fullmatch(brut) and brut not in decrites:
                decrites[brut] = (position, None, {})
        return decrites

    def _colonne(self, x, position, deja):
        c = self.objet(x, position, "colonne")
        if c is None or self.identifiant(c["colonne"], position, "colonne") is None:
            return None
        if deja or ("cle" in c) == ("cles" in c):
            self.refuser("FORMAT", position, "colonne" if deja else "cle")
            return None
        entete = None if c.get("entete_lu") is None else self.texte(c["entete_lu"], position, "entete_lu")
        if "cles" in c:
            if any(k in c for k in _DE_LA_CLE) or not isinstance(c["cles"], list) or not c["cles"]:
                self.refuser("FORMAT", position, "cles")
                return None
            cles = [self.cle(y, f"{position}.cles[{j}]") for j, y in enumerate(c["cles"])
                    if self.objet(y, f"{position}.cles[{j}]", "cle") is not None]
            return position, entete, {k.cle: k for k in cles if k}
        if c["cle"] is None:
            motif = c.get("motif_non_importee")
            if any(k in c for k in _DE_LA_CLE) or not (isinstance(motif, str) and _MOT.fullmatch(motif)):
                self.refuser("FORMAT", position, "motif_non_importee")
                return None
            return position, motif
        k = self.cle(c, position)
        return position, entete, {k.cle: k} if k else {}

    def cles(self, decrites):
        out = {}
        for d in decrites.values():
            for k in (d[2].values() if len(d) == 3 else ()):
                premiere = out.get(k.cle)
                if premiere is None:
                    out[k.cle] = k
                elif (premiere.base, premiere.base_englobante) != (k.base, k.base_englobante):
                    self.refuser("BASE_DISCORDANTE", k.position, "base")
                elif premiere.libelle and k.libelle and premiere.libelle != k.libelle:
                    self.refuser("FORMAT", k.position, "creer_cle")
                elif k.libelle and not premiere.libelle:
                    out[k.cle] = Cle(k.cle, k.base, premiere.base_lue, k.base_englobante, k.libelle, premiere.position)
        return out

    def lecture(self, x, position, nature, colonne, ligne=None):
        sorte = "cellule" if nature == "cellule" else "total"
        x = self.objet(x, position, sorte)
        _, entete, cles = colonne
        if x is None or not cles:
            return None
        avant, etat = len(self.refus), x.get("etat")
        if etat is None:
            self.refuser("ETAT_MANQUANT", position, "etat")
        elif etat not in ETATS:
            self.refuser("FORMAT", position, "etat")
        cid = x.get("cle", next(iter(cles)) if len(cles) == 1 else None)
        if not isinstance(cid, str) or cid not in cles:
            self.refuser("FORMAT", position, "cle")
        if len(self.refus) > avant:
            return None
        valeur = None
        if (etat == "illisible") == (x.get("valeur") is None):
            valeur = None if etat == "illisible" else self.entier(x["valeur"], position, "valeur",
                                                                  code_decimal="VALEUR_NON_ENTIERE")
        else:
            self.refuser("ILLISIBLE_AVEC_VALEUR", position, "valeur")
        den = None if x.get("denominateur") is None else self.entier(x["denominateur"], position, "denominateur", 1)
        norm = () if x.get("normalisation") is None else self.normalisation(x["normalisation"], position)
        texte = None if x.get("texte_lu") is None else self.texte(x["texte_lu"], position, "texte_lu")
        if len(self.refus) > avant or (etat in LISIBLES
                                       and not self._lisible(position, etat, texte, norm, valeur, den, cles[cid])):
            return None
        page = self.page(x.get("page"), position) if nature == "total" else ligne["page"]
        portee, lots = (None, ()) if nature == "cellule" else self._portee(x["portee"], position)
        if nature == "total" and portee is None:
            return None
        textes = {"texte_lu": texte, "entete_lu": entete, "normalisation": [list(p) for p in norm] or None}
        if ligne:
            textes["designation_lue"] = ligne["designation_lue"]
        return Lecture(position, nature, cid, ligne and ligne["lot"], portee, lots, valeur, etat, page,
                       {c: v for c, v in textes.items() if v is not None})

    def _lisible(self, position, etat, texte, norm, valeur, den, cle):
        if texte is None:
            self.refuser("FORMAT", position, "texte_lu")
        elif (etat == "lue") == bool(norm) or (norm and chiffres(texte, norm) == chiffres(texte)):
            self.refuser("FORMAT", position, "normalisation")
        elif not re.fullmatch(f"0*{valeur}{'' if den is None else den}", chiffres(texte, norm)):
            self.refuser("NORMALISATION_NON_REPRODUITE", position, "texte_lu")
        elif den is not None and den not in (cle.base, cle.base_englobante):
            self.refuser("DENOMINATEUR_DISCORDANT", position, "denominateur")
        else:
            return True
        return False

    def _portee(self, v, position):
        if v == "cle":
            return "cle", ()
        if not (isinstance(v, dict) and set(v) == {"lots"} and isinstance(v["lots"], list)):
            self.refuser("FORMAT", position, "portee")
            return None, ()
        if not v["lots"]:
            self.refuser("PORTEE_VIDE", position, "portee")
            return None, ()
        lots = [self.identifiant(lot, position, "portee") for lot in v["lots"]]
        if None in lots or len(set(lots)) != len(lots):
            if None not in lots:
                self.refuser("FORMAT", position, "portee")
            return None, ()
        return "lots", tuple(lots)

    def lots_a_creer(self, liste):
        out = {}
        if liste is None:
            return out
        if not isinstance(liste, list):
            self.refuser("FORMAT", "lots_a_creer")
            return out
        for i, x in enumerate(liste):
            position = f"lots_a_creer[{i}]"
            x = self.objet(x, position, "lot")
            lot = x and self.identifiant(x["lot"], position, "lot")
            if lot is None:
                continue
            if lot in out:
                self.refuser("FORMAT", position, "lot")
                continue
            attributs = {c: self.texte(x[c], position, c, LONGUEUR_ATTRIBUT) for c in ("bloc", "entree", "etage", "nature")
                         if x.get(c) is not None}
            out[lot] = {"position": position, **attributs}
        return out

    def feuille(self, doc):
        doc = self.objet(doc, "feuille", "feuille")
        if doc is None:
            return None
        if doc["format"] != FORMAT:
            self.refuser("FORMAT", "feuille", "format")
            return None
        piece = self.piece(doc["piece"])
        decrites = self.colonnes(doc["colonnes"])
        cles = self.cles(decrites)
        lots = self.lots_a_creer(doc.get("lots_a_creer"))
        lectures, laissees, vues = [], {}, {}

        def colonne(cid, position):
            d = decrites.get(cid)
            if d is None:
                self.refuser("COLONNE_SANS_CORRESPONDANCE", position, "colonne")
            elif len(d) == 2:
                laissees[cid] = laissees.get(cid, 0) + 1
                return None
            return d

        if not isinstance(doc["lignes"], list) or not doc["lignes"]:
            self.refuser("FORMAT", "lignes")
        for i, x in enumerate(doc["lignes"] if isinstance(doc["lignes"], list) else []):
            position = f"lignes[{i}]"
            x = self.objet(x, position, "ligne")
            lot = x and self.identifiant(x["lot"], position, "lot")
            if lot is None:
                continue
            ligne = {"lot": lot, "page": self.page(x.get("page"), position),
                     "designation_lue": None if x.get("designation_lue") is None
                     else self.texte(x["designation_lue"], position, "designation_lue")}
            if not isinstance(x["cellules"], dict) or not x["cellules"]:
                self.refuser("FORMAT", position, "cellules")
                continue
            for cid, cellule in x["cellules"].items():
                if not _ID.fullmatch(cid):
                    self.refuser("FORMAT", f"{position}.cellules")
                    continue
                d = colonne(cid, f"{position}.cellules.{cid}")
                lu = d and self.lecture(cellule, f"{position}.cellules.{cid}", "cellule", d, ligne)
                if lu:
                    if (lu.lot, lu.cle) in vues:
                        self.refuser("CELLULE_EN_DOUBLE", lu.position)
                    vues[(lu.lot, lu.cle)] = lu.position
                    lectures.append(lu)
        totaux = doc.get("totaux", [])
        if not isinstance(totaux, list):
            self.refuser("FORMAT", "totaux")
            totaux = []
        for i, x in enumerate(totaux):
            position = f"totaux[{i}]"
            cid = x.get("colonne") if isinstance(x, dict) else None
            d = self.identifiant(cid, position, "colonne") and colonne(cid, position)
            lu = d and self.lecture(x, position, "total", d)
            if lu:
                lectures.append(lu)
        self._bases_lues_dans_un_total(cles, decrites, lectures)
        non_importees = [(d[0], d[1], laissees.get(cid, 0)) for cid, d in decrites.items() if len(d) == 2]
        canon = json.dumps(doc, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        return Feuille(canon, piece, cles, lots, lectures, non_importees)

    def _bases_lues_dans_un_total(self, cles, decrites, lectures):
        lues = {(lu.cle, lu.valeur) for lu in lectures if lu.nature == "total" and lu.portee == "cle" and lu.lisible}
        for d in decrites.values():
            for k in (d[2].values() if len(d) == 3 else ()):
                if k.base_lue == "total" and (k.cle, k.base) not in lues:
                    self.refuser("BASE_NON_LUE", k.position, "base_lue")
