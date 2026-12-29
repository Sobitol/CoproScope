# -*- coding: utf-8 -*-
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from ...core import commandes_communes as communes

SIGNES = {"@": "note.mention", "+": "note.boucle", "^": "note.lieu", "!": "note.intervention", "€": "note.affectation",
          "&": "note.document", "%": "note.demande", "/": "note.commandes"}
VUE_ENTREPRISES = "note.entreprise"

PASSAGE_SEUL = "passage"
PIECES_ATTENDUES = "pieces_attendues"
ENTREPRISE = "entreprise"


@dataclass(frozen=True)
class Intervention:
    code: str
    nom: str
    detail: str
    mots: str
    effet: str = PASSAGE_SEUL
    passage: str = ""

    def texte_du_passage(self) -> str:
        return self.passage or self.nom


INTERVENTIONS: tuple[Intervention, ...] = (
    Intervention("urgent", "Travaux urgents", "Propose devis, facture et rapport d'intervention",
                 "réparation urgente urgence", PIECES_ATTENDUES),
    Intervention("intervenir", "Faire intervenir une entreprise", "Écrit « faire intervenir », puis propose les entreprises connues",
                 "intervenir entreprise artisan prestataire réparateur", ENTREPRISE, "faire intervenir"),
    Intervention("commences", "Travaux commencés", "Écrit « travaux commencés » dans la note ; le ticket ne change pas",
                 "commencer commencement début", PASSAGE_SEUL, "travaux commencés"),
    Intervention("clore", "Clore l'incident", "Écrit « incident clos » dans la note ; la clôture du ticket reste « Clore… » de la fiche",
                 "clôturer fermer réparé résolu", PASSAGE_SEUL, "incident clos"),
)
INTERVENTION_PAR_CODE = {i.code: i for i in INTERVENTIONS}

PIECES_DES_TRAVAUX_URGENTS = ("devis", "facture", "rapport")


@dataclass(frozen=True)
class Nature:

    code: str
    nom: str
    un: str
    plusieurs: str
    mots: str = ""

    def dit(self, nombre: int) -> str:
        return self.un if nombre == 1 else "%d %s" % (nombre, self.plusieurs)


NATURES: tuple[Nature, ...] = (
    Nature("devis", "devis", "un devis", "devis", "chiffrage proposition"),
    Nature("facture", "facture", "une facture", "factures", "règlement paiement"),
    Nature("rapport", "rapport d'intervention", "un rapport d'intervention", "rapports d'intervention", "compte rendu"),
    Nature("livraison", "preuve de livraison", "une preuve de livraison", "preuves de livraison", "bon de livraison"),
    Nature("reception", "PV de réception", "un PV de réception", "PV de réception", "procès-verbal réception travaux"),
    Nature("justificatif", "justificatif", "un autre justificatif", "autres justificatifs", "pièce justificative"),
)
NATURE_PAR_CODE = {n.code: n for n in NATURES}

COMMANDES_QUI_ECRIVENT = {"clore_l_incident": "clore"}


MOTS_DES_RELATIONS = {"concerne": "Concerné", "concerne_le_lot": "Lot concerné", "a_dans_la_boucle": "Dans la boucle",
                      "depense_supportee_par": "Supporte la dépense"}


def liens_par_signe() -> dict[str, dict[str, str]]:
    from . import gestes_liens
    return {signe: {genre: MOTS_DES_RELATIONS[relation] for genre, relation in genres.items()}
            for signe, genres in gestes_liens.RELATIONS_PAR_SIGNE.items()}


def donnees_de_la_page() -> dict[str, Any]:
    return {
        "signes": dict(SIGNES),
        "vues": {"commandes": SIGNES["/"], "intervention": SIGNES["!"], "demande": SIGNES["%"], "document": SIGNES["&"],
                 "entreprise": VUE_ENTREPRISES, "mention": SIGNES["@"], "boucle": SIGNES["+"], "lieu": SIGNES["^"],
                 "affectation": SIGNES["€"]},
        "liens": liens_par_signe(),
        "interventions": [{"code": i.code, "nom": i.nom, "effet": i.effet, "passage": i.texte_du_passage()} for i in INTERVENTIONS],
        "natures": [{"code": n.code, "nom": n.nom, "un": n.un, "plusieurs": n.plusieurs} for n in NATURES],
        "pieces_urgentes": list(PIECES_DES_TRAVAUX_URGENTS),
        "commandes": [c.en_json(communes.NOTE) for c in communes.pour(communes.NOTE)],
        "commandes_qui_ecrivent": {cmd: INTERVENTION_PAR_CODE[code].texte_du_passage() for cmd, code in COMMANDES_QUI_ECRIVENT.items()},
    }
