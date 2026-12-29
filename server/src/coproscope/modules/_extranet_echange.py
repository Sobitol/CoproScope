from __future__ import annotations

import hashlib
from typing import Any, Iterable, Mapping, Sequence

FORMAT = "coproscope.extranet.observation/3"

DOMAINE = b"coproscope-extranet-recoupement-v1\x00"

LONGUEUR = 32


def empreinte(valeur: str, sel: str) -> str:
    if not sel:
        raise ValueError(
            "Un sel est obligatoire. Sans lui, l'export devient un oracle: "
            "quiconque obtient le fichier peut tester une hypothese sur un "
            "libelle en calculant son empreinte."
        )
    brut = DOMAINE + f"{sel}\x00{valeur}".encode("utf-8")
    return hashlib.sha256(brut).hexdigest()[:LONGUEUR]


def temoin_sel(sel: str) -> str:
    return hashlib.sha256(
        DOMAINE + f"temoin\x00{sel}".encode("utf-8")
    ).hexdigest()[:16]


def exporter(
    passage: Mapping[str, Any],
    rubriques: Sequence[Mapping[str, Any]],
    pieces: Sequence[Mapping[str, Any]],
    *,
    sel: str,
    observateur: str,
) -> dict[str, Any]:
    return {
        "format": FORMAT,
        "temoin_sel": temoin_sel(sel),
        "observateur": observateur,
        "editeur": passage.get("editeur", ""),
        "espace": passage.get("espace", ""),
        "debut": passage.get("debut", ""),
        "fin": passage.get("fin", ""),
        "rubriques": [
            {
                "emp_rubrique": empreinte(r.get("rubrique_code", ""), sel),
                "etat": r.get("etat", ""),
                "cloture": r.get("cloture", ""),
                "nb_pieces": r.get("nb_pieces", "0"),
            }
            for r in rubriques
        ],
        "pieces": [
            {
                "emp_rubrique": empreinte(p.get("rubrique_code", ""), sel),
                "emp_emplacement": empreinte(p.get("emplacement", ""), sel)
                if p.get("emplacement")
                else "",
                "emp_nom": empreinte(p["nom_serveur"], sel)
                if (p.get("nom_serveur") or "").strip()
                else "",
                "emp_contenu": empreinte(p["empreinte"], sel)
                if (p.get("empreinte") or "").strip()
                else "",
            }
            for p in pieces
        ],
    }


class SelDifferent(ValueError):
    pass


def _controler(paquets: Iterable[Mapping[str, Any]]) -> None:
    temoins = {p.get("temoin_sel", "") for p in paquets}
    if len(temoins) > 1:
        raise SelDifferent(
            "Ces observations n'emploient pas le meme sel de copropriete. "
            "Elles ne peuvent pas etre recoupees, et un zero de concordance "
            "serait ici un artefact de configuration, pas un desaccord."
        )


def recouper(mien: Mapping[str, Any], sien: Mapping[str, Any]) -> dict[str, Any]:
    _controler((mien, sien))

    cov_a = {r["emp_rubrique"]: r for r in mien.get("rubriques", ())}
    cov_b = {r["emp_rubrique"]: r for r in sien.get("rubriques", ())}
    parcourues_a = {c for c, r in cov_a.items() if r.get("etat") == "PARCOURUE"}
    parcourues_b = {c for c, r in cov_b.items() if r.get("etat") == "PARCOURUE"}
    communes = parcourues_a & parcourues_b

    def _index(paquet: Mapping[str, Any]) -> dict[str, Mapping[str, Any]]:
        return {
            p["emp_emplacement"]: p
            for p in paquet.get("pieces", ())
            if p.get("emp_emplacement")
        }

    ia, ib = _index(mien), _index(sien)
    corrobores = sorted(set(ia) & set(ib))

    def _ecarts(source, autre, cov_autre_parcourues):
        vus, contradictoires = [], []
        for cle, piece in source.items():
            if cle in autre:
                continue
            (contradictoires if piece.get("emp_rubrique") in cov_autre_parcourues
             else vus).append(cle)
        return sorted(vus), sorted(contradictoires)

    hors_a, contra_a = _ecarts(ia, ib, parcourues_b)
    hors_b, contra_b = _ecarts(ib, ia, parcourues_a)

    return {
        "observateurs": [mien.get("observateur", ""), sien.get("observateur", "")],
        "corrobores": corrobores,
        "nb_corrobores": len(corrobores),
        "rubriques_communes": sorted(communes),
        "couverture_gagnee": sorted(parcourues_b - parcourues_a),
        "couverture_apportee": sorted(parcourues_a - parcourues_b),
        "seulement_mien_hors_couverture": hors_a,
        "seulement_sien_hors_couverture": hors_b,
        "divergences_dans_couverture_commune": sorted(contra_a + contra_b),
    }


def fusionner_couverture(paquets: Sequence[Mapping[str, Any]]) -> dict[str, str]:
    _controler(paquets)
    etat: dict[str, str] = {}
    for paquet in paquets:
        for rubrique in paquet.get("rubriques", ()):
            code = rubrique.get("emp_rubrique", "")
            if not code:
                continue
            if rubrique.get("etat") == "PARCOURUE" or code not in etat:
                etat[code] = rubrique.get("etat", "")
    return etat
