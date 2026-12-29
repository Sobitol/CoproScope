from __future__ import annotations

import re

CONVOCATION_FIELDS = [
    "convocation_id",
    "doc_id",
    "ag_date",
    "points_ordre_du_jour",
    "sous_points",
    "devis_cites",
    "devis_quantifies",
    "annexes_citees",
    "declarations",
    "extraction_complete",
    "origine",
]

DEVIS_CITE_FIELDS = [
    "devis_cite_id",
    "convocation_id",
    "doc_id",
    "ag_date",
    "numero",
    "sous_numero",
    "objet",
    "entreprise",
    "montant_ttc",
    "etat_prix",
    "majorite_annoncee",
    "cle_repartition",
    "avis_cs_affirme",
    "analyse_offres_affirmee",
    "montant_intitule",
    "discordance_intitule_corps",
    "page",
    "origine",
]

DECLARATION_FIELDS = [
    "declaration_id",
    "convocation_id",
    "doc_id",
    "nature",
    "ag_visee",
    "questions_visees",
    "portee",
    "page",
    "origine",
]

PRIX_QUANTIFIE = "QUANTIFIE"
PRIX_NON_QUANTIFIE = "NON_QUANTIFIE"
PRIX_NON_LU = "NON_LU"

NATURE_CONTESTATION = "CONTESTATION"
NATURE_REJEU = "REJEU"

PORTEE_PARTIELLE = "PARTIELLE"
PORTEE_TOTALE = "TOTALE"

ORIGINE_EXTRAIT = "EXTRAIT"
ORIGINE_CORRIGE = "CORRIGE_HUMAIN"


ORDRE_DU_JOUR_RE = re.compile(r"ordre\s+du\s+jour", re.IGNORECASE)

SEPARATEUR = r"[-–.)\]]"
SOUS_POINT_RE = re.compile(
    rf"(?m)^\s*(\d{{1,3}})\s*[.\s]\s*(\d{{1,2}})\s*{SEPARATEUR}\s*(.{{0,160}}?)\s*$"
)
POINT_RE = re.compile(rf"(?m)^\s*(\d{{1,3}})\s*{SEPARATEUR}\s*(.{{0,180}}?)\s*$")

RESOLUTION_PREFIXE_RE = re.compile(
    r"(?mi)^\s*r[ée]solution\s*n[°o]\s*(\d{1,3})\s*:?\s*(.{0,180}?)\s*$"
)

SANS_VOTE_RE = re.compile(r"^\s*(?:sans\s+vote|titre)\s*$", re.IGNORECASE)

ENTREPRISE_AVEC_PRIX_RE = re.compile(
    r"par\s+l[’']entreprise\s+(?P<entreprise>[^.;•\n]{1,50}?)\s+pour\s+"
    r"(?P<montant>\d[\d\s.,\n]{2,16}[.,]\d{2})\s*(?:€|EUR)",
    re.IGNORECASE,
)
ENTREPRISE_SANS_PRIX_RE = re.compile(
    r"par\s+l[’']entreprise\s+(?P<entreprise>[^.;•\n\d]{2,50}?)\s*[.;]",
    re.IGNORECASE,
)
CHOIX_ENTREPRISE_RE = re.compile(
    r"choix\s+de\s+l['’]entreprise\s*:\s*(?P<entreprise>[^\n:]{2,60}?)\s*$",
    re.IGNORECASE | re.MULTILINE,
)

PRIX_UNITAIRE_RE = re.compile(r"(?:€|EUR)\s*TTC\s*l[’']unit[ée]", re.IGNORECASE)

_CORPS_DELIBERE = (
    r"retient\s+la\s+proposition"
    r"|assembl[ée]e\s+g[ée]n[ée]rale[^.]{0,300}?d[ée]lib[ée]r"
)
CORPS_RESOLUTION_RE = re.compile(
    rf"(?:{_CORPS_DELIBERE}|projets?\s+de\s+r[ée]solutions?)",
    re.IGNORECASE,
)
CORPS_DELIBERE_RE = re.compile(rf"(?:{_CORPS_DELIBERE})", re.IGNORECASE)

MONTANT_INTITULE_RE = re.compile(
    r"pour\s+(?P<montant>\d[\d\s.,]{2,16}[.,]\d{2})\s*(?:€|EUR)", re.IGNORECASE
)

MAJORITE_RE = re.compile(
    r"articles?\s*(?:n[°o]\s*)?(2[3456](?:\s*-\s*\d{1,2})?)", re.IGNORECASE
)
CLE_REPARTITION_RE = re.compile(r"cl[ée]\s+([A-Z0-9]{2,6})\s+du\s+Syndic", re.IGNORECASE)

AVIS_CS_AFFIRME_RE = re.compile(r"avis\s+du\s+conseil\s+syndical", re.IGNORECASE)
ANALYSE_OFFRES_RE = re.compile(r"analyse\s+des\s+offres", re.IGNORECASE)
CONDITIONS_ESSENTIELLES_RE = re.compile(r"conditions\s+essentielles", re.IGNORECASE)


ANNEXE_NUMEROTEE_RE = re.compile(r"annexes?\s*(?:n[°o]\s*)?(\d{1,2})\b", re.IGNORECASE)
MONTANT = r"\d[\d\s., ]{2,16}[.,]\d{2}"
TOTAL_ANNEXE_RE = re.compile(
    rf"(?P<montant>{MONTANT})\s*(?:€|EUR)?[^;]{{0,90}}?total\s+de\s+l['’]annexe\s+(?P<annexe>\d{{1,2}})",
    re.IGNORECASE,
)

DATE_AG_RE = re.compile(r"(\d{2})[/.-](\d{2})[/.-](\d{4})")

HORS_FIN_DE_PHRASE = r"(?:[^.]|(?<=\d)\.(?=\d))"
CONTESTATION_RE = re.compile(
    rf"(?:proc[ée]dure|action|recours){HORS_FIN_DE_PHRASE}{{0,80}}?"
    r"(?:en\s+)?(?:nulit[ée]|nullit[ée]|annulation|contestation)"
    rf"(?P<suite>{HORS_FIN_DE_PHRASE}{{0,400}})",
    re.IGNORECASE,
)
REJEU_RE = re.compile(
    rf"(?:faire\s+)?re-?voter(?P<suite>{HORS_FIN_DE_PHRASE}{{0,240}})", re.IGNORECASE
)
REJEU_TOTAL_RE = re.compile(
    r"toutes\s+les\s+questions\s+de\s+l[’']ordre\s+du\s+jour", re.IGNORECASE
)
INTRODUCTEUR_QUESTIONS_RE = re.compile(
    r"(?:questions?|r[ée]solutions?|points?)\s*(?:n[°o]\s*)?", re.IGNORECASE
)
QUESTIONS_VISEES_RE = re.compile(r"\b(\d{1,3}(?:-\d{1,2})?)\b")
