# -*- coding: utf-8 -*-

from __future__ import annotations

from typing import Any, NamedTuple
from urllib.parse import quote


OUVRABLE = "ouvrable"
INCONNU = "inconnu"

LECTEUR = "/lecteur"

MOTIFS = {
    INCONNU: (
        "Le contrôle désigne une pièce que le registre documentaire ne porte "
        "pas : il n'y a aucun document à ouvrir."
    ),
}


class Acces(NamedTuple):

    verdict: str
    motif: str
    libelle: str = ""


def nom_de_piece(ligne: Any) -> str:
    from ..core.libelle_public import _date_lisible, _type_lisible

    nature = _type_lisible((ligne or {}).get("document_type"))
    date = _date_lisible((ligne or {}).get("suspected_date"))
    if not date:
        return nature
    return f"{nature or 'Pièce'} du {date}"


def date_lisible(valeur: Any) -> str:
    from ..core.libelle_public import _date_lisible

    brute = str(valeur or "").strip()
    return _date_lisible(brute) or brute


def acces_aux_pieces(instance: Any) -> dict[str, Acces]:
    from ..core.common import read_csv

    try:
        chemin = instance.register("documents")
    except Exception:
        return {}
    try:
        if not chemin or not chemin.exists():
            return {}
        _, lignes = read_csv(chemin)
    except Exception:
        return {}

    verdicts: dict[str, Acces] = {}
    for ligne in lignes:
        doc_id = str(ligne.get("doc_id") or "").strip()
        if doc_id and doc_id not in verdicts:
            verdicts[doc_id] = Acces(OUVRABLE, "", nom_de_piece(ligne))
    return verdicts


def chemin_de_piece(doc_id: str, page: str = "") -> str:
    identifiant = str(doc_id or "").strip()
    if not identifiant:
        return ""
    chemin = LECTEUR + "?piece=" + quote(identifiant, safe="")
    numero = str(page or "").strip()
    return chemin + "&page=" + quote(numero, safe="") if numero else chemin


def chemin_pour_sujet(chemin: str, sujet_kind: str, sujet_id: str) -> str:
    identifiant = str(sujet_id or "").strip()
    if not chemin or not identifiant:
        return chemin
    return chemin + "&sujet=" + quote(f"{sujet_kind}:{identifiant}", safe="")


COLONNES_A_BULLES = ("fonde", "seuil", "execution")


def citations_de(ligne: dict[str, Any]) -> list[dict[str, Any]]:
    trouvees = []
    for colonne in COLONNES_A_BULLES:
        for bulle in ligne.get(colonne) or ():
            for candidate in [bulle, *(bulle.get("sous") or ())]:
                citation = candidate.get("citation") or {}
                if str(citation.get("doc_id") or "").strip():
                    trouvees.append({**citation, "quoi": str(candidate.get("texte") or "")})
    return trouvees


def poser_les_chemins_du_lecteur(lignes: list[dict[str, Any]], acces: dict[str, Acces]) -> None:
    for ligne in lignes or ():
        identifiant = str(ligne.get("id") or "")
        premiere = ""
        for colonne in COLONNES_A_BULLES:
            for bulle in ligne.get(colonne) or ():
                for candidate in [bulle, *(bulle.get("sous") or ())]:
                    citation = candidate.get("citation")
                    if not citation or not citation.get("href"):
                        continue
                    citation["href"] = chemin_pour_sujet(citation["href"], "acte", identifiant)
                    if not premiere and str(citation.get("doc_id") or "") in acces:
                        premiere = citation["href"]
        doc_id = str(ligne.get("doc_id") or "")
        if not premiere and doc_id in acces:
            premiere = chemin_pour_sujet(chemin_de_piece(doc_id), "acte", identifiant)
        ligne["lecteur_href"] = premiere


def resumer_acces(lignes: list[dict[str, Any]], acces: dict[str, Acces]) -> dict[str, Any]:
    citees: dict[str, str] = {}
    for ligne in lignes or ():
        for citation in citations_de(ligne):
            doc_id = str(citation.get("doc_id") or "").strip()
            verdict = acces.get(doc_id)
            citees[doc_id] = verdict.verdict if verdict else INCONNU
    compte = {etat: sum(1 for v in citees.values() if v == etat) for etat in (OUVRABLE, INCONNU)}
    return {
        "citees": len(citees),
        "ouvrables": compte[OUVRABLE],
        "inconnues": compte[INCONNU],
        "phrase": _phrase_de_resume(len(citees), compte),
    }


def _phrase_de_resume(citees: int, compte: dict[str, int]) -> str:
    inconnues = compte.get(INCONNU, 0)
    if not citees or not inconnues:
        return ""
    suite = (
        f"{inconnues} ne figurent pas au registre documentaire : il n'y a aucun document à ouvrir"
        if inconnues > 1 else
        f"{inconnues} ne figure pas au registre documentaire : il n'y a aucun document à ouvrir"
    )
    return f"Cet écran cite {citees} pièce{'s' if citees > 1 else ''}. {suite}."
