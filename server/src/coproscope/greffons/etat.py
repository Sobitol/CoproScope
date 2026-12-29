from __future__ import annotations

from collections.abc import Collection
from dataclasses import dataclass
from typing import Any

from .chargeur import Chargement, GreffonLu, GreffonRefuse
from .gestes import GESTE_ACTIVE, Geste, dernier_geste, lire_les_gestes
from .refus import Refus
from .registre import Registre, construire_le_registre
from .revocation import lire_les_revoques

ETAT_INACTIF = "inactif"
ETAT_ACTIF = "actif"
ETAT_FICHE_CHANGEE = "fiche_changee"
ETAT_ABSENT = "absent_du_poste"
ETAT_FICHE_REFUSEE = "fiche_refusee"
ETAT_REVOQUE = "revoque"
ETATS = (ETAT_INACTIF, ETAT_ACTIF, ETAT_FICHE_CHANGEE, ETAT_ABSENT, ETAT_FICHE_REFUSEE, ETAT_REVOQUE)


@dataclass(frozen=True)
class EtatDuGreffon:

    plugin_id: str
    etat: str
    geste: Geste | None
    greffon: GreffonLu | None
    refus: tuple[Refus, ...] = ()

    @property
    def tourne(self) -> bool:
        return self.etat == ETAT_ACTIF


def calculer_les_etats(chargement: Chargement, gestes: tuple[Geste, ...],
                       revoques: Collection[str]) -> tuple[EtatDuGreffon, ...]:
    lus = {g.plugin_id: g for g in chargement.lus}
    refuses = {r.plugin_id: r for r in chargement.refuses if r.plugin_id is not None}
    identifiants = sorted({g.plugin_id for g in gestes} | set(lus) | set(refuses))
    return tuple(_etat_de(i, dernier_geste(gestes, i), lus.get(i), refuses.get(i), i in revoques) for i in identifiants)


def _etat_de(plugin_id: str, geste: Geste | None, lu: GreffonLu | None, refuse: GreffonRefuse | None, revoque: bool) -> EtatDuGreffon:
    refus = tuple(refuse.refus) if refuse is not None else ()
    if revoque:
        etat = ETAT_REVOQUE
    elif geste is None or geste.geste != GESTE_ACTIVE:
        etat = ETAT_INACTIF
    elif lu is not None:
        etat = ETAT_ACTIF if lu.empreinte == geste.empreinte else ETAT_FICHE_CHANGEE
    elif refuse is not None:
        etat = ETAT_FICHE_REFUSEE
    else:
        etat = ETAT_ABSENT
    return EtatDuGreffon(plugin_id, etat, geste, lu, refus)


def lire_l_etat(instance: Any, chargement: Chargement) -> tuple[EtatDuGreffon, ...]:
    return calculer_les_etats(chargement, lire_les_gestes(instance), lire_les_revoques())


def greffons_qui_tournent(etats: tuple[EtatDuGreffon, ...]) -> tuple[GreffonLu, ...]:
    return tuple(e.greffon for e in etats if e.tourne and e.greffon is not None)


def registre_des_actifs(etats: tuple[EtatDuGreffon, ...]) -> Registre:
    return construire_le_registre(greffons_qui_tournent(etats))
