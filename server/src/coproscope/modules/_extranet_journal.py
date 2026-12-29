from __future__ import annotations

from collections import Counter
from typing import Any, Iterable, Mapping, Sequence

from ._extranet_schema import (
    CLOTURE_AUCUNE,
    CONTENU_VERIFIE,
    EMPLACEMENT_QUALIFIE,
    RUBRIQUE_PARCOURUE,
    composantes,
)


AJOUT = "AJOUT"
RETRAIT = "RETRAIT"
MODIFICATION = "MODIFICATION"
INCHANGE = "INCHANGE"
PRESENCE_INCHANGEE = "PRESENCE_INCHANGEE"
INDETERMINE = "INDETERMINE"
DEPLACE = "DEPLACE_OU_RENOMME"

MOTIF_NON_PARCOURUE = "RUBRIQUE_NON_PARCOURUE"
MOTIF_CLOTURE = "CLOTURE_INSUFFISANTE"
MOTIF_EMPLACEMENT = "EMPLACEMENT_INDETERMINE"
MOTIF_COLLISION = "CLE_NON_INJECTIVE"

_EXPLICATIONS = {
    MOTIF_NON_PARCOURUE: (
        "La rubrique n'a pas été parcourue lors d'au moins un des deux passages. "
        "Une pièce absente d'un passage où personne n'est allé n'a pas été "
        "retirée : elle n'a pas été vue."
    ),
    MOTIF_CLOTURE: (
        "Rien ne prouve que la liste observee etait complete a l'une des deux "
        "dates: ni total annonce par l'editeur, ni index entier constate. Une "
        "absence peut n'être qu'une portion non affichee."
    ),
    MOTIF_EMPLACEMENT: (
        "Une composante de la cle manque - rubrique ou libelle. La piece est "
        "journalisee, mais elle ne peut être comparee a rien."
    ),
    MOTIF_COLLISION: (
        "Plusieurs pieces partagent cet emplacement dans un des deux passages. "
        "La cle ne distingue donc pas ces pieces, et tout verdict les "
        "confondrait."
    ),
}


def explication(motif: str) -> str:
    return _EXPLICATIONS.get(motif, motif)


def collisions(pieces: Iterable[Mapping[str, Any]]) -> dict[str, int]:
    compte = Counter(
        piece.get("emplacement", "")
        for piece in pieces
        if piece.get("emplacement_qualite") == EMPLACEMENT_QUALIFIE
        and piece.get("emplacement")
    )
    return {cle: n for cle, n in compte.items() if n > 1}


def _index(pieces: Sequence[Mapping[str, Any]]) -> dict[str, Mapping[str, Any]]:
    return {
        piece["emplacement"]: piece
        for piece in pieces
        if piece.get("emplacement_qualite") == EMPLACEMENT_QUALIFIE
        and piece.get("emplacement")
    }


def _rubriques(lignes: Sequence[Mapping[str, Any]]) -> dict[str, Mapping[str, Any]]:
    return {ligne["rubrique_code"]: ligne for ligne in lignes}


def _constat(
    emplacement_cle: str,
    verdict: str,
    *,
    motif: str = "",
    avant: Mapping[str, Any] | None = None,
    apres: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    rubrique, groupe, libelle = composantes(emplacement_cle)
    return {
        "emplacement": emplacement_cle,
        "rubrique_code": rubrique,
        "groupe": groupe,
        "libelle": libelle,
        "verdict": verdict,
        "motif": motif,
        "explication": explication(motif) if motif else "",
        "empreinte_avant": (avant or {}).get("empreinte", ""),
        "empreinte_apres": (apres or {}).get("empreinte", ""),
    }


def _peut_conclure_absence(
    rub_a: Mapping[str, Any] | None, rub_b: Mapping[str, Any] | None
) -> str:
    for rubrique in (rub_a, rub_b):
        if rubrique is None or rubrique.get("etat") != RUBRIQUE_PARCOURUE:
            return MOTIF_NON_PARCOURUE
    for rubrique in (rub_a, rub_b):
        if (rubrique or {}).get("cloture", CLOTURE_AUCUNE) == CLOTURE_AUCUNE:
            return MOTIF_CLOTURE
    return ""


def comparer(
    avant: Mapping[str, Any],
    apres: Mapping[str, Any],
) -> dict[str, Any]:
    pieces_a = list(avant.get("pieces", ()))
    pieces_b = list(apres.get("pieces", ()))
    rub_a = _rubriques(list(avant.get("rubriques", ())))
    rub_b = _rubriques(list(apres.get("rubriques", ())))

    col_a = collisions(pieces_a)
    col_b = collisions(pieces_b)
    index_a = _index(pieces_a)
    index_b = _index(pieces_b)

    noms_b: dict[str, Mapping[str, Any]] = {}
    for piece in pieces_b:
        nom = (piece.get("nom_serveur") or "").strip()
        if nom and nom not in noms_b:
            noms_b[nom] = piece

    constats: list[dict[str, Any]] = []
    non_comparables = 0

    for piece in pieces_a + pieces_b:
        if piece.get("emplacement_qualite") != EMPLACEMENT_QUALIFIE:
            non_comparables += 1

    for cle in sorted(set(index_a) | set(index_b)):
        rubrique = composantes(cle)[0]
        ra, rb = rub_a.get(rubrique), rub_b.get(rubrique)

        if cle in col_a or cle in col_b:
            constats.append(_constat(cle, INDETERMINE, motif=MOTIF_COLLISION))
            continue

        dans_a, dans_b = cle in index_a, cle in index_b

        if dans_a and dans_b:
            pa, pb = index_a[cle], index_b[cle]
            verifie = (
                pa.get("contenu_etat") == CONTENU_VERIFIE
                and pb.get("contenu_etat") == CONTENU_VERIFIE
                and pa.get("empreinte")
                and pb.get("empreinte")
            )
            if not verifie:
                constats.append(
                    _constat(cle, PRESENCE_INCHANGEE, avant=pa, apres=pb)
                )
            elif pa["empreinte"] != pb["empreinte"]:
                constats.append(_constat(cle, MODIFICATION, avant=pa, apres=pb))
            else:
                constats.append(_constat(cle, INCHANGE, avant=pa, apres=pb))
            continue

        if dans_b:
            if rb is None or rb.get("etat") != RUBRIQUE_PARCOURUE:
                constats.append(
                    _constat(cle, INDETERMINE, motif=MOTIF_NON_PARCOURUE)
                )
            elif ra is None or ra.get("etat") != RUBRIQUE_PARCOURUE:
                constats.append(
                    _constat(cle, INDETERMINE, motif=MOTIF_NON_PARCOURUE)
                )
            else:
                constats.append(_constat(cle, AJOUT, apres=index_b[cle]))
            continue

        motif = _peut_conclure_absence(ra, rb)
        if motif:
            constats.append(_constat(cle, INDETERMINE, motif=motif, avant=index_a[cle]))
            continue

        nom = (index_a[cle].get("nom_serveur") or "").strip()
        if nom and nom in noms_b:
            constats.append(
                _constat(cle, DEPLACE, avant=index_a[cle], apres=noms_b[nom])
            )
        else:
            constats.append(_constat(cle, RETRAIT, avant=index_a[cle]))

    comptes = Counter(constat["verdict"] for constat in constats)
    return {
        "passage_avant": avant.get("passage", {}).get("passage_id", ""),
        "passage_apres": apres.get("passage", {}).get("passage_id", ""),
        "constats": constats,
        "comptes": dict(comptes),
        "pieces_non_comparables": non_comparables,
        "collisions_avant": col_a,
        "collisions_apres": col_b,
        "rubriques_non_parcourues": sorted(
            code
            for code in set(rub_a) | set(rub_b)
            if (rub_a.get(code) or {}).get("etat") != RUBRIQUE_PARCOURUE
            or (rub_b.get(code) or {}).get("etat") != RUBRIQUE_PARCOURUE
        ),
    }


RANG_VERDICT = {
    RETRAIT: 0,
    MODIFICATION: 1,
    DEPLACE: 1,
    INDETERMINE: 2,
    AJOUT: 3,
    PRESENCE_INCHANGEE: 4,
    INCHANGE: 5,
}


def trier(constats: Sequence[Mapping[str, Any]]) -> list[Mapping[str, Any]]:
    return sorted(
        constats,
        key=lambda c: (
            RANG_VERDICT.get(c.get("verdict", ""), 9),
            c.get("rubrique_code", ""),
            c.get("groupe", ""),
            c.get("libelle", ""),
        ),
    )
