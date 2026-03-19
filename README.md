# wptom — Web Page To Markdown

[![Deploy to Azure](https://aka.ms/deploytoazurebutton)](https://portal.azure.com/#create/Microsoft.Template)

> **Recommended deployment** — use [Azure Developer CLI](https://aka.ms/azd):
>
> ```bash
> azd auth login
> azd up
> ```

A self-contained tool that takes a URL as input, extracts the main content, converts it to clean Markdown, optionally translates it, and publishes the result as a new GitHub repository.

## Features

- **Smart extraction** — Strips menus, ads, and noise via `readability-lxml`
- **Markdown conversion** — HTML → readable Markdown with `markdownify`
- **Image handling** — Downloads images locally and rewrites paths
- **Link rewriting** — Relative links converted to absolute URLs
- **Translation** — Automatic translation via Google Translate (free)
- **GitHub publishing** — Auto-creates repo + commit + push
- **Dry-run mode** — Generate locally without pushing, for review
- **REST API** — FastAPI with `/convert` endpoint
- **CLI** — Simple `wptom convert` command
- **robots.txt compliance** — Checked before each scrape

## Prerequisites

- Python 3.11+
- Git installed and in PATH
- A [GitHub Personal Access Token](https://github.com/settings/tokens) with `repo` scope

## Installation

### Quick deploy (no Python needed)

If you just want to deploy to Azure, you only need [Azure Developer CLI](https://aka.ms/azd):

```bash
git clone https://github.com/jlou07/wptom && cd wptom
azd auth login
azd up
```

That's it — Docker handles everything.

### Local development

```bash
git clone https://github.com/jlou07/wptom
cd wptom
```

**Windows (PowerShell):**

```powershell
py -3 -m venv .venv
.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
```

> **`py` not recognized?** Install Python from [python.org](https://www.python.org/downloads/)
> and **check "Add Python to PATH"** during setup.

**Linux / macOS:**

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
```

## Configuration

Copy `.env.example` to `.env` and set your token:

```bash
copy .env.example .env
# Edit .env and set GITHUB_TOKEN
```

Available variables:

| Variable | Default | Description |
|---|---|---|
| `GITHUB_TOKEN` | *(required)* | GitHub Personal Access Token |
| `TARGET_LANG` | `fr` | Default target language |
| `HTTP_TIMEOUT` | `30` | HTTP timeout in seconds |
| `HTTP_RETRIES` | `3` | Number of retries |
| `LOG_LEVEL` | `INFO` | Log level |
| `TRANSLATION_PROVIDER` | `google` | Translation provider |

## Usage

### CLI

```bash
# Full conversion with GitHub push
wptom convert "https://example.com/article" --repo my-doc --lang fr

# Dry-run mode (generate locally without push)
wptom convert "https://example.com/article" --repo my-doc --lang fr --dry-run

# Private repository
wptom convert "https://example.com/article" --repo my-doc --private

# Help
wptom --help
wptom convert --help
```

### REST API

```bash
# Start the server
wptom serve

# Or directly
uvicorn wptom.api:app --reload
```

Endpoint:

```bash
curl -X POST http://localhost:8000/convert \
  -H "Content-Type: application/json" \
  -d '{
    "url": "https://example.com/article",
    "repo_name": "my-doc",
    "target_lang": "fr",
    "private": false,
    "dry_run": true
  }'
```

Health check: `GET /health`

### Docker

```bash
# Build
docker build -t wptom .

# API server
docker run -p 8000:8000 -e GITHUB_TOKEN=ghp_xxx wptom

# CLI
docker run -e GITHUB_TOKEN=ghp_xxx wptom convert "https://example.com" --repo test --dry-run
```

## Deploy to Azure (azd up)

This project is ready for one-command deployment via [Azure Developer CLI](https://learn.microsoft.com/azure/developer/azure-developer-cli/).

**Provisioned resources**: Resource Group, Azure Container Registry, Container App Environment, Container App, Log Analytics workspace.

### Prerequisites

- [Azure Developer CLI](https://aka.ms/azd) installed
- An active Azure subscription

### Getting started

```bash
# Log in to Azure
azd auth login

# Provision infra + Docker build + ACR push + deploy Container App
azd up
```

`azd` will prompt for an environment name and Azure region, then handles everything:

1. Creates the Resource Group `rg-<env>`
2. Creates the ACR, Container App Environment, and Log Analytics workspace
3. Builds the Dockerfile and pushes the image to ACR
4. Deploys the Container App with the image

The application URL is displayed at the end as `SERVICE_WEB_URL`.

### Useful commands

```bash
azd deploy         # Re-deploy after code changes
azd down           # Delete all Azure resources
azd monitor        # Open logs in the Azure portal
```

## Tests

```bash
pytest
pytest -v --tb=short
coverage run -m pytest && coverage report
```

## Project structure

```
src/wptom/
├── __init__.py            # Version
├── api.py                 # FastAPI
├── cli.py                 # CLI (Typer)
├── config.py              # Configuration (.env)
├── models.py              # Pydantic models
├── scraper.py             # Download + extraction
├── converter.py           # HTML → Markdown
├── images.py              # Images + links
├── translator.py          # Translation
├── github_publisher.py    # Repo creation + push
└── pipeline.py            # Orchestration
```

## Pipeline

```
URL → Scrape → Extract content → Download images
    → HTML → Markdown → Rewrite links
    → Translate → Write files
    → Create GitHub repo → Commit + Push → Repo URL
```

## License

MIT
