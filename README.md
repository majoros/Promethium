# Promethium

Backend API for a heating-oil delivery business: customers and their tanks, delivery orders, trucks and drivers, invoices and payments. The web UI lives in [Promethium-UI](https://github.com/majoros/Promethium-UI).

FastAPI, SQLAlchemy (async), Alembic and PostgreSQL, on Python 3.15 managed with `uv`.

## Run it

Everything runs in one dev container (API, Postgres, migrations and sample data). Docker is the only requirement.

```bash
sbin/dev BUILD     # build the image; rerun after dependency changes
sbin/dev RUN       # start API on :7230 and Postgres on :7231 (Ctrl-C stops)
```

The first start migrates the database and seeds it with sample data. The API docs are at <http://localhost:7230/api/v1/docs>.

Other actions:

| Action | What it does |
| --- | --- |
| `sbin/dev SEED` | Drop and reseed the database |
| `sbin/dev BOOTSTRAP <email>` | Create the first admin, or reset a user's password |
| `sbin/dev CLEAN` | Delete the Postgres data directory |
| `sbin/test` | Test suite with coverage; HTML report in `htmlcov/` |
| `sbin/uml` | Regenerate the class diagrams in `docs/uml` |
| `sbin/mermaid` | Local Mermaid editor on :7234 for viewing them |

## Sample logins

Every seeded user has the password `12345678`.

| Email | Role |
| --- | --- |
| `admin@promethium.local` | Admin |
| `dispatch@promethium.local` | Dispatcher |
| `mike.driver@promethium.local` | Driver |

## Security

Login is email and password. Passwords are stored as Argon2 hashes. A successful login sets an HttpOnly, SameSite=Lax cookie holding a signed JWT; every other endpoint requires it and returns 401 without it.

Authorization is by role, enforced on the server in `managers/users.py`:

| Role | May |
| --- | --- |
| Admin | Everything, including user management |
| Dispatcher | Everything except user management |
| Driver | See and complete their own delivery orders only |

Known limitations: no login rate limiting, and a password change does not revoke sessions already issued.

## Configuration

Settings are read from environment variables with the prefix `PM_ENV_`.

| Variable | Default | Notes |
| --- | --- | --- |
| `ENVIRONMENT` | `PROD` | `DEV` enables the fixed dev signing key; the dev container sets it |
| `SECRET_KEY` | none | Required outside `DEV` |
| `ACCESS_TOKEN_TTL_MINUTES` | `720` | Session lifetime |
| `COOKIE_SECURE` | `True` outside `DEV` | HTTPS-only cookie |

Database settings use the prefix `PM_<ENVIRONMENT>_`, for example `PM_PROD_SQL_HOST`, `SQL_PORT`, `SQL_USER`, `SQL_PASSWORD`, `SQL_DATABASE`.

## Deploy

The production stack is Docker Compose on one VM: Postgres, the API (`Dockerfile`), the UI from the Promethium-UI repo, and Caddy in front for routing and TLS. Everything for it is in `deploy/`.

On a fresh Amazon Linux 2023 instance, open ports 22, 80 and 443 in the Lightsail console, then:

```bash
curl -fsSLO https://raw.githubusercontent.com/majoros/Promethium/main/deploy/setup-vm.sh && sudo bash setup-vm.sh
```

That installs Docker, clones both repos under `/opt/promethium` and writes `/opt/promethium/.env` with a generated signing key and database password. Log out and in, then:

```bash
/opt/promethium/Promethium/deploy/prod up
/opt/promethium/Promethium/deploy/prod bootstrap you@example.com
```

With no hostname the site is plain HTTP on the instance IP. With one, set `SITE_ADDRESS=your.host.name` and `PM_ENV_COOKIE_SECURE=true` in `.env` and run `prod up` again; Caddy obtains the certificate. `prod update` pulls both repos and rebuilds; `prod logs`, `prod ps` and `prod down` do what they say.

## Tests

```bash
sbin/test
```

The suite runs against SQLite with no container needed. The script adds coverage and writes an HTML report to `htmlcov/index.html`; plain `uv run pytest` works too.

## Layout

```text
src/promethium/
  routes/      FastAPI routers, one per resource
  managers/    business rules and role policies
  database/    SQLAlchemy models and CRUD
  schemas/     Pydantic request and response models
  alembic/     migrations
  commands/    dev seed and admin bootstrap
docs/
  openapi.json  generated API spec
  uml/          generated class diagrams
```
