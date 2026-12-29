from __future__ import annotations


def _ajouter_commandes_documentaires(subparsers: argparse._SubParsersAction, instance_parent: argparse.ArgumentParser) -> None:
    subparsers.add_parser("doctor", aliases=["diagnostic"], parents=[instance_parent], help="Diagnostiquer une instance et ses dependances.")
    subparsers.add_parser("inventory", aliases=["inventaire"], parents=[instance_parent], help="Inventorier les documents bruts.")

    extract = subparsers.add_parser("extract-text", aliases=["extraire-texte"], parents=[instance_parent], help="Extraire le texte natif.")
    extract.add_argument("--doc-id", help="Limiter l'extraction a un identifiant documentaire.")
    extract.add_argument(
        "--docai",
        choices=["off", "local-basic", "local-heavy"],
        default="off",
        help="Activer la couche Document Intelligence apres extraction native.",
    )

    classify = subparsers.add_parser("classify", aliases=["classer"], parents=[instance_parent], help="Classer les documents.")
    classify.add_argument("--no-copy", action="store_true", help="Ne pas copier les fichiers dans la zone de classement.")

    subparsers.add_parser("missing-docs", aliases=["pieces-manquantes"], parents=[instance_parent], help="Produire le rapport de completude.")
    subparsers.add_parser("kpi", aliases=["indicateurs"], parents=[instance_parent], help="Calculer les indicateurs documentaires.")

    tools_parser = subparsers.add_parser("tools", aliases=["outils"], help="Verifier les outils systeme et modules Python.")
    tools_subparsers = tools_parser.add_subparsers(dest="tools_command", required=True)
    tools_subparsers.add_parser("status", aliases=["statut"], help="Afficher les outils disponibles.")

    accounting_parser = subparsers.add_parser("accounting", aliases=["compta"], parents=[instance_parent], help="Commandes ComptaScope.")
    accounting_subparsers = accounting_parser.add_subparsers(dest="accounting_command", required=True)
    accounting_reconstruct = accounting_subparsers.add_parser(
        "reconstruct",
        aliases=["reconstituer"],
        parents=[instance_parent],
        help="Reconstituer une comptabilite candidate depuis les factures.",
    )
    accounting_reconstruct.add_argument("--year", "--annee", dest="year", type=int, required=True)
    accounting_controls = accounting_subparsers.add_parser(
        "controls",
        aliases=["controles"],
        parents=[instance_parent],
        help="Synthese des controles comptables.",
    )
    accounting_controls.add_argument("--year", "--annee", dest="year", type=int, required=True)

    invoices_parser = subparsers.add_parser("invoices", aliases=["factures"], parents=[instance_parent], help="Commandes FactureOps.")
    invoices_subparsers = invoices_parser.add_subparsers(dest="invoices_command", required=True)
    invoices_extract = invoices_subparsers.add_parser(
        "extract",
        aliases=["extraire"],
        parents=[instance_parent],
        help="Extraire et analyser les factures candidates via FactureOps.",
    )
    invoices_extract.add_argument("--year", "--annee", dest="year", type=int, required=True)

    grist_parser = subparsers.add_parser("grist", parents=[instance_parent], help="Exports et synchronisation Grist.")
    grist_subparsers = grist_parser.add_subparsers(dest="grist_command", required=True)
    grist_sync = grist_subparsers.add_parser("sync", aliases=["synchroniser"], parents=[instance_parent], help="Exporter les tables Grist.")
    grist_sync.add_argument("--target", choices=["local", "self-hosted"], default="local")
    grist_sync.add_argument("--dataset", choices=["demo", "private"], default="demo")
    grist_sync.add_argument("--year", "--annee", dest="year", type=int, default=2025)

    evidence_parser = subparsers.add_parser("evidence", parents=[instance_parent], help="Rapports Evidence locaux.")
    evidence_subparsers = evidence_parser.add_subparsers(dest="evidence_command", required=True)
    evidence_build = evidence_subparsers.add_parser("build", aliases=["construire"], parents=[instance_parent], help="Construire un rapport Evidence.")
    evidence_build.add_argument("--dataset", choices=["demo", "private"], default="demo")
    evidence_build.add_argument("--year", "--annee", dest="year", type=int, default=2025)

    workers_parser = subparsers.add_parser("workers", parents=[instance_parent], help="Executer des workers CoproScope.")
    workers_subparsers = workers_parser.add_subparsers(dest="workers_command", required=True)
    workers_run = workers_subparsers.add_parser("run", aliases=["executer"], parents=[instance_parent], help="Executer un groupe de workers.")
    workers_run.add_argument("--scope", choices=["inventory", "documents", "syndic", "ag", "invoices", "accounting", "dashboards", "all"], default="all")
    workers_run.add_argument("--year", "--annee", dest="year", type=int, default=2025)

    privacy_parser = subparsers.add_parser("privacy", aliases=["confidentialite"], parents=[instance_parent], help="Screening, politique d'acces et BiffageOps.")
    privacy_subparsers = privacy_parser.add_subparsers(dest="privacy_command", required=True)
    privacy_screen = privacy_subparsers.add_parser(
        "screen-existing",
        aliases=["screening-existant", "scanner-existant"],
        parents=[instance_parent],
        help="Scanner les documents deja deposes et enrichir le registre confidentialite.",
    )
    privacy_screen.add_argument("--skip-generated", action="store_true", help="Ne pas scanner outputs/staging.")
    privacy_screen.add_argument("--max-text-chars", type=int, default=50000, help="Nombre maximum de caracteres lus localement par document.")
    privacy_screen.add_argument("--prune-unseen", action="store_true", help="Remplacer le registre par le perimetre scanne au lieu de conserver les anciennes lignes.")
    privacy_screen.add_argument(
        "--scan-workspace-prefixes",
        action="store_true",
        help="Inclure explicitement les dossiers metier 100_, 200_, 220_, etc. en plus du brut/restreint.",
    )
    privacy_queue = privacy_subparsers.add_parser(
        "redaction-queue",
        aliases=["file-biffage"],
        parents=[instance_parent],
        help="Construire la file BiffageOps sans biffer les sources.",
    )
    privacy_redact = privacy_subparsers.add_parser("redact", aliases=["biffer"], parents=[instance_parent], help="Biffer un document par doc_id.")
    privacy_redact.add_argument("--doc-id", required=True)
    privacy_redact.add_argument("--mode", choices=["redaction_irreversible", "pseudonymisation_tracee"], default="redaction_irreversible")
    privacy_redact.add_argument("--target-college", default="C2_Coproprietaires")
    privacy_required = privacy_subparsers.add_parser(
        "redact-required",
        aliases=["biffer-requis"],
        parents=[instance_parent],
        help="Biffer les documents de la file qui sont prets pour un biffage local.",
    )
    privacy_required.add_argument("--mode", choices=["redaction_irreversible", "pseudonymisation_tracee"], default="redaction_irreversible")
    privacy_required.add_argument("--target-college", default="C2_Coproprietaires")
    privacy_required.add_argument("--limit", type=int, default=None)
    privacy_subparsers.add_parser(
        "create-salt",
        aliases=["creer-sel"],
        parents=[instance_parent],
        help="Creer le sel des pseudonymes de cette instance. Geste explicite, fait une fois; refuse s'il existe.",
    )
