from __future__ import annotations

from dataclasses import dataclass

SOURCE_ETAT_DEPENSES = "expense_statement"
SOURCE_GRAND_LIVRE = "ledger"
SOURCE_FACTURES = "invoice"
SOURCE_AUCUNE = ""

_LIBELLES_SOURCE = {
    SOURCE_ETAT_DEPENSES: "etat des depenses",
    SOURCE_GRAND_LIVRE: "grand livre reconstitue",
    SOURCE_FACTURES: "factures rapprochees",
}

NON_CALCULABLE = "non calculable - etat des depenses non charge"


def libelle_source(source: str) -> str:

    if not source:
        return "aucune source"
    return _LIBELLES_SOURCE.get(source, source)


@dataclass(frozen=True)
class MontantLu:

    valeur: float | None = None
    source: str = SOURCE_AUCUNE
    demande: str = SOURCE_ETAT_DEPENSES
    lignes: int = 0

    @property
    def repond(self) -> bool:

        return self.valeur is not None and self.source == self.demande

    @property
    def substitue(self) -> bool:

        return self.valeur is not None and self.source != self.demande

    @property
    def lu_sur(self) -> str:

        return libelle_source(self.source)

    @property
    def attendu_sur(self) -> str:

        return libelle_source(self.demande)

    def libelle(self, formate) -> str:

        if self.repond:
            return formate(self.valeur)
        return NON_CALCULABLE

    def mention_substitut(self, formate) -> str:

        if not self.substitue:
            return ""
        return f"{formate(self.valeur)} lu sur {self.lu_sur}"

    def as_dict(self, formate) -> dict[str, object]:

        return {
            "valeur": self.libelle(formate),
            "repond": self.repond,
            "substitue": self.substitue,
            "lu_sur": self.lu_sur if self.valeur is not None else "",
            "attendu_sur": self.attendu_sur,
            "lignes": self.lignes,
            "substitut": self.mention_substitut(formate),
        }
