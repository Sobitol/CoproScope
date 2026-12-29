from __future__ import annotations

import re

from ._resolutions_cloture import ancres, hors_des_clotures
from ._resolutions_motifs import (
    MAJORITE_RE,
    MINIMUM_SERIE,
    NUMERO_RE_A,
    NUMERO_RE_B_FLUX,
    NUMERO_RE_B_LIGNE,
    NUMERO_RE_PREFIXE,
    TITRE_ODJ_RE,
    PAS_DE_VOTE_RE,
    POUR_RE,
    SIGNATURE_RE,
)


def _signature(suffixe: str) -> str:
    return re.sub(r"\s+", "", suffixe)


def _plus_longue_suite(valeurs: list[int]) -> int:
    meilleure = courante = 1 if valeurs else 0
    for avant, apres in zip(valeurs, valeurs[1:]):
        courante = courante + 1 if apres == avant + 1 else 1
        meilleure = max(meilleure, courante)
    return meilleure


def _blocs(text: str, positions: list[int]) -> list[str]:
    bornes = positions + [len(text)]
    return [text[bornes[i]:bornes[i + 1]] for i in range(len(positions))]


def _bloc_qualifie(bloc: str) -> bool:
    if not MAJORITE_RE.search(bloc):
        return False
    return bool(
        ancres(bloc)[0]
        or POUR_RE.search(bloc)
        or PAS_DE_VOTE_RE.search(bloc)
    )


def calibrate(text: str) -> dict[str, object] | None:
    ancrages, _ = ancres(text)
    if len(ancrages) < MINIMUM_SERIE:
        return None

    par_signature: dict[str, list[tuple[int, int]]] = {}
    for match in SIGNATURE_RE.finditer(text):
        par_signature.setdefault(_signature(match.group(2)), []).append(
            (int(match.group(1)), match.start())
        )

    meilleur: dict[str, object] | None = None
    for signature, marques in par_signature.items():
        if len(marques) < 3:
            continue
        valeurs = [n for n, _ in marques]
        if min(valeurs) > 3:
            continue
        blocs = _blocs(text, [pos for _, pos in marques])
        qualifies = sum(1 for bloc in blocs if _bloc_qualifie(bloc))
        if qualifies < 3 or qualifies / len(marques) < 0.5:
            continue
        candidat = {
            "signature": signature,
            "occurrences": len(marques),
            "qualifies": qualifies,
            "suite": _plus_longue_suite(valeurs),
            "premier": min(valeurs),
            "dernier": max(valeurs),
            "ancres": len(ancrages),
        }
        if meilleur is None or (candidat["suite"], candidat["qualifies"]) > (
            meilleur["suite"],
            meilleur["qualifies"],
        ):
            meilleur = candidat
    return meilleur


def _marqueurs_calibres(text: str, signature: str) -> list[tuple[int, int]]:
    motif = re.escape(signature).replace(r"\°", "°")
    regex = re.compile(
        rf"(?<![\d,.])(\d{{1,3}})\s*{motif[1:] if motif.startswith('°') else motif}\s*(?=[A-Za-zÀ-ÿ«\"])"
    )
    return [(int(m.group(1)), m.start()) for m in regex.finditer(text)]


def detect_family(text: str) -> str:
    if NUMERO_RE_A.search(text):
        return "A"
    if NUMERO_RE_B_LIGNE.search(text) or NUMERO_RE_B_FLUX.search(text):
        return "B"
    return "inconnue"


def _marqueurs_par_cloture(text: str) -> list[tuple[int, int]]:
    ancrages, _ = ancres(text)
    bornes = [(m.start(), m.end()) for m in ancrages]
    if len(bornes) < MINIMUM_SERIE:
        return []
    debuts: list[tuple[int, int]] = []
    numeros: list[int | None] = []
    for rang, depart in enumerate([0] + [fin for _, fin in bornes[:-1]], start=1):
        borne = bornes[rang - 1][0]
        titre = TITRE_ODJ_RE.search(text, depart, borne)
        debuts.append((rang, titre.start() if titre else depart))
        numeros.append(int(titre.group(1)) if titre else None)
    lus = [n for n in numeros if n is not None]
    if len(lus) >= 0.7 * len(debuts) and lus == sorted(lus) and len(set(lus)) == len(lus):
        return [
            (numero if numero is not None else rang, debut)
            for (rang, debut), numero in zip(debuts, numeros)
        ]
    return debuts


def _marqueurs(text: str) -> list[tuple[int, int]]:
    nb_ancres = len(ancres(text)[0])

    def _couvre(marques: list[tuple[int, int]]) -> bool:
        return nb_ancres == 0 or len(marques) >= 0.7 * nb_ancres

    for regex in (NUMERO_RE_A, NUMERO_RE_PREFIXE):
        marques = [(int(m.group(1)), m.start()) for m in regex.finditer(text)]
        marques = hors_des_clotures(marques, text)
        if marques and _couvre(marques):
            return marques

    for regex in (NUMERO_RE_B_LIGNE, NUMERO_RE_B_FLUX):
        trouve = hors_des_clotures(
            [(int(m.group(1)), m.start()) for m in regex.finditer(text)], text
        )
        if len(trouve) >= MINIMUM_SERIE and min(n for n, _ in trouve) <= 3:
            blocs = _blocs(text, [pos for _, pos in trouve])
            qualifie = sum(1 for b in blocs if _bloc_qualifie(b)) / len(trouve) >= 0.5
            if qualifie and _couvre(trouve):
                return trouve
    return _marqueurs_par_cloture(text)
