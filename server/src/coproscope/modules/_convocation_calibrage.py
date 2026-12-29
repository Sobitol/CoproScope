from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

CANDIDATE_RE = re.compile(
    r"^[\s•\-–]*(?P<prefixe>[^\d\n]{0,24}?)(?P<numero>\d{1,3})(?P<suffixe>[^\w\n]{0,4})(?P<reste>.*)$"
)

ECART_TOLERE = 2

PORTEE_MINIMALE = 4


@dataclass(frozen=True)
class Signature:

    prefixe: str
    suffixe: str
    numeros: tuple[int, ...]
    portee: int
    ancrage_majorite: int = 0

    @property
    def motif(self) -> re.Pattern[str]:
        debut = _motif_tolerant_aux_accents(self.prefixe) + r"\s*" if self.prefixe else ""
        fin = re.escape(self.suffixe) if self.suffixe else ""
        return re.compile(rf"(?mi)^[\s•]*{debut}(\d{{1,3}})\s*{fin}\s*(.{{0,180}})")

    def __str__(self) -> str:
        forme = f"{self.prefixe}N{self.suffixe}" if self.prefixe else f"N{self.suffixe}"
        return f"{forme!r} portee={self.portee} ancrage={self.ancrage_majorite}"


VARIANTES_ACCENTUEES = {
    "a": "aàâä", "c": "cç", "e": "eéèêë", "i": "iîï",
    "o": "oôö", "u": "uùûü", "y": "yÿ",
}


def _motif_tolerant_aux_accents(litteral: str) -> str:
    morceaux = []
    for caractere in litteral:
        variantes = VARIANTES_ACCENTUEES.get(caractere)
        morceaux.append(f"[{variantes}]" if variantes else re.escape(caractere))
    return "".join(morceaux)


def _sans_accent(valeur: str) -> str:
    decompose = unicodedata.normalize("NFKD", valeur)
    return "".join(c for c in decompose if not unicodedata.combining(c))


def _prefixe_normalise(brut: str) -> str:
    nettoye = _sans_accent(brut).strip().lower()
    nettoye = re.sub(r"\s+", " ", nettoye)
    if not nettoye:
        return ""
    if len(nettoye) > 20 or not re.fullmatch(r"[a-z°\s.]{2,20}", nettoye):
        return ""
    return nettoye


def _suffixe_normalise(brut: str) -> str:
    return re.sub(r"\s+", "", brut or "")


def portee_de(numeros: set[int]) -> int:
    if not numeros:
        return 0
    ordonnes = sorted(numeros)
    if ordonnes[0] > 2:
        return 0
    portee = 1
    precedent = ordonnes[0]
    for numero in ordonnes[1:]:
        if numero - precedent > ECART_TOLERE:
            break
        portee += 1
        precedent = numero
    return portee


MAJORITE_PROCHE_RE = re.compile(
    r"(?:articles?\s*(?:n[°o]\s*)?2[3456]|sans\s+vote|majorit[ée])", re.IGNORECASE
)


def signatures_candidates(pages: list[str]) -> dict[tuple[str, str], tuple[set[int], int]]:
    releve: dict[tuple[str, str], set[int]] = {}
    ancrage: dict[tuple[str, str], int] = {}
    for texte in pages:
        lignes = texte.splitlines()
        for rang, ligne in enumerate(lignes):
            trouve = CANDIDATE_RE.match(ligne)
            if not trouve:
                continue
            prefixe = _prefixe_normalise(trouve.group("prefixe"))
            if prefixe == "" and trouve.group("prefixe").strip():
                continue
            suffixe = _suffixe_normalise(trouve.group("suffixe"))
            if not _suivi_d_un_libelle(trouve.group("reste"), lignes, rang):
                continue
            cle = (prefixe, suffixe)
            releve.setdefault(cle, set()).add(int(trouve.group("numero")))
            voisinage = " ".join([trouve.group("reste"), *lignes[rang + 1: rang + 4]])
            if MAJORITE_PROCHE_RE.search(voisinage):
                ancrage[cle] = ancrage.get(cle, 0) + 1
    return {cle: (numeros, ancrage.get(cle, 0)) for cle, numeros in releve.items()}


def _suivi_d_un_libelle(reste: str, lignes: list[str], rang: int) -> bool:
    if _est_un_libelle(reste):
        return True
    for suivante in lignes[rang + 1: rang + 3]:
        if suivante.strip():
            return _est_un_libelle(suivante)
    return False


def _est_un_libelle(valeur: str) -> bool:
    nettoye = valeur.strip()
    return len(nettoye) >= 3 and sum(c.isalpha() for c in nettoye) >= 3


def calibrer(pages: list[str]) -> Signature | None:
    meilleures: list[Signature] = []
    for (prefixe, suffixe), (numeros, ancrage) in signatures_candidates(pages).items():
        portee = portee_de(numeros)
        if portee < PORTEE_MINIMALE:
            continue
        meilleures.append(Signature(prefixe, suffixe, tuple(sorted(numeros)), portee, ancrage))
    if not meilleures:
        return None
    meilleures.sort(
        key=lambda s: (
            s.portee + min(s.ancrage_majorite, s.portee),
            len(s.prefixe) + len(s.suffixe),
            s.portee,
        ),
        reverse=True,
    )
    return meilleures[0]
