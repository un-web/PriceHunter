# Price Hunter

Local, single-user price anomaly discovery from public marketplace catalogs.

**Status:** v0.1 bootstrap. The CLI displays help and the installed version.

**Targets:** Ozon, Wildberries, Yandex Market, Megamarket, AliExpress. **Modes:** search query and product category; anonymous browsing. **Capacity goal:** 50–200 configured scenarios. **Alerts:** Telegram and email. No automatic purchases.

Start with [AGENTS.md](AGENTS.md), [requirements](docs/REQUIREMENTS.md), [architecture](docs/ARCHITECTURE.md), [roadmap](ROADMAP.md), [security](docs/SECURITY.md), and [acceptance criteria](docs/ACCEPTANCE_CRITERIA.md).

## Local setup

Use Python 3.12 or newer. From the repository root, create a virtual environment,
activate it, and install the project with its development dependencies.

```sh
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install ".[dev]"
price-hunter --help
python -m app --version
```

Run the same checks as GitHub Actions after installation.

```sh
ruff check .
ruff format --check .
pytest
```

Dependency installation may require network access. The CLI and checks run
without network access, credentials, or marketplace connections.

Use feature branches and pull requests. Do not commit credentials, local
profiles, or databases.
