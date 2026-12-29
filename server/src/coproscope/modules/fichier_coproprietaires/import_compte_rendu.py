from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field


@dataclass
class CompteRendu:
    essai: bool
    lisible: bool = True
    raison: str | None = None
    lues: int = 0
    ecrites: Counter = field(default_factory=Counter)
    mises_a_jour: Counter = field(default_factory=Counter)
    deja_vues: Counter = field(default_factory=Counter)
    fusionnees: Counter = field(default_factory=Counter)
    incompletes: Counter = field(default_factory=Counter)
    cascade: Counter = field(default_factory=Counter)
    apres_refus: Counter = field(default_factory=Counter)
    absences: Counter = field(default_factory=Counter)
    identites_non_gardees: Counter = field(default_factory=Counter)
    valeurs_nouvelles: Counter = field(default_factory=Counter)
    refus: list = field(default_factory=list)
    controles: dict = field(default_factory=dict)
    anomalies_de_chaine: int | None = None
    tx: int | None = None
    tete: str | None = None

    @property
    def ecrit(self):
        return self.tx is not None

    @property
    def code(self):
        return 1 if not self.lisible else 3 if self.refus else 0
