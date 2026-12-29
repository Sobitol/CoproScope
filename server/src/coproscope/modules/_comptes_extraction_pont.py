from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from decimal import Decimal

from ._comptes_extraction_etat import lire_etat_depenses
from ._comptes_extraction_modele import EtatDepenses, LigneEtat

TOLERANCE = Decimal("0.01")

ADMIS = "ADMIS"
REFUS_TOTAL_ABSENT = "REFUS_TOTAL_GENERAL_ABSENT"
REFUS_CONSERVATION = "REFUS_CONSERVATION_NON_TENUE"
REFUS_AUCUNE_LIGNE = "REFUS_AUCUNE_LIGNE"

_MOTIFS_LISIBLES = {
    ADMIS: "Le document publie son total general et la somme de ses lignes retombe dessus.",
    REFUS_TOTAL_ABSENT: (
        "Le document ne publie aucun total general. Rien ne permet de verifier "
        "que ses lignes forment un etat des depenses complet."
    ),
    REFUS_CONSERVATION: (
        "La somme des lignes lues ne retombe pas sur le total general imprime. "
        "La lecture est incomplete ou le document n'est pas un etat des depenses."
    ),
    REFUS_AUCUNE_LIGNE: "Aucune ligne de depense n'a ete lue dans ce document.",
}


@dataclass(frozen=True)
class Admission:

    admis: bool = False
    motif: str = REFUS_AUCUNE_LIGNE
    total_imprime: Decimal | None = None
    somme_lignes: Decimal = Decimal("0.00")
    ecart: Decimal | None = None
    nombre_lignes: int = 0
    lignes: tuple[LigneEtat, ...] = ()
    constats: tuple[str, ...] = ()

    @property
    def explication(self) -> str:

        base = _MOTIFS_LISIBLES.get(self.motif, self.motif)
        if self.motif == REFUS_CONSERVATION and self.ecart is not None:
            return f"{base} Ecart mesure: {self.ecart} EUR."
        return base


def _somme(lignes: tuple[LigneEtat, ...] | list[LigneEtat]) -> Decimal:
    total = Decimal("0.00")
    for ligne in lignes:
        if ligne.montant_a_repartir is not None:
            total += ligne.montant_a_repartir
    return total


def admettre(etat: EtatDepenses) -> Admission:

    lignes = tuple(etat.lignes)
    codes = tuple(sorted({constat.code for constat in etat.constats}))
    somme = _somme(lignes)
    total = etat.total_general

    if not lignes:
        return Admission(
            motif=REFUS_AUCUNE_LIGNE, somme_lignes=somme, constats=codes, total_imprime=total
        )
    if total is None:
        return Admission(
            motif=REFUS_TOTAL_ABSENT,
            somme_lignes=somme,
            nombre_lignes=len(lignes),
            constats=codes,
        )

    ecart = somme - total
    if abs(ecart) > TOLERANCE:
        return Admission(
            motif=REFUS_CONSERVATION,
            total_imprime=total,
            somme_lignes=somme,
            ecart=ecart,
            nombre_lignes=len(lignes),
            constats=codes,
        )
    return Admission(
        admis=True,
        motif=ADMIS,
        total_imprime=total,
        somme_lignes=somme,
        ecart=ecart,
        nombre_lignes=len(lignes),
        lignes=lignes,
        constats=codes,
    )


def admettre_texte(texte: str) -> Admission:

    return admettre(lire_etat_depenses(texte))


def _identifiant(annee: int, rang: int) -> str:
    return f"DEP-{annee}-{rang:04d}"


def lignes_csv(admission: Admission, annee: int, source: str = "") -> list[dict[str, str]]:

    return [row for _, row in lignes_numerotees(admission, annee, source)]


def lignes_numerotees(
    admission: Admission, annee: int, source: str = ""
) -> list[tuple[int, dict[str, str]]]:

    if not admission.admis:
        return []
    rows: list[tuple[int, dict[str, str]]] = []
    for rang, ligne in enumerate(admission.lignes, start=1):
        if ligne.montant_a_repartir is None:
            continue
        rows.append(
            (rang, {
                "statement_line_id": _identifiant(annee, rang),
                "date": ligne.date,
                "account": ligne.compte,
                "account_label": ligne.compte_libelle,
                "reference": ligne.reference_piece,
                "supplier_hint": "",
                "label": ligne.libelle,
                "amount": f"{ligne.montant_a_repartir:.2f}",
                "source": source,
            })
        )
    return rows


@dataclass(frozen=True)
class Conservation:

    total_lu: Decimal = Decimal("0.00")
    total_admis: Decimal = Decimal("0.00")
    total_ecarte: Decimal = Decimal("0.00")
    documents_admis: int = 0
    documents_ecartes: int = 0
    motifs: tuple[tuple[str, str], ...] = ()

    @property
    def tient(self) -> bool:

        return abs((self.total_admis + self.total_ecarte) - self.total_lu) <= TOLERANCE


def absorber(
    pieces: dict[str, str],
    annee: int,
    donneur: Callable[[str, int, str, dict[str, str]], object] | None = None,
) -> tuple[list[dict[str, str]], Conservation]:

    lignes: list[dict[str, str]] = []
    rangs: list[tuple[str, int]] = []
    total_lu = Decimal("0.00")
    total_admis = Decimal("0.00")
    total_ecarte = Decimal("0.00")
    admis = 0
    ecartes = 0
    motifs: list[tuple[str, str]] = []

    for identifiant in sorted(pieces):
        admission = admettre_texte(pieces[identifiant])
        total_lu += admission.somme_lignes
        if admission.admis:
            admis += 1
            total_admis += admission.somme_lignes
            for rang, row in lignes_numerotees(admission, annee, source=identifiant):
                lignes.append(row)
                rangs.append((identifiant, rang))
            motifs.append((identifiant, ADMIS))
        else:
            ecartes += 1
            total_ecarte += admission.somme_lignes
            motifs.append((identifiant, admission.motif))

    for position, row in enumerate(lignes, start=1):
        row["statement_line_id"] = _identifiant(annee, position)
        if donneur is not None:
            piece, rang_dans_la_piece = rangs[position - 1]
            donneur(piece, rang_dans_la_piece, row["statement_line_id"], row)

    return lignes, Conservation(
        total_lu=total_lu,
        total_admis=total_admis,
        total_ecarte=total_ecarte,
        documents_admis=admis,
        documents_ecartes=ecartes,
        motifs=tuple(motifs),
    )
