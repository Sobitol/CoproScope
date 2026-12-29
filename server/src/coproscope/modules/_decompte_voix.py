"""Décompte des voix à partir des informations transmises par l’appelant.

Le pont utilisé en production transmet cinq parametres sur quatorze.
Il ne transmet pas voix_totales, voix_presentes ni issue_annoncee.
"""

from __future__ import annotations

from typing import Optional

from ._decompte_voix_branches import (
    verdict_amendement,
    verdict_article_25,
    verdict_article_26,
    verdict_unanimite,
    verdict_voix_exprimees,
)
from ._decompte_voix_controles import (
    CONSTAT_CONTROLE_CROISE_NON_CONDUIT,
    ISSUE_SANS_VOTE,
    incoherences,
    issue_proclamee,
    lire_voix,
    majorite_25_atteignable,
    passerelle_25_1_ouverte,
    seuil_deux_tiers,
    seuil_majorite_absolue,
    seuil_passerelle_25_1,
    voix_exprimees,
)
from ._decompte_voix_etats import (
    ETAT_ADOPTEE_CONFIRMEE,
    ETAT_ASSIETTE_INDETERMINEE,
    ETAT_DECOMPTE_ABSENT,
    ETAT_DECOMPTE_ILLISIBLE,
    ETAT_DECOMPTE_INCOHERENT,
    ETAT_DECOMPTE_INSUFFISANT,
    ETAT_ISSUE_CONTREDITE,
    ETAT_PASSERELLE_25_1_NON_OUVERTE,
    ETAT_PASSERELLE_25_1_REQUISE,
    ETAT_REJET_CONFIRME,
    ETAT_SANS_VOTE,
    Verdict,
)
from ._decompte_voix_regimes import (
    ASSIETTE_DOUBLE,
    ASSIETTE_TOUTES_LES_VOIX,
    ASSIETTE_UNANIMITE,
    ASSIETTE_VOIX_EXPRIMEES,
    ASSIETTES,
    MAJORITE_24,
    MAJORITE_25,
    MAJORITE_25_1,
    MAJORITE_26,
    MAJORITE_UNANIMITE,
    REGIMES,
    SOURCE_CLE_SPECIALE,
    SOURCE_CORRESPONDANCE_AMENDEE,
    SOURCE_CORRESPONDANCE_PRESENT,
    SOURCE_FEUILLE_ANNEXEE,
    SOURCE_FEUILLE_PRESENCE,
    SOURCE_VOIX,
    Regime,
    majorite_enoncee,
    normaliser_majorite,
    regime_de_majorite,
    sources_du_scrutin,
)

__all__ = [
    "ASSIETTES",
    "ASSIETTE_DOUBLE",
    "ASSIETTE_TOUTES_LES_VOIX",
    "ASSIETTE_UNANIMITE",
    "ASSIETTE_VOIX_EXPRIMEES",
    "ETAT_ADOPTEE_CONFIRMEE",
    "ETAT_ASSIETTE_INDETERMINEE",
    "ETAT_DECOMPTE_ABSENT",
    "ETAT_DECOMPTE_ILLISIBLE",
    "ETAT_DECOMPTE_INCOHERENT",
    "ETAT_DECOMPTE_INSUFFISANT",
    "ETAT_ISSUE_CONTREDITE",
    "ETAT_PASSERELLE_25_1_NON_OUVERTE",
    "ETAT_PASSERELLE_25_1_REQUISE",
    "ETAT_REJET_CONFIRME",
    "ETAT_SANS_VOTE",
    "MAJORITE_24",
    "MAJORITE_25",
    "MAJORITE_25_1",
    "MAJORITE_26",
    "MAJORITE_UNANIMITE",
    "REGIMES",
    "Regime",
    "SOURCE_CLE_SPECIALE",
    "SOURCE_CORRESPONDANCE_AMENDEE",
    "SOURCE_CORRESPONDANCE_PRESENT",
    "SOURCE_FEUILLE_ANNEXEE",
    "SOURCE_FEUILLE_PRESENCE",
    "SOURCE_VOIX",
    "Verdict",
    "decompte_resolution",
    "incoherences",
    "issue_proclamee",
    "lire_voix",
    "majorite_25_atteignable",
    "majorite_enoncee",
    "normaliser_majorite",
    "passerelle_25_1_ouverte",
    "regime_de_majorite",
    "seuil_deux_tiers",
    "seuil_majorite_absolue",
    "seuil_passerelle_25_1",
    "sources_du_scrutin",
    "voix_exprimees",
]


def decompte_resolution(
    majorite: Optional[str],
    voix_pour: Optional[int] = None,
    voix_contre: Optional[int] = None,
    voix_abstention: Optional[int] = None,
    voix_totales: Optional[int] = None,
    voix_presentes: Optional[int] = None,
    denominateur_ecrit: Optional[int] = None,
    issue_annoncee: Optional[str] = None,
    nombre_membres: Optional[int] = None,
    nombre_votants_pour: Optional[int] = None,
    resolution_amendee: bool = False,
    voix_correspondance_favorables: Optional[int] = None,
    voix_pour_premier_vote: Optional[int] = None,
    cle_speciale: bool = False,
) -> Verdict:

    regime = regime_de_majorite(majorite)
    constats: list[str] = []

    if regime is None:
        return Verdict(
            etat=ETAT_ASSIETTE_INDETERMINEE,
            motif=_motif_majorite_absente(majorite),
            denominateur_ecrit=denominateur_ecrit,
        )

    lectures: dict[str, Optional[int]] = {}
    refus_de_lecture: list[str] = []
    for nom, brut in (
        ("les voix pour", voix_pour),
        ("les voix contre", voix_contre),
        ("les abstentions", voix_abstention),
        ("le total des voix du syndicat", voix_totales),
        ("la feuille de presence", voix_presentes),
        ("le denominateur imprime", denominateur_ecrit),
        ("le nombre de membres du syndicat", nombre_membres),
        ("le nombre de votants pour", nombre_votants_pour),
        ("les voix favorables par correspondance", voix_correspondance_favorables),
        ("les voix pour du premier vote", voix_pour_premier_vote),
    ):
        valeur, refus = lire_voix(nom, brut)
        lectures[nom] = valeur
        if refus:
            refus_de_lecture.append(refus)

    voix_pour = lectures["les voix pour"]
    voix_contre = lectures["les voix contre"]
    voix_abstention = lectures["les abstentions"]
    voix_totales = lectures["le total des voix du syndicat"]
    voix_presentes = lectures["la feuille de presence"]
    denominateur_ecrit = lectures["le denominateur imprime"]
    nombre_membres = lectures["le nombre de membres du syndicat"]
    nombre_votants_pour = lectures["le nombre de votants pour"]
    voix_correspondance_favorables = lectures[
        "les voix favorables par correspondance"
    ]
    voix_pour_premier_vote = lectures["les voix pour du premier vote"]

    sources = sources_du_scrutin(
        regime,
        cle_speciale=cle_speciale,
        presence_lue=voix_presentes is not None,
        correspondance_lue=(
            resolution_amendee or voix_correspondance_favorables is not None
        ),
    )

    if refus_de_lecture:
        return Verdict(
            etat=ETAT_DECOMPTE_ILLISIBLE,
            assiette=regime.assiette,
            motif=refus_de_lecture[0],
            constats=list(refus_de_lecture),
            sources=sources,
            denominateur_ecrit=denominateur_ecrit,
        )

    if voix_pour is None:
        if issue_proclamee(issue_annoncee) == ISSUE_SANS_VOTE:
            return Verdict(
                etat=ETAT_SANS_VOTE,
                assiette=regime.assiette,
                motif=(
                    "le proces-verbal enonce que la question n'a pas ete mise "
                    "aux voix; l'absence de decompte est constatee sur le "
                    "document et n'est pas une irregularite du syndic"
                ),
                sources=sources,
                denominateur_ecrit=denominateur_ecrit,
            )
        return Verdict(
            etat=ETAT_DECOMPTE_ABSENT,
            assiette=regime.assiette,
            motif=(
                "le proces-verbal ne publie pas les voix; l'article 17 du "
                "decret impose pourtant le resultat du vote sous chaque "
                "question"
            ),
            sources=_avec(sources, SOURCE_FEUILLE_ANNEXEE),
            denominateur_ecrit=denominateur_ecrit,
        )

    if cle_speciale and voix_presentes is not None:
        constats.append(CONSTAT_CONTROLE_CROISE_NON_CONDUIT)

    contradictions = incoherences(
        voix_pour=voix_pour,
        voix_contre=voix_contre,
        voix_abstention=voix_abstention,
        voix_presentes=voix_presentes,
        voix_totales=voix_totales,
        cle_speciale=cle_speciale,
    )
    if contradictions:
        return Verdict(
            etat=ETAT_DECOMPTE_INCOHERENT,
            assiette=regime.assiette,
            voix_pour=int(voix_pour),
            motif=contradictions[0],
            constats=list(contradictions),
            sources=_avec(sources, SOURCE_FEUILLE_PRESENCE),
            denominateur_ecrit=denominateur_ecrit,
        )

    if resolution_amendee:
        refus, voix_pour, constats_amendement = verdict_amendement(
            int(voix_pour),
            voix_correspondance_favorables,
            regime.assiette,
            sources,
            denominateur_ecrit,
        )
        if refus is not None:
            return refus
        constats.extend(constats_amendement)
        sources = _avec(sources, SOURCE_CORRESPONDANCE_AMENDEE)

    if regime.assiette == ASSIETTE_UNANIMITE:
        return verdict_unanimite(
            regime,
            voix_pour=int(voix_pour),
            voix_totales=voix_totales,
            denominateur_ecrit=denominateur_ecrit,
            issue_annoncee=issue_annoncee,
            sources=sources,
            constats=constats,
        )

    if regime.assiette == ASSIETTE_DOUBLE:
        return verdict_article_26(
            regime,
            voix_pour=int(voix_pour),
            voix_totales=voix_totales,
            voix_presentes=voix_presentes,
            denominateur_ecrit=denominateur_ecrit,
            issue_annoncee=issue_annoncee,
            nombre_membres=nombre_membres,
            nombre_votants_pour=nombre_votants_pour,
            sources=sources,
            constats=constats,
        )

    if regime.assiette == ASSIETTE_VOIX_EXPRIMEES:
        return verdict_voix_exprimees(
            regime,
            voix_pour=int(voix_pour),
            voix_contre=voix_contre,
            voix_totales=voix_totales,
            voix_pour_premier_vote=voix_pour_premier_vote,
            denominateur_ecrit=denominateur_ecrit,
            issue_annoncee=issue_annoncee,
            sources=sources,
            constats=constats,
        )

    return verdict_article_25(
        regime,
        voix_pour=int(voix_pour),
        voix_totales=voix_totales,
        voix_presentes=voix_presentes,
        denominateur_ecrit=denominateur_ecrit,
        issue_annoncee=issue_annoncee,
        sources=sources,
        constats=constats,
    )


def _avec(sources: tuple, source: tuple) -> tuple:

    return sources if source in sources else sources + (source,)


def _motif_majorite_absente(majorite: Optional[str]) -> str:

    if majorite_enoncee(majorite):
        return (
            f"la majorite \"{normaliser_majorite(majorite)}\" est enoncee au "
            "proces-verbal mais n'est pas un regime reconnu par ce module; "
            "l'assiette du decompte en depend et ne peut pas etre supposee. Le "
            "document n'est pas en defaut"
        )
    return (
        "la majorite applicable n'est pas enoncee; l'assiette du decompte en "
        "depend et ne peut pas etre supposee"
    )
