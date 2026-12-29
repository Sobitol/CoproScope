from __future__ import annotations

import re
import unicodedata

from ..core.common import InstanceConfig, read_csv


CHAMPS_PRIVES_INTERROGEABLES = ("file_name", "filename", "original_path")

CHAMPS_PUBLICS_INTERROGEABLES = (
    "doc_id",
    "document_type",
    "suspected_date",
    "source_zone",
    "title",
    "subject",
)

LONGUEUR_MINIMALE_TERME = 2

LONGUEUR_MAXIMALE_REQUETE = 200
NOMBRE_MAXIMAL_TERMES = 8


def _normalise(valeur: object) -> str:

    texte = unicodedata.normalize("NFKD", str(valeur or ""))
    texte = "".join(char for char in texte if not unicodedata.combining(char))
    return " ".join(re.split(r"[^0-9a-z]+", texte.lower())).strip()


def termes_de_recherche(requete: object) -> list[str]:

    normalisee = _normalise(str(requete or "")[:LONGUEUR_MAXIMALE_REQUETE])
    termes = [mot for mot in normalisee.split(" ") if len(mot) >= LONGUEUR_MINIMALE_TERME]
    return termes[:NOMBRE_MAXIMAL_TERMES]


def _identite_interrogeable(ligne: dict[str, str]) -> str:

    morceaux = [
        ligne.get(champ, "")
        for champ in (*CHAMPS_PUBLICS_INTERROGEABLES, *CHAMPS_PRIVES_INTERROGEABLES)
    ]
    return _normalise(" ".join(str(morceau or "") for morceau in morceaux))


def _lignes_du_registre(instance: InstanceConfig) -> list[dict[str, str]]:
    try:
        chemin = instance.register("documents")
    except KeyError:
        return []
    _, lignes = read_csv(chemin)
    return lignes


def doc_ids_correspondants(instance: InstanceConfig, termes: list[str]) -> set[str]:

    if not termes:
        return set()
    trouves: set[str] = set()
    for ligne in _lignes_du_registre(instance):
        doc_id = str(ligne.get("doc_id", "") or "").strip()
        if not doc_id:
            continue
        identite = _identite_interrogeable(ligne)
        if all(terme in identite for terme in termes):
            trouves.add(doc_id)
    return trouves


def modele_recherche(
    instance: InstanceConfig,
    lignes_publiques: list[dict[str, str]],
    requete: object,
    plafond: int = 12,
) -> dict[str, object]:

    termes = termes_de_recherche(requete)
    if not termes:
        return {"active": False, "total": 0, "lignes": [], "plafond": plafond}
    identifiants = doc_ids_correspondants(instance, termes)
    lignes = [
        ligne
        for ligne in lignes_publiques
        if str(ligne.get("doc_id", "") or "").strip() in identifiants
    ]
    return {
        "active": True,
        "total": len(lignes),
        "lignes": lignes[:plafond],
        "plafond": plafond,
    }
