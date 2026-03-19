# wptom — Web Page To Markdown

[![Deploy to Azure](https://aka.ms/deploytoazurebutton)](https://portal.azure.com/#create/Microsoft.Template)

> **Déploiement recommandé** — utilisez [Azure Developer CLI](https://aka.ms/azd) :
>
> ```bash
> azd auth login
> azd up
> ```

Outil autonome qui prend une URL en entrée, extrait le contenu, le convertit en Markdown propre, traduit si nécessaire, et publie le résultat dans un nouveau repository GitHub.

## Fonctionnalités

- **Extraction intelligente** — Supprime menus, pubs, bruit via `readability-lxml`
- **Conversion Markdown** — HTML → Markdown lisible avec `markdownify`
- **Gestion des images** — Téléchargement local + réécriture des chemins
- **Réécriture des liens** — Liens relatifs convertis en absolus
- **Traduction** — Traduction automatique via Google Translate (gratuit)
- **Publication GitHub** — Création automatique du repo + commit + push
- **Mode Dry Run** — Génération locale sans push, pour validation
- **API REST** — FastAPI avec endpoint `/convert`
- **CLI** — Commande simple `wptom convert`
- **Respect robots.txt** — Vérification avant chaque scraping

## Prérequis

- Python 3.11+
- Git installé et dans le PATH
- Un [Personal Access Token GitHub](https://github.com/settings/tokens) avec les scopes `repo`

## Installation

```bash
# Cloner le projet
git clone <repo-url> && cd wptom1

# Créer un environnement virtuel
python -m venv .venv
.venv\Scripts\activate     # Windows
# source .venv/bin/activate  # Linux/macOS

# Installer
pip install -e ".[dev]"

# Configurer git (nécessaire pour les commits)
git config --global user.email "you@example.com"
git config --global user.name "Your Name"
```

## Configuration

Copier `.env.example` vers `.env` et renseigner votre token :

```bash
copy .env.example .env
# Éditer .env et remplacer la valeur de GITHUB_TOKEN
```

Variables disponibles :

| Variable | Défaut | Description |
|---|---|---|
| `GITHUB_TOKEN` | *(requis)* | Personal Access Token GitHub |
| `TARGET_LANG` | `fr` | Langue cible par défaut |
| `HTTP_TIMEOUT` | `30` | Timeout HTTP en secondes |
| `HTTP_RETRIES` | `3` | Nombre de retries |
| `LOG_LEVEL` | `INFO` | Niveau de log |
| `TRANSLATION_PROVIDER` | `google` | Fournisseur de traduction |

## Utilisation

### CLI

```bash
# Conversion complète avec push GitHub
wptom convert "https://example.com/article" --repo mon-doc --lang fr

# Mode dry-run (génère localement sans push)
wptom convert "https://example.com/article" --repo mon-doc --lang fr --dry-run

# Repository privé
wptom convert "https://example.com/article" --repo mon-doc --private

# Aide
wptom --help
wptom convert --help
```

### API REST

```bash
# Démarrer le serveur
wptom serve

# Ou directement
uvicorn wptom.api:app --reload
```

Endpoint :

```bash
curl -X POST http://localhost:8000/convert \
  -H "Content-Type: application/json" \
  -d '{
    "url": "https://example.com/article",
    "repo_name": "mon-doc",
    "target_lang": "fr",
    "private": false,
    "dry_run": true
  }'
```

Health check : `GET /health`

### Docker

```bash
# Build
docker build -t wptom .

# Serveur API
docker run -p 8000:8000 -e GITHUB_TOKEN=ghp_xxx wptom

# CLI
docker run -e GITHUB_TOKEN=ghp_xxx wptom convert "https://example.com" --repo test --dry-run
```

## Déploiement Azure (azd up)

Le projet est prêt pour un déploiement en une commande via [Azure Developer CLI](https://learn.microsoft.com/azure/developer/azure-developer-cli/).

**Ressources provisionnées** : Resource Group, Azure Container Registry, Container App Environment, Container App, Log Analytics workspace.

### Prérequis

- [Azure Developer CLI](https://aka.ms/azd) installé
- Un abonnement Azure actif

### Lancement

```bash
# Se connecter à Azure
azd auth login

# Provisionner l'infra + build Docker + push ACR + déployer Container App
azd up
```

`azd` vous demandera un nom d'environnement et une région Azure, puis s'occupe de tout :

1. Crée le Resource Group `rg-<env>`
2. Crée l'ACR, le Container App Environment et le Log Analytics
3. Build le Dockerfile et push l'image vers l'ACR
4. Déploie la Container App avec l'image

L'URL de l'application est affichée à la fin dans `SERVICE_WEB_URL`.

### Commandes utiles

```bash
azd deploy         # Re-déployer après un changement de code
azd down           # Supprimer toutes les ressources Azure
azd monitor        # Ouvrir les logs dans le portail
```

## Tests

```bash
pytest
pytest -v --tb=short
coverage run -m pytest && coverage report
```

## Structure du projet

```
src/wptom/
├── __init__.py            # Version
├── api.py                 # FastAPI
├── cli.py                 # CLI Typer
├── config.py              # Configuration (.env)
├── models.py              # Modèles Pydantic
├── scraper.py             # Téléchargement + extraction
├── converter.py           # HTML → Markdown
├── images.py              # Images + liens
├── translator.py          # Traduction
├── github_publisher.py    # Création repo + push
└── pipeline.py            # Orchestration
```

## Pipeline

```
URL → Scraping → Extraction contenu → Download images
    → HTML → Markdown → Réécriture liens
    → Traduction → Écriture fichiers
    → Création repo GitHub → Commit + Push → URL repo
```

## Licence

MIT
