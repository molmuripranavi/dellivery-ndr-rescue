# Deploying to Render

`render.yaml` describes everything Render needs: the app, its PostgreSQL database and its settings.
You never type a password or key. Render creates the database password and the encryption key.

**Cost.** In December 2026, Render's site listed about $7 a month for this web service and about $6
for this database, plus a small storage charge. Check the price Render shows before you confirm.
Do not switch to the free web plan for judging: it sleeps after 15 minutes without traffic and takes
about a minute to wake.

## First deployment

1. Sign up at <https://dashboard.render.com> with your GitHub account.
2. Choose **New**, then **Blueprint**.
3. Give Render access to the `dellivery-ndr-rescue` repository only, then select it.
4. Check that it lists one web service and one database, and the price. Then apply it.
5. Wait until the web service shows as live, and copy its address (`https://....onrender.com`).

Button names may differ slightly from these.

## Check it

Open `https://YOUR-ADDRESS/health/ready`. It should show `{"status":"ok"}`. Then run a full test
against the real TMS sandbox (it uses its own throwaway sandbox key):

```bash
uv run python scripts/live_check.py https://YOUR-ADDRESS
```

## Open the dashboard

Go to `https://YOUR-ADDRESS/ops`. The password is the `OPS_PASSWORD` value under the web service's
**Environment** tab in Render. Any name works; it is recorded next to your actions. The list fills in
about two to three minutes the first time.

## What to submit

- `POST https://YOUR-ADDRESS/api/eval/conversations`
- `POST https://YOUR-ADDRESS/api/eval/conversations/{id}/messages`

## Later updates

Each push to `main` deploys automatically once the GitHub tests pass. Database changes are applied
first; if they fail, the old version keeps running.

## If something goes wrong

| Problem | What to check |
|---|---|
| Deploy fails at the pre-deploy step | The database may still be starting: deploy again |
| `/health/ready` shows `unavailable` | The database is down or not migrated: see the service logs |
| Evaluation API returns 401 | The TMS did not accept the `tms_api_key` in the request |
| Evaluation API returns 503 | The TMS sandbox did not respond for 40 seconds, or its rate limit did not clear in 75: try again |
