from __future__ import annotations


def _ajouter_commandes_instance_et_analyses(subparsers: argparse._SubParsersAction, instance_parent: argparse.ArgumentParser) -> None:
    instance_parser = subparsers.add_parser("instance", aliases=["instances"], parents=[instance_parent], help="Gestion locale d'une instance CoproScope.")
    instance_subparsers = instance_parser.add_subparsers(dest="instance_command", required=True)
    instance_git_init = instance_subparsers.add_parser(
        "git-init",
        aliases=["initialiser-git"],
        parents=[instance_parent],
        help="Initialiser la racine d'instance comme depot Git local sans remote GitHub.",
    )
    instance_git_init.add_argument(
        "--no-gitignore",
        action="store_true",
        help="Ne pas ajouter les garde-fous .gitignore d'instance.",
    )
    instance_git_init.add_argument(
        "--force-nested",
        action="store_true",
        help="Autoriser l'initialisation si l'instance est deja sous un autre worktree Git.",
    )
    instance_subparsers.add_parser(
        "git-status",
        aliases=["statut-git"],
        parents=[instance_parent],
        help="Verifier qu'une instance est un depot Git local sans remote GitHub.",
    )
    instance_layout_parser = instance_subparsers.add_parser(
        "layout",
        aliases=["arborescence"],
        parents=[instance_parent],
        help="Planifier une arborescence d'instance novice sans modifier les fichiers.",
    )
    instance_layout_subparsers = instance_layout_parser.add_subparsers(dest="instance_layout_command", required=True)
    instance_layout_subparsers.add_parser(
        "plan",
        aliases=["planifier"],
        parents=[instance_parent],
        help="Afficher le dry-run JSON de l'arborescence novice recommandee.",
    )

    ag_parser = subparsers.add_parser("ag", aliases=["assemblee-generale"], parents=[instance_parent], help="Commandes du module AG.")
    ag_subparsers = ag_parser.add_subparsers(dest="ag_command", required=True)
    ag_subparsers.add_parser(
        "analyze",
        aliases=["analyser"],
        parents=[instance_parent],
        help="Analyser les documents AG et creer un registre de preparation.",
    )

    dd_parser = subparsers.add_parser("due-diligence", aliases=["diligence"], parents=[instance_parent], help="Commandes de diligence.")
    dd_subparsers = dd_parser.add_subparsers(dest="dd_command", required=True)
    dd_subparsers.add_parser(
        "summarize",
        aliases=["synthese"],
        parents=[instance_parent],
        help="Resumer les recherches publiques de diligence deja en cache.",
    )

    audit360_parser = subparsers.add_parser("audit360", aliases=["audit"], parents=[instance_parent], help="Preparation Audit360 et frontiere anonymisee.")
    audit360_subparsers = audit360_parser.add_subparsers(dest="audit360_command", required=True)
    audit360_prepare = audit360_subparsers.add_parser(
        "prepare-anonymized",
        aliases=["preparer-anonymise"],
        parents=[instance_parent],
        help="Preparer un manifeste d'audit IA/cloud sans references aux pieces brutes.",
    )
    audit360_prepare.add_argument("--doc-id", help="Limiter la preparation a un document.")
    audit360_prepare.add_argument("--all", action="store_true", help="Inclure tous les documents du registre.")

    pipeline = subparsers.add_parser("pipeline", aliases=["chaine"], parents=[instance_parent], help="Executer la chaine CoproScope v1.")
    pipeline_subparsers = pipeline.add_subparsers(dest="pipeline_command", required=True)
    run_parser = pipeline_subparsers.add_parser("run", aliases=["executer"], parents=[instance_parent], help="Executer la chaine sur l'instance.")
    run_parser.add_argument("--no-copy", action="store_true", help="Ne pas preparer de copies classees.")
    run_parser.add_argument(
        "--docai",
        choices=["off", "local-basic", "local-heavy"],
        default="off",
        help="Activer Document Intelligence dans le pipeline.",
    )

    docai_parser = subparsers.add_parser("docai", aliases=["ia-doc"], parents=[instance_parent], help="Commandes Document Intelligence locales.")
    docai_subparsers = docai_parser.add_subparsers(dest="docai_command", required=True)
    docai_ocr = docai_subparsers.add_parser("ocr", parents=[instance_parent], help="Executer l'OCR local sur les documents OCR_REQUIRED.")
    docai_ocr.add_argument("--doc-id", help="Limiter l'OCR a un identifiant documentaire.")
    docai_ocr.add_argument("--engine", choices=["sidecar-ocr", "rapidocr", "tesseract", "gutenocr"], help="Forcer un moteur OCR local.")
    docai_ocr.add_argument("--mode", choices=["local-basic", "local-heavy"], default="local-basic", help="Mode DocAI a utiliser.")

    docai_enrich = docai_subparsers.add_parser("enrich", parents=[instance_parent], help="Enrichir des documents via un backend DocAI.")
    docai_enrich.add_argument("--doc-id", help="Limiter l'enrichissement a un identifiant documentaire.")
    docai_enrich.add_argument("--backend", required=True, choices=["docling", "qwen-vl", "layoutlmv3", "layoutalm"], help="Backend d'enrichissement.")
    docai_enrich.add_argument("--mode", choices=["local-basic", "local-heavy"], default="local-basic", help="Mode DocAI a utiliser.")

    docai_status = docai_subparsers.add_parser("status", parents=[instance_parent], help="Afficher les backends DocAI disponibles.")
    docai_status.add_argument("--mode", choices=["off", "local-basic", "local-heavy"], default=None, help="Mode DocAI a evaluer.")

    mcp_parser = subparsers.add_parser("mcp", help="Serveur stdio minimal compatible MCP.")
    mcp_subparsers = mcp_parser.add_subparsers(dest="mcp_command", required=True)
    mcp_subparsers.add_parser("serve", help="Servir les messages JSON-RPC sur stdio.")

    share_parser = subparsers.add_parser("share-audit", aliases=["audit-partage"], help="Auditer ce qui peut etre publie sur GitHub.")
    share_parser.add_argument("--repo-root", default="..", help="Racine du depot a auditer.")
    share_parser.add_argument(
        "--config",
        default="src/coproscope/configs/github_sharing.default.yml",
        help="Chemin vers le fichier de politique de partage.",
    )
    share_export = subparsers.add_parser("share-export", aliases=["export-partage"], help="Copier le sous-ensemble publiable dans un dossier propre.")
    share_export.add_argument("--repo-root", default="..", help="Racine du depot a auditer puis exporter.")
    share_export.add_argument(
        "--config",
        default="src/coproscope/configs/github_sharing.default.yml",
        help="Chemin vers le fichier de politique de partage.",
    )
    share_export.add_argument("--output-dir", required=True, help="Dossier destination pour l'export public.")
    share_export.add_argument("--clean", action="store_true", help="Supprimer le dossier d'export avant la copie.")


def _ajouter_commandes_des_gestes(parser: argparse.ArgumentParser) -> None:
    from . import gestes_declares

    gestes = tuple(
        geste
        for nom in modules_de_declaration(gestes_declares) if nom != "coulisses"
        for geste in importlib.import_module(f"{gestes_declares.__name__}.{nom}").GESTES_DECLARES
    )
    ajouter_les_commandes_declarees(parser, gestes)
    for chemin, feuille in feuilles_du_parseur(parser):
        if feuille.get_default(CLE_DU_GESTE):
            feuille.add_argument("--instance", help="Chemin vers un fichier instance.yml ou un dossier d'instance.")
            feuille.add_argument("--instance-root", help="Chemin vers un dossier d'instance contenant instance.yml.")
        if chemin == ("constats", "compter"):
            feuille.add_argument("--annee", type=int, help="Exercice a lire ; tous par defaut.")
