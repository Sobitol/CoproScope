from __future__ import annotations

from urllib.parse import urlsplit

BARRE_INVERSEE = chr(92)


def chemin_local(retour: object, defaut: str) -> str:
    if not isinstance(retour, str) or not retour.startswith("/"):
        return defaut
    if retour.startswith("//") or retour.startswith("/" + BARRE_INVERSEE):
        return defaut
    if BARRE_INVERSEE in retour:
        return defaut
    if any(ord(caractere) <= 0x20 or ord(caractere) == 0x7F for caractere in retour):
        return defaut
    try:
        morceaux = urlsplit(retour)
    except ValueError:
        return defaut
    if morceaux.scheme or morceaux.netloc:
        return defaut
    return retour
