from __future__ import annotations

from typing import Any, Sequence

from ._extranet_adaptateur import Noeud, ProfilEditeur, analyser
from ._extranet_schema import (
    CLOTURE_AUCUNE,
    CLOTURE_CONSTATEE,
    CONTENU_NON_VERIFIE,
    EMPLACEMENT_QUALIFIE,
    ORIGINE_EXTRAIT,
    RUBRIQUE_PARCOURUE,
    SEPARATEUR_EMPLACEMENT,
)

PROVENANCE_SYNDIC = "SYNDIC"

CLE_HORS_GROUPE = "(hors groupe)"


def _largeur_modale(lignes: Sequence[Noeud]) -> int:
    comptes: dict[int, int] = {}
    for ligne in lignes:
        n = len([c for c in ligne.enfants if c.tag in ("td", "th")])
        if n > 2:
            comptes[n] = comptes.get(n, 0) + 1
    if not comptes:
        return 0
    return max(comptes.items(), key=lambda kv: kv[1])[0]


def _cellules(ligne: Noeud) -> list[str]:
    return [c.texte_total() for c in ligne.enfants if c.tag in ("td", "th")]


def _a_une_facture(ligne: Noeud, profil: ProfilEditeur) -> bool:
    return any(
        profil.marqueur_lien in (a.attrs.get("href") or "")
        for a in ligne.descendants("a")
    )


def lire_depenses(
    html: str,
    profil: ProfilEditeur,
    passage_id: str,
    *,
    cellules_max_groupe: int = 2,
) -> dict[str, Any]:
    racine = analyser(html)
    cloture = CLOTURE_CONSTATEE
    for noeud in racine.descendants():
        classe = (noeud.attrs.get("class") or "").lower()
        if any(m in classe for m in profil.marqueurs_pagination):
            cloture = CLOTURE_AUCUNE
            break

    cle_charge = CLE_HORS_GROUPE
    pieces: list[dict[str, str]] = []
    liens: list[dict[str, str]] = []
    vues: set[str] = set()
    par_rubrique: dict[str, int] = {}
    rang = 0
    ignorees = 0

    lignes = list(racine.descendants("tr"))
    largeur = _largeur_modale(lignes)

    for ligne in lignes:
        cellules = _cellules(ligne)
        porte_facture = _a_une_facture(ligne, profil)

        if not porte_facture and len(cellules) <= cellules_max_groupe:
            texte = " ".join(c for c in cellules if c).strip()
            if texte:
                cle_charge = texte
            continue

        if largeur and len(cellules) != largeur:
            ignorees += 1
            continue

        colonnes = [c.strip() for c in cellules if c.strip()]
        if not colonnes:
            continue

        cle = SEPARATEUR_EMPLACEMENT.join([cle_charge, *colonnes])
        par_rubrique[cle_charge] = par_rubrique.get(cle_charge, 0) + 1

        liens.append(
            {
                "passage_id": passage_id,
                "cle_charge": cle_charge,
                "emplacement": cle,
                "colonnes": " | ".join(colonnes),
                "a_une_facture": "oui" if porte_facture else "non",
                "provenance": PROVENANCE_SYNDIC,
                "origine": ORIGINE_EXTRAIT,
            }
        )

        if not porte_facture or cle in vues:
            continue
        vues.add(cle)
        pieces.append(
            {
                "passage_id": passage_id,
                "rubrique_code": cle_charge,
                "rang": str(rang),
                "groupe": colonnes[0] if colonnes else "",
                "libelle": " | ".join(colonnes[1:]) if len(colonnes) > 1 else colonnes[0],
                "emplacement": cle,
                "emplacement_qualite": EMPLACEMENT_QUALIFIE,
                "nom_serveur": "",
                "empreinte": "",
                "contenu_etat": CONTENU_NON_VERIFIE,
                "doc_id": "",
                "origine": ORIGINE_EXTRAIT,
            }
        )
        rang += 1

    rubriques = [
        {
            "passage_id": passage_id,
            "rubrique_code": code,
            "rubrique_libelle": code,
            "etat": RUBRIQUE_PARCOURUE,
            "cloture": cloture,
            "nb_pieces": str(nb),
            "motif": "",
            "doc_id": "",
            "origine": ORIGINE_EXTRAIT,
        }
        for code, nb in sorted(par_rubrique.items())
    ]
    return {
        "rubriques": rubriques,
        "pieces": pieces,
        "liens": liens,
        "lignes_ignorees": ignorees,
        "largeur_donnees": largeur,
    }


def lignes_sans_facture(liens: Sequence[dict[str, str]]) -> list[dict[str, str]]:
    return [lien for lien in liens if lien.get("a_une_facture") != "oui"]
