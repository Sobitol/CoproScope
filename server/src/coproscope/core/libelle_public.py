from __future__ import annotations

import re


_REFERENCE_RE = re.compile(r"[A-Z0-9]{4,}$")

_DATE_ISO_RE = re.compile(r"^(\d{4})-(\d{2})-(\d{2})")

LIBELLE_PAR_DEFAUT = "Document"


def _type_lisible(valeur: object) -> str:

    texte = str(valeur or "").strip()
    if not texte:
        return ""
    mots = [mot for mot in re.split(r"[_\s]+", texte) if mot]
    if not mots:
        return ""
    premier, *suite = mots
    return " ".join([premier.replace("-", "-"), *(mot.lower() for mot in suite)])


def type_lisible(valeur: object) -> str:

    return _type_lisible(valeur)


def _date_lisible(valeur: object) -> str:

    match = _DATE_ISO_RE.match(str(valeur or "").strip())
    if not match:
        return ""
    annee, mois, jour = match.groups()
    return f"{jour}/{mois}/{annee}"


def reference_courte(doc_id: object) -> str:

    texte = str(doc_id or "").strip().upper()
    if not texte:
        return ""
    fin = texte.rsplit("-", 1)[-1]
    return fin[-6:] if _REFERENCE_RE.fullmatch(fin) else ""


def libelle_public_document(row: dict[str, str]) -> str:

    morceaux: list[str] = []
    type_lisible = _type_lisible(row.get("document_type"))
    if type_lisible:
        morceaux.append(type_lisible)
    date_lisible = _date_lisible(row.get("suspected_date"))
    if date_lisible:
        morceaux.append(f"du {date_lisible}")

    doc_id = str(row.get("doc_id") or "").strip()
    if not morceaux:
        return f"{LIBELLE_PAR_DEFAUT} ({doc_id})" if doc_id else LIBELLE_PAR_DEFAUT
    libelle = " ".join(morceaux)
    reference = reference_courte(doc_id)
    return f"{libelle} ({reference})" if reference else libelle
