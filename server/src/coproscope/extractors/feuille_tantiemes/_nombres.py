from __future__ import annotations

import unicodedata
from dataclasses import dataclass

CHIFFRES = "0123456789"
GLYPHES = {"I": "1", "l": "1", "|": "1", "O": "0", "o": "0"}
MILLIERS = (" ", " ", " ", " ", ".", "'", "’")
VIRGULE = ","
ENTIER_MAX = 10 ** 12

LUE, CORRIGEE, INCERTAINE, ILLISIBLE = "lue", "corrigee", "incertaine", "illisible"


@dataclass(frozen=True)
class Nombre:
    etat: str
    texte: str | None = None
    valeur: int | None = None
    normalisation: tuple = ()
    denominateur: int | None = None
    motif: str | None = None


def est_un_tiret(texte: str) -> bool:
    t = (texte or "").strip()
    return bool(t) and all(_est_un_trait(c) or c in " _.…" for c in t) and any(_est_un_trait(c) for c in t)


def _est_un_trait(c: str) -> bool:
    return unicodedata.category(c) == "Pd" or "MINUS" in unicodedata.name(c, "")


def _dans_le_nombre(c: str) -> bool:
    if c in CHIFFRES or c in GLYPHES or c.isspace():
        return True
    return c != "/" and unicodedata.category(c)[0] in "PS"


def _coupe(texte: str) -> tuple[str, str]:
    i = 0
    while i < len(texte) and _dans_le_nombre(texte[i]):
        i += 1
    return texte[:i].strip(), texte[i:].strip()


def _groupes(nombre: str):
    groupes, seps, courant, sep = [], [], "", ""
    bord = False
    for c in nombre:
        if c in CHIFFRES or c in GLYPHES:
            if sep:
                if groupes or courant:
                    seps.append(sep)
                else:
                    bord = bord or bool(sep.strip())
                sep = ""
            courant += c
        else:
            if courant:
                groupes.append(courant)
                courant = ""
            sep += c
    if courant:
        groupes.append(courant)
    if sep.strip():
        bord = True
    return groupes, seps, bord


def _regrouper(groupes: list[str], seps: list[str]):
    if len(groupes) == 1:
        return groupes[0], LUE, None
    simples = all(len(s) == 1 for s in seps)
    if simples and all(s in MILLIERS for s in seps):
        regulier = all(len(g) == 3 for g in groupes[1:]) and 1 <= len(groupes[0]) <= 3
        if not regulier:
            return None, ILLISIBLE, "decimale_ou_groupes_irreguliers"
        return "".join(groupes), (LUE if len(set(seps)) == 1 else INCERTAINE), (None if len(set(seps)) == 1 else "separateurs_mixtes")
    if simples and seps == [VIRGULE]:
        if len(groupes[1]) == 3 and 1 <= len(groupes[0]) <= 3:
            return "".join(groupes), INCERTAINE, "virgule_decimale_ou_de_milliers"
        return None, ILLISIBLE, "decimale"
    if VIRGULE in seps:
        return None, ILLISIBLE, "decimale_ou_groupes_irreguliers"
    return "".join(groupes), INCERTAINE, "separateur_inconnu"


def _partie(texte: str):
    nombre, reste = _coupe(texte)
    if not any(c in CHIFFRES for c in nombre):
        return None
    groupes, seps, bord = _groupes(nombre)
    concat, etat, motif = _regrouper(groupes, seps)
    glyphes = {}
    if concat is not None:
        chiffres = ""
        for c in concat:
            if c in GLYPHES:
                glyphes[c] = GLYPHES[c]
                chiffres += GLYPHES[c]
            else:
                chiffres += c
        if len(chiffres) > 12 or int(chiffres) > ENTIER_MAX:
            return None, nombre, glyphes, ILLISIBLE, "trop_long", reste
        valeur = int(chiffres)
    else:
        valeur = None
    if etat in (LUE,) and bord:
        etat, motif = INCERTAINE, "signe_en_bord"
    elif etat == INCERTAINE and motif is None and bord:
        motif = "signe_en_bord"
    return valeur, nombre, glyphes, etat, motif, reste


def lire(texte: str) -> Nombre | None:
    t = (texte or "").strip()
    if not t:
        return None
    gauche, _, droite = t.partition("/")
    a = _partie(gauche.strip())
    if a is None:
        return None
    valeur, coeur, glyphes, etat, motif, reste_a = a
    if t.count("/") > 1:
        return Nombre(ILLISIBLE, motif="plusieurs_barres")
    denominateur, coeur_d = None, None
    if "/" in t:
        if reste_a:
            return Nombre(ILLISIBLE, motif="texte_avant_la_barre")
        b = _partie(droite.strip())
        if b is None:
            return Nombre(ILLISIBLE, motif="denominateur_non_lu")
        dval, coeur_d, gl_d, etat_d, motif_d, reste_b = b
        glyphes = {**glyphes, **gl_d}
        if reste_b and not reste_b.isalpha():
            return Nombre(ILLISIBLE, motif="texte_apres_le_denominateur")
        if etat_d == ILLISIBLE or dval is None or dval < 1:
            return Nombre(ILLISIBLE, motif="denominateur_non_lu")
        if etat_d == INCERTAINE and etat != ILLISIBLE:
            etat, motif = INCERTAINE, motif or motif_d
        denominateur = dval
    elif reste_a:
        if not reste_a.isalpha():
            return Nombre(ILLISIBLE, motif="texte_apres_le_nombre")
        if etat in (LUE,):
            etat, motif = INCERTAINE, "mot_apres_le_nombre"
    if etat == ILLISIBLE or valeur is None:
        return Nombre(ILLISIBLE, motif=motif)
    if etat == LUE and glyphes:
        etat = CORRIGEE
    norm = tuple(sorted(glyphes.items()))
    texte_lu = coeur if coeur_d is None else f"{coeur}/{coeur_d}"
    return Nombre(etat, texte_lu, valeur, norm, denominateur, motif)


def est_numerique(texte: str) -> bool:
    return lire(texte) is not None
