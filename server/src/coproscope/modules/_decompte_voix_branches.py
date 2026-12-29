from __future__ import annotations

from typing import Optional

from ._decompte_voix_controles import (
    ISSUE_ADOPTEE,
    ISSUE_REJETEE,
    constat_denominateur,
    constat_hors_atteinte,
    issue_proclamee,
    passerelle_25_1_ouverte,
    seuil_deux_tiers,
    seuil_majorite_absolue,
    seuil_passerelle_25_1,
    voix_exprimees,
)
from ._decompte_voix_etats import (
    ETAT_ADOPTEE_CONFIRMEE,
    ETAT_ASSIETTE_INDETERMINEE,
    ETAT_DECOMPTE_INCOHERENT,
    ETAT_DECOMPTE_INSUFFISANT,
    ETAT_ISSUE_CONTREDITE,
    ETAT_PASSERELLE_25_1_NON_OUVERTE,
    ETAT_PASSERELLE_25_1_REQUISE,
    ETAT_REJET_CONFIRME,
    Verdict,
)
from ._decompte_voix_regimes import (
    MAJORITE_25_1,
    REGIMES,
    SOURCE_CORRESPONDANCE_AMENDEE,
    Regime,
)


def confronter(atteint: bool, issue_annoncee: Optional[str]) -> str:

    proclamee = issue_proclamee(issue_annoncee)
    if atteint:
        if proclamee == ISSUE_REJETEE:
            return ETAT_ISSUE_CONTREDITE
        return ETAT_ADOPTEE_CONFIRMEE
    if proclamee == ISSUE_ADOPTEE:
        return ETAT_DECOMPTE_INSUFFISANT
    return ETAT_REJET_CONFIRME


def motif_confrontation(etat: str, enonce: str) -> str:
    if etat == ETAT_ISSUE_CONTREDITE:
        return (
            "le seuil de la majorite annoncee est atteint et le proces-verbal "
            f"conclut au rejet ({enonce})"
        )
    if etat == ETAT_DECOMPTE_INSUFFISANT:
        return (
            "proclamee adoptee alors que le seuil de la majorite annoncee "
            f"n'est pas atteint ({enonce})"
        )
    return enonce


def verdict_amendement(
    voix_pour: int,
    voix_correspondance_favorables: Optional[int],
    assiette: str,
    sources: tuple,
    denominateur_ecrit: Optional[int],
) -> tuple[Optional[Verdict], int, list[str]]:

    if voix_correspondance_favorables is None:
        return (
            Verdict(
                etat=ETAT_ASSIETTE_INDETERMINEE,
                assiette=assiette,
                voix_pour=int(voix_pour),
                motif=(
                    "la resolution a ete amendee en seance: le votant par "
                    "correspondance ayant vote favorablement est assimile a un "
                    "coproprietaire defaillant, et ses voix sortent du pour "
                    "comme de l'assiette; le proces-verbal ne publie pas la "
                    "ligne de ces voix, le recalcul serait une reconstitution "
                    "et le controle n'est pas conduit"
                ),
                sources=sources + (SOURCE_CORRESPONDANCE_AMENDEE,),
                denominateur_ecrit=denominateur_ecrit,
            ),
            voix_pour,
            [],
        )

    retirees = int(voix_correspondance_favorables)
    if retirees < 0 or retirees > int(voix_pour):
        return (
            Verdict(
                etat=ETAT_DECOMPTE_INCOHERENT,
                assiette=assiette,
                voix_pour=int(voix_pour),
                motif=(
                    f"le proces-verbal publie {retirees} voix favorables par "
                    f"correspondance assimilees a des defaillants, pour "
                    f"{int(voix_pour)} voix pour: la ligne ne peut pas etre "
                    "retiree du pour"
                ),
                sources=sources + (SOURCE_CORRESPONDANCE_AMENDEE,),
                denominateur_ecrit=denominateur_ecrit,
            ),
            voix_pour,
            [],
        )

    constat = (
        f"resolution amendee en seance: {retirees} voix favorables exprimees "
        "par correspondance sont assimilees a des defaillants et sortent du "
        "pour comme de l'assiette"
    )
    return None, int(voix_pour) - retirees, [constat]


def verdict_article_26(
    regime: Regime,
    voix_pour: int,
    voix_totales: Optional[int],
    voix_presentes: Optional[int],
    denominateur_ecrit: Optional[int],
    issue_annoncee: Optional[str],
    nombre_membres: Optional[int],
    nombre_votants_pour: Optional[int],
    sources: tuple,
    constats: list[str],
) -> Verdict:

    seuil_voix = seuil_deux_tiers(voix_totales)
    if seuil_voix is None:
        return Verdict(
            etat=ETAT_ASSIETTE_INDETERMINEE,
            assiette=regime.assiette,
            voix_pour=voix_pour,
            motif="le total des voix du syndicat n'est pas connu",
            sources=sources,
            constats=constats,
            denominateur_ecrit=denominateur_ecrit,
        )

    base = int(voix_totales)
    for constat in (
        constat_denominateur(denominateur_ecrit, base),
        constat_hors_atteinte(voix_presentes, seuil_voix, base, "26"),
    ):
        if constat:
            constats.append(constat)

    if nombre_membres is None or nombre_votants_pour is None:
        return Verdict(
            etat=ETAT_ASSIETTE_INDETERMINEE,
            assiette=regime.assiette,
            base_retenue=base,
            seuil_requis=seuil_voix,
            voix_pour=voix_pour,
            motif=(
                "l'article 26 exige une majorite en nombre de membres du "
                "syndicat en plus des deux tiers des voix; le nombre de "
                "membres n'est pas publie, la seconde condition ne peut "
                "pas etre verifiee"
            ),
            sources=sources,
            constats=constats,
            denominateur_ecrit=denominateur_ecrit,
        )

    atteint = (
        voix_pour >= seuil_voix
        and int(nombre_votants_pour) * 2 > int(nombre_membres)
    )
    etat = confronter(atteint, issue_annoncee)
    if atteint:
        constats.append(CONSTAT_UNANIMITE_NON_VERIFIEE)
    return Verdict(
        etat=etat,
        assiette=regime.assiette,
        base_retenue=base,
        seuil_requis=seuil_voix,
        voix_pour=voix_pour,
        pourcentage=round(100.0 * voix_pour / base, 2),
        motif=motif_confrontation(etat, regime.enonce),
        sources=sources,
        constats=constats,
        denominateur_ecrit=denominateur_ecrit,
    )


CONSTAT_UNANIMITE_NON_VERIFIEE = (
    "les deux tiers sont le seuil general de l'article 26; son dernier alinea "
    "reserve certains objets a l'unanimite des voix. L'objet de la resolution "
    "n'est pas lu ici: la question de savoir si l'unanimite etait requise "
    "n'est pas tranchee par ce verdict"
)


def verdict_unanimite(
    regime: Regime,
    voix_pour: int,
    voix_totales: Optional[int],
    denominateur_ecrit: Optional[int],
    issue_annoncee: Optional[str],
    sources: tuple,
    constats: list[str],
) -> Verdict:

    if voix_totales is None or int(voix_totales) <= 0:
        return Verdict(
            etat=ETAT_ASSIETTE_INDETERMINEE,
            assiette=regime.assiette,
            voix_pour=voix_pour,
            motif=(
                "l'unanimite se compte sur les voix de tous les "
                "coproprietaires; ce total n'est pas connu"
            ),
            sources=sources,
            constats=constats,
            denominateur_ecrit=denominateur_ecrit,
        )

    base = int(voix_totales)
    constat = constat_denominateur(denominateur_ecrit, base)
    if constat:
        constats.append(constat)

    etat = confronter(voix_pour >= base, issue_annoncee)
    return Verdict(
        etat=etat,
        assiette=regime.assiette,
        base_retenue=base,
        seuil_requis=base,
        voix_pour=voix_pour,
        pourcentage=round(100.0 * voix_pour / base, 2),
        motif=motif_confrontation(etat, regime.enonce),
        sources=sources,
        constats=constats,
        denominateur_ecrit=denominateur_ecrit,
    )


def _refus_passerelle_non_verifiable(
    regime: Regime,
    voix_pour: int,
    sources: tuple,
    constats: list[str],
    denominateur_ecrit: Optional[int],
) -> Verdict:
    return Verdict(
        etat=ETAT_ASSIETTE_INDETERMINEE,
        assiette=regime.assiette,
        voix_pour=voix_pour,
        motif=(
            "le second vote de l'article 25-1 n'est ouvert que si le projet a "
            "recueilli au moins le tiers des voix de tous les coproprietaires; "
            "ce total n'est pas connu et la condition d'ouverture ne peut pas "
            "etre verifiee"
        ),
        sources=sources,
        constats=constats,
        denominateur_ecrit=denominateur_ecrit,
    )


def _verdict_passerelle_fermee(
    regime: Regime,
    premier: int,
    tiers: Optional[int],
    voix_totales: int,
    sources: tuple,
    constats: list[str],
    denominateur_ecrit: Optional[int],
) -> Verdict:
    constats.append(
        f"le premier vote a recueilli {premier} voix pour un tiers de {tiers} "
        f"sur {voix_totales}: la passerelle de l'article 25-1 n'etait pas "
        "ouverte"
    )
    return Verdict(
        etat=ETAT_PASSERELLE_25_1_NON_OUVERTE,
        assiette=regime.assiette,
        base_retenue=voix_totales,
        seuil_requis=tiers,
        voix_pour=premier,
        motif=(
            "un second vote a la majorite de l'article 24 a ete applique alors "
            "que le premier vote n'a pas atteint le tiers des voix de tous les "
            "coproprietaires; la loi interdisait ce second vote, aucun "
            "pourcentage n'est recevable"
        ),
        sources=sources,
        constats=constats,
        denominateur_ecrit=denominateur_ecrit,
    )


def verdict_voix_exprimees(
    regime: Regime,
    voix_pour: int,
    voix_contre: Optional[int],
    voix_totales: Optional[int],
    voix_pour_premier_vote: Optional[int],
    denominateur_ecrit: Optional[int],
    issue_annoncee: Optional[str],
    sources: tuple,
    constats: list[str],
) -> Verdict:

    if regime.majorite == MAJORITE_25_1:
        premier = (
            voix_pour if voix_pour_premier_vote is None else int(voix_pour_premier_vote)
        )
        ouverte = passerelle_25_1_ouverte(premier, voix_totales)
        if ouverte is None:
            return _refus_passerelle_non_verifiable(
                regime, voix_pour, sources, constats, denominateur_ecrit
            )
        tiers = seuil_passerelle_25_1(voix_totales)
        if not ouverte:
            return _verdict_passerelle_fermee(
                regime,
                premier,
                tiers,
                int(voix_totales),
                sources,
                constats,
                denominateur_ecrit,
            )
        origine = (
            "au premier vote"
            if voix_pour_premier_vote is not None
            else "au vote lu (le premier vote n'est pas fourni separement)"
        )
        constats.append(
            f"condition d'ouverture de l'article 25-1 verifiee: {premier} voix "
            f"{origine}, pour un tiers de {tiers} sur {int(voix_totales)}"
        )

    base = voix_exprimees(voix_pour, voix_contre)
    if base is None:
        return Verdict(
            etat=ETAT_ASSIETTE_INDETERMINEE,
            assiette=regime.assiette,
            voix_pour=voix_pour,
            motif=(
                "les voix contre ne sont pas publiees; les voix exprimees "
                "ne peuvent pas etre reconstituees, et les abstentions "
                "n'en font pas partie"
            ),
            sources=sources,
            constats=constats,
            denominateur_ecrit=denominateur_ecrit,
        )
    if base <= 0:
        return Verdict(
            etat=ETAT_ASSIETTE_INDETERMINEE,
            assiette=regime.assiette,
            motif="aucune voix exprimee: il n'y a rien a rapporter a une base",
            sources=sources,
            constats=constats,
            denominateur_ecrit=denominateur_ecrit,
        )
    seuil = base // 2 + 1
    constat = constat_denominateur(denominateur_ecrit, base)
    if constat:
        constats.append(constat)
    etat = confronter(voix_pour >= seuil, issue_annoncee)
    return Verdict(
        etat=etat,
        assiette=regime.assiette,
        base_retenue=base,
        seuil_requis=seuil,
        voix_pour=voix_pour,
        pourcentage=round(100.0 * voix_pour / base, 2),
        motif=motif_confrontation(etat, regime.enonce),
        constats=constats,
        sources=sources,
        denominateur_ecrit=denominateur_ecrit,
    )


def verdict_article_25(
    regime: Regime,
    voix_pour: int,
    voix_totales: Optional[int],
    voix_presentes: Optional[int],
    denominateur_ecrit: Optional[int],
    issue_annoncee: Optional[str],
    sources: tuple,
    constats: list[str],
) -> Verdict:

    seuil = seuil_majorite_absolue(voix_totales)
    if seuil is None:
        return Verdict(
            etat=ETAT_ASSIETTE_INDETERMINEE,
            assiette=regime.assiette,
            voix_pour=voix_pour,
            motif=(
                "l'article 25 se compte sur les voix de tous les "
                "coproprietaires; ce total n'est pas connu"
            ),
            sources=sources,
            constats=constats,
            denominateur_ecrit=denominateur_ecrit,
        )

    base = int(voix_totales)
    for constat in (
        constat_denominateur(denominateur_ecrit, base),
        constat_hors_atteinte(voix_presentes, seuil, base, "25"),
    ):
        if constat:
            constats.append(constat)

    pourcentage = round(100.0 * voix_pour / base, 2)

    if voix_pour >= seuil:
        etat = confronter(True, issue_annoncee)
        return Verdict(
            etat=etat,
            assiette=regime.assiette,
            base_retenue=base,
            seuil_requis=seuil,
            voix_pour=voix_pour,
            pourcentage=pourcentage,
            motif=motif_confrontation(etat, regime.enonce),
            constats=constats,
            sources=sources,
            denominateur_ecrit=denominateur_ecrit,
        )

    if passerelle_25_1_ouverte(voix_pour, voix_totales):
        return Verdict(
            etat=ETAT_PASSERELLE_25_1_REQUISE,
            assiette=regime.assiette,
            base_retenue=base,
            seuil_requis=seuil,
            voix_pour=voix_pour,
            pourcentage=pourcentage,
            motif=(
                "le seuil de l'article 25 n'est pas atteint, mais le projet a "
                f"recueilli au moins le tiers des voix "
                f"({seuil_passerelle_25_1(base)}); la passerelle de l'article "
                "25-1 ouvre un second vote immediat a la majorite de "
                "l'article 24"
            ),
            constats=constats,
            sources=REGIMES[MAJORITE_25_1].sources,
            denominateur_ecrit=denominateur_ecrit,
        )

    if issue_proclamee(issue_annoncee) == ISSUE_ADOPTEE:
        return Verdict(
            etat=ETAT_DECOMPTE_INSUFFISANT,
            assiette=regime.assiette,
            base_retenue=base,
            seuil_requis=seuil,
            voix_pour=voix_pour,
            pourcentage=pourcentage,
            motif=(
                "proclamee adoptee alors que ni le seuil de l'article 25 ni le "
                "tiers ouvrant la passerelle de l'article 25-1 ne sont atteints"
            ),
            constats=constats,
            sources=sources + REGIMES[MAJORITE_25_1].sources,
            denominateur_ecrit=denominateur_ecrit,
        )

    return Verdict(
        etat=ETAT_REJET_CONFIRME,
        assiette=regime.assiette,
        base_retenue=base,
        seuil_requis=seuil,
        voix_pour=voix_pour,
        pourcentage=pourcentage,
        motif=(
            "ni le seuil de l'article 25 ni le tiers de l'article 25-1 ne sont "
            "atteints"
        ),
        constats=constats,
        sources=sources + REGIMES[MAJORITE_25_1].sources,
        denominateur_ecrit=denominateur_ecrit,
    )
