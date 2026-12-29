# -*- coding: utf-8 -*-
from __future__ import annotations

from contextlib import contextmanager
from typing import Any, Callable, Iterator

from . import magasin as m
from . import vocabulaire as v

Equivalents = Callable[[str], tuple[str, ...]]


@contextmanager
def equivalents_des_actes(instance: Any) -> Iterator[Equivalents]:
    with m.ouvrir(instance, ecrire=False) as cx:
        yield lambda acte_id: m.equivalents(cx, v.ANCIEN_ACTE_ID, acte_id).ids
