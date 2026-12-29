from __future__ import annotations

import re
import unicodedata

from ._actes_dates import date_iso

_NON_ALNUM = re.compile(r"[^A-Za-z0-9]+")

MARQUE_SANS_DATE = "SANS-DATE"


def _jeton(valeur: str) -> str:
    texte = unicodedata.normalize("NFKD", str(valeur or ""))
    texte = "".join(c for c in texte if not unicodedata.combining(c))
    return _NON_ALNUM.sub("-", texte).strip("-").upper()


def acte_id_resolution(
    date_ag: str, numero: str, *, sous_numero: str = "", doc_id: str = ""
) -> str:
    numero_norme = _jeton(numero) or "0"
    suffixe = _jeton(sous_numero)
    if suffixe and suffixe != "0":
        numero_norme = f"{numero_norme}-{suffixe}"
    date_norme = date_iso(date_ag)
    if date_norme:
        return f"ACTE-AG-{_jeton(date_norme)}-R{numero_norme}"
    return f"ACTE-AG-{MARQUE_SANS_DATE}-{_jeton(doc_id)}-R{numero_norme}"


def acte_id_decision_cs(date_decision: str, rang: int, *, doc_id: str = "") -> str:
    date_norme = date_iso(date_decision)
    if date_norme:
        return f"ACTE-CS-{_jeton(date_norme)}-D{rang:03d}"
    return f"ACTE-CS-{MARQUE_SANS_DATE}-{_jeton(doc_id)}-D{rang:03d}"


def acte_id_urgence(date_engagement: str, rang: int, *, doc_id: str = "") -> str:
    date_norme = date_iso(date_engagement)
    if date_norme:
        return f"ACTE-URG-{_jeton(date_norme)}-U{rang:03d}"
    return f"ACTE-URG-{MARQUE_SANS_DATE}-{_jeton(doc_id)}-U{rang:03d}"


def lien_id(
    source_kind: str,
    source_id: str,
    relation: str,
    target_kind: str,
    target_id: str,
    provenance: str,
) -> str:
    return f"{source_kind}:{source_id}|{relation}|{target_kind}:{target_id}|{provenance}"
