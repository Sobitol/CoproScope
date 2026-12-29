# -*- coding: utf-8 -*-

from __future__ import annotations

from dataclasses import dataclass

COMPTAGE_PIECES_DISTINCTES = "pieces_distinctes"
COMPTAGE_SYNTHESE = "synthese"
COMPTAGE_RAPPROCHEMENTS = "rapprochements"
COMPTAGE_PREUVES_VERIFIEES = "preuves_verifiees"
COMPTAGE_LIGNES_ETAT_DEPENSES = "lignes_etat_depenses"
COMPTAGE_ECRITURES = "ecritures"
COMPTAGE_CATEGORIES = "categories"
COMPTAGE_FACTURES = "factures"
COMPTAGE_AUCUN = ""

_LIBELLES = {
    COMPTAGE_PIECES_DISTINCTES: "pieces distinctes",
    COMPTAGE_SYNTHESE: "compteur de la synthese",
    COMPTAGE_RAPPROCHEMENTS: "rapprochements et non-rapprochements",
    COMPTAGE_PREUVES_VERIFIEES: "pieces a preuve verifiee",
    COMPTAGE_LIGNES_ETAT_DEPENSES: "lignes de l'etat des depenses",
    COMPTAGE_ECRITURES: "ecritures",
    COMPTAGE_CATEGORIES: "categories",
    COMPTAGE_FACTURES: "comptage de factures",
}


def libelle_comptage(source: str) -> str:
    if not source:
        return "aucune source"
    return _LIBELLES.get(source, source)


@dataclass(frozen=True)
class ComptageLu:

    valeur: int = 0
    source: str = COMPTAGE_AUCUN
    demandee: str = COMPTAGE_AUCUN
    candidats: tuple[tuple[str, int], ...] = ()

    @property
    def repond(self) -> bool:
        return bool(self.source) and self.source == self.demandee

    @property
    def substitue(self) -> bool:
        return bool(self.source) and self.source != self.demandee

    @property
    def diverge(self) -> bool:
        valeurs = {valeur for _source, valeur in self.candidats}
        return len(valeurs) > 1

    @property
    def ecart(self) -> int:
        valeurs = [valeur for _source, valeur in self.candidats]
        return max(valeurs) - min(valeurs) if valeurs else 0

    def phrase(self) -> str:
        if not self.candidats:
            return "aucune source de comptage"
        base = "lu sur %s" % libelle_comptage(self.source)
        if not self.diverge:
            return base
        return "%s; les sources se contredisent de %d (%s)" % (
            base, self.ecart,
            ", ".join("%s %d" % (libelle_comptage(s), v)
                      for s, v in self.candidats))


def le_plus_grand(demandee: str, *candidats: tuple[str, int]) -> ComptageLu:
    retenus = tuple((str(source), int(valeur))
                    for source, valeur in candidats if int(valeur) >= 0)
    if not retenus:
        return ComptageLu(0, COMPTAGE_AUCUN, demandee, ())
    source, valeur = max(retenus, key=lambda couple: couple[1])
    for candidat_source, candidat_valeur in retenus:
        if candidat_valeur == valeur:
            source, valeur = candidat_source, candidat_valeur
            break
    return ComptageLu(valeur, source, demandee, retenus)
