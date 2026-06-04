# Music Agent v1 Operations

## Runtime model

- Deploy one public Render `web` service for FastAPI and the bundled frontend.
- Deploy one private Render `pserv` for MySQL 8 with a persistent disk mounted at `/var/lib/mysql`.
- Keep `MUSIC_AGENT_USE_MOCKS=false` in production.
- Use `https://www.suno-api.io` as `SUNO_BASE_URL` for v1 real generation.

## Required environment variables

```env
MUSIC_AGENT_ENVIRONMENT=production
MUSIC_AGENT_USE_MOCKS=false
MUSIC_AGENT_STORE_BACKEND=mysql
MUSIC_AGENT_SESSION_TTL_HOURS=168
OPENAI_API_KEY=
OPENAI_MODEL=gpt-5.1
SUNO_API_KEY=
SUNO_BASE_URL=https://www.suno-api.io
MYSQL_HOST=
MYSQL_PORT=3306
MYSQL_USER=
MYSQL_PASSWORD=
MYSQL_DATABASE=
MUSIC_AGENT_BOOTSTRAP_USERS=[{"username":"admin","password":"change-me-now","display_name":"Admin"}]
```

## User management

```powershell
music-agent create-user --username alice --password "strong-password" --display-name "Alice"
music-agent rotate-password --username alice --password "new-strong-password"
```

## Health checks

- `GET /health` returns lightweight app status and configuration flags.
- `GET /ready` verifies production-critical configuration and MySQL connectivity.

## Deploy checklist

1. Set `MUSIC_AGENT_USE_MOCKS=false`.
2. Confirm `SUNO_BASE_URL=https://www.suno-api.io`.
3. Confirm `GET /ready` returns `200`.
4. Create or rotate at least one real login account.
5. Run `pytest` before deploy.

## Troubleshooting

- If `GET /ready` returns `503`, check missing env vars first, then MySQL reachability.
- If login starts failing broadly, inspect app logs for repeated `401` or `429` responses.
- If planning fails, inspect OpenAI configuration and upstream status.
- If render submission or polling fails, inspect Suno credentials, upstream response codes, and recoverable `PENDING` messages in `/v1/renders/{task_id}`.
- The app stores project metadata and render state, but v1 still relies on upstream audio URLs instead of self-managed object storage.
