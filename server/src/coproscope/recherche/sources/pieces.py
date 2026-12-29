from __future__ import annotations

import hashlib
import hmac
from typing import Any

from ...core.reconnaissance_des_mots import Nature
from ...web.refus_des_regles import ALERTE_COURTE, marque_des_regles, regles_lisibles
from ...web.tickets_view import jjmmaaaa
from .. import acces
from ..declarations import ABSENTE, ILLISIBLE, LUE, VIDE, ChampDeclare, Etat, Fiche, Source
from ..lecteur import Lecteur
from ._aides import ERREURS_DE_LECTURE, empreinte_de_fichiers, jour_iso, raison_de

NOM_DU_FICHIER = "nom du fichier"
NATURE = "nature de la pièce"
_DOMAINE_DE_LA_CLE = b"coproscope.recherche.piece.cle\x00"

CHAMPS = (
    ChampDeclare("libellé", Nature.TEXTE, poids=3),
    ChampDeclare("titre", Nature.TEXTE, poids=3),
    ChampDeclare("objet", Nature.TEXTE, poids=2),
    ChampDeclare(NATURE, Nature.TEXTE, poids=2, filtrable=True),
    ChampDeclare("type du registre", Nature.TEXTE, poids=1),
    ChampDeclare("date", Nature.DATE, poids=2),
    ChampDeclare("référence", Nature.REFERENCE, poids=3),
    ChampDeclare("zone", Nature.TEXTE, poids=1),
    ChampDeclare(NOM_DU_FICHIER, Nature.TEXTE, poids=1, rendu=False),
)


def _sel_de_l_instance(instance: Any) -> bytes | None:
    try:
        from ...modules import biffageops

        return biffageops.load_corpus_salt(instance)
    except (FileNotFoundError, ImportError, AttributeError, *ERREURS_DE_LECTURE):
        return None


def _cle_masquee(identifiant: str, sel: bytes | None, rang: int) -> str:
    if sel is None:
        return f"masque-{rang}"
    return "masque-" + hmac.new(sel, _DOMAINE_DE_LA_CLE + identifiant.encode("utf-8"), hashlib.sha256).hexdigest()[:20]


def _fiche(ligne: dict[str, str], lecteur: Lecteur, rang: int, sel: bytes | None = None) -> Fiche:
    identifiant = str(ligne["doc_id"]).strip()
    cle = identifiant if str(ligne.get("display_doc_id") or "") == identifiant else _cle_masquee(identifiant, sel, rang)
    valeurs: dict[str, object] = {
        "libellé": ligne.get("display_file_name"),
        "titre": ligne.get("title"),
        "objet": ligne.get("subject"),
        NATURE: ligne.get("display_document_type"),
        "type du registre": ligne.get("document_type"),
        "date": jour_iso(ligne.get("suspected_date")),
        "référence": identifiant,
        "zone": ligne.get("source_zone"),
    }
    if acces.peut_comparer_les_noms_de_fichier(lecteur):
        valeurs[NOM_DU_FICHIER] = ligne.get("file_name") or ligne.get("filename")
    return Fiche(
        cle=cle,
        libelle=str(ligne.get("display_file_name") or identifiant),
        detail=" · ".join(morceau for morceau in (ligne.get("display_document_type"), jjmmaaaa(jour_iso(ligne.get("suspected_date")) or "")) if morceau),
        lien=str(ligne.get("detail_href") or ""),
        valeurs=valeurs,
    )


def lire(instance: Any, lecteur: Lecteur) -> tuple[Etat, list[Fiche]]:
    if not regles_lisibles(instance):
        return Etat(ILLISIBLE, ALERTE_COURTE), []
    try:
        lignes = acces.lignes_publiques_des_pieces(instance, lecteur)
    except acces.RegistreAbsent as erreur:
        return Etat(ABSENTE, str(erreur)), []
    except acces.AucuneRegleDAcces as erreur:
        return Etat(ILLISIBLE, str(erreur)), []
    except ERREURS_DE_LECTURE as erreur:
        return Etat(ILLISIBLE, raison_de(erreur)), []
    if not lignes:
        return Etat(VIDE), []
    lignes.sort(key=lambda ligne: ligne["doc_id"])
    lignes.sort(key=lambda ligne: str(ligne.get("suspected_date") or ""), reverse=True)
    sel = _sel_de_l_instance(instance)
    fiches = [_fiche(ligne, lecteur, rang, sel) for rang, ligne in enumerate(lignes)]
    return Etat(LUE), fiches


def empreinte(instance: Any) -> str:
    try:
        return empreinte_de_fichiers(instance.register("documents")) + marque_des_regles(instance)
    except KeyError:
        return "absent"


SOURCE = Source(
    cle="pieces", type="piece", titre="Pièces", nom_du_type="Pièce", champs=CHAMPS, lire=lire, empreinte=empreinte,
    abreviations=("pi",),
)
