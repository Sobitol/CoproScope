from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from typing import Optional


ASSIETTE_VOIX_EXPRIMEES = "VOIX_EXPRIMEES"

ASSIETTE_TOUTES_LES_VOIX = "TOUTES_LES_VOIX"

ASSIETTE_DOUBLE = "DOUBLE_MAJORITE"

ASSIETTE_UNANIMITE = "UNANIMITE"

ASSIETTES = (
    ASSIETTE_VOIX_EXPRIMEES,
    ASSIETTE_TOUTES_LES_VOIX,
    ASSIETTE_DOUBLE,
    ASSIETTE_UNANIMITE,
)

MAJORITE_24 = "24"
MAJORITE_25 = "25"
MAJORITE_25_1 = "25-1"
MAJORITE_26 = "26"

MAJORITE_UNANIMITE = "unanimite"


@dataclass(frozen=True)
class Regime:

    majorite: str
    assiette: str
    enonce: str
    sources: tuple

    def __str__(self) -> str:
        return f"article {self.majorite}: {self.enonce}"


REGIMES = {
    MAJORITE_24: Regime(
        majorite=MAJORITE_24,
        assiette=ASSIETTE_VOIX_EXPRIMEES,
        enonce=(
            "majorite des voix exprimees des coproprietaires presents, "
            "representes ou ayant vote par correspondance"
        ),
        sources=(("loi 65-557, art. 24 I", "LEGIARTI000051749514"),),
    ),
    MAJORITE_25: Regime(
        majorite=MAJORITE_25,
        assiette=ASSIETTE_TOUTES_LES_VOIX,
        enonce="majorite des voix de tous les coproprietaires",
        sources=(("loi 65-557, art. 25", "LEGIARTI000051749507"),),
    ),
    MAJORITE_25_1: Regime(
        majorite=MAJORITE_25_1,
        assiette=ASSIETTE_VOIX_EXPRIMEES,
        enonce=(
            "second vote immediat a la majorite de l'article 24, ouvert "
            "seulement si le projet a recueilli au moins le tiers des voix de "
            "tous les coproprietaires"
        ),
        sources=(
            ("loi 65-557, art. 25-1", "LEGIARTI000049398359"),
            ("loi 65-557, art. 24 I", "LEGIARTI000051749514"),
        ),
    ),
    MAJORITE_26: Regime(
        majorite=MAJORITE_26,
        assiette=ASSIETTE_DOUBLE,
        enonce=(
            "majorite des membres du syndicat representant au moins les deux "
            "tiers des voix"
        ),
        sources=(("loi 65-557, art. 26", "LEGIARTI000050623612"),),
    ),
    MAJORITE_UNANIMITE: Regime(
        majorite=MAJORITE_UNANIMITE,
        assiette=ASSIETTE_UNANIMITE,
        enonce="unanimite des voix de tous les coproprietaires",
        sources=(("loi 65-557, art. 26 dernier alinea", "LEGIARTI000050623612"),),
    ),
}

SOURCE_VOIX = ("loi 65-557, art. 22 I", "LEGIARTI000039313531")

SOURCE_CLE_SPECIALE = ("loi 65-557, art. 10 dernier alinea", "LEGIARTI000043977284")

SOURCE_FEUILLE_PRESENCE = ("decret 67-223, art. 14", "LEGIARTI000042078670")
SOURCE_FEUILLE_ANNEXEE = ("decret 67-223, art. 17", "LEGIARTI000042078689")

SOURCE_CORRESPONDANCE_AMENDEE = (
    "loi 65-557, art. 17-1 A al. 2",
    "LEGIARTI000039313644",
)

SOURCE_CORRESPONDANCE_PRESENT = ("decret 67-223, art. 14-1", "LEGIARTI000042076720")


def sources_du_scrutin(
    regime: "Regime",
    cle_speciale: bool = False,
    presence_lue: bool = False,
    correspondance_lue: bool = False,
) -> tuple:

    citees: list[tuple] = list(regime.sources)
    ajouts = [SOURCE_VOIX]
    if cle_speciale:
        ajouts.append(SOURCE_CLE_SPECIALE)
    if presence_lue:
        ajouts.append(SOURCE_FEUILLE_PRESENCE)
    if correspondance_lue:
        ajouts.append(SOURCE_CORRESPONDANCE_PRESENT)
    for source in ajouts:
        if source not in citees:
            citees.append(source)
    return tuple(citees)


_BRUIT_MAJORITE_RE = re.compile(r"(?i)^\s*(?:articles?|art\.?)\s*(?:n[°o]\s*)?")


def normaliser_majorite(majorite: Optional[str]) -> str:

    if majorite is None:
        return ""
    texte = _BRUIT_MAJORITE_RE.sub("", str(majorite).strip())
    return re.sub(r"\s+", "", texte)


def regime_de_majorite(majorite: Optional[str]) -> Optional[Regime]:

    cle = normaliser_majorite(majorite)
    regime = REGIMES.get(cle)
    if regime is not None:
        return regime
    return REGIMES.get(_replie(cle))


def _replie(cle: str) -> str:

    sans_accent = unicodedata.normalize("NFKD", cle)
    return "".join(c for c in sans_accent if not unicodedata.combining(c)).lower()


def majorite_enoncee(majorite: Optional[str]) -> bool:

    return bool(normaliser_majorite(majorite))
