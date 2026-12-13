# Notifications

Required independent channels: Telegram Bot API and email through SMTP/TLS.

Each verified or explicitly labeled unverified anomaly event is persisted before send. Outbox uses stable idempotency key per anomaly+channel+significant price change, retry backoff with bounded attempts, independent per-channel state, and delivery audit. Do not notify on every identical scan result.

Suggested defaults (operator configurable): immediate candidate alert after verification, repeat after additional 5% drop, daily digest, fault summaries. These defaults await confirmation.

Message includes product, marketplace, variant, current price, reference basis, deviation, verification confidence, observation timestamp, region, and direct source link. Never imply checkout price where only a public listing price is known.


## Тестовый Telegram-бот — отдельный канал уведомлений

Telegram не используется для управления поиском или для получения данных маркетплейсов. Для первого подключения достаточно одного токена выделенного бота из @BotFather: локальный CLI `price-hunter-dispatch --env-file .env --pair-telegram` показывает одноразовую команду /start и читает её из личного чата с помощью `getUpdates`. Привязка сохраняет идентификатор чата в `data/telegram-pairing.json` без самого токена. Повторно привязывайте чат после смены токена. Вручную заданный `PRICEHUNTER_TELEGRAM_CHAT_ID` продолжает работать.

Отдельная команда `price-hunter-dispatch --env-file .env --test-telegram` отправляет **ровно одно явно запрошенное тестовое сообщение**, без обращения к SQLite, очереди уведомлений или маркетплейсам. Остальные команды сохраняют режим dry-run по умолчанию и отправляют реальные уведомления только с явным `--send-confirmed`.
