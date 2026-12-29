from __future__ import annotations

from pathlib import Path

from ._assemblage import assembler
from ._ecriture import SortieRefusee, ecrire_sans_remplacer, verifier_la_sortie
from ._piece import lire_la_piece
from ._registre_en_lecture import document, lire_le_registre, texte_du_document


class PieceIllisible(Exception):
    pass


Refus = (PieceIllisible, SortieRefusee)


def produire_la_feuille(instance, doc_id: str) -> tuple[int, dict, bytes | None]:
    ligne = document(instance, doc_id)
    if ligne is None:
        raise PieceIllisible("pièce absente du registre des documents")
    texte = texte_du_document(instance, ligne)
    if texte is None:
        raise PieceIllisible("texte extrait absent")
    empreinte = (ligne.get("sha256") or "").strip().lower()
    connu = lire_le_registre(instance, empreinte)
    piece = lire_la_piece(ligne, texte, connu)
    if piece is None:
        raise PieceIllisible("empreinte du fichier absente du registre")
    resultat = assembler(texte, piece, connu)
    rapport = {"statut": "ecrite" if resultat.octets else "aucune_feuille", **resultat.rapport, "pertes": resultat.pertes}
    return (0 if resultat.octets else 3), rapport, resultat.octets


def feuille_depuis_piece(instance, doc_id: str, sortie: Path) -> tuple[int, dict]:
    verifier_la_sortie(sortie)
    code, rapport, octets = produire_la_feuille(instance, doc_id)
    if octets is not None:
        ecrire_sans_remplacer(sortie, octets)
    return code, rapport
