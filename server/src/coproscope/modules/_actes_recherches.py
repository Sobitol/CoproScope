from __future__ import annotations

from typing import Iterable, Mapping

from ._actes_seuils_normes import ENTREES_SEUIL
from ._actes_vocabulaire import (
    REL_ANNEXE_VISEE,
    REL_ANNULE,
    REL_AUTORISE,
    REL_AVIS_CS,
    REL_CITE_L_ASSEMBLEE,
    REL_DEVIS_RETENU,
    REL_FONDE_PAR,
    REL_MODIFIE,
    REL_RAPPORT_CS,
    REL_RATIFIE_PAR,
    REL_RATTACHE,
    REL_REND_COMPTE_A,
    RELATIONS,
)

RECHERCHE_DEVIS_ET_AVIS = "_pont_actes_liens.liens_du_devis"
RECHERCHE_SEUIL = "_pont_actes_liens.liens_seuil"
RECHERCHE_MODIFICATIF = "modificatifs.liens_du_modificatif"
RECHERCHE_CITATION_D_ASSEMBLEE = "_assemblee_citee.liens_des_citations"


class RegistreDesRecherchesIncomplet(ValueError):
    pass


class RelationSansRecherche(ValueError):
    pass


RECHERCHES: dict[str, str | None] = {
    **{entree.relation: RECHERCHE_SEUIL for entree in ENTREES_SEUIL},
    REL_DEVIS_RETENU: RECHERCHE_DEVIS_ET_AVIS,
    REL_AVIS_CS: RECHERCHE_DEVIS_ET_AVIS,
    REL_MODIFIE: RECHERCHE_MODIFICATIF,
    REL_CITE_L_ASSEMBLEE: RECHERCHE_CITATION_D_ASSEMBLEE,
    REL_ANNEXE_VISEE: None,
    REL_RAPPORT_CS: None,
    REL_FONDE_PAR: None,
    REL_REND_COMPTE_A: None,
    REL_RATIFIE_PAR: None,
    REL_AUTORISE: None,
    REL_ANNULE: None,
    REL_RATTACHE: None,
}


def verifier(registre: Mapping[str, str | None], relations: Iterable[str]) -> None:
    attendues = list(relations)
    sans_entree = [r for r in attendues if r not in registre]
    hors_vocabulaire = [r for r in registre if r not in attendues]
    noms_vides = [
        r for r, nom in registre.items()
        if nom is not None and not (isinstance(nom, str) and nom.strip())
    ]
    if not (sans_entree or hors_vocabulaire or noms_vides):
        return
    ecarts: list[str] = []
    if sans_entree:
        ecarts.append("relations du vocabulaire sans entree: " + ", ".join(sans_entree))
    if hors_vocabulaire:
        ecarts.append("entrees hors du vocabulaire: " + ", ".join(hors_vocabulaire))
    if noms_vides:
        ecarts.append("recherche au nom vide: " + ", ".join(noms_vides))
    raise RegistreDesRecherchesIncomplet(
        "Le registre des recherches (modules/_actes_recherches.py) ne couvre pas "
        "exactement les RELATIONS du vocabulaire. " + " ; ".join(ecarts) + ". "
        "Chaque relation declare le nom de la recherche qui l'ecrit, ou `None` "
        "quand aucune ne l'ecrit: sans cela, l'ecran lirait son absence comme "
        "« manquante »."
    )


verifier(RECHERCHES, RELATIONS)


def recherche_de(relation: str) -> str | None:
    try:
        return RECHERCHES[relation] or None
    except KeyError:
        raise RegistreDesRecherchesIncomplet(
            f"relation {relation!r} absente du registre des recherches "
            "(modules/_actes_recherches.py). Un nom de relation vient du code: "
            "c'est une faute de frappe, ou une relation neuve a declarer."
        ) from None


def exiger_une_recherche(relation: str, *, table: str = "") -> None:
    if recherche_de(relation) is not None:
        return
    prefixe = f"table '{table}': " if table else ""
    raise RelationSansRecherche(
        f"{prefixe}la relation {relation!r} n'a aucune recherche declaree. Une "
        "ligne EXTRAIT dit « CoproScope a cherche »; sans recherche declaree, "
        "son absence se lirait « cherchee et non trouvee » alors que personne ne "
        "cherche. Declarer la recherche dans RECHERCHES "
        "(modules/_actes_recherches.py) avant de l'ecrire."
    )
