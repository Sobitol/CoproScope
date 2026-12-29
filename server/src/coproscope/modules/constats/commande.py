from __future__ import annotations

from collections import Counter
from typing import Any

from .forme import ETATS
from .lecture import lire
from .registre import QUESTIONS


def compter(instance: Any, annee: int | str | None = None) -> tuple[int, dict[str, Any]]:
    lue = lire(instance, exercice=annee)
    questions = dict(lue.questions)
    par_controle = Counter(c.controle for c in lue.constats)
    par_etat = Counter(c.etat for c in lue.constats)
    par_question = Counter(questions[c.controle] for c in lue.constats)
    rapport = {
        "exercice": None if annee is None else str(annee),
        "controles_interroges": len(lue.controles),
        "constats": len(lue.constats),
        "par_controle": dict(sorted(par_controle.items())),
        "par_etat": {etat: par_etat[etat] for etat in ETATS},
        "par_question": {q: par_question[q] for q in QUESTIONS},
        "tus": len(lue.tus),
        "hors_filtre": len(lue.hors_filtre),
        "pannes": {p.controle: p.genre for p in lue.pannes},
        "phrases_heritees": lue.phrases_heritees,
    }
    return (1 if lue.pannes else 0), rapport
