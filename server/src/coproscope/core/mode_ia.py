# -*- coding: utf-8 -*-
from __future__ import annotations

import json
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from .gestes_decouverte import Declarations, toutes_les_declarations
from .gestes_types import Geste, formes_permises_a_l_ia

VARIABLE_DU_MODE = "COPROSCOPE_MODE_IA"
VARIABLE_DE_L_INSTANCE = "COPROSCOPE_INSTANCE_IA"
MODES_IA = ("ia",)
NOM_DU_FICHIER_D_INSTANCE = "instance.yml"
CLE_DE_LA_NATURE = "nature"
NATURE_INVENTEE = "inventee"
NATURE_REELLE = "reelle"
CODE_DE_REFUS = 4

PHRASES = {
    "mode_inconnu": "Ce mode n'existe pas pour l'IA : la commande n'est pas lancée.",
    "instance_non_fixee": "Aucune copropriété n'est fixée pour l'IA : la commande n'est pas lancée.",
    "sans_marqueur": "Cette copropriété n'est pas marquée comme inventée : l'IA n'y travaille pas.",
    "commande_non_declaree": "Cette commande n'est pas ouverte à l'IA.",
    "coulisse": "Cette commande est réservée à une personne : l'IA ne la lance pas.",
    "niveau_zero": "Cette commande est réservée à une personne : l'IA ne la lance pas.",
    "proposer_seulement": "L'IA peut seulement proposer ce geste : la personne le fait à l'écran.",
}
FORME_EXECUTER, FORME_PROPOSER = "executer", "proposer"


PHRASE_OBJET_NON_SERVI = "{sorte} : aucun résultat pour cette demande."


def phrase_objet_non_servi(sorte: str) -> str:
    return PHRASE_OBJET_NON_SERVI.format(sorte=sorte[:1].upper() + sorte[1:])


@dataclass(frozen=True)
class Refus:

    code: str
    details: tuple[tuple[str, object], ...] = ()

    @property
    def phrase(self) -> str:
        return PHRASES[self.code]

    def en_json(self) -> dict[str, object]:
        return {"statut": "refuse", "code": self.code, "phrase": self.phrase, **dict(self.details)}


def nature_de_l_instance(racine: Path) -> str | None:
    try:
        contenu = json.loads((Path(racine) / NOM_DU_FICHIER_D_INSTANCE).read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return None
    valeur = contenu.get(CLE_DE_LA_NATURE) if isinstance(contenu, dict) else None
    return valeur if isinstance(valeur, str) else None


def decider(env: Mapping[str, str], commande: tuple[str, ...] | None = None,
            declarations: Declarations | None = None, forme: str = FORME_EXECUTER) -> Refus | None:
    if not env.get(VARIABLE_DU_MODE, "").strip():
        return None
    if env[VARIABLE_DU_MODE] not in MODES_IA:
        return Refus("mode_inconnu", (("variable", VARIABLE_DU_MODE), ("valeurs_admises", list(MODES_IA))))
    racine = env.get(VARIABLE_DE_L_INSTANCE, "")
    if not racine.strip():
        return Refus("instance_non_fixee", (("variable_attendue", VARIABLE_DE_L_INSTANCE),))
    if nature_de_l_instance(Path(racine)) != NATURE_INVENTEE:
        return Refus("sans_marqueur", (("cle_attendue", CLE_DE_LA_NATURE), ("valeur_attendue", NATURE_INVENTEE)))
    if commande is None:
        return None
    geste = (declarations or toutes_les_declarations()).par_commande(tuple(commande))
    if geste is None:
        return Refus("commande_non_declaree")
    return refus_pour_le_geste(geste, forme)


def en_mode_ia(env: Mapping[str, str]) -> bool:
    return bool(env.get(VARIABLE_DU_MODE, "").strip())


def refus_pour_le_geste(geste: Geste, forme: str) -> Refus | None:
    formes = formes_permises_a_l_ia(geste)
    if not formes:
        return Refus("coulisse" if geste.coulisse else "niveau_zero")
    if forme not in formes:
        return Refus("proposer_seulement", (("forme_permise", FORME_PROPOSER),))
    return None
