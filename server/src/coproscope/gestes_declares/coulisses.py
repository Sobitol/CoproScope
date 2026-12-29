from __future__ import annotations

from ..core.gestes_commandes import coulisses_du_parseur


def _depuis_le_parseur_reel():
    from ..cli import build_parser

    return coulisses_du_parseur(build_parser())


GESTES_DECLARES = _depuis_le_parseur_reel()
