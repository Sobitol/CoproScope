from __future__ import annotations

import os
from collections.abc import Mapping

VARIABLES_DU_PROGRAMME = ("PATH", "SystemRoot", "TEMP", "TMP", "TMPDIR")


def environnement_du_programme(source: Mapping[str, str] | None = None) -> dict[str, str]:
    voulues = {nom.upper() for nom in VARIABLES_DU_PROGRAMME}
    return {nom: valeur for nom, valeur in (os.environ if source is None else source).items() if nom.upper() in voulues}
