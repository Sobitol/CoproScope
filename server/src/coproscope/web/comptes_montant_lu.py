# -*- coding: utf-8 -*-

from __future__ import annotations

import csv
from decimal import Decimal, InvalidOperation
from typing import Any

MOTIF = "montant lu par CoproScope sur la facture"


def _centimes(texte: str) -> int | None:
    try:
        valeur = Decimal((texte or "").strip().replace(",", "."))
    except InvalidOperation:
        return None
    return int(valeur * 100) if valeur > 0 else None


def montant_lu_sur_la_facture(instance: Any, doc_id: str) -> int | None:
    try:
        dossier = instance.artifact("accounting_dir")
        fichiers = sorted(dossier.glob("*/invoice_evidence_*.csv"))
    except (OSError, KeyError):
        return None
    lus: set[int] = set()
    for fichier in fichiers:
        try:
            with fichier.open(encoding="utf-8", newline="") as flux:
                for ligne in csv.DictReader(flux):
                    if (ligne.get("doc_id") or "").strip() == doc_id:
                        valeur = _centimes(ligne.get("ttc", ""))
                        if valeur is not None:
                            lus.add(valeur)
        except (OSError, UnicodeDecodeError, csv.Error):
            continue
    return lus.pop() if len(lus) == 1 else None
