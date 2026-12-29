# -*- coding: utf-8 -*-
from __future__ import annotations

REGLE = "ancres-v1"

PROVENANCE_LUE = "lue_par_la_machine"
PROVENANCE_RATTACHEE = "rattachee_par_la_machine"
PROVENANCE_PERSONNE = "creee_par_une_personne"
PROVENANCES = (PROVENANCE_LUE, PROVENANCE_RATTACHEE, PROVENANCE_PERSONNE)
PROVENANCES_ECRITES_PAR_LA_MACHINE = (PROVENANCE_LUE, PROVENANCE_RATTACHEE)

GENRE_ASSEMBLEE = "assemblee"
GENRE_RESOLUTION = "resolution"
GENRE_ACTE = "acte"
GENRE_LIGNE_DEPENSE = "ligne_depense"
GENRE_DOSSIER = "dossier"
PREFIXES = {
    GENRE_ASSEMBLEE: "ASM-",
    GENRE_RESOLUTION: "RSL-",
    GENRE_ACTE: "AUT-",
    GENRE_LIGNE_DEPENSE: "LDP-",
    GENRE_DOSSIER: "DOS-",
}
GENRES_OBJET = tuple(PREFIXES)

GENRE_SOURCE_DOCUMENT = "document"
GENRE_SOURCE_ANCRE = "ancre"
GENRES_SOURCE = (GENRE_SOURCE_DOCUMENT, GENRE_SOURCE_ANCRE)

ISSUE_AUCUNE = ""
ISSUE_NEUVE = "neuve"
ISSUE_RATTACHEE = "rattachee"
ISSUE_REFUSEE = "refusee"
ISSUES = (ISSUE_AUCUNE, ISSUE_NEUVE, ISSUE_RATTACHEE, ISSUE_REFUSEE)

RAISONS: dict[str, str] = {
    "": "",
    "premiere_lecture": "premier document lu pour cette séance",
    "date_non_lue": "non rattachée : le jour de la séance n'est pas lu",
    "date_incomplete": "non rattachée : le jour de la séance n'est pas complet",
    "concordance": "rattachée : le jour de la séance est le même et rien ne la contredit",
    "deux_candidats": "refusée : plusieurs assemblées possibles ce jour-là",
    "role_deja_present": "refusée : un document du même rôle est déjà rattaché à l'assemblée de ce jour",
    "heure_differente": "refusée : l'heure lue n'est pas la même",
    "nature_differente": "refusée : la nature de l'assemblée lue n'est pas la même",
    "numero_vote_hors_ordre_du_jour": "refusée : un numéro voté manque à l'ordre du jour lu",
    "conflit_dans_le_groupe": "refusée : un autre document du même jour la contredit",
    "cle_disputee_dans_le_document":
        "refusée : le même numéro est lu plusieurs fois dans le document, le sous-numéro n'est peut-être pas lu",
    "numero_deduit": "non établie : le numéro vient du rang de la ligne, pas d'un numéro lu",
}
RELATION_MEME_LIGNE = "meme_ligne_autre_version"
RELATIONS = (RELATION_MEME_LIGNE,)

ANCIEN_AG_ID = "ag_id"
ANCIEN_RESOLUTION_ID = "resolution_id"
ANCIEN_ACTE_ID = "acte_id"
ANCIEN_STATEMENT_LINE_ID = "statement_line_id"
ANCIENS_GENRES = (ANCIEN_AG_ID, ANCIEN_RESOLUTION_ID, ANCIEN_ACTE_ID, ANCIEN_STATEMENT_LINE_ID)
