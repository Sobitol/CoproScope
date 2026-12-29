# -*- coding: utf-8 -*-
from __future__ import annotations

import csv
import json
import os
import re
import stat
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path, PureWindowsPath
from typing import Any

from .common import InstanceConfig
from .mode_ia import NATURE_INVENTEE, nature_de_l_instance

FICHIER_D_INSTANCE = "instance.yml"

NON_INVENTEE = "non_inventee"
SORT_DU_DOSSIER = "sort_du_dossier"
IDENTIFIANT_INVALIDE = "identifiant_invalide"

_A_DEVELOPPER = re.compile(r"^~|%[^%]+%|\$\{")
_A_DISTANCE = re.compile(r"^(?:[\\/]{2}|[\\/]\?\?)")
_DISQUE_LONG = re.compile(r"^\\\\\?\\(?=[A-Za-z]:)")


def motif_de_refus_pour_une_ia(dossier: Path) -> str | None:
    try:
        dossier = Path(dossier).resolve()
        if nature_de_l_instance(dossier) != NATURE_INVENTEE:
            return NON_INVENTEE
        fichier = dossier / FICHIER_D_INSTANCE
        if fichier.resolve() != fichier:
            return SORT_DU_DOSSIER
        contenu = json.loads(fichier.read_text(encoding="utf-8-sig"))
        return _motif_du_contenu(dossier, InstanceConfig(path=fichier, payload=contenu), contenu)
    except (OSError, ValueError, TypeError, RuntimeError, RecursionError, csv.Error):
        return SORT_DU_DOSSIER


def _motif_du_contenu(dossier: Path, config: InstanceConfig, contenu: dict[str, Any]) -> str | None:
    if any(_texte_qui_sort(dossier, config, texte) for texte in _textes(contenu)):
        return SORT_DU_DOSSIER
    registres = list(_registres_nommes(config, contenu))
    if any(_porte_un_flux(registre) for registre in registres):
        return SORT_DU_DOSSIER
    return _motif_des_fichiers(dossier, config, registres)


def _motif_des_fichiers(dossier: Path, config: InstanceConfig, registres: list[Path]) -> str | None:
    for entree in _fichiers_sans_sortir(dossier):
        if entree is None:
            return SORT_DU_DOSSIER
        if entree.suffix.lower() == ".csv":
            registres.append(entree)
    base = _espace_de_travail(config)
    if any(registre.is_file() and _registre_qui_sort(dossier, base, registre) for registre in registres):
        return SORT_DU_DOSSIER
    return IDENTIFIANT_INVALIDE if _piece_mal_nommee(config) else None


_IDENTIFIANT = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,127}")


def est_un_identifiant_de_piece(valeur: object) -> bool:
    return isinstance(valeur, str) and _IDENTIFIANT.fullmatch(valeur) is not None


def est_a_distance(texte: str) -> bool:
    return bool(_A_DISTANCE.match(texte))


def ia_peut_voir(dossier: Path) -> bool:
    return motif_de_refus_pour_une_ia(dossier) is None


def _textes(valeur: Any) -> Iterator[str]:
    if isinstance(valeur, str):
        yield valeur
    elif isinstance(valeur, dict):
        for element in valeur.values():
            yield from _textes(element)
    elif isinstance(valeur, list):
        for element in valeur:
            yield from _textes(element)


def _hors(dossier: Path, chemin: Path) -> bool:
    return not chemin.resolve().is_relative_to(dossier)


def _texte_qui_sort(dossier: Path, config: InstanceConfig, texte: str) -> bool:
    if est_a_distance(texte) or _A_DEVELOPPER.search(texte):
        return True
    chemin = config.resolve_path(texte)
    return chemin is not None and _hors(dossier, chemin)


def _registres_nommes(config: InstanceConfig, contenu: dict[str, Any]) -> Iterator[Path]:
    for section in ("registres", "registers"):
        for valeur in _textes(contenu.get(section)):
            chemin = config.resolve_path(valeur)
            if chemin is not None:
                yield chemin


def _porte_un_flux(chemin: Path) -> bool:
    return any(":" in partie for partie in chemin.parts[1:])


def _espace_de_travail(config: InstanceConfig) -> Path:
    try:
        return config.root("workspace")
    except KeyError:
        return config.instance_root


def _est_un_renvoi(entree: os.DirEntry) -> bool:
    attributs = getattr(entree.stat(follow_symlinks=False), "st_file_attributes", 0)
    return entree.is_symlink() or bool(attributs & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0))


def _cible_du_renvoi(chemin: str) -> str | None:
    try:
        ecrite = _DISQUE_LONG.sub("", os.readlink(chemin))
    except (OSError, ValueError):
        return os.path.realpath(chemin)
    if est_a_distance(ecrite):
        return None
    return os.path.normpath(os.path.join(os.path.dirname(chemin), ecrite))


def _fichiers_sans_sortir(dossier: Path) -> Iterator[Path | None]:
    a_voir = [str(dossier)]
    while a_voir:
        with os.scandir(a_voir.pop()) as entrees:
            for entree in entrees:
                if _est_un_renvoi(entree):
                    cible = _cible_du_renvoi(entree.path)
                    if cible is None or not Path(os.path.normcase(cible)).is_relative_to(os.path.normcase(dossier)):
                        yield None
                        return
                    if os.path.normcase(cible) != os.path.normcase(entree.path):
                        continue
                if entree.is_dir(follow_symlinks=False):
                    a_voir.append(entree.path)
                else:
                    yield Path(entree.path)


def _piece_mal_nommee(config: InstanceConfig) -> bool:
    try:
        registre = config.register("documents")
    except KeyError:
        return False
    if not registre.is_file():
        return False
    with registre.open("r", encoding="utf-8-sig", errors="replace", newline="") as flux:
        return any(_ligne_mal_nommee(ligne) for ligne in csv.DictReader(flux))


def _ligne_mal_nommee(ligne: dict[str, str]) -> bool:
    identifiant = ligne.get("doc_id")
    if identifiant and not est_un_identifiant_de_piece(identifiant):
        return True
    return lot_qui_sort(ligne.get("lot") or "")


def lot_qui_sort(lot: str | None) -> bool:
    lot = lot or ""
    chemin = PureWindowsPath(lot)
    return bool(chemin.anchor) or ".." in chemin.parts or ":" in lot


def _registre_qui_sort(dossier: Path, base: Path, registre: Path) -> bool:
    with registre.open("r", encoding="utf-8-sig", errors="replace", newline="") as flux:
        for ligne in csv.DictReader(flux):
            for colonne, valeur in ligne.items():
                if colonne and colonne.strip().lower().endswith("_path") and valeur and (
                        est_a_distance(valeur) or _hors(dossier, base / valeur) or _porte_un_flux(base / valeur)):
                    return True
    return False


RESEAU, PROGRAMME, FICHIER = "le reseau", "un autre programme du poste", "un fichier que la personne emporte"
HORS_COPRO = "le poste, hors du dossier de la copropriete"
SANS_PREUVE = "aucun"


@dataclass(frozen=True)
class Porte:

    cle: str
    quoi: str
    vers: str
    geste: str
    garde: str
    preuve: str
    modules: tuple[str, ...]
    reserve: str = ""
    routes: tuple[str, ...] = ()
    commandes: tuple[str, ...] = ()
    verifiee: bool = False


PORTES: tuple[Porte, ...] = (
    Porte("serveur_d_outils", "ce que les outils rendent a une IA exterieure", PROGRAMME, "`coproscope mcp serve`",
          "core/sorties_du_poste.py:motif_de_refus_pour_une_ia", "test_sorties_du_poste_serveur.py",
          ("mcp/server.py",), verifiee=True),
    Porte("volet_assistant", "la question et le contexte envoyes a l'assistant", RESEAU, "poser une question au volet",
          "ia_scope/relais/service.py:est_inventee", "test_relais_retenues.py",
          ("ia_scope/relais/lancement.py", "ia_scope/relais/groupe.py", "web/relais_ia_route.py"),
          "juge la nature, pas les racines qui sortent du dossier", verifiee=True),
    Porte("ligne_de_commande_ia", "ce qu'une commande imprime a une IA", PROGRAMME, "une IA lance `coproscope`",
          "core/mode_ia.py:decider", "test_mode_ia.py", ("_cli_parts/02_dispatch.py",),
          "ne joue que si le lancement pose la variable du mode IA", verifiee=True),
    Porte("drive_paquet", "un paquet chiffre et l'autorisation Google", RESEAU, "`coproscope drive ...`",
          "modules/gdriveops.py:guard_encrypted_drive_upload_candidate", "test_gdriveops.py",
          ("modules/gdriveops.py", "modules/gdrive_transport.py"),
          commandes=("drive smoke", "drive pull-package")),
    Porte("drive_suivi", "l'etat de la copropriete vers un dossier partage", RESEAU, "`drive watch-once`, `watch-loop`",
          "", SANS_PREUVE, ("modules/drive_watch.py", "modules/drive_instance_sync.py"),
          "ouverte : une cle commune en clair",
          commandes=("drive watch-once", "drive watch-loop")),
    Porte("depot_git_de_la_copropriete", "tout l'historique, en clair", PROGRAMME, "`instance git-init`, diagnostic",
          "", SANS_PREUVE, ("modules/instancegit.py",),
          "ouverte : les exclusions ne citent ni les pieces brutes ni les registres"),
    Porte("export_des_actions", "la liste des actions", FICHIER, "/exports/actions.csv et .md", "", SANS_PREUVE,
          ("web/depot_export.py",), "ouverte : les deux adresses rendent la liste sans passer par un filtre",
          routes=("/exports/actions.csv", "/exports/actions.md")),
    Porte("pack_local", "les registres, rapports, comptes et depots declares", FICHIER, "/exports/local.zip",
          "web/depot_export.py:_trier_les_fichiers", "test_sorties_du_poste_pack.py", ("web/depot_export.py",),
          "les registres emportes portent les noms des fichiers et du texte saisi", routes=("/exports/local.zip",), verifiee=True),
    Porte("passation", "le dossier de passation", FICHIER, "/exports/passation",
          "modules/_passation_exports_parts/02_safety_and_formatting.py:_assert_export_safe", "test_passation_exports.py",
          ("modules/passation_exports.py",),
          routes=("/exports/passation", "/exports/passation.json", "/exports/passation.txt",
                  "/exports/passation/blocages/{blocker_id}")),
    Porte("retours_de_tri", "les retours sur le classement", FICHIER, "/exports/docops-feedback-tri",
          "web/docops_feedback_route.py:_safe_export_value", "test_ui_docops_feedback_route.py",
          ("web/docops_feedback_route.py",),
          routes=("/exports/docops-feedback-tri.csv", "/exports/docops-feedback-tri.json")),
    Porte("annotations_de_recette", "les annotations d'essai", FICHIER, "/exports/recette-annotations",
          "modules/recetteops.py:export_row", "test_ui_recette_mode.py", ("web/recette_mode.py",),
          routes=("/exports/recette-annotations.json", "/exports/recette-annotations.md")),
    Porte("liste_des_coproprietaires", "tous les noms, lots et roles", FICHIER, "/coproprietaires.csv", "", SANS_PREUVE,
          ("web/coproprietaires_view.py",), "ouverte : des noms en clair", routes=("/coproprietaires.csv",)),
    Porte("fichier_des_faits", "tous les noms du registre, en clair", FICHIER, "`coproscope fichier exporter`",
          "modules/fichier_coproprietaires/export_commande.py:_sortie",
          "test_fichier_coproprietaires_exporteur_refus.py",
          ("modules/fichier_coproprietaires/export_commande.py",),
          "s'ecrit au chemin demande, hors depot, copropriete et zone synchronisee", commandes=("fichier exporter",)),
    Porte("strategie", "le document de strategie", FICHIER, "`coproscope strategy export`", "", SANS_PREUVE,
          ("modules/strategy.py",), commandes=("strategy export",)),
    Porte("partage_du_depot", "le sous-ensemble publiable du code", FICHIER, "`coproscope share-export`",
          "core/share.py:audit_repo", "test_pipeline.py", ("core/share.py",), commandes=("share-export",), verifiee=True),
    Porte("export_de_demonstration", "une copropriete fictive publiable", FICHIER, "fabriquer la demonstration",
          "modules/_demoops_parts/02_accounting_outputs.py:_validate_generated_instance", "test_ui_demo.py",
          ("modules/demoops.py",),
          commandes=("demo build",)),
    Porte("drive_synchroniser", "le paquet de la copropriete vers Drive", RESEAU, "`coproscope drive sync-now`", "",
          SANS_PREUVE, ("modules/drive_sync_now.py",),
          "envoie par un service recu en argument : la garde des modules ne le voit pas",
          commandes=("drive sync-now",)),
    Porte("code_de_cle", "le code d'acces du coffre", FICHIER, "`coproscope drive key-export`, ecran Drive", "",
          SANS_PREUVE, ("modules/drive_key_transfer.py", "web/drive_mvp_view.py"), "ouverte : le code ouvre le coffre",
          commandes=("drive key-export", "drive key-import")),
    Porte("remarques", "le texte libre de la personne, l'adresse et le titre de la page", HORS_COPRO,
          "envoyer une remarque", "web/remarques.py:sans_jeton", "test_bulle_remarque.py", ("web/remarques.py",),
          "seul le jeton est retire du texte"),
    Porte("usage_de_l_assistant", "des comptes de questions, par minute", HORS_COPRO, "poser une question au volet",
          "", SANS_PREUVE, ("ia_scope/relais/profil.py",)),
    Porte("essai_d_un_import", "une base entiere des coproprietaires, au dossier temporaire", HORS_COPRO,
          "`coproscope fichier importer` a blanc", "", SANS_PREUVE,
          ("modules/fichier_coproprietaires/import_commande.py", "modules/fichier_coproprietaires/cles_commande.py"),
          "la base reste si le programme est tue"),
    Porte("journal_du_lanceur", "les messages du lanceur", HORS_COPRO, "la variable COPROSCOPE_LAUNCHER_LOG", "",
          SANS_PREUVE, ("executable_app.py",)),
    Porte("jeton_google", "l'autorisation Google, en clair au profil", HORS_COPRO, "`coproscope drive auth`", "",
          SANS_PREUVE, ("modules/gdriveops.py",),
          commandes=("drive auth",)),
    Porte("etat_de_l_epoque_drive", "profil et etats du partage, au profil", HORS_COPRO, "l'ecran Drive", "",
          SANS_PREUVE, ("modules/drive_local_setup.py",)),
    Porte("ancien_registre_en_garde", "l'ancien registre des coproprietaires, noms compris", FICHIER,
          "`coproscope fichier migrer --garde`",
          "modules/fichier_coproprietaires/migration_commande.py:migrer_registre",
          "test_fichier_coproprietaires_migration_commande.py",
          ("modules/fichier_coproprietaires/migration_commande.py",),
          "reste en clair dans le dossier choisi, hors de la copropriete", commandes=("fichier migrer",)),
    Porte("feuille_de_tantiemes", "les lots et leurs tantiemes", FICHIER, "`coproscope fichier feuille-depuis-piece`",
          "extractors/feuille_tantiemes/commande.py:feuille_depuis_piece", "test_feuille_tantiemes_bout_en_bout.py",
          ("extractors/feuille_tantiemes/commande.py",), "identifiants indirects : des numeros de lots",
          commandes=("fichier feuille-depuis-piece",)),
    Porte("coffre_synchronise", "une copie chiffree des fichiers importes, vers le dossier synchronise", RESEAU,
          "`coproscope vault ...`", "", SANS_PREUVE, ("vault/core.py",), "le dossier synchronise est choisi au lancement",
          commandes=("vault init", "vault import", "vault import-audit360-rows", "vault status", "vault verify",
                     "vault snapshot")),
    Porte("lecture_par_modele", "les images des pages d'une copie masquee", PROGRAMME, "`docai enrich --backend qwen_vl`",
          "modules/copie_masquee.py:motif_de_refus", "test_copie_masquee.py", ("modules/docai.py",),
          "un nom trace en courbes ne se voit pas", verifiee=True),
    Porte("audit_pour_le_cloud", "le texte d'une copie masquee, dit envoyable", FICHIER, "`audit360 prepare-anonymized`",
          "modules/copie_masquee.py:motif_de_refus", "test_copie_masquee.py", ("modules/audit360.py",),
          "un nom trace en courbes ne se voit pas", verifiee=True),
    Porte("fiche_version_masquee", "la copie montree comme masquee sur la fiche d'une piece", PROGRAMME,
          "ouvrir la fiche d'une piece", "modules/copie_masquee.py:motif_de_refus", "test_copie_masquee.py",
          ("web/document_viewer.py",), "un nom trace en courbes ne se voit pas", verifiee=True),
    Porte("tesseract", "les pages a lire", PROGRAMME, "lire un document scanne",
          "modules/docai.py:_lancer_tesseract", "test_docai_environnement_de_tesseract.py",
          ("modules/docai.py", "core/enceinte.py"), verifiee=True),
    Porte("ghostscript", "les pages a rendre en images", PROGRAMME, "lire un PDF",
          "modules/moyens_de_lecture/ghostscript.py:_executer", "test_moyens_de_lecture_ghostscript.py",
          ("modules/moyens_de_lecture/ghostscript.py",), verifiee=True),
    Porte("telechargement_de_modeles", "des demandes de modeles de lecture", RESEAU, "lecture RapidOCR ou Docling",
          "", SANS_PREUVE,
          ("modules/docai.py", "modules/moyens_de_lecture/layoutlmv3.py", "modules/moyens_de_lecture/qwen_vl.py"),
          "ouverte hors du serveur d'outils ; LayoutLMv3 et Qwen ne chargent aujourd'hui qu'en local"),
    Porte("telechargement_d_un_complement", "l'adresse d'un outil a ajouter ; rien de la copropriete", RESEAU,
          "ajouter un complement", "complements/archive.py:ouvrir_l_adresse", "test_complements_archive.py",
          ("complements/archive.py",), "aucun ecran ne l'appelle encore", verifiee=True),
    Porte("commande_d_un_complement", "la commande fixe de l'editeur, sans rien de la copropriete", PROGRAMME,
          "ajouter un complement, puis le confirmer", "complements/ajout.py:executer", "test_complements_ajout.py",
          ("complements/lanceur.py",),
          "lance ce que l'editeur publie ce jour-la ; aucun ecran ne l'appelle encore", verifiee=True),
    Porte("type_du_disque", "une question a Windows sur le disque ; rien de la copropriete", PROGRAMME,
          "ouvrir une copropriete", "modules/zone_synchronisee.py:raison_de_refus", "test_zone_synchronisee.py",
          ("modules/zone_synchronisee.py",), verifiee=True),
    Porte("verrou_entre_programmes", "une empreinte du chemin de la copropriete, donnee a Windows ; rien d'autre", PROGRAMME,
          "ouvrir une copropriete", "core/verrou_entre_programmes.py:nom_de", "test_verrou_entre_programmes.py",
          ("core/verrou_entre_programmes.py",), "qui devine le chemin retrouve l'empreinte", verifiee=True),
    Porte("versions_des_outils", "les commandes de version", PROGRAMME, "l'etat des outils", "", SANS_PREUVE,
          ("modules/tools.py",)),
    Porte("ecran_local", "tous les ecrans, a qui atteint le port", PROGRAMME, "`coproscope ui`",
          "web/_app_fragments/part_003.pyfrag:_require_token", "test_ui_security_routes.py",
          ("web/_app_fragments/part_004.pyfrag", "web/_app_fragments/part_005.pyfrag"),
          "un seul jeton pour tout le serveur, et aucun si aucun n'est pose"),
    Porte("fenetre_et_navigateur", "l'adresse de l'ecran et son jeton", PROGRAMME, "ouvrir l'application",
          "", SANS_PREUVE, ("executable_app.py", "executable_poste.py"),
          "le choix du port et la fenetre ramenee devant n'envoient rien ; `--host` admet une autre adresse que ce poste"),
)
