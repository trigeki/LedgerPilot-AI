# Operations: deployment, backup and recovery

## Production configuration checklist

1. Set `APP_ENV=production` (disables the OpenAPI docs).
2. Set `APP_USERNAME`, `APP_PASSWORD` and `API_TOKEN` (generate with `openssl rand -hex 32`).
3. Serve **only over HTTPS**: terminate TLS at a reverse proxy (Caddy, nginx, Traefik) in front of port 3000.
   Basic auth sends credentials with every request.
4. Set `BUSINESS_NAME` so the AI can tell your sales invoices from bills you received.
5. Choose an AI provider. With `openai`/`anthropic`, document content is sent to that provider. Review their
   data-retention terms and tell your users (see `/about`).
6. Put the data volume (`ledgerpilot-data` in Docker, or `backend/data/` locally) on encrypted storage.
7. Schedule backups (below) and test a restore.

## What to back up

| Item | Location (Docker) | Location (local) |
|---|---|---|
| Database | `/app/data/ledgerpilot.db` | `backend/data/ledgerpilot.db` |
| Uploaded files | `/app/data/uploads/` | `backend/data/uploads/` |
| Configuration | `.env` (store separately; contains secrets) | `.env` |

## Backup (safe while the app is running)

SQLite runs in WAL mode, so **do not copy the `.db` file directly** while the app is running. Use SQLite's online
backup API:

```bash
docker compose exec backend python -c "import sqlite3; s=sqlite3.connect('/app/data/ledgerpilot.db'); d=sqlite3.connect('/app/data/backup.db'); s.backup(d); d.close()"
```

```bash
docker compose cp backend:/app/data/backup.db ./ledgerpilot-$(date +%F).db
```

```bash
docker compose cp backend:/app/data/uploads ./uploads-$(date +%F)
```

The in-app **Settings → Export all data (JSON)** is a human-readable export, not a restorable backup.

## Restore

1. Stop the stack: `docker compose down`.
2. Copy the backup database to `/app/data/ledgerpilot.db` and the uploads to `/app/data/uploads/` in the volume.
3. Start the stack and open **Audit trail**. The chain must show *verified*. A broken chain means the backup is
   incomplete or was modified.

**Verified procedure (pre-release audit):** an online backup was taken with the backup API while the server was
running. The backup and the uploads folder were then served by a second, fresh server instance. The result was the
same transaction count (94), documents (9) and audit chain (234 events, valid).

## Upgrades

v0.1 has no schema migrations: tables are created on start-up. Back up before upgrading. Alembic migrations are on
the roadmap.

## Retention

**Settings → Delete all data** is permanent. Financial records are often subject to statutory retention periods,
so export and back up before deleting, and check your obligations with a qualified adviser.
