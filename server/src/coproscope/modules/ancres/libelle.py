# -*- coding: utf-8 -*-
from __future__ import annotations

REPLI_SUFFIXE_DU_DOC = "suffixe_du_doc"
REPLI_DOC_ENTIER = "doc_entier"
REPLI_CONVOCATION = "convocation"
REPLIS_DE_LIBELLE = (REPLI_SUFFIXE_DU_DOC, REPLI_DOC_ENTIER, REPLI_CONVOCATION)


def ag_id_libelle(date: str, doc_id: str = "", *, repli: str = REPLI_DOC_ENTIER, convocation_id: str = "") -> str:
    if date:
        return f"AG-{date}"
    if repli == REPLI_SUFFIXE_DU_DOC:
        return f"AG-{(doc_id or '')[-6:]}"
    if repli == REPLI_DOC_ENTIER:
        return f"AG-{doc_id}"
    if repli == REPLI_CONVOCATION:
        return convocation_id
    raise ValueError("repli de libellé inconnu : il se déclare dans REPLIS_DE_LIBELLE")
