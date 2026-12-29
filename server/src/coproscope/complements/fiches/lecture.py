# -*- coding: utf-8 -*-
from __future__ import annotations

from ..fiche import AVenir, Fiche
from ..reconnaissance import par_outil_json

FICHE = Fiche(
    identifiant="lecture",
    nom="Lire les pièces scannées",
    phrase="Lire un vieux règlement scanné ou une facture photographiée. Tout se fait sur ce poste.",
    editeur="Projet Tesseract",
    licence="Apache 2.0 ; des bibliothèques jointes sous d'autres licences libres, dont LGPL et GPL",
    source="https://github.com/tesseract-ocr/tesseract/releases",
    poids="25 Mo sur le disque, 9 Mo compressés, français compris",
    reconnaitre=par_outil_json("tesseract", "outils_de_lecture/tesseract"),
    dossier="tesseract",
    voie=AVenir("L'outil ne se télécharge pas encore à part : relancez l'installation de CoproScope."),
)
