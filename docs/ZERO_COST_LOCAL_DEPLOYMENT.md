# Zero-cost local deployment

Last reviewed: 2026-12-13

## Decision and hosting boundary

The current hosting ceiling is **$0/month**. No Render service, paid disk, database, or other paid resource is authorized.

Render's free web-service filesystem is ephemeral. A persistent disk is a paid-service feature, so a free Render deployment cannot meet PermitSignal's SQLite durability requirement. Do not deploy the production database to a free Render instance.

For the $0 configuration, run the production container on the user's own computer. Docker Compose creates a named Docker volume mounted at `/data`; SQLite stores its database at `/data/permitsignal.db`. The volume survives container recreation and ordinary image upgrades. This is local hosting, not a public, always-on internet service. The computer and Docker must remain running for access.

The existing Dockerfile already defaults to the correct database path. The new `docker-compose.production.yml` sets production mode, requires an API key, binds the port to loopback only, and mounts the named persistent volume.

## Start locally

1. Install and start Docker Desktop.
2. From the repository root, create a private environment file:

   ```sh
   cp .env.example .env
   ```

3. Generate a strong API key and place it in `.env` as `PERMITSIGNAL_API_KEY`. Keep `.env` private; it is git-ignored. For example, generate a value with:

   ```sh
   python3 -c 'import secrets; print(secrets.token_urlsafe(48))'
   ```

4. Start the production-configured local container:

   ```sh
   docker compose -f docker-compose.production.yml up -d --build
   ```

5. Open `http://127.0.0.1:8000`. The dashboard will request the API key for protected actions. Check `http://127.0.0.1:8000/health` for service health.

## Persistence and backup

- The database lives in the Docker named volume `permitsignal_data`, mounted at `/data`.
- Recreating or upgrading the container does not remove the named volume.
- Do not run `docker compose down -v`; the `-v` flag deletes the database volume.
- Keep encrypted, independent backups. A local volume alone is not a backup against disk failure or loss of the computer.
- To create a consistent SQLite backup while the service is running:

  ```sh
  mkdir -p backups
  docker compose -f docker-compose.production.yml exec -T api python -c 'import sqlite3; src=sqlite3.connect("/data/permitsignal.db"); dst=sqlite3.connect("/tmp/permitsignal-backup.db"); src.backup(dst); dst.close(); src.close()'
  docker cp "$(docker compose -f docker-compose.production.yml ps -q api):/tmp/permitsignal-backup.db" "backups/permitsignal-$(date +%Y%m%d-%H%M%S).db"
  ```

  Protect the backup directory; it may contain operational records. Test restore before relying on a backup.

## Limitations and future hosted deployment

- This is $0 in additional hosting charges, assuming an existing computer, internet connection, and Docker installation. It is not a public hosted deployment and does not include managed uptime, off-site backups, or a separate network egress boundary.
- The API is bound to `127.0.0.1` intentionally. Do not expose it directly to the internet or forward port 8000.
- If public hosting becomes necessary, keep SQLite only with a provider-supported persistent disk mounted at `/data`, TLS ingress, secret injection, tested backups, and network-level outbound restrictions. Render's persistent disk requires a paid service; obtain and present the exact current monthly total before asking for approval. Do not create or sync paid infrastructure without explicit approval.
- A free cloud alternative would require a different persistence design (for example, a managed SQLite-compatible database), not a persistent SQLite file. That is a separate architecture decision and is not silently substituted here.
