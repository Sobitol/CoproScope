# -*- coding: utf-8 -*-
from __future__ import annotations

from ..core._privacy_couverture import CHAMP, RIEN_LU
from ..core.privacy import exposure_risk_for
from ..modules._verdict_de_lecture import (
    A_ARBITRER,
    AUCUN_TEXTE,
    DECIDE,
    PAS_ENCORE_LU,
    QUELQUES_MOTS,
    etat_de_lecture,
    signal_de_lecture,
)
from .motifs_de_la_piece import motifs_de_la_piece, motifs_groupes

LIBELLE_PAS_ENCORE_LU = "? Pas encore lu"
LIBELLE_LU_EN_PARTIE = "? Lu en partie"
EXPLICATION_AUCUN_TEXTE = ("CoproScope n'a pu lire aucun texte dans cette pièce : il ne peut pas aider à décider de sa "
                           "diffusion.")
SANS_MOTEUR_SUR_CE_POSTE = "La reconnaissance de texte n'est pas installée sur ce poste"
SANS_MOTEUR_COURT = SANS_MOTEUR_SUR_CE_POSTE + " : la pièce reste « pas encore lue »."
SANS_MOTEUR = SANS_MOTEUR_COURT + " Vous pouvez décider de sa diffusion vous-même."
SANS_MOTEUR_PAGE = SANS_MOTEUR_SUR_CE_POSTE + "."
GESTE_DE_LECTURE = "Faire lire la pièce"
ACTION_SANS_MOTEUR = "Décider de sa diffusion vous-même"

_CAS: dict[str, dict[str, str]] = {
    "pas_encore_lu": {
        "label": LIBELLE_PAS_ENCORE_LU,
        "state": "unread",
        "action": "Faire lire la pièce",
        "detail": EXPLICATION_AUCUN_TEXTE,
        "next_step": "Faire lire la pièce (reconnaissance du texte).",
    },
    "lu_en_partie": {
        "label": LIBELLE_LU_EN_PARTIE,
        "state": "unread",
        "action": "Faire lire la pièce",
        "detail": "",
        "next_step": "Faire lire la pièce (reconnaissance du texte).",
    },
    "bloquee": {
        "label": "Diffusion bloquée",
        "state": "blocked",
        "action": "Ne pas partager cette pièce",
        "detail": "Un arbitrage de confidentialité bloque la sortie de cette pièce.",
        "next_step": "Passer par la revue de confidentialité avant tout export ou envoi.",
    },
    "a_arbitrer": {
        "label": "Diffusion à arbitrer",
        "state": "review",
        "action": "Faire valider la diffusion",
        "detail": "Un humain doit confirmer ce qui peut sortir du dossier local.",
        "next_step": "Vérifier le niveau de partage et noter la décision.",
    },
    "biffage": {
        "label": "Biffage requis",
        "state": "redaction",
        "action": "Préparer une version biffée",
        "detail": "La pièce peut servir de preuve locale, mais sa diffusion doit passer par une version dérivée.",
        "next_step": "Vérifier ou produire la version biffée avant partage.",
    },
    "synthese": {
        "label": "Synthèse seulement",
        "state": "limited",
        "action": "Partager une synthèse",
        "detail": "La pièce détaillée reste locale ; seule une information agrégée doit sortir.",
        "next_step": "Rattacher la pièce, puis utiliser une synthèse comme preuve diffusable.",
    },
    "metadonnees": {
        "label": "Métadonnées seulement",
        "state": "limited",
        "action": "Partager uniquement la référence",
        "detail": "Le contenu ne doit pas sortir ; garder seulement le titre, la date, le type et l'empreinte.",
        "next_step": "Éviter tout extrait du contenu dans les exports larges.",
    },
    "directe": {
        "label": "Diffusion directe possible",
        "state": "open",
        "action": "Rattacher la pièce à l'action",
        "detail": "La politique connue ne signale pas de transformation obligatoire.",
        "next_step": "Garder l'empreinte et le lien de contexte avec l'action.",
    },
    "a_verifier": {
        "label": "Diffusion à vérifier",
        "state": "unknown",
        "action": "Vérifier avant partage",
        "detail": "Le statut de diffusion n'est pas assez clair pour un utilisateur novice.",
        "next_step": "Consulter la confidentialité ou demander un arbitrage.",
    },
}

_CAS_DE_LA_DECISION = {
    "BLOQUE": "bloquee",
    "A_ARBITRER": "a_arbitrer",
    "DIFFUSABLE_APRES_BIFFAGE": "biffage",
    "DIFFUSABLE_APRES_AGREGATION": "synthese",
    "DIFFUSABLE_BRUT": "directe",
}


def _cas(nom: str, **surcharges: str) -> dict[str, str]:
    return {**_CAS[nom], **surcharges}


def _entier(valeur: object) -> int:
    try:
        return int(str(valeur or "0").strip() or 0)
    except ValueError:
        return 0


def explication_quelques_mots(row: dict[str, str]) -> str:
    n, p = _entier(row.get("text_char_count")), max(_entier(row.get("page_count")), 1)
    return (f"CoproScope n'a lu que quelques mots de cette pièce ({n} caractère{'s' if n > 1 else ''} pour {p} "
            f"page{'s' if p > 1 else ''}) : sur ce seul texte, il ne peut pas aider à décider de sa diffusion.")


def signaux_de_la_piece(row: dict[str, str], refus: dict[str, str] | None = None) -> list[str]:
    etat, raison = etat_de_lecture(row, refus)
    if etat == DECIDE or row.get(CHAMP) != RIEN_LU:
        return []
    statut = row.get("privacy_review_status") or ""
    tous = motifs_de_la_piece(row)
    autres = len(tous) - 1
    motifs = (tous[0] + (f" et {autres} autre{'s' if autres > 1 else ''} motif{'s' if autres > 1 else ''}"
                         if autres else "")) if tous else ""
    signaux = []
    if statut == "BLOQUE":
        signaux.append(f"Bloquée : {motifs}" if motifs else _CAS["bloquee"]["label"])
    elif (statut in {"A_ARBITRER", "A_REVOIR"} or row.get("review_required")
          or exposure_risk_for(dict(row))[0] in ("P0", "P1")):
        signaux.append(f"! {motifs} : à arbitrer" if motifs else _CAS["a_arbitrer"]["label"])
    elif raison:
        signaux.append(_CAS["a_arbitrer"]["label"])
    lecture = signal_de_lecture(row, refus)
    return signaux + ([f"? {lecture}"] if lecture else [])


def _en_tete(signal: str) -> str:
    return f"? {signal[2:3].upper()}{signal[3:]}" if signal.startswith("? ") else signal


def _explication(row: dict[str, str], refus: dict[str, str] | None, raison: str) -> str:
    lecture = signal_de_lecture(row, refus)
    if lecture == AUCUN_TEXTE:
        return EXPLICATION_AUCUN_TEXTE
    if lecture == QUELQUES_MOTS:
        return explication_quelques_mots(row)
    return f"? {raison} : un humain doit décider ce qui peut sortir du dossier local." if raison else ""


def diffusion_de_la_piece(row: dict[str, str], refus: dict[str, str] | None = None) -> dict[str, str]:
    etat, raison = etat_de_lecture(row, refus)
    cas = _cas_de_la_piece(row, etat, raison)
    signaux = signaux_de_la_piece(row, refus)
    lecture = signal_de_lecture(row, refus)
    a_lire = lecture if lecture in (AUCUN_TEXTE, QUELQUES_MOTS) else ""
    cas.update(
        etat=etat,
        signaux=[_en_tete(signal) for signal in signaux],
        ligne=" — ".join(signaux) or cas["label"],
        lecture=a_lire,
        explication=_explication(row, refus, raison) if signaux else "",
        motifs=motifs_groupes(row) if signaux and len(motifs_de_la_piece(row)) > 1 else [],
        geste=GESTE_DE_LECTURE,
        geste_href=f"/documents/non-lus?doc={row.get('doc_id', '')}" if a_lire and row.get("doc_id") else "",
    )
    if signaux:
        cas["label"] = _en_tete(signaux[0])
    return cas


def _cas_de_la_piece(row: dict[str, str], etat: str, raison: str) -> dict[str, str]:
    statut = (row.get("privacy_review_status") or row.get("review_required") or "").strip()
    if etat == DECIDE:
        return _cas(_CAS_DE_LA_DECISION.get(statut, "a_verifier"))
    if statut == "BLOQUE":
        return _cas("bloquee", detail=row.get("publication_blocker", "") or _CAS["bloquee"]["detail"])
    if etat == A_ARBITRER and raison:
        return _cas("a_arbitrer", detail=f"? {raison} : un humain doit décider ce qui peut sortir du dossier local.")
    if etat == A_ARBITRER:
        return _cas("a_arbitrer", next_step=row.get("review_next_step", "") or _CAS["a_arbitrer"]["next_step"])
    if etat == PAS_ENCORE_LU:
        doc_id = row.get("doc_id", "")
        quelques_mots = signal_de_lecture(row) == QUELQUES_MOTS
        return _cas("lu_en_partie" if quelques_mots else "pas_encore_lu",
                    detail=explication_quelques_mots(row) if quelques_mots else EXPLICATION_AUCUN_TEXTE,
                    href=f"/documents/non-lus?doc={doc_id}" if doc_id else "/documents/non-lus")
    publication_form = (row.get("publication_form") or "").strip()
    transformations = (row.get("required_transformations") or "").lower()
    revue = (row.get("review_required") or "").strip().lower() in {"1", "yes", "true", "oui", "a_revoir"}
    if statut == "BLOQUE":
        return _cas("bloquee", detail=row.get("publication_blocker", "") or _CAS["bloquee"]["detail"])
    if statut in {"A_ARBITRER", "A_REVOIR", "REVIEW_PENDING", "YES", "true", "True"} or revue:
        return _cas("a_arbitrer", next_step=row.get("review_next_step", "") or _CAS["a_arbitrer"]["next_step"])
    if publication_form in {"redaction_required", "pseudonymization_or_redaction_required"} or "redaction" in transformations:
        return _cas("biffage")
    if publication_form == "aggregation_required" or "aggregation" in transformations:
        return _cas("synthese")
    if publication_form == "metadata_only":
        return _cas("metadonnees")
    if publication_form == "raw" or statut in {"AUTO_POLICY", "DIFFUSABLE_BRUT", "DEMO_FICTIVE"}:
        return _cas("directe")
    return _cas("a_verifier")


def libelle_de_revue(row: dict[str, str], refus: dict[str, str] | None = None) -> str:
    return diffusion_de_la_piece(row, refus)["ligne"]


def diffusion_de_l_arrivee(ligne_brute: dict[str, object]) -> dict[str, str] | None:
    ligne = str(ligne_brute.get("lecture_ligne") or "")
    return {"tone": "p2", "label": ligne, "body": str(ligne_brute.get("lecture_explication") or "")} if ligne else None


def sans_promesse_de_lecture(texte: str, lecture: str, moteur: bool) -> str:
    if not texte.startswith(GESTE_DE_LECTURE) or (lecture and moteur):
        return texte
    return SANS_MOTEUR_COURT if lecture else _CAS["a_arbitrer"]["next_step"]


def promesse_de_lecture_du_poste(diffusion: dict[str, str]) -> dict[str, str]:
    from .lisibilite_route import moteur_de_lecture_present

    moteur = moteur_de_lecture_present()
    if diffusion.get("href") and not moteur:
        diffusion.update(next_step=SANS_MOTEUR, href="", action=ACTION_SANS_MOTEUR)
    for cle in ("next_step", "action"):
        diffusion[cle] = sans_promesse_de_lecture(diffusion[cle], diffusion["lecture"], moteur)
    if diffusion.get("geste_href") and not moteur:
        diffusion.update(geste_href="", sans_moteur=SANS_MOTEUR)
    return diffusion
