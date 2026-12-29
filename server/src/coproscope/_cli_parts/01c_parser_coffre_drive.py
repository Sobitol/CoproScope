from __future__ import annotations


def _ajouter_commandes_coffre_et_drive(subparsers: argparse._SubParsersAction, instance_parent: argparse.ArgumentParser) -> None:
    vault_parent = _vault_parent()
    vault_parser = subparsers.add_parser("vault", aliases=["coffre"], help="Vault local chiffre, signe et synchronisable.")
    vault_subparsers = vault_parser.add_subparsers(dest="vault_command", required=True)
    vault_init = vault_subparsers.add_parser("init", aliases=["initialiser"], parents=[vault_parent], help="Initialiser un vault local et son dossier sync.")
    vault_init.add_argument("--essai", action="store_true", help="Coffre d'essai, marque comme tel : sa phrase vient de COPROSCOPE_ESSAI_PHRASE. Jamais un coffre reel.")
    vault_import = vault_subparsers.add_parser("import", aliases=["importer"], parents=[vault_parent], help="Importer un fichier dans le vault.")
    vault_import.add_argument("--path", required=True, help="Fichier local a importer.")
    vault_audit360 = vault_subparsers.add_parser(
        "import-audit360-rows",
        aliases=["importer-audit360-lignes"],
        parents=[vault_parent],
        help="Importer des lignes Audit360 fictives/publiques dans la reconstruction locale.",
    )
    vault_audit360.add_argument("--path", required=True, help="Fichier CSV, JSON ou JSONL Audit360 a importer.")
    vault_audit360.add_argument("--db-path", help="Cache de reconstruction local; doit rester sous --local-root.")
    vault_audit360.add_argument("--source-kind", default="audit360", help="Type source a inscrire dans la reconstruction.")
    vault_audit360.add_argument("--import-run-id", default="manual-audit360-import", help="Identifiant local de reprise.")
    vault_audit360.add_argument("--imported-at", help="Horodatage ISO de l'import; par defaut, maintenant en UTC.")
    vault_subparsers.add_parser("status", aliases=["statut"], parents=[vault_parent], help="Afficher le statut du vault.")
    vault_subparsers.add_parser("verify", aliases=["verifier"], parents=[vault_parent], help="Verifier les evenements, signatures et blobs.")
    vault_subparsers.add_parser("snapshot", parents=[vault_parent], help="Creer un snapshot chiffre de reconstruction rapide.")

    drive_parser = subparsers.add_parser("drive", aliases=["lecteur"], help="Bootstrap Google Drive pour transport chiffre.")
    drive_subparsers = drive_parser.add_subparsers(dest="drive_command", required=True)
    drive_status = drive_subparsers.add_parser("status", aliases=["statut"], help="Verifier les fichiers OAuth locaux sans afficher de secrets.")
    drive_status.add_argument("--client-secrets", help="Chemin du JSON OAuth Desktop app, hors Git.")
    drive_status.add_argument("--token-path", help="Chemin du token utilisateur local, hors Git.")
    drive_auth = drive_subparsers.add_parser("auth", aliases=["authentifier"], help="Ouvrir le consentement Google Drive dans le navigateur.")
    drive_auth.add_argument("--client-secrets", help="Chemin du JSON OAuth Desktop app, hors Git.")
    drive_auth.add_argument("--token-path", help="Chemin du token utilisateur local, hors Git.")
    drive_auth.add_argument("--no-browser", action="store_true", help="Afficher l'URL au lieu d'ouvrir automatiquement le navigateur.")
    drive_smoke = drive_subparsers.add_parser(
        "smoke",
        aliases=["fumee"],
        help="Preparer ou executer un smoke Drive chiffre.",
    )
    drive_smoke.add_argument("--sync-root", required=True, help="Surface vault chiffree candidate pour Drive.")
    drive_smoke.add_argument("--encrypted-path", help="Fichier chiffre candidat; par defaut, premier blob/snapshot trouve.")
    drive_smoke.add_argument("--token-path", help="Chemin du token utilisateur local, hors Git.")
    drive_smoke.add_argument("--upload", action="store_true", help="Executer l'upload Drive apres le gate anti-fuite.")
    drive_smoke.add_argument("--folder-name", default=gdriveops.DEFAULT_SMOKE_FOLDER_NAME, help="Dossier Drive smoke a creer/reutiliser.")
    drive_smoke.add_argument("--cleartext-canary", help="Marqueur clair a refuser dans le candidat chiffre; jamais affiche.")
    drive_smoke.add_argument(
        "--generation",
        type=int,
        default=gdriveops.DEFAULT_SYNC_GENERATION,
        help="Generation du paquet chiffre pour detection de conflit collaboratif.",
    )
    drive_smoke.add_argument(
        "--parent-sha256",
        help="Hash parent attendu; vide pour la premiere generation, jamais un chemin ou un secret.",
    )
    drive_pull = drive_subparsers.add_parser(
        "pull-package",
        aliases=["recuperer-paquet", "readback"],
        help="Telecharger le dernier paquet chiffre visible dans le dossier Drive choisi.",
    )
    drive_pull.add_argument("--folder-id", required=True, help="ID du dossier Google Drive partage; jamais affiche dans la sortie.")
    drive_pull.add_argument("--sync-root", required=True, help="Surface locale qui recevra uniquement les paquets chiffres.")
    drive_pull.add_argument("--token-path", help="Chemin du token utilisateur local, hors Git.")
    drive_sync = drive_subparsers.add_parser(
        "sync-now",
        aliases=["synchroniser-maintenant", "sync"],
        parents=[instance_parent],
        help="Lire Drive puis publier ce poste en une action manuelle.",
    )
    drive_sync.add_argument("--folder-id", required=True, help="ID du dossier Google Drive partage; jamais affiche dans la sortie.")
    drive_sync.add_argument("--sync-root", required=True, help="Surface locale qui contient uniquement les paquets chiffres.")
    drive_sync.add_argument("--local-state-root", required=True, help="Etat local de ce poste; doit rester hors Drive et hors Git.")
    drive_sync.add_argument("--token-path", help="Chemin du token utilisateur local, hors Git.")
    drive_watch_once = drive_subparsers.add_parser(
        "watch-once",
        aliases=["surveiller-une-fois"],
        parents=[instance_parent],
        help="Faire un tour de surveillance Drive sans boucle permanente.",
    )
    drive_watch_once.add_argument("--folder-id", required=True, help="ID du dossier Google Drive partage; jamais affiche dans la sortie.")
    drive_watch_once.add_argument("--sync-root", required=True, help="Surface locale qui contient uniquement les paquets chiffres.")
    drive_watch_once.add_argument("--local-state-root", required=True, help="Etat local de ce poste; doit rester hors Drive et hors Git.")
    drive_watch_once.add_argument("--local-change-marker", help="Marqueur local opaque; jamais affiche, seulement compare par empreinte.")
    drive_watch_once.add_argument("--token-path", help="Chemin du token utilisateur local, hors Git.")
    drive_watch_loop_parser = drive_subparsers.add_parser(
        "watch-loop",
        aliases=["surveiller"],
        parents=[instance_parent],
        help="Surveiller Drive en cycles bornes; Ctrl+C pour arreter en usage interactif.",
    )
    drive_watch_loop_parser.add_argument("--folder-id", required=True, help="ID du dossier Google Drive partage; jamais affiche dans la sortie.")
    drive_watch_loop_parser.add_argument("--sync-root", required=True, help="Surface locale qui contient uniquement les paquets chiffres.")
    drive_watch_loop_parser.add_argument("--local-state-root", required=True, help="Etat local de ce poste; doit rester hors Drive et hors Git.")
    drive_watch_loop_parser.add_argument("--local-change-marker", help="Marqueur local opaque; jamais affiche, seulement compare par empreinte.")
    drive_watch_loop_parser.add_argument("--interval-seconds", type=float, default=15.0, help="Delai entre deux controles Drive.")
    drive_watch_loop_parser.add_argument("--max-cycles", type=int, help="Nombre de tours a executer; omis = boucle jusqu'a arret manuel.")
    drive_watch_loop_parser.add_argument("--token-path", help="Chemin du token utilisateur local, hors Git.")
    drive_key_export = drive_subparsers.add_parser(
        "key-export",
        aliases=["exporter-cle"],
        help="Ecrire le code d'acces du coffre dans un fichier temporaire, sans l'afficher.",
    )
    drive_key_export.add_argument("--local-state-root", required=True, help="Etat local de ce poste; doit rester hors Drive et hors Git.")
    drive_key_export.add_argument("--output-file", required=True, help="Fichier temporaire qui recevra le code; son chemin n'est jamais affiche.")
    drive_key_import = drive_subparsers.add_parser(
        "key-import",
        aliases=["importer-cle"],
        help="Lire un code d'acces de coffre depuis un fichier et l'installer sur ce poste.",
    )
    drive_key_import.add_argument("--local-state-root", required=True, help="Etat local de ce poste; doit rester hors Drive et hors Git.")
    drive_key_import.add_argument("--code-file", required=True, help="Fichier contenant le code recu; son chemin n'est jamais affiche.")
    drive_folder_rights = drive_subparsers.add_parser(
        "folder-rights",
        aliases=["droits-dossier", "share-status"],
        help="Verifier les droits Google du dossier choisi sans afficher les comptes.",
    )
    drive_folder_rights.add_argument("--folder-id", required=True, help="ID du dossier Google Drive partage; jamais affiche dans la sortie.")
    drive_folder_rights.add_argument("--token-path", help="Chemin du token utilisateur local, hors Git.")
