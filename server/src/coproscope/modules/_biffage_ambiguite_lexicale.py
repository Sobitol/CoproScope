from __future__ import annotations

import re

from ._biffage_identites import VOCABULAIRE_PROTEGE
from ._biffage_pliage import _fold_preserving
from ._biffage_sel import normalize_identity_key


_MOTIF_MOT_BAS_DE_CASSE = re.compile(
    r"(?<![A-Za-z0-9_])(\w[\w'’\-]*)(?![A-Za-z0-9_])"
)

_SEPARATEURS_INTERNES = re.compile(r"['’\-]+")


def mots_en_bas_de_casse(texte_replie: str) -> frozenset[str]:

    vocabulaire: set[str] = set()
    for match in _MOTIF_MOT_BAS_DE_CASSE.finditer(texte_replie):
        mot = match.group(1)
        if not mot.islower():
            continue
        vocabulaire.add(mot)
        vocabulaire.update(part for part in _SEPARATEURS_INTERNES.split(mot) if part)
    return frozenset(vocabulaire)


def vocabulaire_bas_de_casse_corpus(textes: dict[str, str]) -> frozenset[str]:

    vocabulaire: set[str] = set()
    for texte in textes.values():
        vocabulaire |= mots_en_bas_de_casse(_fold_preserving(texte))
    return frozenset(vocabulaire)


def forme_ambigue_avec_le_lexique(forme: str, bas_de_casse: frozenset[str]) -> bool:

    mots = [token for token in forme.split() if token]
    if not mots:
        return False
    return all(token.lower() in bas_de_casse for token in mots)


def _forme_seule_applicable(forme: str, bas_de_casse: frozenset[str]) -> bool:

    if normalize_identity_key(forme) in VOCABULAIRE_PROTEGE:
        return False
    return not forme_ambigue_avec_le_lexique(forme, bas_de_casse)
