# -*- coding: utf-8 -*-
from __future__ import annotations

RELATIONS_MONTREES: dict[str, str] = {
    "regroupe_dans": "regroupé dans", "regle_par": "réglé par", "lie_a": "lié à",
    "decision_de": "décision d'assemblée citée", "concerne_le_lot": "concerne le lot",
    "intervient": "intervient dans ce ticket", "cite": "cité dans ce ticket",
    "concerne": "concernée", "a_dans_la_boucle": "dans la boucle", "depense_supportee_par": "supporte la dépense",
}
MOTS_DE_L_HISTORIQUE: dict[str, dict[str, str]] = {
    "concerne": {"lien_ajoute": "Personne concernée", "lien_retire": "Plus concernée"},
    "a_dans_la_boucle": {"lien_ajoute": "Ajouté à la boucle", "lien_retire": "Retiré de la boucle"},
    "depense_supportee_par": {"lien_ajoute": "Supporte la dépense", "lien_retire": "Ne supporte plus la dépense"},
}
RELATIONS_LUES_AILLEURS: dict[str, str] = {
    "apporte_la_piece": "Pièces", "signale": "Boucle", "repond_a": "Boucle", "informe": "Boucle",
    "franchit_l_etape": "Tâches",
}
RELATIONS_DU_RETRAIT_A_PART = ("regroupe_dans", "apporte_la_piece")
