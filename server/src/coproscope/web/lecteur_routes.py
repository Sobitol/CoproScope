# -*- coding: utf-8 -*-
from __future__ import annotations

from collections.abc import Callable
from typing import Any

from fastapi import HTTPException, Request
from fastapi.responses import JSONResponse, Response

from ..core.common import InstanceConfig
from ..core.libelle_public import libelle_public_document
from ..modules import lecteur_etat, lecteur_rendu

SANS_CACHE = {"Cache-Control": "no-store"}


def register_lecteur_routes(
    app: Any,
    instance: InstanceConfig,
    require_token: Callable[[Request], None],
) -> None:
    def _identifiant_ou_404(doc_id: str) -> None:
        from .document_viewer import _is_safe_doc_id

        if not _is_safe_doc_id(doc_id):
            raise HTTPException(status_code=404, detail="Document introuvable.")

    def _ligne_ou_404(doc_id: str) -> dict[str, str]:
        from .document_viewer import _find_document_row

        _identifiant_ou_404(doc_id)
        ligne = _find_document_row(instance, doc_id)
        if ligne is None:
            raise HTTPException(status_code=404, detail="Document introuvable.")
        return ligne

    @app.get("/documents/{doc_id}/lecture")
    def lecture_de_piece(request: Request, doc_id: str):
        require_token(request)
        ligne = _ligne_ou_404(doc_id)
        try:
            lecture = lecteur_etat.decrire(instance, doc_id)
        except lecteur_etat.PieceInconnue as exc:
            raise HTTPException(status_code=404, detail="Document introuvable.") from exc
        return JSONResponse(
            {
                "doc_id": lecture.doc_id,
                "libelle": libelle_public_document(ligne),
                "etat": lecture.etat,
                "raison": lecture.raison,
                "motif": lecture.motif,
                "empreinte": lecture.empreinte,
                "pages_connues": lecture.pages_connues,
                "pages": [
                    {"n": page.numero, "largeur": round(page.largeur, 2), "hauteur": round(page.hauteur, 2)}
                    for page in lecture.pages
                ],
                "echelles": list(lecteur_etat.ECHELLES),
            },
            headers=SANS_CACHE,
        )

    @app.get("/documents/{doc_id}/page")
    def page_de_piece(
        request: Request,
        doc_id: str,
        n: int = 1,
        echelle: float = lecteur_etat.ECHELLE_PAR_DEFAUT,
    ):
        require_token(request)
        _identifiant_ou_404(doc_id)
        try:
            image = lecteur_rendu.image_de_page(instance, doc_id, n, echelle)
        except lecteur_rendu.EchelleRefusee as exc:
            raise HTTPException(status_code=422, detail="Échelle refusée.") from exc
        except lecteur_etat.PieceInconnue as exc:
            raise HTTPException(status_code=404, detail="Document introuvable.") from exc
        except lecteur_rendu.PageIndisponible as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        return Response(
            content=image.octets,
            media_type="image/png",
            headers={**SANS_CACHE, "X-CoproScope-Echelle": f"{image.echelle:.3f}"},
        )


__all__ = ["register_lecteur_routes"]
