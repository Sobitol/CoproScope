# CoproScope

Une facture de travaux arrive. Le conseil syndical veut retrouver la décision d’assemblée générale qui autorise la dépense et savoir quelle pièce demander au syndic si le dossier est incomplet. CoproScope aide à parcourir les documents et à examiner ce qu’ils permettent d’établir.

## Essayer avec Les Glycines

Les Glycines est une résidence entièrement inventée. L’essai utilise 13 pièces fictives, générées dans un dossier à part sur votre ordinateur.

1. Suivez les étapes d’[installation sous Windows](#installation-sous-windows).
2. Dans **Documents**, vérifiez que le dossier affiché est celui des Glycines et parcourez les pièces.
3. Ouvrez **Contrôle**, puis **Gouvernance**. Examinez les décisions d’assemblée et les pièces que l’outil a pu associer. Comparez les constats avec le document d’origine. S’il manque une pièce pour répondre à votre question, relevez-la pour en parler au syndic.

## Ce que couvre cette version d’essai

Cette première version publique contient le logiciel et les exemples fictifs. Les essais automatiques restent dans le dépôt de travail.

Le parcours se concentre sur la consultation des documents et le suivi des décisions d’assemblée. Les rapprochements entre décisions, factures et comptes restent partiels. Le bilan de traitement indique les problèmes détectés. Un constat peut manquer parce qu’une pièce est absente ou parce que CoproScope n’a pas su la lire ou l’associer.

Faites vos premiers essais uniquement avec Les Glycines. Pour une décision réelle, appuyez-vous sur les pièces originales et les vérifications du syndic ou d’un professionnel compétent.

Parmi les pistes de travail figurent le suivi des travaux et l’usage d’un même dossier par plusieurs membres du conseil.

## Installation sous Windows

Il vous faut une copie du code, PowerShell, une connexion Internet pour l’installation et [uv, l’outil qui installe Python et les dépendances](https://docs.astral.sh/uv/getting-started/installation/#winget). Ouvrez PowerShell dans le dossier du projet, là où se trouvent `server` et `tools`. Gardez cette fenêtre pour toutes les étapes.

### 1. Installer Python 3.12 et CoproScope

```powershell
uv python install 3.12
uv sync --directory server --frozen --python 3.12 --extra ui --extra accounting --extra drive --extra security
```

Cette commande d’installation suit les versions fixées dans `server/uv.lock`. Si une commande échoue, arrêtez-vous à cette étape.

### 2. Créer et traiter le dossier fictif

```powershell
$dossierEssai = Join-Path $env:TEMP ("coproscope-essai-" + [guid]::NewGuid().ToString("N"))
$glycines = Join-Path $dossierEssai "Les-Glycines"
& .\server\.venv\Scripts\python.exe .\tools\pool_fictif\generer.py $glycines
```

La génération doit afficher les noms des pièces créées. Si elle échoue, arrêtez-vous ici. Sinon, lancez le traitement.

```powershell
& .\server\.venv\Scripts\coprocs.exe pipeline run --instance-root $glycines
$LASTEXITCODE
```

Lisez le bloc `verdict` du bilan imprimé avant le code de sortie.

- Si le statut est `ok` et le code vaut `0`, ouvrez l’interface.
- Si le statut est `pertes_declarees` et le code vaut `1`, lisez les avertissements. Si la liste `empechements` est vide, vous pouvez parcourir les résultats disponibles des Glycines. Le traitement a signalé un résultat partiel.
- Si la liste `empechements` contient une entrée, si le verdict est absent ou si une autre erreur apparaît, arrêtez-vous et consultez la [page de contribution](CONTRIBUTING.md).

### 3. Ouvrir puis fermer l’interface

```powershell
$env:COPROSCOPE_INSTANCES_ROOT = $dossierEssai
& .\server\.venv\Scripts\coprocs.exe ui serve --instance-root $glycines --host 127.0.0.1 --port 8765
```

Copiez dans votre navigateur l’adresse complète affichée après `CoproScope UI token URL:`. Elle donne accès à votre session sur cet ordinateur. Gardez-la pour vous.

Si le port 8765 est déjà utilisé, relancez avec `--port 8766` et utilisez la nouvelle adresse affichée. À la fin de l’essai, revenez dans PowerShell, appuyez sur `Ctrl+C` pour arrêter le serveur, puis fermez cette fenêtre. Le dossier fictif reste dans le dossier temporaire de Windows.

## Contribuer et signaler un problème

Les [consignes de contribution](CONTRIBUTING.md) expliquent comment décrire un problème avec Les Glycines. Pour une faille de sécurité ou une fuite de données, consultez la [page dédiée](SECURITY.md).

## Licence

CoproScope est distribué sous la licence [GNU AGPL version 3 uniquement (AGPL-3.0-only)](LICENSE). Les composants tiers restent soumis à leurs propres licences.
