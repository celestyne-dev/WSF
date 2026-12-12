# Deployment Guide — Women Shaping Futures

Target architecture: a single Hostinger VPS running

```
Nginx
  ├── serves the React/Vite production build (static files)
  ├── proxies /api/  ->  Gunicorn  ->  Flask  ->  PostgreSQL
  └── serves /media/ directly from disk
```

No Docker, no Kubernetes, no Redis, no Celery, no CDN, no managed email
service. Scheduled publishing runs via a plain cron entry or systemd timer
calling an existing Flask CLI command — not a message broker.

This document describes how to deploy safely. **It does not deploy
anything itself** — every command below is something an operator runs
manually on the real VPS, in their own shell, after reviewing it.

---

## 1. Architecture recap

| Layer | Technology | Notes |
|---|---|---|
| Frontend | React + Vite, built to static files | Served by Nginx from `frontend/dist` |
| API | Flask, served by Gunicorn (WSGI) | Bound to `127.0.0.1:8000`, never exposed directly |
| Database | PostgreSQL | One instance; separate `_dev`/`_test`/production databases |
| Media | Local VPS filesystem | Uploaded via Flask, served by Nginx |
| Scheduler | cron or systemd timer | Calls `flask publish-due-content`; no Celery/Redis |

## 2. Prerequisites (installed once, manually, on the VPS)

- Python 3.12.x (matches local development — do not deploy on a different
  major version without testing)
- PostgreSQL server, reachable from the app (same host or private network)
- Node.js + npm (build-time only, for `npm run build`; the built static
  files are all that ships to the served directory — Node is never running
  as part of the live site)
- Nginx
- A dedicated, non-root system user to run the Gunicorn service (e.g.
  `womenshapingfutures`)

## 3. Filesystem layout (adjust to whatever actually exists on the VPS)

```
/var/www/womenshapingfutures/        <- the git checkout; replaced wholesale
├── backend/                            on every redeploy (fresh clone,
│   └── .venv/                          git clean -fdx, or similar)
└── frontend/
    └── dist/           # `npm run build` output — this is what Nginx serves

/var/lib/womenshapingfutures/        <- persistent data; NEVER inside the
└── media/              # MEDIA_ROOT — uploaded files   checkout above
```

Mutable uploaded media lives in its own tree, entirely separate from the
git checkout — not as a sibling directory alongside `backend/`/`frontend/`.
`/var/www/womenshapingfutures/` is expected to be disposable: a redeploy
that does a fresh clone, `git clean -fdx`, or replaces the directory
outright must never be able to touch real uploads. `config.py`'s
`require_production_settings` enforces this at startup — it refuses to
start if `MEDIA_ROOT` resolves anywhere inside the checkout root (the
parent directory containing both `backend/` and `frontend/`), not just
inside `backend/` itself. `/var/lib/womenshapingfutures/` above is one
conventional choice for this kind of persistent, non-checkout data; any
separate location works equally well — the separation is what matters,
not the exact path.

Do not assume these directories exist yet — creating them (and setting
their ownership/permissions) is a manual VPS operation, not something this
repository does for you.

## 4. Environment configuration

Copy `backend/.env.example` to `backend/.env` on the server and fill in
**real** values — never commit this file, and never reuse a development
secret in it. See that file for the full, documented variable list. The
ones that matter most for going to production safely:

| Variable | Production requirement |
|---|---|
| `FLASK_CONFIG` | `production` |
| `SECRET_KEY` | Required. No default exists for `ProductionConfig` — the app refuses to start without a real value (see `config.py:require_production_settings`). Generate with `python -c "import secrets; print(secrets.token_hex(32))"`. |
| `JWT_SECRET_KEY` | Required, same rule as `SECRET_KEY`. Use a **different** random value, not the same one. |
| `REDIS_URL` | Required. The shared rate-limit store, e.g. `redis://127.0.0.1:6379/0` (or `redis://:PASSWORD@127.0.0.1:6379/0` when Redis has a password). The app refuses to start without it; see §15b. |
| `CSP_MODE` | Optional. `report-only` (default) or `enforce`; see §15a. |
| `COMMENT_IP_HASH_KEY` | Optional. Secret key for the comment IP hash (HMAC-SHA256). When unset, a key derived from `SECRET_KEY` is used. Changing either only makes older hashes unmatchable (they expire after 90 days anyway). |
| `TWO_FACTOR_ENCRYPTION_KEY` | Required. Fernet key that encrypts stored two-factor secrets. Generate once with `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"` and keep it in the root-readable env file and the backup secrets store: losing it makes every enrolled authenticator unreadable (each account then needs a Super Admin reset). |
| `DATABASE_URL` | Required. Must point at the real production database — the app refuses to start if it still contains `wsf_dev`/`wsf_test`. |
| `CORS_ORIGINS` | Required. Comma-separated exact origin(s), e.g. `https://womenshapingfutures.org`. The app refuses to start if this includes `localhost`/`127.0.0.1`. |
| `MEDIA_ROOT` | Absolute path entirely outside the deployment checkout (not a subdirectory of wherever `backend/`/`frontend/` live), e.g. `/var/lib/womenshapingfutures/media`. The app refuses to start if this resolves inside the checkout root. |
| `TRUSTED_PROXY_COUNT` | `1` (exactly one Nginx hop in front of Gunicorn). |
| `LOG_LEVEL` | `INFO` (or `WARNING` once things are stable). |
| `EMAIL_BACKEND` | Must be `smtp`. The app refuses to start in production with the `console` backend (see §4a) — it would log raw password-reset links. |
| `SMTP_HOST`, `SMTP_FROM_EMAIL` | Required when `EMAIL_BACKEND=smtp`. |
| `SMTP_PORT`, `SMTP_USERNAME`, `SMTP_PASSWORD`, `SMTP_USE_TLS`, `SMTP_FROM_NAME` | Fill in per whatever SMTP relay/provider you use — see §4a. |

### 4a. Outbound email (password recovery)

The forgot/reset-password flow (see `app/services/password_reset.py`)
sends a reset-link email through `app/services/email.py`, a small
provider-neutral service with two backends, selected by `EMAIL_BACKEND`:

- `console` — logs the email instead of sending it. **Local development
  only.** `config.py:require_production_settings` (run automatically by
  `create_app("production")`, and by `flask production-check`, §13)
  refuses to start if this is selected in production, because it would
  write a raw, usable password-reset link to the application log.
- `smtp` — sends via Python's standard library (`smtplib`/`email`), not
  a vendor SDK, so WSF isn't locked into one provider. Point it at
  whatever SMTP relay you have: the VPS's own mail transfer agent, or a
  transactional-email provider's SMTP endpoint (e.g. Postmark, SES,
  SendGrid, Mailgun — any of them work as plain SMTP, no provider-specific
  code is required).

Required when `EMAIL_BACKEND=smtp`:

| Variable | Notes |
|---|---|
| `SMTP_HOST` | Required. |
| `SMTP_PORT` | Default `587` (STARTTLS). |
| `SMTP_USERNAME` / `SMTP_PASSWORD` | Required by most providers; some internal relays allow unauthenticated local delivery and can leave these blank. |
| `SMTP_USE_TLS` | `true`/`false`, default `true`. |
| `SMTP_FROM_EMAIL` | Required. The reply-to/from address recipients see. |
| `SMTP_FROM_NAME` | Display name, default `Women Shaping Futures`. |

**Never** put any of these in a frontend `.env`/`VITE_*` variable — they
belong to the backend only, and the frontend never needs them.

The reset link itself is built from `FRONTEND_URL` (already set above) —
make sure that's the real `https://` production URL before anyone can
request a reset; an email with an `http://` or `localhost` link in
production means `FRONTEND_URL` is still wrong.

Changing any of these env vars requires a Gunicorn restart to take
effect — see §18's `systemctl restart` step; nothing picks up a changed
`.env` file without one.

Run `flask production-check` (see §13) after filling this in — it verifies
all of the above without touching the database and without ever printing
a secret value.

Frontend: copy `frontend/.env.example` to `frontend/.env.production` (or
set the same variables however your build pipeline reads them) with:

```
VITE_API_URL=/api/v1
VITE_USE_MOCK=false
VITE_MEDIA_BASE_URL=/media
```

Same-origin, root-relative values — Nginx proxies `/api/v1` and `/media` to
Flask/the filesystem from the same domain the frontend is served from (see
§15's route map), so there's no separate backend origin to hard-code, and
nothing to get wrong if the domain ever changes. `.env.production` is
loaded automatically by `npm run build` (Vite's "production" mode) and
takes precedence over a stray `frontend/.env`/`frontend/.env.local` on the
build machine — **confirm neither of those two files exists on the VPS**
before building; `.env.local` in particular is loaded in every mode,
including production builds, and would silently win over `.env.production`
for any key it also sets.

`VITE_USE_MOCK` is fail-closed by design (`api/client.js`): mock mode only
turns on for the literal string `"true"`, so leaving it unset would already
be safe, but setting it explicitly to `false` here removes any ambiguity.
Every `src/api/*.js` module already routes to the real backend when this is
false, and never substitutes mock data on a failed request — a failed
request produces a real error/empty state in the UI, not fabricated
content (verified as part of this task's audit).

## 5. Backend setup

```bash
cd /var/www/womenshapingfutures/backend
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## 6. Database migrations

**Always** apply already-reviewed, already-committed migrations:

```bash
flask --app run:app db upgrade
```

**Never** run `flask db init` or `flask db migrate` against production —
those generate new migration files from the current model state, which is
a development-time authoring step, not a deployment step. A production
deploy only ever consumes migrations that were already written, reviewed,
and committed to this repository.

Before running `flask db upgrade` on a real deploy: **back up the database
first** (§10) and sanity-check the migration graph:

```bash
flask --app run:app db heads     # must show exactly one head
flask --app run:app db current   # confirms what's actually applied right now
```

Every command in this section uses `--app run:app` explicitly rather than
relying on Flask's bare CLI auto-discovery — see §11 for exactly why a
bare `flask ...` invocation can silently run against the wrong
configuration.

## 7. Bootstrap data (idempotent — safe to re-run)

```bash
flask --app run:app seed-roles       # roles/permissions — safe, idempotent
flask --app run:app seed-geography   # country reference table — safe, idempotent
flask --app run:app seed-pages       # required system Pages (About/Contact/Privacy/Terms/Cookies/Editorial Policy) — safe, idempotent
flask --app run:app seed-navigation  # header "primary"/"secondary" menus — safe, idempotent
flask --app run:app seed-footer      # footer's four canonical groups (Explore/Opportunities/About/Legal) — safe, idempotent
flask --app run:app seed-advertise   # /advertise page + its eight canonical offerings — safe, idempotent
```

`seed-pages` runs before `seed-navigation` because the header's "About"
link and the footer's Legal group both link to the real Page rows it
creates. It only ever creates a system page's row the first time it's
missing (by `key`) — an existing system page, whether seeded before or
since edited by an admin, is never modified. Without it, `GET
/api/v1/pages/public/<key>` 404s for every system page on a fresh
database, since the pages table starts empty and (unlike `seed-demo`)
nothing else in this app's normal boot path creates these rows.

`seed-navigation` bootstraps the public header's core sections (Stories,
Topics, People, Opportunities, Resources, Events, Community, Shop, and the
utility bar) the first time it runs, and — unlike a plain create-only
seed guard — heals a menu that already exists but is missing one of
those sections (e.g. after a later release added a new top-level page)
without ever renaming, reordering, or removing anything already saved
through AdminNavigation. Safe to re-run after every deploy.

`seed-footer` runs after `seed-pages` (its Legal/About items link to real
Page rows) and heals the footer the same way `seed-navigation` heals the
header: it adds any canonical destination (Resources/Events/Community/
Mentorship/Contact/Advertise/Cookies/Editorial Policy, etc.) missing from
an already-existing footer_explore/footer_opportunity/footer_wsf/
footer_legal group, without touching anything an admin has configured,
relabeled, or moved — including recognizing a legacy route link (e.g.
`url="/privacy"` from before Legal links were Page-backed) as already
satisfying its canonical destination, so it's never duplicated. It does
**not** seed footer settings (brand description, newsletter copy, contact
email, copyright text) or social links — `get_footer_settings()` already
has a safe blank-ish presentational fallback with no row required, and
this command's scope is limited to the canonical group/link structure
described in its own docstring (`app/services/footer.py:
heal_footer_defaults`); fabricating a specific social-media handle or
contact email as a "default" belongs to a deliberate admin decision
through AdminFooter, not an automated bootstrap.

`seed-advertise` bootstraps the single-row AdvertisePage (id=1) and its
eight canonical AdvertiseOffering rows (Sponsored Editorial, Sponsored
Series, Newsletter Sponsorship, Social Media Campaigns, Employer
Branding, Event Sponsorship, Sponsored Resources, Research Partnerships —
the same eight paid formats /partnerships describes and that are
selectable in its inquiry form). `GET /api/v1/advertise/public` 404s
whenever that page is missing or not "published" — the migration that
creates the row (`e7f3b2a9c1d4`) deliberately leaves it draft with no
content, so a freshly migrated, properly bootstrapped site still 404s on
`/advertise` without this command. It only ever acts on a genuinely
missing row or one that is still exactly that migration's untouched
placeholder (every field still at its migration default — see
`app/services/advertise.py:_is_untouched_placeholder`); any other
existing row, including one an administrator intentionally left in
draft, is left completely alone, publication status included. Each
offering is created only if no existing offering already has that exact
name, so an admin's own edits are never duplicated or overwritten. Safe
to re-run after every deploy.

**One-off: historical article redirects (SEO corrections, Dec 2026).**
`flask article-redirects-backfill` creates three `redirects` rows for old
article URLs that 404 (see `WSF_PLATFORM_HARDENING_PROGRESS.md`, "Technical
SEO corrections"). It is a dry run unless `--apply` is given, refuses the
whole run on any conflict, never touches article content or dates, and a
second `--apply` changes nothing. `--report-links` (read-only) lists stored
content that still contains the old slugs. It never runs automatically.

**Never run `flask seed-demo` in production.** It loads fictional
articles/jobs/opportunities/events for local development and manual
verification only.

## 8. First Super Admin

There is no default admin account and no hard-coded password anywhere in
this codebase. Create the first Super Admin explicitly, once, with a
strong password you generate yourself:

```bash
flask --app run:app create-superadmin --email you@womenshapingfutures.org --password '<a-real-strong-password>'
```

Never reuse a password that has appeared anywhere else (including any
development/demo password used while building this app) — treat this as a
brand-new credential.

## 9. Frontend build

```bash
cd /var/www/womenshapingfutures/frontend
npm ci          # reproducible install from package-lock.json — not `npm install`
npm run build   # outputs to dist/
```

Nginx serves `dist/` directly (see `deploy/nginx/womenshapingfutures.conf.example`).
Never run `npm run dev` in production, and never point Nginx at anything
other than the built `dist/` directory.

## 10. Backups (automated, encrypted, off-site)

`deploy/backup/wsf-backup.sh` runs daily from a systemd timer. Each run:
dumps PostgreSQL (`pg_dump -Fc`, checked with `pg_restore --list`), archives
`MEDIA_ROOT`, `PROTECTED_MEDIA_ROOT` and the backend `.env`, encrypts the
bundle with **age** to a public key only (the VPS cannot decrypt its own
backups), writes a SHA-256 checksum, uploads both with **rclone** to off-site
storage, verifies the upload (size, then a full re-download hash), applies
retention (newest **30 daily** and **12 monthly**; the monthly copy is made on
the 1st of each month, UTC), and deletes its local working files: no backup
stays on the VPS. Any failure exits non-zero, so systemd marks the run
failed (`systemctl status womenshapingfutures-backup`, `journalctl -u
womenshapingfutures-backup`).

Restorability fix: migration `c6f2b8d0e4a7` pins `search_path` on the search
functions. Without it, no dump of this database could be restored (the
article search index failed during `pg_restore`); run migrations before
relying on backups.

**One-time set-up on the VPS** (as root):

1. Tools:

   ```bash
   apt-get install -y age rclone postgresql-client
   ```

2. Keys. Create the key pair on a trusted computer, **not** the VPS, and keep
   the private key (`AGE-SECRET-KEY-...`) in the password manager or offline:

   ```bash
   age-keygen -o wsf-backup-identity.txt
   ```

   Copy only the public key line (`age1...`, printed by `age-keygen -y
   wsf-backup-identity.txt`) to the VPS:
   `/etc/womenshapingfutures/backup-recipients.txt` (chmod 600).
3. Off-site storage: an object-storage bucket (or SFTP host) with a provider
   that is not this VPS. Configure it with `rclone config` as root (stored in
   `/root/.config/rclone/rclone.conf`, chmod 600). Prefer credentials that can
   only write to that bucket, and enable the provider's object versioning or
   object lock if it offers them.
4. Database access: a read-only role is enough. Put its password in
   `/root/.pgpass` (chmod 600), never in a script or on a command line.
5. Configuration: copy `deploy/backup/backup.env.example` to
   `/etc/womenshapingfutures/backup.env`, fill it in, `chmod 600`. The script
   refuses to run if that file is readable by others, or if the recipients
   file contains a private key.
6. Schedule:

   ```bash
   cp deploy/systemd/womenshapingfutures-backup.service.example /etc/systemd/system/womenshapingfutures-backup.service
   ```

   ```bash
   cp deploy/systemd/womenshapingfutures-backup.timer.example /etc/systemd/system/womenshapingfutures-backup.timer
   ```

   ```bash
   systemctl daemon-reload && systemctl enable --now womenshapingfutures-backup.timer
   ```

7. First run and check:

   ```bash
   systemctl start womenshapingfutures-backup.service && journalctl -u womenshapingfutures-backup -n 30
   ```

**Before every deploy that includes a migration**, also run the backup service
once by hand (step 7) and confirm it succeeded.

**Restore test** (at least once a month, and after any change to the backup
set-up). `deploy/backup/wsf-restore-test.sh [latest | daily/<name> |
monthly/<name>]` downloads a backup, checks its SHA-256, decrypts it with the
private key (`AGE_IDENTITY_FILE`), checks the inner checksums, restores into
a **temporary** database `wsf_restore_test_<timestamp>`, checks the Alembic
revision (against `EXPECTED_ALEMBIC_HEAD` when set), prints representative
record counts (users, articles, pages, media), confirms sampled media rows
have their files, runs `flask --app run:app production-check` with the
restored `.env` against the temporary database, and finally drops the
temporary database and deletes every temporary file. It never touches the
live database or media. Run it on a separate machine with PostgreSQL, or on
the VPS with the private key copied in only for the test and deleted
afterwards.

**Full restore** (disaster recovery) uses the same steps as the restore test
but into the real database name and real media paths, after stopping the
service; follow the test's steps by hand.

### Hostinger specifics that still need checking

Not verified from this repository (no access to hPanel): whether the plan
includes Hostinger's own VPS snapshots/backups, their schedule, retention and
location, and whether they are stored off the VPS. Treat them, if present, as
an extra layer only: they are not encrypted with WSF's key and are not
restore-tested by this procedure.

## 11. Gunicorn

`backend/gunicorn.conf.py` is checked into this repository and is the
canonical way to run the app in production:

```bash
cd /var/www/womenshapingfutures/backend
source .venv/bin/activate
gunicorn -c gunicorn.conf.py "run:app"
```

`run:app` refers to the Flask app object created in `backend/run.py` via
`create_app(os.environ.get("FLASK_CONFIG", "development"))` — set
`FLASK_CONFIG=production` in the environment (already covered by `.env`
via `EnvironmentFile` in the systemd unit, §12) so it boots
`ProductionConfig`.

Worker count is not hard-coded — `GUNICORN_WORKERS` overrides the default
`(2 x CPU cores) + 1` heuristic. Pick a real number once you know the
VPS's actual CPU/RAM budget; see §14 for how that interacts with database
connection limits.

`flask run` (the Flask development server) must never be used in
production — only Gunicorn serves real traffic. `flask` itself remains
the right tool for CLI commands (migrations, seeding, the scheduler hook)
— but **never invoke it bare** in production. Without `--app run:app`,
Flask's own CLI auto-discovery finds `app/__init__.py`'s `create_app`
factory and calls it with no argument, silently loading
`DevelopmentConfig` regardless of what `FLASK_CONFIG` is set to in the
environment — `run.py`'s own `create_app(os.environ.get("FLASK_CONFIG",
...))` call is never reached at all. Every production Flask CLI command
in this document explicitly says `flask --app run:app ...` for exactly
this reason; `flask production-check` additionally fails hard (not a
warning) if the active `CONFIG_NAME` isn't `production`, as a second,
automated guard against this exact mistake.

## 12. Running as a service (systemd)

Example unit files are provided under `deploy/systemd/*.example` — copy,
edit the paths/user, then install manually:

```bash
sudo cp deploy/systemd/womenshapingfutures.service.example /etc/systemd/system/womenshapingfutures.service
# edit paths/user in the copy
sudo systemctl daemon-reload
sudo systemctl enable --now womenshapingfutures
```

Restart after a code deploy:

```bash
sudo systemctl restart womenshapingfutures
```

A `restart` briefly drops connections; a full zero-downtime rolling
restart would need multiple Gunicorn instances behind a load balancer,
which is not part of this architecture — don't promise zero downtime here.
`systemctl reload` sends Gunicorn a graceful `HUP` (workers finish their
current request, up to `graceful_timeout` in `gunicorn.conf.py`, before
restarting) and is a smaller disruption than a full restart when only
application code changed and the master process itself doesn't need to
restart.

Logs land in the systemd journal:

```bash
journalctl -u womenshapingfutures -f
```

## 13. Pre-flight check

Run this after configuring `.env` and before starting the service, and
again any time `.env` changes:

```bash
FLASK_CONFIG=production flask --app run:app production-check
```

**Always include `--app run:app`.** Without it, Flask's CLI
auto-discovery loads the app factory directly with no config_name
argument and silently runs `DevelopmentConfig` regardless of
`FLASK_CONFIG` — `production-check` itself now guards against exactly
this (it fails hard, not with a warning, if the active `CONFIG_NAME`
isn't `production`), but the explicit flag is what gets the real
production app checked in the first place, not a decoy.

It verifies `SECRET_KEY`/`JWT_SECRET_KEY`/`DATABASE_URL`/`CORS_ORIGINS`/
`MEDIA_ROOT`/`EMAIL_BACKEND` (and its required `SMTP_*` variables, see
§4a) are present and sane, **without printing any secret value** and
**without touching the database** (no migration, no seed, no write —
safe to run repeatedly, including against a live deployment).

## 14. Database connection pooling

Each Gunicorn worker is a separate process with its own SQLAlchemy
connection pool (default: 5 connections + 10 overflow — see
`config.py`'s `SQLALCHEMY_ENGINE_OPTIONS`). That means the realistic
upper bound on simultaneous database connections from this app is
approximately:

```
GUNICORN_WORKERS x (pool_size + max_overflow) = GUNICORN_WORKERS x 15
```

Check PostgreSQL's own `max_connections` (`SHOW max_connections;`) before
picking a worker count, and leave headroom for `psql`/admin/backup
connections on top of the app's own usage. Do not guess a large pool size
or worker count without doing this arithmetic against the real VPS's
Postgres configuration — that's how a small VPS Postgres instance gets
starved of connections under real load.

`pool_pre_ping` and `pool_recycle=1800` are already set (see `config.py`)
so a connection Postgres has silently dropped is detected and replaced
rather than surfacing as a request failure.

## 15. Nginx

An example site config is provided at
`deploy/nginx/womenshapingfutures.conf.example` — **not installed
automatically**. Review it, copy it into
`/etc/nginx/sites-available/`, adjust the domain/paths, symlink into
`sites-enabled/`, then:

```bash
sudo nginx -t      # validate syntax before touching the running config
sudo systemctl reload nginx
```

It covers:

- Serving the Vite production build from `frontend/dist`, with an SPA
  fallback (`try_files ... /index.html`) so direct navigation to a
  client-side route (`/learning/...`, `/admin/...`, a flat article slug
  like `/some-article-title`, etc.) works instead of a raw Nginx 404.
- Proxying `/api/` to Gunicorn on `127.0.0.1:8000`, forwarding `Host`,
  `X-Real-IP`, `X-Forwarded-For`, `X-Forwarded-Proto` — matched by
  `TRUSTED_PROXY_COUNT=1` in the backend and `forwarded_allow_ips` in
  `gunicorn.conf.py`.
- Serving `/media/` directly from disk (Flask is never in the hot path
  for delivering an uploaded image) with a sensible `Cache-Control`, and
  never executing anything in that directory as code.
- Long-lived immutable caching for hashed `/assets/*` build output;
  `no-cache` on `index.html` specifically, so it always reflects the
  latest deploy's asset hashes.
- Denying access to `.env`, `.git`, and other files that should never be
  reachable over HTTP.
- Basic gzip for text assets (images are already WebP from
  `app/services/media.py` — Nginx does not recompress them).

TLS/HTTPS is a prerequisite this document assumes gets provisioned
separately (Let's Encrypt/certbot, or Hostinger's own tooling) — **this
task does not issue a certificate**. Add the HSTS header
(`Strict-Transport-Security`) only after confirming HTTPS works correctly
end-to-end; sending it prematurely can lock returning visitors' browsers
out of ever falling back to plain HTTP for the header's `max-age`.

### 15c. Staff two-factor authentication (first deploy)

Accounts with the `super_admin`, `admin` or `editor` role (Super Admin, Admin,
Editor) must use TOTP two-factor authentication (`TWO_FACTOR_REQUIRED_ROLES`
in `backend/config.py`, the only place the list is kept). Two-factor is
optional for members and every other role. Nobody is
locked out by the deploy: at their next sign-in these staff see a set-up
screen (QR code + manual key), confirm one code, save their 10 recovery
codes, and are signed in. If someone loses both the authenticator and the
recovery codes, a Super Admin uses Studio -> Users -> the account -> "Reset
two-factor" (audited), after confirming who they are. Members can turn
two-factor on in Account -> Security.

### 15b. Redis (shared rate-limit store)

Rate limits (sign-in, sign-up, password reset, unsubscribe, contact, story
submission and image upload, and later comments; the full list is in
`backend/app/services/rate_limits.py`) are counted in Redis so every
Gunicorn worker shares one count. While Redis is unavailable the app counts
in PostgreSQL (`rate_limit_counters`) and logs `RATE LIMITING IS USING THE
DATABASE FALLBACK` (at most once a minute); it retries Redis every 30
seconds. It never falls back to per-process memory.

**Authentication limits are counted in PostgreSQL only.** These limits never
use Redis:

- sign-in;
- sign-up;
- password-reset request and submit;
- session refresh;
- two-factor challenge, setup and management;
- email-verification confirm and resend.

The full list is `AUTHORITATIVE_LIMITS` in `backend/app/services/rate_limits.py`.
These counters are shared by every Gunicorn worker. A Redis outage, restart or
flap never resets them. If PostgreSQL fails, the request fails rather than
going unlimited. Each counter is per client address and per endpoint, not
per account, so an attacker cannot lock a legitimate user out of their
account. Windows expire on their own, and nothing locks an account
permanently.

What the failover guarantees for every **other** limit (forms, newsletter,
comments and so on):

- **Redis back after an outage:** counts kept in PostgreSQL move into Redis,
  so the windows continue rather than restart. Exactly one worker claims
  each counter. The claim is committed only after Redis accepts the count.
  - If Redis fails or a worker dies mid-hand-over, the count stays in
    PostgreSQL.
  - If Redis applied the count but its reply was lost, the count can be
    applied twice. That is stricter, never looser.
- **Redis going down:** counts that existed only in Redis cannot be read,
  so each affected window restarts once per real outage. It never means
  "unlimited". A flapping Redis is not used again until two health checks
  in a row pass.
- **PostgreSQL also down:** the request fails instead of being let through.

Remaining limits:

- Counters are per client address, as seen by the app. Behind Nginx (§15)
  `TRUSTED_PROXY_COUNT` must match the real number of proxies (default 1),
  so the client's address is used, not the proxy's.
- An attacker spread across many addresses is not stopped by per-address
  limits. There is no per-account lockout by design.
- Two-factor codes (single use per time step) and recovery codes (single
  use) are enforced in the database, independently of these counters.

Install and secure it on the VPS (Ubuntu/Debian):

```bash
sudo apt-get install -y redis-server
```

In `/etc/redis/redis.conf`:

- `bind 127.0.0.1 ::1` and `protected-mode yes` (never expose port 6379).
- `requirepass <long random value>` (generate with
  `python3 -c "import secrets; print(secrets.token_urlsafe(32))"`), then use
  `REDIS_URL=redis://:<that value>@127.0.0.1:6379/0`.
- Persistence is not required: counters are short-lived. `save ""` and
  `appendonly no` are fine; losing counters on a Redis restart only resets
  the current windows.
- `maxmemory 64mb` and `maxmemory-policy volatile-ttl` (every counter has
  an expiry).

```bash
sudo systemctl enable --now redis-server
```

```bash
redis-cli -a '<password>' ping
```

Then confirm the app uses it:

```bash
flask --app run:app production-check
```

It prints `Rate-limit store: redis`; `database` there means Redis is not
reachable and is reported as a warning.

### 15a. Security headers and the Content Security Policy

The app sets these itself (`backend/app/services/security_headers.py`);
nginx adds only the static-file copies in the `/assets/` and `/media/`
blocks of `deploy/nginx/womenshapingfutures.conf.example`.

| Header | Where | Value |
|---|---|---|
| `Strict-Transport-Security` | production (`ProductionConfig.HSTS_ENABLED`), HTTPS requests only | `max-age=31536000; includeSubDomains` (no `preload`) |
| `X-Content-Type-Options` | every response | `nosniff` |
| `Referrer-Policy` | every response | `strict-origin-when-cross-origin` |
| `X-Frame-Options` | every response | `DENY` |
| `Permissions-Policy` | every response | unused powerful features `=()`; fullscreen, picture-in-picture, encrypted-media allowed only for WSF and the four video players |
| `Content-Security-Policy-Report-Only` | HTML pages | built per request; see below |

`includeSubDomains` applies HSTS to every subdomain of
womenshapingfutures.org. Before the first production deploy, confirm every
subdomain in use (if any) serves HTTPS. Do not add `preload` unless that
is a deliberate, separate decision: preload lists are hard to leave.

**CSP collection.** Browsers send violations to
`POST /api/v1/security/csp-report`; they are stored aggregated (directive,
blocked origin, page path, count; no IP, no query strings). Review with:

```bash
flask --app run:app csp-report-summary --days 7
```

**Switching from Report-Only to enforced** (after at least one week of
normal traffic with no unexplained violations):

1. Run `flask --app run:app csp-report-summary --days 7`. Every row must be
   explained: browser extensions (`chrome-extension`, `moz-extension`
   origins) and blocked third parties that WSF does not use are expected
   and harmless. Anything on a WSF page from a WSF feature is not:
   fix the code or add the exact origin to `build_csp()` and redeploy, then
   wait another week.
2. Also check after any change in Studio -> Settings -> Integrations
   (GA4, LinkedIn, Meta): each adds its own origins to the policy only when
   configured, so give each newly configured integration a report-only
   period too.
3. Add `CSP_MODE=enforce` to the backend environment file and restart the
   service (`sudo systemctl restart womenshapingfutures`).
4. Confirm: `curl -sI https://womenshapingfutures.org/ | grep -i content-security-policy`
   shows `Content-Security-Policy:` (not `-Report-Only`), then load the home
   page, an Article, a page with a video, /account, Studio, and complete a
   Paystack checkout in test mode; the browser console must show no CSP
   errors. Reports keep arriving in enforced mode, so keep checking the
   summary.
5. To roll back instantly: remove `CSP_MODE` (or set `report-only`) and
   restart. No deploy is needed.

## 16. Scheduled publishing

The app already has `flask publish-due-content` (see
`app/services/articles_workflow.py` for its concurrency-safety/
idempotency guarantees — safe to run on a schedule, safe to re-run, never
double-publishes). This task does not add Celery/Redis or any other
scheduler — it only documents invoking the existing command.

The same command also closes listings whose dates have passed: published/
scheduled Jobs past their deadline or expiry become `expired`, published
Opportunities past theirs become `closed` (idempotent, never deletes or
archives; listings without dates are untouched). The public site already
hides them by date, so this only keeps Studio accurate; no extra timer is
needed. `flask --app run:app expire-closed-listings` runs just that step.

It also runs the retention engine once a day (`app/services/retention.py`;
`flask --app run:app retention-run --dry-run` shows what it would remove):
analytics events 14 months, sign-in/sign-up IP and browser 12 months,
contact inquiries 2 years, inactive accounts 3 years (warning email 30 days
before), declined story submissions 12 months, password-reset tokens 24
hours, payment records 6 years, consent records 2 years after account
deletion, moderator-removed comment text 12 months. Periods are editable in
Studio -> Settings -> Retention (bounded). New accounts whose email was
never confirmed are removed after 30 days. This applies only to accounts
registered under the verification-required flow; older accounts, staff and
paid accounts are never touched.

Server/error logs (90 days) are not application-controlled: install
`deploy/journald/90-womenshapingfutures-retention.conf.example` and
`deploy/logrotate/womenshapingfutures.example` (cron log file).

It also clears article-comment IP hashes older than 90 days (comments keep
only an HMAC-SHA256 hash of the client address, for abuse review; never the
address itself). `flask --app run:app comments-purge-ip-hashes` runs just
that step; both are idempotent.

Read-only checks, safe on production at any time:
`flask --app run:app legal-pages-audit` (legal Pages and the browser
technologies in use; advisory) and
`flask --app run:app learning-lifetime-preflight` (/lifetime slug and
Lifetime plan; exits 1 on a slug conflict).

**Cron** (simplest option):

```cron
*/5 * * * * cd /var/www/womenshapingfutures/backend && /var/www/womenshapingfutures/backend/.venv/bin/flask --app run:app publish-due-content >> /var/log/womenshapingfutures/publish.log 2>&1
```

(Set `FLASK_CONFIG=production` and the rest of `.env` however cron reads
environment on this system — e.g. via a wrapper script that sources
`.env` first, since cron does not read it automatically. `--app run:app`
is not optional here: without it, cron's bare `flask publish-due-content`
would silently run against `DevelopmentConfig` regardless of
`FLASK_CONFIG`, exactly the auto-discovery trap described in §11.)

**systemd timer** (alternative): example unit + timer files are provided
at `deploy/systemd/womenshapingfutures-publish.{service,timer}.example` —
not installed automatically; same manual copy/edit/enable flow as §12.

## 17. Health checks

`GET /api/v1/health` returns `{"status": "ok"}` with no authentication and
no database query — safe and cheap for an uptime monitor or load balancer
health check. It intentionally reveals nothing about the environment,
dependency versions, or any count derived from user data. There is no
separate deep/readiness endpoint in this task's scope; if one is added
later, keep it distinct from this endpoint and keep it inexpensive (e.g. a
bare `SELECT 1`), and never let it leak a raw database error message.

## 18. Deployment sequence (manual — nothing here is automated)

1. **Back up** the database (§10) and media directory before any deploy
   that includes a migration.
2. **Pull** the reviewed, already-tested code (a specific commit/tag, not
   an untested branch).
3. **Activate** the virtualenv, **install** backend dependencies
   (`pip install -r requirements.txt`), then run `pip check` (it must
   report no broken requirements).
4. **Apply** committed migrations: `flask --app run:app db upgrade`.
5. **Seed** roles and permissions (idempotent; adds new permissions such
   as `comments.moderate` to existing roles):
   `flask --app run:app seed-roles`.
6. **Build** the frontend: `npm ci && npm run build`.
7. **Run** `flask --app run:app production-check` — fix anything it
   flags before proceeding.
8. **Review** `flask --app run:app legal-pages-audit` (implementation
   facts and warnings, e.g. a missing email-footer postal address) and
   `flask --app run:app retention-run --dry-run` before the first
   scheduled retention run.
9. **Restart** Gunicorn: `sudo systemctl restart womenshapingfutures`.
10. **Reload** Nginx only if its config changed: `sudo nginx -t &&
    sudo systemctl reload nginx`.
11. **Verify** health: `curl https://womenshapingfutures.org/api/v1/health`.
12. **Smoke-test** the site (§20).
13. **Verify** scheduled publishing is still wired up (cron/timer still
    enabled, hasn't been overwritten); it also runs account purges
    (`accounts-purge-due`) and the daily retention run.

## 19. Rollback

Record the exact commit/tag you deployed before you deploy it, so
"rollback" means "redeploy that known-good commit," not guesswork.

**Application code** rolls back cleanly by redeploying the previous
commit and restarting Gunicorn.

**Database migrations are the hard part.** A code rollback does not
automatically undo a schema change. Before treating `flask db downgrade`
as your rollback plan:

- Confirm the specific migration's `downgrade()` is actually safe and
  reversible for this migration (some are not, by nature — a dropped
  column with real data in it cannot be un-dropped by a downgrade).
- Prefer restoring from the pre-deploy backup (§10) over downgrading a
  live database, if the migration is at all destructive.
- A **forward fix** (a new migration that corrects the problem) is often
  safer than reversing history that other now-newer code may already
  depend on.

Do not treat `flask db downgrade` as the default rollback strategy — it's
one option, evaluated per-migration, not a blanket procedure.

## 20. Post-deploy smoke test

**Public pages** (each should load without error and without exposing
draft/private content):

- `/` (homepage)
- A published Article's flat URL (`/some-article-slug`)
- `/learning`
- `/jobs`
- `/opportunities`
- `/events`
- `/resources`
- `/directory`
- `/contact`

**Admin** (log in as the Super Admin created in §8):

- Login succeeds; an unauthenticated request to an admin API route is
  rejected (401/403 — never a Flask HTML debug page).
- Dashboard loads.
- Media library loads; a test upload of an allowed image type succeeds
  and appears via its `/media/...` URL.
- Articles list loads.
- Notifications bell/inbox loads.

**Backend:**

- `GET /api/v1/health` returns `{"status": "ok"}`.
- Search returns results for a known term.
- `flask publish-due-content` runs cleanly with 0 due articles (a no-op
  is not an error).

## 21. Security smoke test

- A draft (unpublished) Article's URL returns 404, not the draft content.
- An unauthenticated request to an admin API endpoint (e.g.
  `GET /api/v1/admin/notifications`) returns 401, not data.
- The frontend is built with `VITE_USE_MOCK=false` and genuinely calls the
  real API — check the Network tab, don't just trust the env file.
- Uploading a disallowed file type (anything outside
  `ALLOWED_IMAGE_EXTENSIONS`) is rejected, not silently accepted.
- A private-data admin endpoint (Contact inquiries, Mentorship
  applications, Story Submissions, Nominations, Partnership inquiries)
  requires the right permission — test with a logged-in account that
  deliberately lacks it and confirm a 403.
- Hitting `/api/...` with a path that doesn't exist returns the app's own
  JSON 404, not a Flask/Werkzeug HTML debug page, and never a stack trace.
- `curl -sI https://womenshapingfutures.org/` shows
  `Strict-Transport-Security: max-age=31536000; includeSubDomains`,
  `X-Content-Type-Options: nosniff`,
  `Referrer-Policy: strict-origin-when-cross-origin`, a `Permissions-Policy`
  and `Content-Security-Policy-Report-Only` (see §15a).
- `https://womenshapingfutures.org/.env` and
  `https://womenshapingfutures.org/.git/config` both return 404 (blocked
  by the Nginx config in §15).

## 22. Logging

Application logs (via `app/logging_config.py`) use a consistent
`timestamp LEVEL [logger] message` format and honor `LOG_LEVEL`. Under
systemd they land in the journal (§12); Gunicorn's own access/error logs
(`gunicorn.conf.py`) go to the same place by default.

**Never logged, anywhere in this app:** passwords, JWT tokens,
`Authorization` headers, full Contact messages, Mentorship application
answers, Story Submission bodies, or any other private submission
content. Server-side logs record that an event happened (a login, an
unexpected exception, a scheduler run) and enough to correlate it (a
request ID — see the `X-Request-ID` response header), not the sensitive
content involved.

## 23. What still needs manual VPS setup

This repository provides code, configuration templates, and this guide —
it does not and cannot do the following for you:

- Provisioning the VPS itself, installing PostgreSQL/Nginx/Python/Node.
- Creating the real `/var/www/womenshapingfutures/` (code checkout) and
  `/var/lib/womenshapingfutures/` (`MEDIA_ROOT`, kept separate from the
  checkout) directories and setting their ownership — the app's service
  user needs write access to `MEDIA_ROOT`; Nginx needs read access; never
  make anything world-writable.
- Issuing a TLS certificate and pointing DNS at the VPS.
- Installing the Nginx/systemd example configs from `deploy/` as real
  system files.
- Setting real values in `backend/.env` (never committed) and the
  frontend's production env file.
- Creating the first Super Admin account with a real, unique password.
- Setting up the actual backup schedule/retention/off-server copy and
  testing a restore.
- Any ongoing monitoring beyond the basic `/api/v1/health` endpoint —
  Sentry or a similar service is a reasonable **future** addition but is
  explicitly out of scope here (no vendor credentials are part of this
  repository).

## 24. Optional future enhancements (not built, not required)

- External error monitoring (e.g. Sentry) — would need its own account
  and DSN; not added here.
- A CI workflow that runs the backend/frontend test+build steps on every
  push (this repo has none yet) — a reasonable next step, kept simple
  (test + build only, no automated production deploy), not built as part
  of this task.
- A real XML sitemap endpoint — audited as part of this task and found
  not to exist yet; building one is a content-surface feature, out of
  scope for a production-hardening pass, and is called out as a
  remaining gap rather than invented here.
