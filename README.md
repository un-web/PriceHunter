# Price Hunter

Local, single-user price anomaly discovery from public marketplace catalogs.

**Status:** v0.1 foundation. The CLI displays help and the installed version and validates local settings.

**Targets:** Ozon, Wildberries, Yandex Market, Megamarket, AliExpress. **Modes:** search query and product category; user-operated browser sessions where allowed. **Capacity goal:** 50–200 configured scenarios. **Alerts:** Telegram and email. No automatic purchases.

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

## Local configuration

Run `price-hunter --check-config` to validate defaults and process environment
variables. To load a local file, copy `.env.example` to `.env` and run
`price-hunter --check-config --env-file .env`. Nonempty environment variables
override file values. Relative paths resolve from the working directory.

`PRICEHUNTER_DATA_DIR` defaults to `data`. The database URL defaults to
`pricehunter.sqlite3` in that directory. To override it, use a local SQLite
file URL (`sqlite:///relative.db` or `sqlite:////absolute/path.db`). The
supported extensions are `.db`, `.sqlite`, and `.sqlite3`.
`PRICEHUNTER_LOG_LEVEL` accepts `DEBUG`, `INFO`, `WARNING`, `ERROR`, and
`CRITICAL`.

Telegram and email credentials and addresses are optional. The SMTP port
defaults to `587`. Validation checks settings without creating directories,
opening the database, or contacting notification services. Notification
delivery and service-specific completeness checks belong to the transport
implementations.

## Checks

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

## Веб-панель

После обновления кода перезапустите процесс панели с прежними параметрами запуска. Работающий сервер регистрирует страницы при старте.

Запустите `price-hunter-dashboard` и откройте `http://127.0.0.1:8000`. При старте применяются миграции SQLite. На телефоне и планшете доступны те же страницы. Для доступа с другого устройства используйте локальный порт SSH-туннеля на этом устройстве, например `ssh -N -L 127.0.0.1:8000:127.0.0.1:8000 user@computer`, где `computer` — компьютер с панелью и настроенным SSH. Затем откройте тот же адрес в браузере устройства.

- В **Сценариях** задайте папку «Жёсткие диски» для поисков «6 ТБ» и «8 ТБ». Ссылка **Аномалии папки** покажет последние 100 находок этих сценариев вместе. При переносе сценария его находки отображаются в новой папке. В уведомлении указывается папка на момент обнаружения. Старые находки без сведений о сценарии доступны в общем списке.
- В **Корзине** вручную добавьте HTTPS-ссылку на карточку товара. Проверки сопоставляют точную ссылку с предложениями локального каталога, даже если сценариев нет. Показаны последние наблюдения по продавцу и варианту. Удаление ссылки сохраняет историю цен.
- Для примера добавьте `https://example.test/pricehunter-demo-ssd` в корзину, затем в **Управлении** нажмите **Запустить тестовую проверку**. Этот адрес есть во встроенном демокаталоге. CLI-воркер аналогично использует переданный ему файл фикстур. Ссылки на реальные товары получат цену только при наличии соответствующего наблюдения. Живой сбор с маркетплейсов пока не подключён.

## Offline fixture worker

After creating a scenario in the local dashboard, run `price-hunter-worker --once --fixtures config/offline-listings.example.json` to execute one bounded batch against **synthetic local fixtures only**. Scenarios whose marketplace is not supplied in that JSON file are not scheduled. The worker stores public-listing observations, anomalies labeled **unverified**, and pending Telegram/Email outbox entries in SQLite. It **never** contacts a marketplace or sends notifications. Repeat runs respect configured schedules. This command is not a continuous background service.

## Notification outbox delivery

The default command `price-hunter-dispatch` runs in **dry-run** mode, reports confirmed messages eligible for sending, and neither contacts external services nor changes delivery state. To explicitly send **independently confirmed** anomalies, configure Telegram or SMTP credentials locally and invoke `price-hunter-dispatch --send-confirmed`. The process sends a bounded batch once; it is **not** a background daemon. Unverified listing-only candidates are never dispatched, including those from `price-hunter-worker` with fake fixtures. Each channel records success, retryable failures and permanent failures independently in the SQLite outbox. Sending is at-least-once across crashes; a remote send followed by a crash before local acknowledgement can be repeated.

## Operator-owned browser mode (requirements v1.1)

The operator may open a **visible, separate Chromium profile** and sign in manually. Account passwords and cookies stay local in the dedicated browser profile; no browser session or login is controlled via Telegram. Browser startup alone does not turn on automated marketplace collection, which requires explicit per-site acceptable-use approval and adapter support. See [amended requirements](docs/REQUIREMENTS.md) and [ADR-0002](docs/decisions/0002-operator-browser-session.md).

## Browser session controls and demo checks (PH-024)

Install the optional browser extra and browser binaries if you want to open a visible Chromium session:

```sh
python -m pip install ".[browser]"
python -m playwright install chromium
price-hunter-dashboard
```

Open http://127.0.0.1:8000, choose a marketplace and press **Открыть браузер**. The browser opens on `about:blank` with an isolated persistent profile in `data/browser_profiles/<marketplace>/`. Navigate manually, sign in yourself and finish any consent or MFA in that window. **Session running is not proof of sign-in.** Close the browser using the dashboard control. Reopening the same marketplace reuses its local profile; never commit or share the profile.

**Запустить тестовую проверку** runs the existing bounded worker against synthetic fixture offers (all marketplaces, with example region Москва), storing only unverified candidates locally. This button does **not** operate the open browser, visit any marketplace or send notifications. Real account-based catalog automation requires a separately approved integration and safe adapter.

## Подключение тестового Telegram-бота

1. В Telegram откройте [@BotFather](https://t.me/BotFather), отправьте `/newbot`, создайте отдельного бота Price Hunter Test. **Не публикуйте токен в GitHub, чате поддержки или логах.**
2. Скопируйте `.env.example` в локальный `.env` и установите только `PRICEHUNTER_TELEGRAM_BOT_TOKEN=...`. Оставьте `PRICEHUNTER_TELEGRAM_CHAT_ID` пустым. Этот файл исключён из Git.
3. Выполните `price-hunter-dispatch --env-file .env --pair-telegram`. Терминал покажет одноразовую команду `/start <код>`; отправьте её **своему** боту в личном чате и нажмите Enter в терминале. Chat ID будет записан локально в `data/telegram-pairing.json`, связанном с конкретным токеном.
4. Отправьте одно проверочное сообщение командой `price-hunter-dispatch --env-file .env --test-telegram`. Это отдельный тест отправки, **не запускает мониторинг и не отправляет сообщения из очереди аномалий**.

Привязка использует Telegram Bot API `getUpdates`. Если уже работает другой опрашивающий процесс или webhook, остановите его или используйте отдельного тестового бота. Чтобы проверить конфигурацию без сообщений, запустите `price-hunter-dispatch --env-file .env` (dry-run). Только `--send-confirmed` отправляет подтверждённые аномалии из очереди. Не размещайте содержимое локального каталога `data` в публичном репозитории.
