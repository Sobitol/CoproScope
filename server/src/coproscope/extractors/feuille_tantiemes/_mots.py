from __future__ import annotations

from ...core.reconnaissance_des_mots import Candidat, Champ, Nature, mots, plier, reconnaitre


def mots_de(texte: str) -> tuple[str, ...]:
    return mots(texte or "")


def memes_mots(a: str, b: str) -> bool:
    ma = mots_de(a)
    return bool(ma) and ma == mots_de(b)


def porte_un_mot(texte: str, admis: tuple[str, ...]) -> bool:
    presents = set(mots_de(texte))
    return any(plier(m) in presents for m in admis)


def ne_porte_que(texte: str, admis: tuple[str, ...]) -> bool:
    lus = mots_de(texte)
    permis = {plier(m) for m in admis}
    return bool(lus) and all(m in permis for m in lus)


def _candidat(cle: str, libelle: str) -> Candidat:
    return Candidat(cle, (Champ("libelle", Nature.TEXTE, libelle),))


def contient_la_suite(texte: str, suite: tuple[str, ...]) -> bool:
    lus, n = mots_de(texte), len(suite)
    return n > 0 and any(lus[i:i + n] == suite for i in range(len(lus) - n + 1))


def ressemble(a: str, b: str) -> bool:
    if not mots_de(a) or not mots_de(b):
        return False
    return bool(reconnaitre(a, [_candidat("b", b)]).correspondances) or bool(reconnaitre(b, [_candidat("a", a)]).correspondances)
