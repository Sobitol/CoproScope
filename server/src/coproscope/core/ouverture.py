from __future__ import annotations

from pathlib import Path

from .common import InstanceConfig, load_instance
from .version_du_rangement import mettre_a_niveau


def ouvrir(instance: str | None, instance_root: str | None) -> InstanceConfig:
    if instance:
        chemin = Path(instance)
        mettre_a_niveau(chemin if chemin.is_dir() else chemin.parent)
    elif instance_root:
        mettre_a_niveau(instance_root)
    return load_instance(instance, instance_root)
