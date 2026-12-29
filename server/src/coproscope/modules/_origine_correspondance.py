from __future__ import annotations

import re
from dataclasses import replace

from ..core.magasins_a_version import fichier_coproprietaires as mise_a_niveau
from ..core.origine import (ETAT_D_UNE_LECTURE, NON_DIT, Affirmant, Appui, Etat, OrigineLue, OrigineRefusee,
                            Validation)
from ..greffons import gestes as greffons
from ..vault import gouvernance_store as magasin
from . import _actes_vocabulaire as actes
from . import _extranet_depenses as depenses
from . import _personnes_schema as personnes
from . import _suivis_schema as suivis
from . import carte_des_mots as carte
from .ancres import vocabulaire as ancres
from .fichier_coproprietaires import rubriques_de_la_liste as rubriques
from .tickets import propositions
from .tickets import schema as tickets

_UNE_PERSONNE = Validation()


def _lue(affirmant=NON_DIT, moyen=NON_DIT, etat=NON_DIT, validation=NON_DIT, endroit="", absence="",
         protegee=NON_DIT) -> OrigineLue:
    return OrigineLue(affirmant=affirmant, moyen=moyen, etat=etat, validation=validation, endroit=endroit,
                      absence=absence, protegee=protegee)


def _piece(etat=ETAT_D_UNE_LECTURE, moyen=NON_DIT, endroit="") -> OrigineLue:
    return _lue(Affirmant.PIECE, moyen, etat, None, endroit)


def _personne(moyen=NON_DIT, etat=NON_DIT) -> OrigineLue:
    return _lue(Affirmant.PERSONNE, moyen, etat, _UNE_PERSONNE)


def _regle(etat=NON_DIT, moyen=NON_DIT) -> OrigineLue:
    return _lue(Affirmant.REGLE, moyen, etat, None)


_REPRISE = _lue(moyen="reprise_des_registres")

VOCABULAIRES: dict[str, dict[str, OrigineLue]] = {
    "gouvernance": {
        magasin.ORIGINE_EXTRAIT: _lue(protegee=False),
        magasin.ORIGINE_CORRIGE: _lue(protegee=True),
    },
    "fichier_coproprietaires": {
        magasin.ORIGINE_EXTRAIT: _lue(protegee=False),
        magasin.ORIGINE_CORRIGE: _lue(protegee=True),
        "IMPORTE": _lue(moyen="import_de_fichier", protegee=True),
    },
    "niveaux": {
        "lu": _piece(Etat.PROPOSE, "lecture_automatique"),
        "saisi": _personne("saisie", Etat.RETENU),
        "confirme": _personne("confirmation", Etat.RETENU),
        "contredit": _personne(etat=Etat.CONTREDIT),
    },
    "liens": {
        actes.PROV_SYNDIC: _piece(),
        actes.PROV_CALCUL: _regle(Etat.PROPOSE),
        actes.PROV_CONFIRME: _personne("confirmation", Etat.RETENU),
        actes.PROV_CONTREDIT: _personne("geste", Etat.CONTREDIT),
        actes.PROV_POSE: _personne("geste", Etat.RETENU),
        actes.PROV_DEFAIT: _personne("geste", Etat.ANNULE),
        actes.PROV_REFUSE: _personne("geste", Etat.CONTREDIT),
    },
    "ancres": {
        ancres.PROVENANCE_LUE: _piece(moyen="lecture_automatique"),
        ancres.PROVENANCE_RATTACHEE: _regle(moyen="rattachement_automatique"),
        ancres.PROVENANCE_PERSONNE: _personne(),
    },
    "tickets_liens": {
        "pose": _personne("geste", Etat.RETENU),
        "propose": _regle(Etat.PROPOSE),
        "confirme": _personne("confirmation", Etat.RETENU),
        "refuse": _personne("geste", Etat.CONTREDIT),
        "defait": _personne("geste", Etat.ANNULE),
        "migration": _REPRISE,
    },
    "tickets_naissance": {"geste": _personne("geste"), "migration": _REPRISE},
    "tickets_source": {tickets.SOURCE_SAISIE: _lue(), tickets.SOURCE_REGISTRE: _REPRISE},
    "auteur_du_geste": {
        tickets.AUTEUR_PAR_DEFAUT: _personne(),
        tickets.AUTEUR_DE_LA_REPRISE: _REPRISE,
        tickets.AUTEUR_DE_LA_DECLARATION: _regle(moyen="declaration_initiale"),
        propositions.AUTEUR_REGLE: _regle(moyen="rattachement_automatique"),
        mise_a_niveau.AUTEUR: _REPRISE,
    },
    "notes": {
        actes.PAR_PERSONNE: _personne("saisie"),
        actes.PAR_MACHINE: _regle(),
        actes.PAR_IA: _lue(Affirmant.ASSISTANT),
    },
    "affirmation_lue": {
        **{valeur: _piece(endroit=valeur) for valeur in (
            actes.SOURCE_CORPS, actes.SOURCE_ORDRE_DU_JOUR, actes.SOURCE_DEVIS_LIE, actes.SOURCE_ANNEXE)},
        **{valeur: _lue(absence=valeur) for valeur in (actes.SOURCE_ABSENTE, actes.SOURCE_ILLISIBLE)},
    },
    "entites": {personnes.SOURCE_LISTE: _lue(), personnes.SOURCE_HUMAINE: _lue()},
    "suivis_provenance": {suivis.PROVENANCE_IMPORT: _lue(moyen="import_de_fichier")},
    "suivis_source": {suivis.SOURCE_SAISIE: _lue()},
    "suivis_garant": {suivis.GARANT_PERSONNE: _personne(), suivis.GARANT_MACHINE: _regle(Etat.PROPOSE)},
    "silences": {"import_fichier": _lue(moyen="import_de_fichier"), "import_cles": _lue(moyen="import_de_fichier"),
                 "geste": _personne("geste")},
    "greffons": {greffons.AUTEUR_LOCAL: _personne("geste")},
    "comptes_de_la_liste": {rubriques.ORIGINE_DES_COMPTES: _regle()},
    "extranet_depenses": {depenses.PROVENANCE_SYNDIC: _piece()},
    "carte_des_mots": {
        carte.ORIGINE_COUCHE_DE_TEXTE: _piece(moyen="couche_de_texte"),
        carte.ORIGINE_OCR: _piece(moyen="ocr"),
        carte.ORIGINE_AUCUNE: _lue(),
    },
}


_MOTIF = re.compile(
    r"(?:^|_)(origines?|origins?|provenances?|auteurs?|authors?|par|sources?|ecrivains?|garants?|affirmants?|assertions?"
    r"|actors?|acteurs?|declarants?|signataires?|createurs?|emetteurs?)(?:_|$)")


def dit_une_origine(colonne: str) -> bool:
    return bool(_MOTIF.search(colonne))


def _colonnes(base: str, vocabulaire: str, colonne: str, *tables: str) -> dict[tuple[str, str, str], str]:
    return {(base, table, colonne): vocabulaire for table in tables}


_G, _F = "gouvernance", "fichier_coproprietaires"

SANS_COLONNE = frozenset({"extranet_depenses", "carte_des_mots", "comptes_de_la_liste"})

COLONNES: dict[tuple[str, str, str], str] = {
    **_colonnes(_G, "gouvernance", "origine",
                "actes_autorisation", "annuaire_decisions", "attributs_acte", "candidats_personnes", "convocations",
                "corbeille_pieces", "declarations_ag", "devis_cites", "documents_pseudonymes", "dossiers_choix",
                "dossiers_decision", "dossiers_depense", "dossiers_retraits", "extranet_passages",
                "extranet_pieces", "extranet_rubriques", "liens_gouvernance", "liens_personnes", "lisibilite_decisions",
                "lots_copropriete", "notes_de_sujet", "operations_comptes", "personnes", "rattachements_lot",
                "resolutions", "traces_controle"),
    **_colonnes(_F, "fichier_coproprietaires", "origine",
                "cles_etats", "cles_repartition", "contacts_urgence", "coordonnees", "fins", "lectures_cles",
                "lectures_cles_portees", "liens_personnes", "lots", "lots_copropriete", "lots_etats",
                "membres_collectif", "mots_des_niveaux", "mutations", "mutations_etats", "occupations", "personnes",
                "personnes_etats", "preferences_etats", "rattachements_lot", "silences", "usages_coordonnees"),
    **_colonnes(_F, "niveaux", "assertion", "mots_des_niveaux"),
    **_colonnes(_F, "silences", "ecrivain", "silences"),
    **_colonnes(_G, "liens", "provenance", "liens_gouvernance", "attributs_acte"),
    **_colonnes(_G, "ancres", "provenance", "ancres", "ancres_liens", "ancres_sources"),
    **_colonnes(_G, "tickets_liens", "provenance", "ticket_liens"),
    **_colonnes(_G, "tickets_naissance", "provenance", "tickets"),
    **_colonnes(_G, "tickets_source", "source", "ticket_journal"),
    **_colonnes(_G, "auteur_du_geste", "auteur",
                "corbeille_pieces", "dossiers_choix", "dossiers_decision", "dossiers_retraits", "liens_gouvernance",
                "notes_de_sujet", "operations_comptes", "ticket_journal", "ticket_liens", "traces_controle"),
    **_colonnes(_G, "notes", "par", "notes_de_sujet"),
    **_colonnes(_G, "affirmation_lue", "montant_source", "actes_autorisation"),
    **_colonnes(_G, "affirmation_lue", "entreprise_source", "actes_autorisation"),
    **_colonnes(_G, "entites", "source", "personnes", "rattachements_lot"),
    **_colonnes(_G, "suivis_provenance", "provenance", "suivis"),
    **_colonnes(_G, "suivis_source", "source_doc_id", "suivi_evenements"),
    **_colonnes(_G, "suivis_garant", "garant", "suivi_evenements"),
    **_colonnes("greffons", "greffons", "auteur", "greffons_gestes"),
}

def _objets(base: str, colonne: str, *tables: str) -> dict[tuple[str, str, str], str]:
    return {(base, table, colonne): "désigne un objet, une clé ou un texte lu" for table in tables}


PAS_UNE_ORIGINE: dict[tuple[str, str, str], str] = {
    (_G, "ancres_sources", "source"): "désigne la pièce ou l'ancre lue",
    (_G, "documents_pseudonymes", "depose_par_pseudo"): "qui a déposé la pièce, pas qui affirme la ligne",
    (_G, "documents_pseudonymes", "depose_par_utilisateur"): "qui a déposé la pièce, pas qui affirme la ligne",
    (_G, "suivi_evenements", "acteur"): "qui a agi dans le fait raconté ; la ligne a son garant",
    (_G, "ticket_import_oui", "auteur"): "la personne qui a dit oui à la reprise",
    (_F, "transactions", "auteur"): "le rôle qui écrit la transaction ; l'origine est dans chaque ligne",
    (_F, "usages_coordonnees", "declare_par_interesse"): "oui, non, inconnu ; l'origine est dans la colonne origine",
    ("coffre", "request_actions", "actor_role"): "le rôle de qui agit sur la demande",
    **_objets(_F, "source_id",
              "annulations", "cles_etats", "cles_repartition", "contacts_urgence", "coordonnees", "fins", "lectures_cles",
              "lectures_cles_portees", "liens_personnes", "lots", "lots_copropriete", "lots_etats", "membres_collectif",
              "mots_des_niveaux", "mutations", "mutations_etats", "occupations", "personnes", "personnes_etats",
              "preferences_etats", "rattachements_lot", "refs", "silences", "sources", "sources_etats",
              "usages_coordonnees"),
    **_objets(_G, "genre_source", "ancres_sources"),
    **_objets(_G, "ligne_source", "ancres_sources"),
    **_objets(_G, "cree_par_ligne", "interlocuteurs", "ticket_elements", "tickets"),
    **_objets(_G, "source_id", "liens_gouvernance", "ticket_liens"),
    **_objets(_G, "source_kind", "liens_gouvernance", "ticket_liens"),
    **_objets(_G, "personne_source", "liens_personnes"),
    **_objets(_G, "nom_source", "personnes"),
    **_objets(_G, "prenom_source", "personnes"),
    **_objets(_G, "cle_source", "suivis"),
    **_objets(_G, "ticket_origine", "ticket_elements"),
    **_objets(_G, "identifiant_source", "ticket_import_trace"),
    **_objets("coffre", "source_event_ids_json",
              "actions", "comments", "expected_pieces", "exports", "plugin_runs", "points", "privacy_reviews",
              "proof_capsules", "proofs", "requests"),
    **_objets("coffre", "source_module", "actions", "object_event_sources"),
    **_objets("coffre", "source_ref", "actions"),
    **_objets("coffre", "source_sha256", "document_versions", "documents", "source_import_map"),
    **_objets("coffre", "source_object_ids_json", "exports"),
    **_objets("coffre", "source_of_truth", "exports"),
    **_objets("coffre", "source_id", "object_links"),
    **_objets("coffre", "source_kind", "object_links", "source_import_map"),
    **_objets("coffre", "source_proof_ids_json", "proof_capsules"),
    **_objets("coffre", "source_document_id", "proofs"),
    **_objets("coffre", "source_version_id", "proofs"),
    **_objets("coffre", "source_file", "source_import_map"),
    **_objets("coffre", "source_row_id", "source_import_map"),
    **_objets("coffre", "author_key_id", "event_log", "identities", "status_observations"),
    **_objets("coffre_local", "source_sha256", "document_versions", "documents"),
    **_objets("coffre_local", "author_key_id", "devices", "members"),
}


_QUI = ("par", "provenance", "assertion", "garant", "ecrivain")
_MARQUE = "origine"
_AUTEURS_MACHINE = (tickets.AUTEUR_DE_LA_DECLARATION, tickets.AUTEUR_DE_LA_REPRISE, propositions.AUTEUR_REGLE)
AUTEURS_ECARTES: dict[tuple[str, str], str] = {
    ("core/classement_etabli.py", "AUTEUR_NON_IDENTIFIE"):
        "la phrase d'une absence dans la colonne d'un registre CSV ; sans forme d'identifiant, elle se lirait « non dit »",
    ("modules/fichier_coproprietaires/export_ecriture.py", "AUTEUR_A_BLANC"):
        "le rôle d'un essai en mémoire, qui ne s'écrit nulle part",
}


def _valeur(vocabulaire: str, valeur: str) -> OrigineLue:
    try:
        return VOCABULAIRES[vocabulaire][valeur]
    except KeyError:
        raise OrigineRefusee("sans_correspondance", f"valeur non déclarée dans le vocabulaire {vocabulaire}") from None


def _auteur(vocabulaire: str, auteur: str) -> OrigineLue:
    if auteur in _AUTEURS_MACHINE:
        return VOCABULAIRES["auteur_du_geste"][auteur]
    if auteur in VOCABULAIRES[vocabulaire]:
        return VOCABULAIRES[vocabulaire][auteur]
    validation = _validation(auteur)
    return _lue() if validation.personne is None else replace(_personne(), validation=validation)


def _validation(auteur: str) -> Validation:
    try:
        return Validation(auteur)
    except OrigineRefusee:
        return Validation()


def _affirmation(voc: dict[str, str], ligne, champ: str) -> OrigineLue:
    auteur = (ligne.get("auteur") or "") if "auteur" in voc else ""
    if auteur in _AUTEURS_MACHINE:
        return _auteur(voc["auteur"], auteur)
    for colonne in ((f"{champ}_source",) if champ else _QUI):
        if colonne in voc and ligne.get(colonne):
            lue = _valeur(voc[colonne], ligne[colonne])
            if lue.affirmant is Affirmant.PERSONNE and auteur and auteur != tickets.AUTEUR_PAR_DEFAUT:
                lue = replace(lue, validation=_validation(auteur))
            return lue
    return _auteur(voc["auteur"], auteur) if auteur else _lue()


def _piece_de_la_ligne(base: str, ligne: dict) -> tuple[object, str]:
    if "doc_id" in ligne:
        return ligne["doc_id"] or "", ligne.get("ancre") or ""
    if base == _F and "source_id" in ligne:
        return ligne["source_id"] or "", ""
    if ligne.get("genre_source") == ancres.GENRE_SOURCE_DOCUMENT:
        return ligne.get("source") or "", ""
    if "source_doc_id" in ligne:
        piece = ligne["source_doc_id"] or ""
        return "" if piece == suivis.SOURCE_SAISIE else piece, ""
    return None, ""


def _avec_appui(base: str, ligne: dict, lue: OrigineLue) -> OrigineLue:
    piece, endroit = _piece_de_la_ligne(base, ligne)
    if piece is None or lue.absence:
        return lue
    if not piece:
        sans = replace(lue, appuis=())
        return replace(sans, affirmant=NON_DIT, moyen=NON_DIT) if lue.affirmant is Affirmant.PIECE else sans
    page = str(ligne.get("page") or "")
    numero = int(page) if page.isdigit() and int(page) >= 1 else None
    return replace(lue, appuis=(Appui(str(piece), numero, endroit or lue.endroit),))


_RETRAITS = {
    "operations_comptes": ("etat", actes.ETAT_OPERATION_RETIREE),
    "notes_de_sujet": ("etat", actes.ETAT_NOTE_RETIREE),
    "traces_controle": ("statut", actes.STATUT_RETIRE),
}


def lire_ligne(base: str, table: str, ligne, champ: str = "") -> OrigineLue:
    ligne = {colonne: ligne[colonne] for colonne in ligne.keys()}
    voc = {colonne: v for (b, t, colonne), v in COLONNES.items() if (b, t) == (base, table)}
    if not voc or (champ and f"{champ}_source" not in voc):
        raise OrigineRefusee("sans_correspondance", "table ou champ sans correspondance")
    lue = _affirmation(voc, ligne, champ)
    if _MARQUE in voc:
        lue = replace(lue, protegee=_valeur(voc[_MARQUE], ligne.get(_MARQUE) or "").protegee)
    colonne, retiree = _RETRAITS.get(table, ("", ""))
    if colonne and ligne.get(colonne) == retiree:
        lue = replace(lue, etat=Etat.ANNULE)
    return _avec_appui(base, ligne, lue)
