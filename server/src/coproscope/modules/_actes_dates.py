from __future__ import annotations

import re

_ISO_RE = re.compile(r"^(\d{4})-(\d{2})-(\d{2})$")
_JJMMAAAA_RE = re.compile(r"^(\d{1,2})[/.](\d{1,2})[/.](\d{4})$")


class DateNonOrdonnable(ValueError):
    pass


def date_iso(valeur: str) -> str:
    texte = str(valeur or "").strip()
    if not texte:
        return ""
    if _ISO_RE.match(texte):
        annee, mois, jour = texte.split("-")
    else:
        franc = _JJMMAAAA_RE.match(texte)
        if not franc:
            raise DateNonOrdonnable(
                f"Date illisible: {valeur!r}. Attendu 'AAAA-MM-JJ' ou "
                "'jj/mm/aaaa'. Toutes les regles de droit du modele comparent "
                "ces chaines entre elles: une forme non ordonnable rend une "
                "echeance ou un plafond faux, en silence."
            )
        jour, mois, annee = franc.groups()
    if not (1 <= int(mois) <= 12 and 1 <= int(jour) <= 31):
        raise DateNonOrdonnable(
            f"Date impossible: {valeur!r} (mois {mois}, jour {jour})."
        )
    return f"{annee}-{int(mois):02d}-{int(jour):02d}"
