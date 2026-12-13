# Telegram scenario menu

The operator approved status, test notifications, scenario listing, recent
run failures, pause and resume in Telegram. This supersedes the
notification-only Telegram decision in ADR 0002 for these specific commands.

A separate opt-in local process reads Telegram messages via long polling.
It uses the private chat bound during setup and ignores older updates,
groups and all other chats. Scenario commands update the same records used
by the web UI. The queue checks the scenario flag when claiming jobs.
Jobs paused by the scheduler require their own recovery procedure.
Marketplace authentication stays inside the local browser.
