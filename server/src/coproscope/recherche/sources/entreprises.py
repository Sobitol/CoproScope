from __future__ import annotations

from typing import Any

from ...core.reconnaissance_des_mots import Nature
from ...modules.tickets import lecture
from ...modules.tickets.vue import CATEGORIES_MOTS, nom_interlocuteur
from ...vault import gouvernance_store
from .. import acces
from ..declarations import ABSENTE, ILLISIBLE, LUE, VIDE, ChampDeclare, Etat, Fiche, Source
from ..lecteur import Lecteur
from ._aides import ERREURS_DE_LECTURE, empreinte_de_fichiers, raison_de

CHAMPS = (
    ChampDeclare("nom", Nature.TEXTE, poids=3),
    ChampDeclare("catégorie", Nature.TEXTE, poids=1),
)


def _mot_de_la_categorie(categorie: str) -> str:
    return CATEGORIES_MOTS.get(categorie) or categorie.replace("_", " ").capitalize()


def lire(instance: Any, lecteur: Lecteur) -> tuple[Etat, list[Fiche]]:
    try:
        acces.exiger_une_regle(lecteur)
    except acces.AucuneRegleDAcces as erreur:
        return Etat(ILLISIBLE, str(erreur)), []
    try:
        magasin = lecture.lire(instance)
        if magasin.etat == lecture.MAGASIN_ABSENT:
            return Etat(ABSENTE, "le coffre local n'est pas déclaré : aucun magasin de tickets"), []
        categories = magasin.categories_des_interlocuteurs
        fiches = []
        for identifiant in magasin.entreprises_connues():
            nom, categorie = nom_interlocuteur(magasin, identifiant), _mot_de_la_categorie(categories[identifiant])
            fiches.append(Fiche(cle=identifiant, libelle=nom, detail=categorie, lien="",
                                valeurs={"nom": nom, "catégorie": categorie}))
    except ERREURS_DE_LECTURE as erreur:
        return Etat(ILLISIBLE, raison_de(erreur)), []
    return (Etat(LUE), fiches) if fiches else (Etat(VIDE), [])


def empreinte(instance: Any) -> str:
    try:
        chemin = gouvernance_store.store_path(instance)
    except gouvernance_store.GouvernanceStoreIndisponible:
        return "absent"
    return empreinte_de_fichiers(chemin, chemin.with_name(chemin.name + "-wal"))


SOURCE = Source(
    cle="entreprises", type="entreprise", titre="Entreprises", nom_du_type="Entreprise", champs=CHAMPS, lire=lire,
    empreinte=empreinte,
)
