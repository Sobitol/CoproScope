from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from coproscope.modules import zone_synchronisee
from coproscope.vault import gouvernance_store as magasin

DOSSIER_ENV = "COPROSCOPE_GREFFONS_DIR"
NOM_DU_FICHIER = "greffon.json"

CODE_DANS_L_INSTANCE = "dossier_dans_l_instance"
CODE_SYNCHRONISE = "dossier_synchronise"
PHRASES = {
    CODE_DANS_L_INSTANCE: "le dossier des greffons est dans l'instance : les fiches sont du poste, pas de la copropriété.",
    CODE_SYNCHRONISE: "le dossier des greffons est dans un dossier synchronisé, ou sur un disque qui n'est pas local.",
}


class DossierRefuse(ValueError):

    def __init__(self, code: str) -> None:
        self.code = code
        super().__init__(PHRASES[code])


def profil_du_poste() -> Path:
    base = os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local"
    return Path(base) / "CoproScope" / "greffons"


def _zones_de_l_instance(instance: Any) -> list[Path]:
    zones = [Path(instance.instance_root)]
    try:
        zones.append(magasin.store_path(instance).parent)
    except magasin.GouvernanceStoreIndisponible:
        pass
    return [zone.resolve() for zone in zones]


def controler_le_dossier(instance: Any, chemin: Path) -> Path:
    resolu = Path(chemin).expanduser().resolve()
    for zone in _zones_de_l_instance(instance):
        if resolu == zone or zone in resolu.parents:
            raise DossierRefuse(CODE_DANS_L_INSTANCE)
    if zone_synchronisee.raison_de_refus(resolu):
        raise DossierRefuse(CODE_SYNCHRONISE)
    return Path(chemin)


def dossier_des_greffons(instance: Any, poste_reel: bool = False) -> Path | None:
    if os.environ.get(DOSSIER_ENV):
        return controler_le_dossier(instance, Path(os.environ[DOSSIER_ENV]))
    return controler_le_dossier(instance, profil_du_poste()) if poste_reel else None
