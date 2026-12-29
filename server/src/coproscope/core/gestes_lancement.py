# -*- coding: utf-8 -*-
from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any

from . import mode_ia
from .gestes_types import Contexte, Geste


class RefusDuModeIA(Exception):

    def __init__(self, refus: mode_ia.Refus) -> None:
        super().__init__(refus.phrase)
        self.refus = refus


@dataclass(frozen=True)
class Proposition:

    geste_id: str
    parametres: dict[str, Any] = field(default_factory=dict)


def lancer(geste: Geste, contexte: Contexte, parametres: Mapping[str, Any], forme: str = mode_ia.FORME_EXECUTER,
           env: Mapping[str, str] | None = None) -> Any:
    if forme not in (mode_ia.FORME_EXECUTER, mode_ia.FORME_PROPOSER):
        raise ValueError(f"forme inconnue : « {forme} »")
    if not callable(geste.executer_le_geste):
        raise ValueError(f"{geste.id} n'a pas de fonction d'exécution (une coulisse n'en a pas)")
    if mode_ia.en_mode_ia(os.environ if env is None else env):
        refus = mode_ia.refus_pour_le_geste(geste, forme)
        if refus is not None:
            raise RefusDuModeIA(refus)
    if forme == mode_ia.FORME_PROPOSER:
        return Proposition(geste.id, dict(parametres))
    return geste.executer_le_geste(contexte, dict(parametres))
