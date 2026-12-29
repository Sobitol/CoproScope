from __future__ import annotations

from pathlib import Path

from ._ecriture import SUFFIXE_PARTIEL, ecrire_d_un_bloc
from ._piece import TYPES_QUI_DEFINISSENT, identifiant
from ._registre_en_lecture import documents_du_registre
from .commande import PieceIllisible, produire_la_feuille

NOM = "feuilles_tantiemes"
DOSSIER = "feuilles_tantiemes"
SUFFIXE_DE_FEUILLE = ".json"


def releve_de_l_etape(document_type: str) -> bool:
    return (document_type or "") in TYPES_QUI_DEFINISSENT


def porte_une_piece_qui_definit(instance, doc_ids) -> bool:
    voulus = set(doc_ids)
    return any(ligne.get("doc_id") in voulus and releve_de_l_etape(ligne.get("document_type"))
               for ligne in documents_du_registre(instance))


def produire_les_feuilles(instance, run=None) -> dict:
    pieces = [ligne for ligne in documents_du_registre(instance) if releve_de_l_etape(ligne.get("document_type"))]
    dossier = Path(instance.root("staging")) / DOSSIER
    produites: set[str] = set()
    motifs, bilans = [], []
    for ligne in pieces:
        doc_id = ligne.get("doc_id") or ""
        try:
            _, rapport, octets = produire_la_feuille(instance, doc_id)
        except PieceIllisible as raison:
            motifs.append("%s: %s" % (doc_id, str(raison).replace(" ", "_")))
            bilans.append({"doc_id": doc_id, "statut": "illisible"})
            continue
        if octets is not None:
            nom = identifiant(doc_id) + SUFFIXE_DE_FEUILLE
            try:
                ecrire_d_un_bloc(dossier / nom, octets)
            except OSError:
                motifs.append("%s: ecriture_impossible" % doc_id)
                bilans.append({"doc_id": doc_id, "statut": "ecriture_impossible"})
                continue
            produites.add(nom)
        motifs.extend("%s: %s" % (doc_id, perte) for perte in rapport["pertes"])
        bilans.append({"doc_id": doc_id, "statut": rapport["statut"], "tableaux": rapport["tableaux"],
                       "lignes": rapport["lignes"]["ecrites"], "totaux": rapport["totaux"]["transcrits"],
                       "modificatif": rapport["modificatif"], "modificatif_motif": rapport["modificatif_motif"]})
    return {"pieces": len(pieces), "feuilles_ecrites": len(produites), "feuilles_retirees": _retirer_le_perime(dossier, produites),
            "bilans": bilans, "motifs_alerte": motifs}


def _retirer_le_perime(dossier: Path, produites: set[str]) -> int:
    if not dossier.is_dir():
        return 0
    retirees = 0
    for chemin in sorted(dossier.iterdir()):
        a_elle = chemin.name.endswith((SUFFIXE_DE_FEUILLE, SUFFIXE_DE_FEUILLE + SUFFIXE_PARTIEL))
        if chemin.is_file() and a_elle and chemin.name not in produites:
            try:
                chemin.unlink()
                retirees += 1
            except OSError:
                pass
    return retirees
