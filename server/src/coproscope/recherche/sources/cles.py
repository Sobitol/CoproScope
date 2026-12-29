from __future__ import annotations

from typing import Any
from urllib.parse import quote

from ...core.reconnaissance_des_mots import Nature
from ...modules.fichier_coproprietaires import ecran_vue
from ...modules.fichier_coproprietaires.ecran import ordre_lot
from ...modules.fichier_coproprietaires.registre import Registre
from ..declarations import ChampDeclare, Fiche, Source
from ..lecteur import Lecteur
from . import _registre_coproprietaires as commun

LIBELLE = "libellé"
IDENTIFIANT = "clé"

CHAMPS = (
    ChampDeclare(LIBELLE, Nature.TEXTE, poids=3),
    ChampDeclare(IDENTIFIANT, Nature.REFERENCE, poids=2),
)


def _nombre(n: int) -> str:
    return f"{n:,}".replace(",", " ")


def _fabriquer(registre: Registre, jour: str, cle_d_etat: int) -> list[Fiche]:
    vue = ecran_vue.lire(registre, jour, cle_d_etat)
    if vue.get("vide"):
        return []
    return [_fiche(c) for c in vue["cles"]]


def _fiche(c: dict[str, Any]) -> Fiche:
    sans = sorted(c["sans_valeur"], key=ordre_lot)
    base = f"base {_nombre(c['base'])}" if c.get("base") is not None else "base non établie"
    somme = f"somme {_nombre(c['somme'])}" if not sans else "somme non établie"
    detail = " · ".join([base, somme] + ([f"sans valeur : {', '.join(sans)}"] if sans else []))
    return Fiche(
        cle=c["cle"], libelle=c["libelle"], detail=detail,
        lien="/coproprietaires?cle=" + quote(c["cle"], safe=""),
        valeurs={LIBELLE: c["libelle"], IDENTIFIANT: c["cle"]},
    )


def lire(instance: Any, lecteur: Lecteur):
    return commun.lire_le_registre(instance, lecteur, _fabriquer)


SOURCE = Source(
    cle="cles", type="cle", titre="Clés de répartition", nom_du_type="Clé de répartition", champs=CHAMPS, lire=lire,
    empreinte=commun.empreinte,
)
