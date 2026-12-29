# -*- coding: utf-8 -*-
from __future__ import annotations

from typing import Any

from .. import _actes_vocabulaire as av
from .. import _controle_liens as liens
from ..ancres import magasin as ancres_magasin
from . import declaration as d
from . import magasin as m

NATURES_QUI_ANNULENT = ("justice_jugement",)
KIND_DE_LA_CIBLE = {"assemblee": av.KIND_ASSEMBLEE, "resolution": av.KIND_RESOLUTION}


class AnnulationRefusee(ValueError):
    pass


def _verifier(instance: Any, dossier_du_jugement: str, cible_ancre: str) -> tuple[str, str]:
    with m.ouvrir(instance, ecrire=False) as cx:
        if cx is None:
            raise AnnulationRefusee("Aucun dossier n'a jamais été écrit : sans clé qui tient, l'annulation n'est pas rattachable.")
        try:
            type_cle, nature_cle, _creee = m.type_et_nature(cx, dossier_du_jugement)
        except m.ChoixRefuse as faute:
            raise AnnulationRefusee(str(faute)) from faute
        if type_cle != d.TYPE_AUTRE or nature_cle not in NATURES_QUI_ANNULENT:
            raise AnnulationRefusee("Seul le dossier d'un jugement peut annuler une assemblée ou une résolution.")
        cible = ancres_magasin.lire_objet(cx, cible_ancre)
    if not cible or cible["genre_objet"] not in KIND_DE_LA_CIBLE:
        raise AnnulationRefusee("La cible d'une annulation est l'ancre d'une assemblée ou d'une résolution qui existe.")
    return KIND_DE_LA_CIBLE[cible["genre_objet"]], cible_ancre


def _ecrire(instance: Any, dossier: str, cible_ancre: str, provenance: str, auteur: str, motif: str) -> dict[str, str]:
    kind, ancre = _verifier(instance, dossier, cible_ancre)
    try:
        return liens.poser(instance, av.REL_ANNULE, (av.KIND_DOSSIER, dossier), (kind, ancre), provenance=provenance,
                           auteur=auteur, motif=motif)
    except liens.LienRefuse as faute:
        raise AnnulationRefusee(str(faute)) from faute


def poser_l_annulation(instance: Any, dossier_du_jugement: str, cible_ancre: str, *, auteur: str = "", motif: str = "") -> dict[str, str]:
    return _ecrire(instance, dossier_du_jugement, cible_ancre, av.PROV_POSE, auteur, motif)


def confirmer_l_annulation(instance: Any, dossier_du_jugement: str, cible_ancre: str, *, auteur: str = "", motif: str = "") -> dict[str, str]:
    return _ecrire(instance, dossier_du_jugement, cible_ancre, av.PROV_CONFIRME, auteur, motif)


def lever_l_annulation(instance: Any, dossier_du_jugement: str, cible_ancre: str, **champs: Any) -> dict[str, str]:
    kind, ancre = _verifier(instance, dossier_du_jugement, cible_ancre)
    try:
        return liens.defaire(instance, av.REL_ANNULE, (av.KIND_DOSSIER, dossier_du_jugement), (kind, ancre), **champs)
    except liens.LienRefuse as faute:
        raise AnnulationRefusee(str(faute)) from faute


def annulations_visant(instance: Any, cible_ancre: str) -> list[dict[str, str]]:
    return [l for l in liens.liens_en_vigueur(instance, av.REL_ANNULE) if l["target_id"] == cible_ancre]
