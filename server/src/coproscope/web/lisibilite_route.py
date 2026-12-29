from __future__ import annotations

import logging
import threading
from typing import Any

from fastapi import Request
from fastapi.responses import RedirectResponse

MOTEUR = "tesseract"


def moteur_de_lecture_present() -> bool:
    from ..modules.docai import _moteur_present

    return _moteur_present("tesseract_ocr" if MOTEUR == "tesseract" else MOTEUR)


def register_lisibilite_routes(
    app: Any,
    templates: Any,
    context: Any,
    instance: Any,
    year: int,
    require_token: Any,
    shell_model: Any,
    html_response: Any,
    url_with_token: Any,
) -> None:
    @app.get("/documents/non-lus", response_class=html_response)
    def documents_non_lus(request: Request):
        from .lisibilite_view import build_lisibilite_view
        from .refus_des_regles import exiger_les_regles

        require_token(request)
        exiger_les_regles(instance)
        return templates.TemplateResponse(
            request=request,
            name="documents_non_lus.html",
            context=context(
                request,
                "documents",
                model=shell_model(instance, year),
                lisibilite=build_lisibilite_view(instance),
            ),
        )

    @app.post("/documents/non-lus/repondre")
    async def repondre(request: Request):
        from ..modules.lisibilite import ACCEPTE, REFUSE, enregistrer_decision

        require_token(request)
        form = await request.form()
        doc_id = str(form.get("doc_id") or "").strip()
        reponse = str(form.get("reponse") or "").strip().upper()
        if not doc_id or reponse not in {ACCEPTE, REFUSE}:
            return RedirectResponse(
                url=url_with_token(request, "/documents/non-lus?erreur=reponse_invalide"),
                status_code=303,
            )

        enregistrer_decision(
            instance,
            doc_id,
            reponse,
            nom=str(form.get("nom") or ""),
            pages=int(str(form.get("pages") or "0") or 0),
            caracteres=0,
        )
        suite = ""
        if reponse == ACCEPTE:
            _lancer_ocr_en_fond(instance, doc_id)
            suite = "&lance=1"
        return RedirectResponse(
            url=url_with_token(request, f"/documents/non-lus?doc={doc_id}{suite}"),
            status_code=303,
        )


def executer_ocr(instance: Any, doc_id: str) -> bool:
    from ..core.common import RunContext, read_csv
    from ..modules import docai

    try:
        run = RunContext(instance, "docai-ocr")
    except Exception:
        run = None
    try:
        docai.run_ocr(instance, run, doc_id=doc_id, mode="local_basic", engine=MOTEUR)
    except Exception:
        return False
    try:
        _, rows = read_csv(instance.register("documents"))
    except Exception:
        return False
    for row in rows:
        if row.get("doc_id") == doc_id:
            lue = row.get("status_ocr") == "OCR_DONE"
            if lue:
                _reclasser_apres_lecture(instance)
            return lue
    return False


def _reclasser_apres_lecture(instance: Any) -> None:
    from ..core.common import RunContext
    from ..modules import docuscope

    try:
        run = RunContext(instance, "reclassement apres lecture")
        docuscope.classify(instance, run, copy_files=False)
    except Exception as exc:
        logging.getLogger(__name__).warning("%s : %s", "reclassement_en_echec", type(exc).__name__)


def _lancer_ocr_en_fond(instance: Any, doc_id: str) -> None:
    threading.Thread(
        target=executer_ocr, args=(instance, doc_id), name=f"ocr-{doc_id}", daemon=True
    ).start()
