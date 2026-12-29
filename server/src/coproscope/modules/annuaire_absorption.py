from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from ..vault.gouvernance_store import ORIGINE_CORRIGE, lire, remplacer_pour_documents
from .biffageops import (
    STATUT_LISTE_ABSENTE,
    STATUT_LISTE_ILLISIBLE,
    STATUT_LISTE_TROUVEE,
    lit_liste_nominative,
)


TABLE_DECISIONS = "annuaire_decisions"
CLES_DECISIONS = ("doc_id", "origine")
CHAMPS_DECISIONS = ("doc_id", "origine", "decision", "decide_le", "constat")

ATTENDU = "ATTENDU"
SANS_LISTE = "SANS_LISTE"
DECISIONS = (ATTENDU, SANS_LISTE)

PORTEE_CORPUS = "CORPUS"


def constat(textes: dict[str, str]) -> dict[str, Any]:

    trouvees: list[str] = []
    illisibles: list[dict[str, str]] = []
    personnes = 0
    for doc_id, texte in textes.items():
        resultat = lit_liste_nominative(texte)
        statut = resultat["statut"]
        if statut == STATUT_LISTE_TROUVEE:
            trouvees.append(doc_id)
            personnes += len(resultat["entrees"])
        elif statut == STATUT_LISTE_ILLISIBLE:
            illisibles.append({"doc_id": doc_id, "motif": str(resultat["motif"])})

    if trouvees:
        etat = STATUT_LISTE_TROUVEE
    elif illisibles:
        etat = STATUT_LISTE_ILLISIBLE
    else:
        etat = STATUT_LISTE_ABSENTE
    return {
        "etat": etat,
        "documents_avec_liste": trouvees,
        "documents_illisibles": illisibles,
        "personnes_lues": personnes,
        "documents_examines": len(textes),
    }


def demande_utilisateur(constat_courant: dict[str, Any]) -> dict[str, str] | None:

    etat = constat_courant.get("etat")
    if etat == STATUT_LISTE_TROUVEE:
        return None

    if etat == STATUT_LISTE_ILLISIBLE:
        nombre = len(constat_courant.get("documents_illisibles", []))
        return {
            "titre": "Une liste de coproprietaires n'a pas pu etre lue",
            "constat": (
                f"{nombre} piece(s) ressemblent a une liste de coproprietaires - on y "
                "reconnait des numeros de compte et des montants - mais la mise en page "
                "n'a pas permis d'y lire les noms."
            ),
            "consequence": (
                "Sans cette liste, l'outil ne connait aucun nom a masquer. Il masque "
                "quand meme ce qu'il reconnait tout seul, mais il en laisse passer."
            ),
            "remede": (
                "Signalez-le: cette mise en page merite d'etre ajoutee. En attendant, "
                "vous pouvez fournir la meme liste dans un autre format."
            ),
            "question": "Voulez-vous fournir cette liste sous une autre forme ?",
        }

    return {
        "titre": "Il manque la liste des coproprietaires",
        "constat": (
            "Aucune piece du dossier ne contient de liste nominative - typiquement "
            "l'annexe des soldes, ou l'etat des comptes individuels que votre syndic "
            "produit chaque annee."
        ),
        "consequence": (
            "Sans elle, l'outil ne sait pas quels noms masquer. Il masque ce qu'il "
            "reconnait par lui-meme, ce qui est nettement moins fiable: sur un dossier "
            "sans cette liste, aucun nom n'est masque de facon sure."
        ),
        "remede": (
            "Ajoutez l'annexe des soldes ou l'etat des comptes individuels au dossier. "
            "Une seule piece suffit, et elle profite a tout le corpus."
        ),
        "question": "Pouvez-vous ajouter cette piece au dossier ?",
    }


def enregistrer_decision(instance: Any, decision: str, constat_courant: dict[str, Any]) -> None:

    if decision not in DECISIONS:
        raise ValueError(
            f"decision {decision!r} inconnue. Valeurs possibles: {', '.join(DECISIONS)}."
        )
    ligne = {
        "doc_id": PORTEE_CORPUS,
        "origine": ORIGINE_CORRIGE,
        "decision": decision,
        "decide_le": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "constat": str(constat_courant.get("etat", "")),
    }
    remplacer_pour_documents(
        instance,
        CHAMPS_DECISIONS,
        [ligne],
        [PORTEE_CORPUS],
        table=TABLE_DECISIONS,
        cles=CLES_DECISIONS,
    )


def decision_enregistree(instance: Any) -> str:

    lignes = lire(instance, table=TABLE_DECISIONS, ordre="decide_le DESC")
    for ligne in lignes:
        if ligne.get("doc_id") == PORTEE_CORPUS:
            return ligne.get("decision", "")
    return ""
