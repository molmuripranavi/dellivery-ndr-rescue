# Deploying for free: Render + Neon

| What | Where | Plan | Cost |
|---|---|---|---|
| The app (one web service) | Render | Free | 0 |
| The PostgreSQL database | Neon | Free | 0 |

Nothing else is created: no Render database, no Redis, no separate worker, no disk. According to
their websites in December 2026, neither free plan needs a payment card. **If either site asks you to
pay or choose a paid plan, stop.**

## If you already started the earlier, paid setup

Do this first. In the Render dashboard, look for a database called `ndr-db` and a service called
`dellivery-ndr-rescue`. Delete both from their **Settings** pages, and delete the old Blueprint.
Changing `render.yaml` may not delete them for you. Check the **Billing** page afterwards.

## Step 1: Create the database on Neon

1. Sign up at <https://neon.com> and stay on the **Free** plan.
2. Create a project:
   - Name: `dellivery-ndr-rescue`
   - Postgres version: **16** (the version our tests use)
   - Region: **AWS Singapore**, to be close to the app
   - Leave optional extras, such as Neon Auth, switched off.
3. On the project page choose **Connect**.
4. Switch **Connection pooling** off, then copy the connection string. It looks like
   `postgresql://USER:PASSWORD@ep-something.ap-southeast-1.aws.neon.tech/neondb?sslmode=require`

Copy only the part starting with `postgresql://`, without `psql` or quotes. If you forget to switch
pooling off, the app corrects the address itself.

**This string contains your database password.** Paste it only into Render. Do not put it in chat,
GitHub, screenshots or a file in this project.

## Step 2: Create the app on Render

1. Sign in at <https://dashboard.render.com> with GitHub.
2. Choose **New**, then **Blueprint**. Give access to `dellivery-ndr-rescue` only and select it.
3. Render asks for `DATABASE_URL`. Paste the Neon connection string.
4. Check the list before you confirm. It must show **one web service on the Free plan** and **no
   database**. Then apply it.
5. Wait until the service shows as live. The first build takes several minutes. The app creates its
   own database tables when it starts.
6. Copy the address (`https://....onrender.com`).

If Render did not ask for `DATABASE_URL`: open the service, choose **Environment**, add `DATABASE_URL`
with the Neon string, and save.

## Step 3: Keep a private copy of the encryption key

In the service's **Environment** tab, copy `PII_ENCRYPTION_KEY` into a password manager. If you ever
delete and recreate the Render service, it gets a new key, and the data already in Neon can no longer
be read. In that case, put the old key back, or start with a new Neon project.

## Step 4: Check it

1. `https://YOUR-ADDRESS/health/live` shows `{"status":"ok"}`: the app is running.
2. `https://YOUR-ADDRESS/health/ready` shows `{"status":"ok"}`: the database works too.
3. `https://YOUR-ADDRESS/ops` opens the dashboard. The password is `OPS_PASSWORD` in the
   **Environment** tab. The delivery list takes a few minutes to fill the first time.
4. Run the full test against the real TMS sandbox:

```bash
uv run python scripts/live_check.py https://YOUR-ADDRESS
```

## Optional: switch on the AI model

It helps with messages the rules cannot understand. Unlike everything else here it **costs money**: about
₹0.50 for each message it helps with (an estimate). Clear messages do not use it.

1. Sign in to the Claude Console, <https://platform.claude.com>, and add a small amount of credit.
2. Turn automatic top-up **off** and set a low monthly spending limit.
3. Create an API key and copy it. Never put it in chat, in GitHub or in the submission form.
4. In Render, open your service, then **Environment**, and add `ANTHROPIC_API_KEY` with the key.
   Save, and let Render redeploy.

The app also limits itself to 300 AI checks a day and 10 in each conversation. To switch AI off, delete
the variable. The default model, Claude Opus 5.6, needs Anthropic's 30-day data retention.

## What to submit

- `POST https://YOUR-ADDRESS/api/eval/conversations`
- `POST https://YOUR-ADDRESS/api/eval/conversations/{id}/messages`

## What free hosting means

- **It sleeps.** After 15 minutes without visitors, Render stops the app. The next request wakes it and
  waits up to about a minute, or fails.
  Open `/health/ready` a few minutes before any planned demo, and tell the judges if you can.
- **Automatic messages stop while it sleeps.** First messages, reminders and unfinished TMS changes
  continue when it wakes. Deliveries that failed more than 30 minutes earlier are then not contacted
  automatically; use **Start conversation**. The evaluation API is not affected.
- **It is slower.** The free plan has a tenth of a processor.
- **Monthly limits.** Render gives 750 hours a month, enough for one service. Neon gives 100 compute
  hours, which is about 400 hours of the app being awake at Neon's smallest size. If Neon's limit is
  used up, the database stops until the next billing period, and so does the app.

In a test, the first request to the sleeping site returned an error (502) and the next took 19 seconds.
Give judges the [note for judges](JUDGES.md). We do not recommend a monitoring site that keeps the app
awake: Render staff have described that as abuse of the free plan. The reliable way to avoid sleeping is
a paid web plan.

To protect the allowance, open **Compute** settings for your Neon project's branch and set the maximum
size to **0.25 CU**, the smallest.

## Later updates

Each push to `main` deploys once the GitHub tests pass. The app updates the database as it starts. If
that fails, the new version does not start.

## If something goes wrong

| Problem | What to check |
|---|---|
| Log says `DATABASE_URL must be a PostgreSQL URL` | Paste it again, starting with `postgresql://`, without quotes |
| Log says `password authentication failed` | Copy the string from Neon again, with the password shown |
| `/health/live` works but `/health/ready` shows `unavailable` | Look at Neon: is the project active, and is its monthly allowance left? |
| First request is very slow | The app was asleep; try again after a minute |
| Evaluation API returns 401 | The TMS did not accept the `tms_api_key` in the request |
| Evaluation API returns 503 | The TMS did not respond for 40 seconds, or its rate limit did not clear in 75: try again |
