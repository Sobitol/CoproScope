from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

RESOLUTION_FIELDS = [
    "resolution_id",
    "ag_id",
    "doc_id",
    "numero",
    "sous_numero",
    "objet",
    "majorite_annoncee",
    "passerelle_citee",
    "passerelle_utilisee",
    "majorite_appliquee",
    "resultat",
    "voix_relevees",
    "voix_pour",
    "voix_contre",
    "voix_abstention",
    "base_voix",
    "position",
    "numerotation",
    "decision_actee",
    "qualifications",
    "duree_mois",
    "montant_seuil",
    "montant_intitule",
    "duree_intitule",
    "divergences",
    "valide_du",
    "valide_au",
    "etat",
    "origine",
    "confiance",
]

ETAT_CONSTATEE = "CONSTATEE"
ETAT_PROJETEE = "PROJETEE"

ORIGINE_EXTRAIT = "EXTRAIT"
ORIGINE_CORRIGE = "CORRIGE_HUMAIN"

RESULTAT_PROJET = "PROJET"

NUMERO_RE_A = re.compile(r"(?<![\d.])(\d{1,3})\s*\.?\s*°\s*[-–]")

TITRE_ODJ_RE = re.compile(r"(?m)^[ \t]*(\d{1,3})\s*(?:°\s*)?[-–.)]\s*(?=[A-Za-zÀ-ÿ«\"])")

NUMERO_RE_PREFIXE = re.compile(r"(?i)r[ée]solution\s*n[°o]\s*(\d{1,3})")

SOUS_NUMERO_RE = re.compile(r"(?i)r[ée]solution\s*n[°o]\s*\d{1,3}\s*\.\s*(\d{1,3})")
NUMERO_RE_B_LIGNE = re.compile(r"(?m)^[ 	]*(\d{1,3})\s*[-–]\s*(?=[A-Za-zÀ-ÿ«\"])")
NUMERO_RE_B_FLUX = re.compile(r"(?<![\d,.])(\d{1,3})\s*[-–]\s*(?=[A-Za-zÀ-ÿ«\"])")

NUMERO_RE = NUMERO_RE_A

CLOTURE_RE = re.compile(
    r"cette r[ée]solution est\s+(?P<issue>[a-zéèêA-ZÉÈÊ]+(?:\s+[a-zéèêA-ZÉÈÊ]+){0,2})",
    re.IGNORECASE,
)

PASSERELLE_CITEE_RE = re.compile(r"25-1")
PASSERELLE_UTILISEE_RE = re.compile(
    r"il est pass[ée] au vote suivant l.article\s*25-1", re.IGNORECASE
)

MAJORITE_RE = re.compile(
    r"articles?\s*(?:n[°o]\s*)?(2[3456](?:\s*-\s*\d{1,2})?)", re.IGNORECASE
)


def article_lu(capture: str) -> str:
    return re.sub(r"\s*-\s*", "-", str(capture or "").strip())

BASE_TANTIEMES = r"(?:100[.\s]?000|10[.\s]?000|1[.\s]?000)"
VOIX_RE = re.compile(rf"(\d[\d\s.]{{0,8}})\s*/\s*({BASE_TANTIEMES})(?!\d)")

POUR_RE = re.compile(
    r"ont vot[ée]s?\s+pour\s*:?\s*(?:TOTAL\s*:)?\s*(\d[\d\s.]*)(?:\s*/\s*(\d[\d\s.]*))?",
    re.IGNORECASE,
)
CONTRE_RE = re.compile(r"ont vot[ée]s?\s+contre\s*:?\s*(?:TOTAL\s*:)?\s*(\d[\d\s.]*)", re.IGNORECASE)
ABSTENTION_RE = re.compile(r"se sont abstenus?\s*:?\s*(?:TOTAL\s*:)?\s*(\d[\d\s.]*)", re.IGNORECASE)

PAS_DE_VOTE_RE = re.compile(r"pas de vote", re.IGNORECASE)

ISSUE_PREFIXES: tuple[tuple[str, str], ...] = (
    ("adopt", "ADOPTEE"),
    ("approuv", "ADOPTEE"),
    ("rejet", "REJETEE"),
    ("rejat", "REJETEE"),
    ("refus", "REJETEE"),
    ("repouss", "REJETEE"),
    ("report", "REPORTEE"),
    ("ajourn", "REPORTEE"),
)

SANS_OBJET = "SANS_OBJET"
REPORTEE = "REPORTEE"

ISSUE_LOCUTIONS: tuple[tuple[tuple[str, ...], str], ...] = (
    (("sans", "objet"), SANS_OBJET),
)

ISSUE_NON_RECONNUE = "ISSUE_NON_RECONNUE"

PAS_DE_VOTE = "PAS_DE_VOTE"
VOTE_SANS_FORMULE = "VOTE_SANS_FORMULE"
SANS_ISSUE = "SANS_ISSUE_TRACEE"

ISSUE_ENONCEE_NON_LUE = "ISSUE_ENONCEE_NON_LUE"

PARTICIPE_ISSUE_RE = re.compile(
    r"(?i)\b(?:adopt|approuv|rejet|rejat|refus|repouss|report|ajourn)[eéèê]{1,2}s?\b"
)

MINIMUM_SERIE = 3

SEUIL_SERIE_ISSUES = 0.5

SIGNATURE_RE = re.compile(r"(?<![\d,.])(\d{1,3})(\s*(?:°\s*[-–]|[-–).]))\s*(?=[A-Za-zÀ-ÿ«\"])")


TETE_DOCUMENT = 600

TITRE_PV_RE = re.compile(r"(?i)proc[eè]s[\s-]{0,3}verbal")
