from __future__ import annotations

from dataclasses import dataclass

from .._budget_previsionnel_sources import source
from . import schema

NIVEAUX = schema.NIVEAUX
FONDEMENT = source(schema.FONDEMENT_DES_NIVEAUX)
CONFIRME, PROPOSE, ABSENT = "confirme", "propose", "non_renseigne"
NON_RENSEIGNE = "non renseigné"


@dataclass(frozen=True)
class Dit:
    mot: str
    statut: str
    assertion: str
    source_id: str
    page: int
    ligne_id: int
    confirme_par: int | None
    auteur: str
    horodatage: str


@dataclass(frozen=True)
class MotDuNiveau:
    role: str
    statut: str
    dits: tuple[Dit, ...]

    @property
    def mot(self) -> str | None:
        return self.dits[0].mot if self.dits else None

    @property
    def mots(self) -> tuple[str, ...]:
        return tuple(dict.fromkeys(d.mot for d in self.dits))

    @property
    def texte(self) -> str:
        return self.mot or NON_RENSEIGNE


class Niveaux:

    def _lignes_des_niveaux(self, role, K):
        return self._garde(("mots_des_niveaux", role, K), lambda: tuple(
            dict(r) for r in self.db.execute(
                "SELECT x.*, t.auteur, t.horodatage FROM mots_des_niveaux x JOIN transactions t ON t.tx_id = x.tx_id "
                f"WHERE x.role = :role AND {self._valide('mots_des_niveaux')} ORDER BY x.tx_id, x.ligne_id",
                {"role": role, "K": K})))

    def mot_du_niveau(self, role, K):
        if role not in NIVEAUX:
            raise ValueError(f"niveau inconnu : « {role} » n'est pas l'un de {NIVEAUX}")
        lignes = self._lignes_des_niveaux(role, K)
        propositions = {l["ligne_id"]: l for l in lignes if l["assertion"] == "lu"}
        verdict = {}
        for l in lignes:
            if l["cible"] in propositions:
                verdict[l["cible"]] = l

        def dit(porteuse, decide, statut, confirme_par=None):
            return Dit(porteuse["mot"], statut, porteuse["assertion"], porteuse["source_id"], porteuse["page"],
                       porteuse["ligne_id"], confirme_par, decide["auteur"], decide["horodatage"])

        def rang(ligne):
            return (ligne["tx_id"], ligne["ligne_id"])

        confirmes = [(rang(v), dit(propositions[p], v, CONFIRME, v["ligne_id"]))
                     for p, v in verdict.items() if v["assertion"] == "confirme"]
        confirmes += [(rang(l), dit(l, l, CONFIRME)) for l in lignes if l["assertion"] == "saisi"]
        proposes = [(rang(p), dit(p, p, PROPOSE)) for i, p in propositions.items() if i not in verdict]
        dits = tuple(d for _, d in sorted(confirmes, key=lambda c: c[0], reverse=True)) \
            + tuple(d for _, d in sorted(proposes, key=lambda c: c[0], reverse=True))
        statut = CONFIRME if confirmes else PROPOSE if proposes else ABSENT
        return MotDuNiveau(role, statut, dits)
