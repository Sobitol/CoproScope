from __future__ import annotations

import os
from collections.abc import Mapping

from ._environnement_du_programme import environnement_du_programme

VARIABLE_DES_LANGUES = "TESSDATA_PREFIX"


def environnement_de_tesseract(source: Mapping[str, str] | None = None) -> dict[str, str]:
    poste = os.environ if source is None else source
    environnement = environnement_du_programme(poste)
    environnement.update({nom: valeur for nom, valeur in poste.items() if nom.upper() == VARIABLE_DES_LANGUES})
    return environnement
