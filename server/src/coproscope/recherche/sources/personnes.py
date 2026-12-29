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

NOM = "nom"
ROLE = "rôle"
LOTS = "lots"
ANCIEN = "ancien copropriétaire"

CHAMPS = (
    ChampDeclare(NOM, Nature.TEXTE, poids=3, est_un_nom=True),
    ChampDeclare(ROLE, Nature.TEXTE, poids=1),
    ChampDeclare(LOTS, Nature.REFERENCE, poids=2),
)


def _lien(sorte: str, identifiant: str) -> str:
    return "/coproprietaires?" + ("anciens=1&" if sorte == "ancien" else "") + "fiche=" + quote(f"{sorte}:{identifiant}", safe=":")


def _ajouter(par: dict[str, dict[str, Any]], pid: str, libelle: str, role: str, lots: list[str], lien: str) -> None:
    fiche = par.setdefault(pid, {"libelle": libelle, "roles": {}, "lien": lien})
    fiche["roles"].setdefault(role, []).extend(lots)


def _fabriquer(registre: Registre, jour: str, cle_d_etat: int) -> list[Fiche]:
    with registre.memoire():
        vue = ecran_vue.lire(registre, jour, cle_d_etat)
        if vue.get("vide"):
            return []
        par: dict[str, dict[str, Any]] = {}
        for compte in vue["comptes"]:
            lien = _lien("compte", compte["id"])
            titulaires = {t["personne_id"] for t in compte["titulaires"]}
            for t in compte["titulaires"]:
                _ajouter(par, t["personne_id"], t["libelle"], t["droit_libelle"], compte["lot_ids"], lien)
            for v in compte["votes"]:
                if v["personne_id"] and v["personne_id"] not in titulaires and v["libelle"]:
                    _ajouter(par, v["personne_id"], v["libelle"], v["titre"], v["lots"], lien)
        for ancien in vue["anciens"]:
            _ajouter(par, ancien["personne_id"], ancien["libelle"], ANCIEN,
                     [p["lot"]["id"] for p in ancien["periodes"]], _lien("ancien", ancien["personne_id"]))
        return [_fiche(pid, p) for pid, p in par.items()
                if not (registre.personne(pid, cle_d_etat) or {}).get("identite_effacee")]


def _fiche(pid: str, p: dict[str, Any]) -> Fiche:
    roles = {role: sorted(set(lots), key=ordre_lot) for role, lots in p["roles"].items()}
    tous = sorted({lot for lots in roles.values() for lot in lots}, key=ordre_lot)
    return Fiche(
        cle=pid, libelle=p["libelle"],
        detail=" · ".join(f"{role} : {', '.join(lots)}" if role else ", ".join(lots) for role, lots in roles.items()),
        lien=p["lien"],
        valeurs={NOM: p["libelle"], ROLE: " ".join(r for r in roles if r), LOTS: " ".join(tous)},
    )


def lire(instance: Any, lecteur: Lecteur):
    return commun.lire_le_registre(instance, lecteur, _fabriquer)


SOURCE = Source(
    cle="personnes", type="personne", titre="Personnes", nom_du_type="Personne", champs=CHAMPS, lire=lire,
    empreinte=commun.empreinte,
)
