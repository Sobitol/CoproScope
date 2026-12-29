from __future__ import annotations

from typing import Iterable, NamedTuple

from ._actes_typologie import FONDEMENT_PORTEE
from ._actes_vocabulaire import (
    PORTEE_SEUIL,
    REL_SEUIL_CONCURRENCE,
    REL_SEUIL_CONSULTATION_CS,
    REL_SEUIL_NON_ATTRIBUE,
)


class NormeSeuil(NamedTuple):

    cle: str
    relation: str
    prefixe: str
    libelle: str
    phrase: str
    exclut: str


NORME_CONSULTATION_CS = NormeSeuil(
    cle="SEUIL_CONSULTATION_CS",
    relation=REL_SEUIL_CONSULTATION_CS,
    prefixe="seuil_consultation_cs",
    libelle="Seuil de consultation du conseil syndical",
    phrase=(
        "l'assemblee arrete un montant des marches et des contrats a partir "
        "duquel la consultation du conseil syndical est rendue obligatoire"
    ),
    exclut="",
)

NORME_CONCURRENCE = NormeSeuil(
    cle="SEUIL_MISE_EN_CONCURRENCE",
    relation=REL_SEUIL_CONCURRENCE,
    prefixe="seuil_concurrence",
    libelle="Seuil de mise en concurrence",
    phrase=(
        "l'assemblee arrete, a la meme majorite, un montant des marches et des "
        "contrats a partir duquel la mise en concurrence est rendue obligatoire"
    ),
    exclut="les marches et contrats autres que celui de syndic",
)

NORME_NON_ATTRIBUEE = NormeSeuil(
    cle="",
    relation=REL_SEUIL_NON_ATTRIBUE,
    prefixe="seuil",
    libelle="Seuil rattache, norme non attribuee",
    phrase=FONDEMENT_PORTEE[PORTEE_SEUIL][0],
    exclut="",
)

NORMES_SEUIL: tuple[NormeSeuil, ...] = (NORME_CONSULTATION_CS, NORME_CONCURRENCE)

ENTREES_SEUIL: tuple[NormeSeuil, ...] = NORMES_SEUIL + (NORME_NON_ATTRIBUEE,)

PAR_RELATION: dict[str, NormeSeuil] = {n.relation: n for n in ENTREES_SEUIL}

FONDEMENT_COMMUN = FONDEMENT_PORTEE[PORTEE_SEUIL][1]

SEPARATEUR_QUALIFICATIONS = ";"


def jetons(qualifications: str | Iterable[str]) -> frozenset[str]:
    if isinstance(qualifications, str):
        brut: Iterable[str] = qualifications.split(SEPARATEUR_QUALIFICATIONS)
    else:
        brut = qualifications
    return frozenset(x.strip() for x in brut if x and x.strip())


def norme_arretee(qualifications: str | Iterable[str]) -> tuple[NormeSeuil, str]:
    lues = jetons(qualifications)
    trouvees = [n for n in NORMES_SEUIL if n.cle in lues]
    if len(trouvees) == 1:
        return trouvees[0], ""
    if not trouvees:
        return NORME_NON_ATTRIBUEE, (
            "aucune des deux obligations de l'article 21 alinea 2 n'a ete lue "
            "sur cette deliberation: le montant est arrete, ce qu'il declenche "
            "n'est pas etabli"
        )
    return NORME_NON_ATTRIBUEE, (
        "cette deliberation arrete "
        + str(len(trouvees))
        + " montants de l'article 21 alinea 2 a la fois ("
        + ", ".join(n.libelle.lower() for n in trouvees)
        + "): rien ne dit lequel s'applique a quelle obligation"
    )
