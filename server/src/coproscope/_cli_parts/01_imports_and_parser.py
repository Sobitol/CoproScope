from __future__ import annotations

import argparse
import importlib
import json
import os
import re
import secrets
import sys
from datetime import datetime, timezone
from pathlib import Path

from .core.common import RunContext, load_instance
from .core.doctor import run_doctor
from .core.due_diligence import summarize_due_diligence
from .core.pipeline import etapes_du_verdict, run_pipeline
from .core._pipeline_verdict import STATUT_OK, verdict_du_passage
from .core.share import audit_repo, export_shareable
from .vault import cle_emballee as vault_cles
from .vault import core as vault_core
from .modules.fichier_coproprietaires import import_commande as fichier_import
from .modules.fichier_coproprietaires import cles_commande as fichier_cles
from .modules.fichier_coproprietaires import migration_commande as fichier_migration
from .extractors.feuille_tantiemes import commande as feuille_commande
from .modules.fichier_coproprietaires import export_commande as fichier_export
from .modules.tickets import migration_commande as tickets_migration
from .modules.constats import commande as constats_commande
from .core.gestes_commandes import CLE_DU_GESTE, ajouter_les_commandes_declarees, feuilles_du_parseur
from .core.gestes_decouverte import modules_de_declaration
from .modules import (
    accounting,
    agscope,
    audit360,
    biffageops,
    demoops,
    docai,
    decisionops,
    docuscope,
    evidenceops,
    factureops,
    drive_key_transfer,
    drive_sync_now,
    drive_watch,
    drive_watch_loop,
    gdrive_rights,
    gdrive_transport,
    gdriveops,
    gristops,
    instance_layout,
    instancegit,
    privacyops,
    strategy,
    tools,
    workers,
)


COMMAND_ALIASES = {
    "diagnostic": "doctor",
    "inventaire": "inventory",
    "extraire-texte": "extract-text",
    "classer": "classify",
    "pieces-manquantes": "missing-docs",
    "indicateurs": "kpi",
    "assemblee-generale": "ag",
    "diligence": "due-diligence",
    "chaine": "pipeline",
    "ia-doc": "docai",
    "factures": "invoices",
    "outils": "tools",
    "compta": "accounting",
    "confidentialite": "privacy",
    "interface": "ui",
    "demonstration": "demo",
    "decisions": "decisions",
    "signalements": "incidents",
    "strategie": "strategy",
    "coffre": "vault",
    "audit": "audit360",
    "audit-partage": "share-audit",
    "export-partage": "share-export",
    "lecteur": "drive",
    "instances": "instance",
}

SUBCOMMAND_ALIASES = {
    "ag_command": {"analyser": "analyze"},
    "dd_command": {"synthese": "summarize"},
    "pipeline_command": {"executer": "run"},
    "tools_command": {"statut": "status"},
    "accounting_command": {"reconstituer": "reconstruct", "controles": "controls"},
    "invoices_command": {"extraire": "extract"},
    "grist_command": {"synchroniser": "sync"},
    "evidence_command": {"construire": "build"},
    "workers_command": {"executer": "run"},
    "privacy_command": {
        "screening-existant": "screen-existing",
        "scanner-existant": "screen-existing",
        "biffer": "redact",
        "file-biffage": "redaction-queue",
        "biffer-requis": "redact-required",
        "creer-sel": "create-salt",
    },
    "strategy_command": {"exporter": "export"},
    "ui_command": {"servir": "serve"},
    "demo_command": {"construire": "build"},
    "decisions_command": {"construire": "build"},
    "incidents_command": {"construire": "build"},
    "vault_command": {
        "initialiser": "init",
        "importer": "import",
        "importer-audit360-lignes": "import-audit360-rows",
        "statut": "status",
        "verifier": "verify",
    },
    "audit360_command": {"preparer-anonymise": "prepare-anonymized"},
    "drive_command": {"authentifier": "auth", "statut": "status", "fumee": "smoke"},
    "instance_command": {"initialiser-git": "git-init", "statut-git": "git-status", "arborescence": "layout"},
    "instance_layout_command": {"planifier": "plan"},
}

COMMANDES_RETIREES = {
    "incidents": "Cette commande n'existe plus : les incidents se suivent dans les tickets, plus dans l'ancien registre.",
    "suivis": "Cette commande n'existe plus : les suivis se reprennent dans les tickets, plus dans les anciennes tables.",
}


def _ui_open_test_notice() -> str:
    return (
        "Mode test visible AV-safe: serveur au premier plan, arret avec Ctrl+C.\n"
        "Ne pas lancer de scan de ports, taskkill, Start-Process cache ou ouverture navigateur automatique."
    )


def _instance_parent() -> argparse.ArgumentParser:
    parent = argparse.ArgumentParser(add_help=False)
    parent.add_argument("--instance", help="Chemin vers un fichier instance.yml ou un dossier d'instance.")
    parent.add_argument("--instance-root", help="Chemin vers un dossier d'instance contenant instance.yml.")
    return parent


def _vault_parent() -> argparse.ArgumentParser:
    parent = argparse.ArgumentParser(add_help=False)
    parent.add_argument("--local-root", required=True, help="Racine locale jetable/reconstructible du vault.")
    parent.add_argument("--sync-root", required=True, help="Racine synchronisable chiffree du vault.")
    return parent


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="coprocs", description="CLI CoproScope")
    subparsers = parser.add_subparsers(dest="command", required=True)
    instance_parent = _instance_parent()

    _ajouter_commandes_documentaires(subparsers, instance_parent)
    _ajouter_commandes_interface_et_registres(subparsers, instance_parent)
    _ajouter_commandes_coffre_et_drive(subparsers, instance_parent)
    _ajouter_commandes_instance_et_analyses(subparsers, instance_parent)
    _ajouter_commandes_des_gestes(parser)

    return parser


def _normaliser_commandes(args: argparse.Namespace) -> None:
    args.command = COMMAND_ALIASES.get(args.command, args.command)
    for field_name, aliases in SUBCOMMAND_ALIASES.items():
        current = getattr(args, field_name, None)
        if current is not None:
            setattr(args, field_name, aliases.get(current, current))
