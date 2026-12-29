from __future__ import annotations

from collections import Counter
from typing import Any

from ..forme import A_REGARDER, REGLE_DU_PRODUIT, Appui, Constat, Fondement, Occurrence, Phrase, Sujet
from ..lecteurs._fichiers import lire_lignes
from ..matiere import Besoin, juger
from ..registre import Controle

CLE = "documents.meme_fichier"
REGISTRE, INVENTAIRE = "registre_des_doublons", "inventaire_des_pieces"
FONDEMENTS = (Fondement(REGLE_DU_PRODUIT),)
RESERVES = (Phrase.de("doublons.fichiers_identiques_seulement"),)


def _pieces(ligne: dict[str, str]) -> list[str]:
    return [p.strip() for p in (ligne.get("doc_ids") or "").split(";") if p.strip()]


def _copies(ligne: dict[str, str]) -> Occurrence:
    texte = (ligne.get("count") or "").strip()
    nombre = int(texte) if texte.isdigit() else len(_pieces(ligne))
    return Occurrence(Phrase.de("doublons.meme_contenu", copies=nombre), tuple(Appui(p) for p in _pieces(ligne)))


def _constats(lignes: list[dict[str, str]]) -> list[Constat]:
    groupes: dict[str, list[dict[str, str]]] = {}
    for ligne in lignes:
        if pieces := _pieces(ligne):
            groupes.setdefault(pieces[0], []).append(ligne)
    constats = []
    for piece, contenus in groupes.items():
        occurrences = [_copies(ligne) for ligne in contenus]
        seule = occurrences[0] if len(occurrences) == 1 else None
        constats.append(Constat(
            CLE, Sujet("piece", piece), A_REGARDER,
            seule.phrase if seule else Phrase.de("constats.plusieurs_lignes", nombre=len(occurrences)),
            FONDEMENTS, appuis=seule.appuis if seule else (), occurrences=() if seule else tuple(occurrences),
        ))
    return constats


def _inventaire_a_jour(instance: Any, lignes: list[dict[str, str]]) -> bool:
    chemin = instance.register("documents")
    pieces = lire_lignes(chemin) if chemin.is_file() else []
    empreintes = [(p.get("sha256") or "").strip() for p in pieces]
    if not empreintes or not all(empreintes):
        return False
    connues = {(ligne.get("sha256") or "").strip() for ligne in lignes}
    return all(nombre < 2 or empreinte in connues for empreinte, nombre in Counter(empreintes).items())


def _lire(instance: Any, exercice: str | None) -> list[Constat]:
    chemin = instance.register("duplicates")
    present = chemin.is_file()
    lignes = lire_lignes(chemin) if present else []
    return juger(
        CLE, FONDEMENTS, None, lambda: _constats(lignes),
        bloquants=(Besoin(REGISTRE, lambda _: present),),
        pour_rien=(Besoin(INVENTAIRE, lambda _: _inventaire_a_jour(instance, lignes)),),
        reserves=RESERVES)


CONTROLES = (Controle(CLE, "D", ("piece",), (REGISTRE, INVENTAIRE), FONDEMENTS, _lire),)
