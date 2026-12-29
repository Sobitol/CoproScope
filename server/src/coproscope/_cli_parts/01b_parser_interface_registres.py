from __future__ import annotations


def _ajouter_commandes_interface_et_registres(subparsers: argparse._SubParsersAction, instance_parent: argparse.ArgumentParser) -> None:
    ui_parser = subparsers.add_parser("ui", aliases=["interface"], parents=[instance_parent], help="Interface web locale CoproScope.")
    ui_subparsers = ui_parser.add_subparsers(dest="ui_command", required=True)
    ui_serve = ui_subparsers.add_parser("serve", aliases=["servir"], parents=[instance_parent], help="Servir le cockpit web local.")
    ui_serve.add_argument("--year", "--annee", dest="year", type=int, default=2025)
    ui_serve.add_argument("--host", default="127.0.0.1")
    ui_serve.add_argument("--port", type=int, default=8765)
    ui_serve.add_argument(
        "--unsafe-lan",
        action="store_true",
        help="Autoriser explicitement une ecoute hors loopback; protege par jeton local.",
    )
    ui_serve.add_argument("--recette", action="store_true", help="Activer la barre locale de remarques de test.")
    ui_open_test = ui_subparsers.add_parser(
        "open-test",
        aliases=["test-visible"],
        parents=[instance_parent],
        help="Lancer un serveur de test visible, au premier plan, sans process cache.",
    )
    ui_open_test.add_argument("--year", "--annee", dest="year", type=int, default=2025)
    ui_open_test.add_argument("--host", default="127.0.0.1")
    ui_open_test.add_argument("--port", type=int, default=8765)
    ui_open_test.add_argument("--token", default="qa-2000-local", help="Jeton local affiche dans l'URL de test.")
    ui_open_test.add_argument(
        "--unsafe-lan",
        action="store_true",
        help="Autoriser explicitement une ecoute hors loopback; a eviter pour les tests.",
    )
    ui_open_test.add_argument("--recette", action="store_true", help="Activer la barre locale de remarques de test.")

    demo_parser = subparsers.add_parser("demo", aliases=["demonstration"], help="Fabrique de copro demo fictive.")
    demo_subparsers = demo_parser.add_subparsers(dest="demo_command", required=True)
    demo_build = demo_subparsers.add_parser("build", aliases=["construire"], help="Generer une instance demo fictive partageable.")
    demo_build.add_argument("--source-instance", help="Chemin vers instance.yml source ou dossier source.")
    demo_build.add_argument("--source-instance-root", help="Dossier source contenant instance.yml.")
    demo_build.add_argument("--output-instance", required=True, help="Dossier ou fichier instance.yml de sortie.")
    demo_build.add_argument("--mode", choices=["fictive"], default="fictive")
    demo_build.add_argument("--year", "--annee", dest="year", type=int, default=2025)
    demo_build.add_argument("--skip-source-audit", action="store_true", help="Ne pas lancer PrivacyOps/BiffageOps sur la source.")
    demo_build.add_argument("--max-text-chars", type=int, default=12000)

    decisions_parser = subparsers.add_parser("decisions", parents=[instance_parent], help="Registre decisions-actions-preuves.")
    decisions_subparsers = decisions_parser.add_subparsers(dest="decisions_command", required=True)
    decisions_build = decisions_subparsers.add_parser(
        "build",
        aliases=["construire"],
        parents=[instance_parent],
        help="Construire le registre decisions-actions-preuves depuis AGOps et les preuves locales.",
    )
    decisions_build.add_argument("--no-ag-analyze", action="store_true", help="Ne pas relancer AGOps si le registre AG est vide.")
    decisions_build.add_argument("--doc-id", help="Limiter la construction a un document AG.")

    incidents_parser = subparsers.add_parser("incidents", aliases=["signalements"], parents=[instance_parent], help="Commande retiree : les incidents se suivent dans les tickets.")
    incidents_subparsers = incidents_parser.add_subparsers(dest="incidents_command", required=True)
    incidents_subparsers.add_parser(
        "build",
        aliases=["construire"],
        parents=[instance_parent],
        help="Commande retiree : les incidents se suivent dans les tickets.",
    )

    suivis_parser = subparsers.add_parser("suivis", parents=[instance_parent], help="Commande retiree : les suivis se reprennent dans les tickets.")
    suivis_subparsers = suivis_parser.add_subparsers(dest="suivis_command", required=True)
    suivis_importer = suivis_subparsers.add_parser("importer", parents=[instance_parent], help="Commande retiree : les suivis se reprennent dans les tickets.")
    suivis_importer.add_argument("fichier", help="Fichier JSON Lines en UTF-8.")
    suivis_importer.add_argument("--essai", action="store_true", help="Sans effet : la commande est retiree.")

    fichier_parser = subparsers.add_parser("fichier", parents=[instance_parent], help="Registre des coproprietaires : lots, personnes, detentions.")
    fichier_subparsers = fichier_parser.add_subparsers(dest="fichier_command", required=True)
    fichier_importer = fichier_subparsers.add_parser("importer", parents=[instance_parent], help="Importer un fichier de faits, tout ou rien. Sortie : 0 ecrit, ou rien a ecrire ; 3 des lignes refusees, rien n'est ecrit ; 1 rien lu ni ecrit.")
    fichier_importer.add_argument("fichier", help="Fichier de faits : un en-tete, puis une ligne JSON par fait, en UTF-8.")
    fichier_importer.add_argument("--auteur", required=True, help="Role de l'auteur : conseil_syndical, syndic_benevole, syndic ou coproprietaire.")
    fichier_importer.add_argument("--essai", action="store_true", help="Jouer l'import entier, puis tout defaire : les memes refus, rien d'ecrit.")
    fichier_importer_cles = fichier_subparsers.add_parser("importer-cles", parents=[instance_parent], help="Importer la feuille de tantiemes d'une piece, tout ou rien. Sortie : 0 ecrit, deja importee, ou rien a ecrire ; 3 feuille refusee, rien n'est ecrit ; 1 rien lu ni ecrit.")
    fichier_importer_cles.add_argument("feuille", help="Feuille de tantiemes au format feuille_tantiemes/1 : un document JSON en UTF-8.")
    fichier_importer_cles.add_argument("--auteur", required=True, help="Role de l'auteur : conseil_syndical, syndic_benevole, syndic ou coproprietaire.")
    fichier_importer_cles.add_argument("--essai", action="store_true", help="Jouer l'import entier, puis tout defaire : les memes refus, rien d'ecrit.")
    fichier_feuille = fichier_subparsers.add_parser("feuille-depuis-piece", parents=[instance_parent], help="Produire la feuille de tantiemes d'une piece du registre (reglement, etat descriptif), sans l'importer. Sortie : 0 feuille ecrite ; 3 piece lue, aucune feuille ; 1 refus (piece introuvable, sans texte ou sans empreinte ; sortie qui existe deja, ou dans le depot).")
    fichier_feuille.add_argument("doc_id", help="Identifiant de la piece au registre des documents.")
    fichier_feuille.add_argument("sortie", help="Fichier JSON ou la feuille est ecrite : il ne doit pas exister, et ne doit pas etre dans le depot ni dans le dossier de l'application.")
    fichier_migrer = fichier_subparsers.add_parser("migrer",parents=[instance_parent], help="Migrer le registre vers la version du schema du code, l'ancien depose dans un dossier de garde. Sortie : 0 migre, essai sans refus ou deja a jour ; 3 refus, registre intact, ou controle apres l'echange en echec ou impossible, remede et nom du depot au compte rendu ; 1 refus avant tout echange, rien n'est ecrit. Une sortie sans compte rendu (une trace d'erreur, code 1) : sans depot neuf dans le dossier de garde, rien n'a ete echange ; avec un depot neuf, la meme ligne suivie de --essai dit si le registre est deja a jour.")
    fichier_migrer.add_argument("--auteur", required=True, help="Role de l'auteur : conseil_syndical, syndic_benevole, syndic ou coproprietaire.")
    fichier_migrer.add_argument("--garde", required=True, help="Dossier existant, hors de l'instance, ou l'ancien registre est depose : celui des copies de sauvegarde verifiees. Jamais cree par la commande.")
    fichier_migrer.add_argument("--essai", action="store_true", help="Jouer la migration entiere sur un temporaire, sans depot ni echange : rien d'ecrit. Les refus du depot et de l'echange n'apparaissent qu'au vrai passage, qui n'echange alors rien.")
    fichier_exporter = fichier_subparsers.add_parser("exporter", parents=[instance_parent], help="Exporter l'etat courant du registre en fichier de faits (le format de importer), noms en clair : refuse un fichier existant, un chemin dans le depot ou l'instance, une zone synchronisee. Sortie : 0 ecrit ; 1 refus avant toute ecriture.")
    fichier_exporter.add_argument("sortie", help="Fichier a creer : jamais ecrase, jamais cree dans un dossier absent.")
    fichier_exporter.add_argument("--exclusions", help="Regles d'exclusion (exclusions-fichier/1), un fichier de donnees de l'instance, jamais du depot.")
    tickets_migrer = subparsers.add_parser("tickets", parents=[instance_parent], help="Tickets de la copropriete.").add_subparsers(dest="tickets_command", required=True).add_parser("migrer", parents=[instance_parent], help="Migrer une seule fois les registres (incidents, demandes, journal, suivis) vers les tickets, a la coupure ; les CSV restent intacts. Sortie : 0 tout migre ou deja vu ; 3 des lignes ou fichiers refuses, les autres ecrits (sauf --essai) ; 1 aucun registre, ou refus avant toute ecriture.")
    tickets_migrer.add_argument("--auteur", required=True, help="Le role qui lance la migration (conseil_syndical), jamais un nom : il s'ecrit sur chaque ligne.")
    tickets_migrer.add_argument("--essai", action="store_true", help="Jouer la migration sur une copie en memoire du magasin : rien d'ecrit dans le magasin, qui n'est pas cree ; seul le journal d'execution note la commande, sans valeur.")

    strategy_parser = subparsers.add_parser("strategy", aliases=["strategie"], parents=[instance_parent], help="Strategie et feuille de route produit.")
    strategy_subparsers = strategy_parser.add_subparsers(dest="strategy_command", required=True)
    strategy_subparsers.add_parser("export", aliases=["exporter"], parents=[instance_parent], help="Exporter une strategie locale.")
