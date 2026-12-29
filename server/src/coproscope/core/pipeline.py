from __future__ import annotations

from typing import Any, Callable

from ..extractors.feuille_tantiemes import etape as feuilles_tantiemes
from ..modules import (
    _ancres_lecture,
    _assemblee_citee,
    agscope,
    biffageops,
    convocation,
    coprolink,
    docuscope,
    modificatifs,
    pont_actes,
    privacyops,
    resolutions,
)
from .due_diligence import summarize_due_diligence

SEQUENCE_GOUVERNANCE: tuple[tuple[str, Callable[..., Any]], ...] = (
    ("resolutions", resolutions.build_register),
    ("convocations", convocation.build_register),
    ("ag", agscope.analyze),
    ("actes", pont_actes.build_actes),
    ("modificatifs", modificatifs.lier_les_modificatifs),
    ("ancres", _ancres_lecture.passage),
    ("citations", _assemblee_citee.passage),
    (feuilles_tantiemes.NOM, feuilles_tantiemes.produire_les_feuilles),
)


ETAPE_TRANSCRITS = "transcrits"


def etapes_du_verdict(rapport: dict[str, Any]) -> list[dict[str, Any]]:

    return list(rapport.get("etapes") or []) + list(rapport.get("gouvernance") or [])


def run_gouvernance_sequence(
    instance,
    run,
    *,
    step: Callable[[str, Callable[[], Any]], Any] | None = None,
) -> list[dict[str, Any]]:
    rapport: list[dict[str, Any]] = []
    for nom, fonction in SEQUENCE_GOUVERNANCE:
        if step is not None:
            resultat = step(nom, lambda fonction=fonction: fonction(instance, run))
        else:
            resultat = fonction(instance, run)
        rapport.append({"etape": nom, "resultat": resultat if isinstance(resultat, dict) else {}})
    return rapport


def run_pipeline(
    instance,
    run,
    copy_classified: bool = True,
    docai_mode: str = "off",
) -> dict[str, Any]:
    coprolink.bootstrap_instance_state(instance, run)
    docuscope.inventory(instance, run)
    docuscope.extract_text(instance, run, docai_mode=docai_mode)
    docuscope.classify(instance, run, copy_files=copy_classified)
    privacyops.screen_existing(instance, run, include_generated=False)
    biffageops.build_redaction_queue(instance, run)
    transcrits = biffageops.bilan_public(biffageops.build_markdown_corpus_if_enabled(instance, run))
    gouvernance = run_gouvernance_sequence(instance, run)
    docuscope.missing_docs(instance, run)
    docuscope.compute_kpis(instance, run)
    summarize_due_diligence(instance, run)
    return {
        "status": "ok",
        "etapes": [{"etape": ETAPE_TRANSCRITS, "resultat": transcrits}],
        "gouvernance": gouvernance,
    }
