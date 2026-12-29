from __future__ import annotations

import hashlib
import json
import re

PREFIXE = "sha256:"
FORME_D_UNE_EMPREINTE = re.compile(r"sha256:[0-9a-f]{64}")


def forme_canonique(fiche: object) -> bytes:
    return json.dumps(fiche, ensure_ascii=True, separators=(",", ":"), sort_keys=True, allow_nan=False).encode("ascii")


def empreinte_de_la_fiche(fiche: object) -> str:
    return PREFIXE + hashlib.sha256(forme_canonique(fiche)).hexdigest()


def est_une_empreinte(valeur: object) -> bool:
    return isinstance(valeur, str) and FORME_D_UNE_EMPREINTE.fullmatch(valeur) is not None
