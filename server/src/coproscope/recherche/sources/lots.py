from __future__ import annotations

from typing import Any
from urllib.parse import quote

from ...core.reconnaissance_des_mots import Nature
from ...modules.fichier_coproprietaires.ecran import ordre_lot
from ...modules.fichier_coproprietaires.registre import Registre
from ..declarations import ChampDeclare, Fiche, Source
from ..lecteur import Lecteur
from . import _registre_coproprietaires as commun

NATURE = "nature"
NUMERO = "numéro"

CHAMPS = (
    ChampDeclare(NUMERO, Nature.REFERENCE, poids=3),
    ChampDeclare(NATURE, Nature.TEXTE, poids=2, filtrable=True),
)


def _fabriquer(registre: Registre, jour: str, cle_d_etat: int) -> list[Fiche]:
    with registre.memoire():
        return [_fiche(lot, registre.lot(lot, cle_d_etat) or {})
                for lot in sorted(registre.lots_a(jour, cle_d_etat), key=ordre_lot)]


def lire(instance: Any, lecteur: Lecteur):
    return commun.lire_le_registre(instance, lecteur, _fabriquer)


def _fiche(numero: str, etat: dict[str, Any]) -> Fiche:
    nature = str(etat.get("nature") or "").strip()
    return Fiche(
        cle=numero, libelle=f"{numero} · {nature}" if nature else numero, detail="",
        lien="/coproprietaires?" + "vue=lots&fiche=" + quote(f"lot:{numero}", safe=":"),
        valeurs={NUMERO: numero, NATURE: nature},
    )


SOURCE = Source(
    cle="lots", type="lot", titre="Lots", nom_du_type="Lot", champs=CHAMPS, lire=lire, empreinte=commun.empreinte,
)
