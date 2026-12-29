# -*- coding: utf-8 -*-
from __future__ import annotations

import re
from datetime import date
from typing import Any

from .mode_ia import NATURE_INVENTEE, NOM_DU_FICHIER_D_INSTANCE, nature_de_l_instance

CLE_DE_LA_DATE_DE_REFERENCE = "date_de_reference"
_FORME_DE_LA_DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
_SECTIONS_DES_PARAMETRES = ("parametres", "settings")

PHRASES_DE_REFUS = {
    "copropriete_non_inventee": "Cette copropriété n'est pas marquée comme inventée : elle ne peut pas porter de date de référence.",
    "date_illisible": "La date de référence de cette copropriété ne se lit pas : elle s'écrit année-mois-jour (AAAA-MM-JJ).",
    "cle_mal_placee": "La date de référence de cette copropriété est rangée parmi les paramètres : "
                      "elle s'écrit au premier niveau de son fichier.",
}


class DateDeReferenceRefusee(Exception):

    def __init__(self, code: str) -> None:
        super().__init__(PHRASES_DE_REFUS[code])
        self.code = code


def _date_du_poste() -> date:
    return date.today()


def _est_inventee(instance: Any) -> bool:
    return (instance.path.name == NOM_DU_FICHIER_D_INSTANCE
            and nature_de_l_instance(instance.instance_root) == NATURE_INVENTEE)


def _rangee_parmi_les_parametres(contenu: Any) -> bool:
    sections = (contenu.get(nom) for nom in _SECTIONS_DES_PARAMETRES)
    return any(isinstance(section, dict) and CLE_DE_LA_DATE_DE_REFERENCE in section for section in sections)


def aujourd_hui(instance: Any) -> date:
    contenu = instance.payload
    if CLE_DE_LA_DATE_DE_REFERENCE not in contenu:
        if _rangee_parmi_les_parametres(contenu) and _est_inventee(instance):
            raise DateDeReferenceRefusee("cle_mal_placee")
        return _date_du_poste()
    if not _est_inventee(instance):
        raise DateDeReferenceRefusee("copropriete_non_inventee")
    ecrite = contenu[CLE_DE_LA_DATE_DE_REFERENCE]
    if not isinstance(ecrite, str) or not _FORME_DE_LA_DATE.fullmatch(ecrite):
        raise DateDeReferenceRefusee("date_illisible")
    try:
        return date.fromisoformat(ecrite)
    except ValueError:
        raise DateDeReferenceRefusee("date_illisible") from None
