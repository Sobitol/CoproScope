from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation

TOLERANCE = Decimal("0.02")

ADMISE = "ADMISE"
ADMISE_SANS_DECOMPOSITION = "ADMISE_SANS_DECOMPOSITION"
REFUS_SANS_IDENTIFICATION = "REFUS_SANS_IDENTIFICATION"
REFUS_MONTANTS_ILLISIBLES = "REFUS_MONTANTS_ILLISIBLES"
REFUS_CHIFFRAGE_NON_FERME = "REFUS_CHIFFRAGE_NON_FERME"

_MOTIFS_LISIBLES = {
    ADMISE: "La piece porte un numero, une date, et son chiffrage se ferme.",
    ADMISE_SANS_DECOMPOSITION: (
        "La piece porte un numero, une date et un montant du, mais n'imprime pas "
        "sa decomposition de taxe: le chiffrage n'a pas pu être controle."
    ),
    REFUS_SANS_IDENTIFICATION: (
        "La piece ne porte pas de quoi l'identifier comme facture: il lui manque "
        "un numero, une date, ou les deux."
    ),
    REFUS_MONTANTS_ILLISIBLES: (
        "Les montants de la pièce n'ont pas pu être lus. La couche de texte est "
        "probablement absente ou dégradée : une reconnaissance optique du texte est "
        "nécessaire avant de conclure."
    ),
    REFUS_CHIFFRAGE_NON_FERME: (
        "Hors taxes plus taxe ne retombe pas sur le total toutes taxes. La piece "
        "n'est pas une facture, ou sa lecture est incomplete."
    ),
}

_NUMERO = re.compile(
    r"(?:factur\w*|fact\.?|invoice|avoir|note\s+d[e']\s*honoraires?|pi[eè]ce)"
    r"[^\n\r:]{0,24}?[:. ]\s*(?:n[°oº]\s*)?([A-Z]{0,5}[-/ ]?\d+[A-Z0-9-]*)",
    re.IGNORECASE,
)
_NUMERO_NU = re.compile(r"\bn[°oº]\s*[:.]?\s*([A-Z]{0,5}[-/ ]?\d+[A-Z0-9-]*)", re.IGNORECASE)

_DATE = re.compile(r"\b(\d{1,2})[/.\- ](\d{1,2}|[a-zéû]{3,9})[/.\- ](\d{2,4})\b", re.IGNORECASE)

_MONTANT = r"(-?\d{1,3}(?:[\u00a0\u202f .]\d{3})*(?:[.,]\d{2})|-?\d+[.,]\d{2})"

_FENETRE = 80

_LIBELLE_TTC = re.compile(
    r"\bt\.?t\.?c\.?(?![a-z])|\btoutes\s+taxes|\b(?:total|net|montant)\s+(?:a\s+)?payer",
    re.IGNORECASE,
)
_LIBELLE_HT = re.compile(r"\bh\.?\s?t\.?(?![a-z])|\bhors\s+taxes?", re.IGNORECASE)
_LIBELLE_TVA = re.compile(r"\bt\.?v\.?a\.?(?![a-z])|\btaxe\s+sur\s+la\s+valeur", re.IGNORECASE)

_SUIVI_DE_POURCENT = re.compile(r"\s*%")
_NOMBRE = re.compile(_MONTANT)


_TVA_ABSENTE = re.compile(
    r"tva\s+non\s+applicable|exon[ée]r\w*\s+de\s+tva|autoliquidation|article\s+293\s*b",
    re.IGNORECASE,
)


def _nombre(texte: str) -> Decimal | None:
    nettoye = texte.replace(" ", "").replace(" ", "").replace(" ", "")
    if "," in nettoye:
        nettoye = nettoye.replace(".", "").replace(",", ".")
    try:
        return Decimal(nettoye)
    except (InvalidOperation, ValueError):
        return None


def _montants(libelle: re.Pattern[str], texte: str) -> list[Decimal]:

    valeurs: list[Decimal] = []
    for trouve in libelle.finditer(texte):
        fenetre = texte[trouve.end() : trouve.end() + _FENETRE]
        for nombre in _NOMBRE.finditer(fenetre):
            if _SUIVI_DE_POURCENT.match(fenetre[nombre.end() :]):
                continue
            valeur = _nombre(nombre.group(1))
            if valeur is not None and valeur not in valeurs:
                valeurs.append(valeur)
    return valeurs


@dataclass(frozen=True)
class AdmissionFacture:

    admise: bool = False
    motif: str = REFUS_SANS_IDENTIFICATION
    numero: str = ""
    date: str = ""
    ht: Decimal | None = None
    tva: Decimal | None = None
    ttc: Decimal | None = None
    ecart: Decimal | None = None

    @property
    def explication(self) -> str:
        base = _MOTIFS_LISIBLES.get(self.motif, self.motif)
        if self.motif == REFUS_CHIFFRAGE_NON_FERME and self.ecart is not None:
            return f"{base} Ecart mesure: {self.ecart} EUR."
        return base


def _identification(texte: str) -> tuple[str, str]:
    numero = ""
    trouve = _NUMERO.search(texte) or _NUMERO_NU.search(texte)
    if trouve:
        numero = trouve.group(1).strip()
    date = ""
    trouve_date = _DATE.search(texte)
    if trouve_date:
        date = trouve_date.group(0).strip()
    return numero, date


def _chiffrage_ferme(
    ht_values: list[Decimal], tva_values: list[Decimal], ttc_values: list[Decimal]
) -> tuple[Decimal, Decimal, Decimal] | None:

    for ttc in ttc_values:
        for ht in ht_values:
            for tva in tva_values:
                if abs((ht + tva) - ttc) <= TOLERANCE:
                    return ht, tva, ttc
    return None


def admettre_facture(texte: str) -> AdmissionFacture:

    numero, date = _identification(texte)
    if not numero or not date:
        return AdmissionFacture(motif=REFUS_SANS_IDENTIFICATION, numero=numero, date=date)

    ttc_values = _montants(_LIBELLE_TTC, texte)
    ht_values = _montants(_LIBELLE_HT, texte)
    tva_values = _montants(_LIBELLE_TVA, texte)

    if not ttc_values and not ht_values:
        return AdmissionFacture(motif=REFUS_MONTANTS_ILLISIBLES, numero=numero, date=date)

    if _TVA_ABSENTE.search(texte):
        tva_values = [Decimal("0.00"), *tva_values]
    if ttc_values and ht_values and not tva_values:
        tva_values = [Decimal("0.00")]

    if ttc_values and not ht_values and not tva_values:
        return AdmissionFacture(
            admise=True,
            motif=ADMISE_SANS_DECOMPOSITION,
            numero=numero,
            date=date,
            ttc=ttc_values[0],
        )

    ferme = _chiffrage_ferme(ht_values, tva_values, ttc_values)
    if ferme is None:
        ecart = None
        if ttc_values and ht_values:
            ecart = (ht_values[0] + (tva_values[0] if tva_values else Decimal("0.00"))) - ttc_values[0]
        return AdmissionFacture(
            motif=REFUS_CHIFFRAGE_NON_FERME,
            numero=numero,
            date=date,
            ht=ht_values[0] if ht_values else None,
            tva=tva_values[0] if tva_values else None,
            ttc=ttc_values[0] if ttc_values else None,
            ecart=ecart,
        )

    ht, tva, ttc = ferme
    return AdmissionFacture(
        admise=True,
        motif=ADMISE,
        numero=numero,
        date=date,
        ht=ht,
        tva=tva,
        ttc=ttc,
        ecart=(ht + tva) - ttc,
    )


@dataclass(frozen=True)
class BilanAdmission:

    lues: int = 0
    admises: int = 0
    refusees: int = 0
    total_admis: Decimal = Decimal("0.00")
    par_motif: tuple[tuple[str, int], ...] = ()

    @property
    def tient(self) -> bool:
        return self.admises + self.refusees == self.lues


def bilan(pieces: dict[str, str]) -> tuple[dict[str, AdmissionFacture], BilanAdmission]:

    verdicts: dict[str, AdmissionFacture] = {}
    motifs: dict[str, int] = {}
    admises = 0
    total = Decimal("0.00")
    for identifiant in sorted(pieces):
        verdict = admettre_facture(pieces[identifiant])
        verdicts[identifiant] = verdict
        motifs[verdict.motif] = motifs.get(verdict.motif, 0) + 1
        if verdict.admise:
            admises += 1
            if verdict.ttc is not None:
                total += verdict.ttc
    return verdicts, BilanAdmission(
        lues=len(pieces),
        admises=admises,
        refusees=len(pieces) - admises,
        total_admis=total,
        par_motif=tuple(sorted(motifs.items())),
    )
