from __future__ import annotations

from collections import Counter

from ..core.common import InstanceConfig, RunContext
from ._biffage_sel import MOTIF_SEL_ABSENT, STATUT_SEL_ABSENT, _corpus_settings


PLAFOND_DE_TEXTE_PAR_DEFAUT = 5_000_000
RAISON_TEXTE_TROP_VOLUMINEUX = "TEXTE_TROP_VOLUMINEUX"

STATUT_RIEN_A_DECLARER = "ok"
STATUT_A_RELIRE = "a_relire"


def statut_de_la_fabrique(motifs: list[str]) -> str:

    return STATUT_A_RELIRE if motifs else STATUT_RIEN_A_DECLARER


STATUT_TRANSCRIT = "MARKDOWN_OK"
STATUT_SANS_DERIVE = "SANS_DERIVE"
STATUT_ECHEC_DERIVATION = "ECHEC_DERIVATION"
STATUT_DESACTIVE = "DESACTIVE"


def plafond_de_texte(instance: InstanceConfig) -> int:

    valeur = _corpus_settings(instance).get("max_text_chars")
    if valeur is None or valeur == "" or isinstance(valeur, bool):
        return PLAFOND_DE_TEXTE_PAR_DEFAUT
    try:
        plafond = int(valeur)
    except (TypeError, ValueError):
        return PLAFOND_DE_TEXTE_PAR_DEFAUT
    return plafond if plafond >= 0 else PLAFOND_DE_TEXTE_PAR_DEFAUT


def _classe_de_raison(raison: str) -> str:

    return (raison or "").split(":", 1)[0].strip() or "RAISON_NON_DITE"


def motifs_de_la_fabrique(
    couverture: list[dict[str, str]],
    *,
    annuaire_personnes: int,
) -> list[str]:

    motifs: list[str] = []
    sans = Counter(
        _classe_de_raison(ligne.get("raison", ""))
        for ligne in couverture
        if ligne.get("statut") == STATUT_SANS_DERIVE
    )
    for raison, nombre in sorted(sans.items()):
        motifs.append(f"pieces sans transcrit, raison {raison}: {nombre}")
    echecs = sum(1 for ligne in couverture if ligne.get("statut") == STATUT_ECHEC_DERIVATION)
    if echecs:
        motifs.append(f"pieces dont la fabrication du transcrit a echoue: {echecs}")
    autres = Counter(
        ligne.get("statut", "") or "ETAT_NON_DIT"
        for ligne in couverture
        if ligne.get("statut") not in {STATUT_TRANSCRIT, STATUT_SANS_DERIVE, STATUT_ECHEC_DERIVATION}
    )
    for statut, nombre in sorted(autres.items()):
        motifs.append(f"pieces dans un etat non reconnu, {statut}: {nombre}")
    produits = [ligne for ligne in couverture if ligne.get("statut") == STATUT_TRANSCRIT]
    if produits and not annuaire_personnes:
        motifs.append(
            "annuaire vide: aucune personne connue, seules les regles generiques ont remplace des noms"
        )
    suspects = [int(ligne.get("suspects_residuels") or 0) for ligne in produits]
    if sum(suspects):
        motifs.append(
            f"formes suspectes restees en clair: {sum(suspects)}, "
            f"dans {sum(1 for nombre in suspects if nombre)} transcrits; "
            "a relire par une personne, dans la file des formes suspectes de l'instance"
        )
    return motifs


def bilan_public(bilan: dict[str, object]) -> dict[str, object]:

    statut = str(bilan.get("status", "") or "ETAT_NON_DIT")
    public: dict[str, object] = {"status": statut}
    for cle in (
        "documents",
        "markdown_count",
        "sans_derive",
        "annuaire_personnes",
        "identites_remplacees",
        "remplacements_annuaire",
        "suspects_residuels",
    ):
        valeur = bilan.get(cle)
        if isinstance(valeur, int) and not isinstance(valeur, bool):
            public[cle] = valeur
    statuts = bilan.get("statuts")
    if isinstance(statuts, dict):
        public["statuts"] = {str(cle): int(valeur) for cle, valeur in statuts.items()}
    raisons = bilan.get("raisons")
    if isinstance(raisons, dict):
        par_classe: Counter = Counter()
        for raison, nombre in raisons.items():
            par_classe[_classe_de_raison(str(raison))] += int(nombre)
        public["raisons"] = dict(sorted(par_classe.items()))
    motifs = bilan.get("motifs_alerte")
    if isinstance(motifs, (list, tuple)):
        public["motifs_alerte"] = [str(motif) for motif in motifs]
    return public


def _bilan_sel_absent(
    instance: InstanceConfig,
    run: RunContext,
    action: str,
    *,
    documents: int = 0,
) -> dict[str, object]:

    run.log_action(action, instance.root("workspace"), f"{STATUT_SEL_ABSENT}; documents={documents}; derives=0")
    return {
        "status": STATUT_SEL_ABSENT,
        "documents": documents,
        "markdown_count": 0,
        "personnes": 0,
        "nouvelles": 0,
        "motifs_alerte": [MOTIF_SEL_ABSENT],
    }
