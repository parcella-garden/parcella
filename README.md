# Parcella Garden Allotment Manager

---

[![License: AGPL v3](https://img.shields.io/badge/License-AGPL%20v3-blue.svg)](LICENSE)
[![Python](https://img.shields.io/badge/Python-3.12-blue)](https://python.org)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.162-green)](https://fastapi.tiangolo.com)
[![PostgreSQL](https://img.shields.io/badge/PostgreSQL-16-blue)](https://postgresql.org)

Parcella is an open-source web [application for managing allotment garden associations](https://parcella.org) AKA ("Kleingartenverein" / "Schrebergarten" associations): members, parcels,
lease administration, mandatory work hours and much more.

Started as a vibe-coding project for we became sick of these ill-architectured proprietary software - hopefully generic enough for any allotment garden association, in any country. If you miss anything, feel free to drop a line at https://forum.parcella.org - or just fix it yourself here on Github.

## This software provides (tech, operational and logical features):

- ✅ a responsive design so you can use it on your smart phone during your garden inspections, water meter reading etc...
- ✅ strict separation of association and lease
- ✅ REST API with JWT or personal API tokens and a published [API reference](https://docs.parcella.org/api/)
- ✅ Database migrations via Alembic
- ✅ a certain testing suite
- ✅ cloud storage of your choice for file dropping: Nextcloud, WebDAV or S3-compatible
- ✅ CMS integrations for your beloved website
- ✅ bullet proof runs against shannon and strix (for now)
- ✅ switch off and sort modules like "electricity" as you like it


📖 **User guide:** [docs.parcella.org](https://docs.parcella.org) -- every screen explained for board members. **Developer documentation:** [docs/](https://github.com/parcella-garden/parcella/tree/main/docs) (architecture, modules, ADRs).

---

## License

This project is licensed under the **GNU Affero General Public License v3.0** (see [LICENSE](./LICENSE)). In particular, this means: anyone who runs a modified version of this software as a network service (e.g. SaaS for other associations) must make the source code of that modified version publicly available. Details and contribution guidelines in [CONTRIBUTING.md](./CONTRIBUTING.md).

---

## Screenshot of the dashboard

![parcella dashboard](dashboard_screenshot.png "parcella screenshot")

## Features (current state)

### General

- ✅ Session-based login (cookie-based)
- ✅ Invitation system (no public sign-up)
- ✅ Advanced rights and roles via a group system: Admin, board and other users enjoy fine-grained access to modules.
- ✅ Member management (core data, multiple phone numbers, multiple email addresses, IBAN, soft delete for Admin/Board)
- ✅ Parcel management (status: active/terminated/deleted, area, termination)
- ✅ Many-to-many member ↔ parcel assignment, multiple parcels per member; every resident of a parcel is held jointly responsible, with no hierarchy between them
- ✅ CSV export and import (members, parcels) with duplicate detection
- ✅ Custom fields: add your own fields to members, parcels, inspections, external contacts and applicants, without touching the code
- ✅ Dashboard with live statistics (members, parcels, areas, plus open purchase requests and open helpdesk conversations when those modules are enabled)
- ✅ Public website forms, each switched on separately: work-session signup, contact form (creates a helpdesk request) and plot application. The signup lets an external CMS (WordPress, TYPO3, Contao, or anything else) submit work-session signups without a Parcella login, identifying only by parcel number (never a member name - the public site must not expose who lives where). Parcella matches the optional submitted name against the parcel's current residents and registers just that member if it's unambiguous, or every current resident as a precaution if it isn't, creating real participants the board can review and correct like any other signup. Off by default (it opens a public write endpoint) and protected by a regenerable shared token; a reference WordPress connector plugin (`parcella-connector`) is included under `integrations/wordpress/`, with all three forms and the community calendar behind one shared settings screen

### Settings

- ✅ Club settings (A/B/C area sizes, lang settings, SMTP configuration and much more)
- ✅ Custom club branding: upload your own logo and set your club's display name from Admin -> Settings, replacing the default tree icon and "Parcella" placeholder everywhere in the sidebar 
- ✅ i18n: 7 languages (German, English, Polish, Czech, Slovak, French, Dutch), one language per installation, switchable in admin settings, every module and the navigation fully translated. JSON translation catalogs, English as the base/authoring language and the runtime fallback for any missing key.
- ✅ l10n: region and currency are independent settings from language (e.g. an English-language UI can still show German number formatting and EUR). Number and money formatting (correct decimal/thousands separators and currency symbol position per
region); address display order adapts per region (continental
postcode-before-city vs. UK-style postcode-last).

### Modules (can be toggled and sorted in navigation)

#### Working sessions

- ✅ Work-hours system (year-based configuration, configurable per parcel or per member)
- ✅ Work sessions (standard and special), participant management with hours tracking
- ✅ Task backlog for work sessions: create tasks, optionally schedule to a session, optionally assign to a specific signed-up participant (workload label only - no member ability/health data stored, task matching stays a manual coordinator decision)
- ✅ Sponsorships (flat-rate hour credit for area coordinators)
- ✅ Club roles / extended board with work-hours exemption
- ✅ Annual work-hours report with CSV export

#### Water and electricity metering

- ✅ Water and electricity metering (metering points, meters, readings, consumption reports)

#### Insurance

- ✅ Freely configurable insurances and packages per parcel, billed in advance with the annual invoice, with annual report

#### Calendar module

- ✅ Calendar module: community calendar (member meetings, parcel inspections, work sessions - all in one simple upcoming-items list,  no full calendar-grid UI), member birthdays (with a dashboard "this week" widget highlighting round-number birthdays), board appointments, and self-service council absence logging (anyone with a login can enter their own). Each with its own ICS export - the community calendar's feed is public (embeddable on your public website), the other three require a private access token since they contain more sensitive information. Admins can add further calendars of their own

#### Support (helpdesk)

- ✅ No built-in ticket system -- the club's helpdesk is the canonical system for support conversations, chosen from a dropdown on Admin -> Integrations, one at a time: FreeScout, Zammad, Znuny / OTRS, osTicket, Zendesk or Freshdesk. Each one gets exactly the features its API supports (osTicket, for example, can only take new requests from the website contact form). Every logged-in member gets a "Support" nav link straight to it; staff additionally get a Parcella-side conversation list with automatic member/parcel matching (persistent identity mapping, never guessed when ambiguous), a live-fetched full message transcript, reply-to-customer, and one-click promotion of a conversation onto the task board. Off by default. See `docs/module-support.md`.

#### Purchase requests

- ✅ Purchase requests with a two-person approval principle (two distinct board members must approve before a purchase is made); open requests can be edited or withdrawn

#### Announcements module

- ✅ Author a piece of club news once (Markdown body, image, optional print override) and deliver it to all three channels - a paced email send to current members with notifications enabled (plus a one-off test send), a draft on the club's website, and a one-page branded PDF that auto-shortens and adds a QR code to the published website post if the full text doesn't fit. The website is chosen from a dropdown on Admin -> Integrations, one at a time: WordPress (its own REST API), a Markdown folder on cloud storage for static sites (Hugo, Jekyll, Eleventy, Astro, ...), or any CMS with a Parcella plugin following the open [website plugin protocol](docs/website-plugin-protocol.md). Ready-made, GPL-licensed plugins for Drupal, Joomla, TYPO3 and Contao are in `integrations/`. Parcella only ever creates drafts; publishing stays a human decision. Off by default, admin/board only. See `docs/module-announcements.md`.

#### Inventory module

- ✅ An asset register for everything the club owns (and personal items members store on club property, tracked with the same financial fields for insurance/liability purposes), grouped into freely-configurable categories and storage locations, with optional straight-line depreciation and a quantity-aware lending system for borrowable items (checkout/return, a suggested per-loan fee, a board-wide "who has what out right now" view). Full REST API alongside the web UI. See `docs/module-inventory.md`.

#### Cloud storage module

- ✅ Lets board/admin browse, upload to, and download from a per-parcel document folder in the club's own cloud storage (lease agreements, membership paperwork); the same storage holds incoming invoices, contact documents, backups and the Markdown website. Choose it from a dropdown on Admin -> Integrations, one at a time: Nextcloud, any WebDAV server (ownCloud, Seafile, HiDrive, Hetzner Storage Box, ...) or S3-compatible storage (AWS, Hetzner Object Storage, MinIO, Wasabi, ...). Off by default, admin/board only; who can see a folder's contents is managed directly in the storage, not by Parcella. See `docs/module-cloud-storage.md`.

#### Task board module

- ✅ A general kanban board (To Do / In Progress / Done) for club business that isn't tied to a work session, with drag-and-drop reordering, comments, @mentions and links to other records. Admin/board see everything; other groups can be given access to the cards they created or are assigned to. Cards can be synced from Nextcloud Deck. Separate from the work-hours module's session-scoped task backlog. Full REST API alongside the web UI. See `docs/module-tasks.md`.

#### Finances

- ✅ Annual invoice runs per parcel or member: define the items once (fixed amounts, leased area, water and electricity usage, insurance, missing work hours, levies), preview every invoice as PDF, finalize, then deliver by email, as a print bundle or into the cloud folder. Plus payments, reminders, incoming invoices, bank accounts, bookkeeping categories, a budget plan and a cash accounting statement. Off by default. See `docs/module-finances.md`.

#### Applicants

- ✅ A waiting list for free plots: applications from the website form or entered by hand, with a status and the board's notes. See `docs/module-applicants.md`.

#### External contacts

- ✅ Suppliers, craftsmen and authorities as companies and people, linked to invoices and purchase requests, and contact persons (relatives, helpers) linked to a member. See `docs/module-external-contacts.md`.

#### Notes

- ✅ Meeting minutes and other notes in Markdown, with categories, tags and search, optionally kept as files in the club's cloud storage. See `docs/module-notes.md`.

#### Processes

- ✅ Your own step-by-step procedures, such as a parcel handover: build a template from stages and fields, then run it for a parcel, member or applicant. See `docs/module-processes.md`.

#### Parcel inspections

- ✅ Inspection rounds with your own checklist and red/yellow/green ratings per parcel. See `docs/module-inspections.md`.

#### Reporting

- ✅ Club figures over the years as charts, read-only. See `docs/module-reporting.md`.

#### Electronic signatures

- ✅ Send documents such as leases or membership applications for signature through DocuSeal, already filled in with Parcella's data; the signed PDF is filed automatically. Off by default. See `docs/module-signatures.md`.

#### MCP connector for AI clients

- ✅ Lets an AI assistant search, read and write club notes, but only notes you explicitly release for it, and nothing else in Parcella. Off by default. See [ADR 0132](docs/ADR/0132-mcp-connector-released-notes-only.md).

---

## Architecture at a glance

[![Parcella architecture overview](docs/architecture.svg)](docs/architecture.svg)

Clients, the `web` container and its layers, storage, toggleable modules and
the optional external services. The reasoning behind each piece lives in the
[Architecture Decision Records](docs/ADR/README.md).

For the inside of the application -- the request lifecycle through the
middleware chain, and per module its router, template folder, REST API
router, domain logic and models -- see the
[application architecture](docs/architecture-application.svg).

---

## Tech stack

| Component | Technology |
|---|---|
| Backend | Python 3.12 + FastAPI |
| Templates | Jinja2 (server-side rendering) |
| CSS | Bootstrap 5 |
| Database | PostgreSQL 16 |
| Migrations | Alembic |
| i18n/l10n | JSON translation catalogs + Babel (number/currency formatting) |
| Calendar/ICS | icalendar (RFC 5545 feed generation) |
| Announcements | markdown (authoring), bleach (sanitizing), WeasyPrint (PDF), qrcode (print QR codes) |
| Container | Docker + docker compose |

---

## Install (self-hosting)

```bash
mkdir parcella && cd parcella
curl -O https://raw.githubusercontent.com/parcella-garden/parcella/main/docker-compose.yml
docker compose up -d
```

Then open <http://localhost:8000>. No `.env` needed, nothing exposed
beyond this machine; for HTTPS, updates and customizing see
[Production](#production).

## Quick start (development)

### 1. Clone and configure the repository

```bash
git clone https://github.com/parcella-garden/parcella.git
cd parcella
cp .env.example .env

# adjust .env as needed (passwords, SMTP, etc.)
```

### 2. Set UID/GID (avoids root-owned files on the host)

```bash
# only if you work on Linux. Please do not do this on Mac or Windows

echo "UID=$(id -u)" >> .env
echo "GID=$(id -g)" >> .env
```

### 3. Build the Docker container, migrate the database, and start

```bash
docker compose -f docker-compose.dev.yml build web
docker compose -f docker-compose.dev.yml run --rm --entrypoint alembic web upgrade head
docker compose -f docker-compose.dev.yml up -d
```

The application is now available at **http://localhost:8000**; documentation: **https://github.com/parcella-garden/parcella/tree/main/docs**

### 4. First login

An admin account is created automatically on first startup:

- **Email:** `admin@parcella.local`
- **Password:** `admin1234`

⚠️ **Please change the password immediately after your first login! Create yourself a new admin user and delete admin@parcella.local**

---

## REST API

Alongside the web UI, there is a full REST API under `/api/v1/`.

**Documentation:**

- API reference (latest release): https://docs.parcella.org/api/
- OpenAPI schema of your own instance (JSON): http://localhost:8000/api/openapi.json

### Authentication (JWT)

```bash
# Request a token
curl -X POST http://localhost:8000/api/v1/auth/login \
  -H "Content-Type: application/json" \
  -d '{"email": "admin@parcella.local", "password": "admin1234"}'

# Response: {"access_token": "...", "token_type": "bearer", "expires_in_minutes": 1440}

# Use the token
curl http://localhost:8000/api/v1/members \
  -H "Authorization: Bearer <access_token>"
```

Tokens are valid for 24 hours.

For integrations that run for longer (a script, an AI assistant via MCP),
create a **personal API token** instead: profile → *API tokens* (admins:
*Administration → API tokens*). It starts with `pct_`, is shown once,
goes in the same `Authorization: Bearer` header, acts with exactly its
user's permissions, and works until it expires or is revoked (or the
user's password changes). See ADR 0126.

### Key endpoints

A selection; the [API reference](https://docs.parcella.org/api/) lists every endpoint.

| Method | Path | Description |
|---|---|---|
| POST | `/api/v1/auth/login` | Request token (JSON) |
| GET | `/api/v1/auth/me` | Retrieve own profile |
| GET | `/api/v1/stats` | Dashboard statistics |
| GET | `/api/v1/members` | List members (search, pagination) |
| GET | `/api/v1/members/{id}` | Retrieve member incl. parcels |
| POST | `/api/v1/members` | Create member |
| PUT | `/api/v1/members/{id}` | Update member (partial update) |
| DELETE | `/api/v1/members/{id}` | Delete member (soft delete) |
| POST | `/api/v1/members/{id}/phone_numbers` | Add phone number |
| POST | `/api/v1/members/{id}/email-addresses` | Add email address |
| GET | `/api/v1/parcels` | List parcels (status filter) |
| GET | `/api/v1/parcels/{id}` | Retrieve parcel incl. members |
| POST | `/api/v1/parcels` | Create parcel |
| PUT | `/api/v1/parcels/{id}` | Update parcel (also status/termination) |
| POST | `/api/v1/parcels/{id}/assignments` | Assign a member |
| DELETE | `/api/v1/parcels/{id}/assignments/{aid}` | Remove assignment |
| GET | `/api/v1/club-settings` | Retrieve club master data (system admins: all settings except credentials) |
| PUT | `/api/v1/club-settings/{key}` | Set a setting (system admins only) |
| GET/PUT | `/api/v1/work-hours/configuration/{year}` | Work-hours configuration |
| GET/POST/PUT/DELETE | `/api/v1/work-hours/club-roles` | Club roles + assignments |
| GET/POST/PUT/DELETE | `/api/v1/work-hours/sessions` | Work sessions + participations |
| GET/POST/PUT/DELETE | `/api/v1/work-hours/tasks` | Task backlog, scheduling, assignment |
| GET/POST/PUT/DELETE | `/api/v1/work-hours/sponsorships` | Sponsorships |
| GET | `/api/v1/work-hours/evaluation/{year}` | Annual report |
| GET/POST/PUT/DELETE | `/api/v1/water/metering-points` | Water metering points + meters |
| POST | `/api/v1/water/metering-points/{id}/exchange` | Exchange water meter |
| GET/POST | `/api/v1/water/metering-points/{id}/readings` | Water readings (deleted under `/api/v1/water/readings/{id}`) |
| GET | `/api/v1/water/evaluation/{year}` | Water consumption report |
| GET/POST/PUT/DELETE | `/api/v1/electricity/metering-points` | Electricity metering points + meters (same shape as water) |
| GET/POST/PUT/DELETE | `/api/v1/insurance/insurances` | Insurances with their packages and prices |
| PUT/DELETE | `/api/v1/insurance/packages/{id}` | Packages (created under `/api/v1/insurance/insurances/{id}/packages`) |
| PUT/DELETE | `/api/v1/insurance/packages/{id}/prices/{year}` | Price of a package from a year on |
| GET/POST/PUT/DELETE | `/api/v1/insurance/contracts` | Contracts per parcel |
| POST | `/api/v1/insurance/contracts/{id}/change` | Change the package or end the contract on 1 January |
| GET | `/api/v1/insurance/evaluation/{year}` | Annual report |
| GET | `/api/v1/helpdesk/conversations` | List the active helpdesk's open conversation links |
| GET | `/api/v1/helpdesk/conversations/{id}` | Conversation link detail |
| PUT | `/api/v1/helpdesk/conversations/{id}/member` | Set/clear the matched member |
| PUT | `/api/v1/helpdesk/conversations/{id}/parcel` | Set/clear the matched parcel |
| POST | `/api/v1/helpdesk/conversations/{id}/task` | Create/link a task on the task board |
| GET/PUT | `/api/v1/helpdesk`, `/api/v1/website`, `/api/v1/cloud-storage` | Active helpdesk / website / cloud storage and their settings (admin; secrets never returned) |
| | `/api/v1/freescout/conversations...` | Deprecated alias of the helpdesk endpoints with the old field names |
| GET/POST | `/api/v1/purchase-requests` | List/create purchase requests |
| PUT | `/api/v1/purchase-requests/{id}` | Edit an open request (`POST .../withdraw` withdraws it) |
| POST | `/api/v1/purchase-requests/{id}/approve` | Approve (two distinct approvals needed) |
| POST | `/api/v1/purchase-requests/{id}/reject` | Reject (single rejection is enough) |
| GET | `/api/v1/public/work-sessions/upcoming` | Public, unauthenticated: upcoming sessions for external CMS forms |
| GET | `/api/v1/public/parcels` | Public, unauthenticated: parcel list for external CMS forms |
| POST | `/api/v1/public/work-sessions/signup` | Public signup, requires `X-Parcella-API-Token` header |

The API follows the same permissions as the web interface: admins and the
board have full access, everyone else gets what their groups grant
(read, write and delete per module).

---

## Database migrations (Alembic)

Schema changes go through Alembic rather than automatic `create_all()`.

```bash
# Apply migrations (also runs automatically on container startup)
docker compose -f docker-compose.dev.yml run --rm --entrypoint alembic web upgrade head

# Generate a new migration after a model change
docker compose -f docker-compose.dev.yml run --rm web alembic revision --autogenerate -m "Short description"
```

For an existing installation predating Alembic: see
[MIGRATION-NOTE.md](https://github.com/parcella-garden/parcella/blob/main/MIGRATION-NOTE.md).

---

## Production

### Using the published image

Running a club's own instance doesn't require cloning the whole repo or
building the image yourself. Versioned images are published to
[GHCR](https://github.com/parcella-garden/parcella/pkgs/container/parcella) on every
release. One file, one command:

```bash
mkdir parcella && cd parcella
curl -O https://raw.githubusercontent.com/parcella-garden/parcella/main/docker-compose.yml
docker compose up -d
```

Open <http://localhost:8000> on the same machine and log in as
`admin@parcella.local` / `admin1234`; you're asked to set a new password
right away. SMTP, branding and everything else are configured in the admin
panel, not in files.

What happens on first start, so you don't have to:

- the database schema is created and migrated (on every start, too);
- a random `SECRET_KEY` is generated into `data/secrets/secret_key`;
- the `data/` folders are created and given to the app's user.

**Nothing is reachable from outside this machine.** The app listens on
`127.0.0.1:8000` only and the database isn't published at all. For real
use, put a reverse proxy with HTTPS on the same host in front of it -- see
[HTTPS in production](#https-in-production) below.

Everything the running instance writes to disk -- Postgres data, uploaded
logos/avatars/announcement images, the generated secret key -- lives
under this one `data/` folder next to the compose file. **Back up the
whole folder**: without `data/secrets/secret_key`, stored SMTP/Nextcloud/
WordPress passwords in a database backup can't be decrypted. No named Docker volumes, no `-f` flags:
`docker-compose.yml` is Compose's own default-discovered filename, so
every command in this guide, and `/admin/system`'s "update available"
notice, works with bare `docker compose pull` / `up -d`. Pin
`PARCELLA_VERSION` in a `.env` file to a specific release for a
reproducible deploy instead of always tracking `latest`. A `.env` is
optional; see [.env.example](./.env.example) for what it can set.

**Upgrading from an older install** (named `postgres_data` volume, or no
`data/uploads` mount yet)? See
[MIGRATION-NOTE-DATA-LAYOUT.md](https://github.com/parcella-garden/parcella/blob/main/MIGRATION-NOTE-DATA-LAYOUT.md)
for the one-time manual migration -- back up first.

**Updating:** `docker compose pull` never updates the compose file
itself, so fetch it again each time (it's never edited locally, so that's
always safe -- this is also what `/admin/system`'s update notice shows):

```bash
curl -O https://raw.githubusercontent.com/parcella-garden/parcella/main/docker-compose.yml
docker compose pull && docker compose up -d
```

Before 6.4.0 the file published the database on port 5432 to every
network interface; the new one doesn't publish it at all and binds the
app to `127.0.0.1`. If you reached the app directly over your LAN on
port 8000, either put a proxy in front or restore that with a
`ports: !override` entry in `docker-compose.override.yml` (below). If you
never set `SECRET_KEY`, one is generated now and your stored passwords
are re-encrypted with it automatically; everyone has to log in once more.

### Customizing your deployment: use an override file, not local edits

If your setup needs anything `docker-compose.yml` doesn't already cover
-- most commonly a different port, or reaching the app from a reverse
proxy that runs in another container -- put that in a
**`docker-compose.override.yml`** next to `docker-compose.yml`, not by
editing `docker-compose.yml` itself.

Because the base file is named `docker-compose.yml`, Compose auto-merges
a `docker-compose.override.yml` sitting next to it automatically -- no
`-f` flag needed for either file, on any command:

```bash
docker compose pull
docker compose up -d
```

**List-valued settings (e.g. `ports`) merge by combining, not
replacing** -- if you just restate `ports:` in the override, you get
*both* the base file's port mapping *and* yours, not a swap. Use the
`!override` tag to fully replace one instead:

```yaml
# docker-compose.override.yml
services:
  web:
    ports: !override
      - "127.0.0.1:8082:8000"
```

The base file already runs uvicorn with `--proxy-headers
--forwarded-allow-ips=*`, so a proxy on the host needs no extra flags:
login throttling and the public form rate limits see the real client
address. Trusting forwarded headers from anyone is safe **only** because
the port is bound to `127.0.0.1`, so nothing but the local proxy can
reach the app. **Keep it that way:** never publish the port on
`0.0.0.0` (e.g. `"8000:8000"`) -- that exposes the app without HTTPS and
lets any client fake its IP address.

(A custom Postgres data path is no longer a common reason to need an
override -- the base file already bind-mounts it under `./data/postgres`
by default. Only add a `db:` block here if you need a *different* host
path than that.)

**Why this matters for updates:** `docker compose pull` only refreshes
the image `web:` points at -- it does nothing for the compose *file's
own content*, since that isn't something Docker pulls at all. If you
hand-edit `docker-compose.yml` directly (e.g. change `image:` to
`build:`, or just add flags inline) instead of using an override file,
that edit is permanent: nothing in the documented update flow, or in
`/admin/system`'s notice, will ever touch it again. Worse, `pull`/`up`
will keep running without any error either way, so a stale or
locally-diverged `docker-compose.yml` fails **silently** -- it looks
like the update succeeded while nothing actually changed. Keeping
customizations in a separate override file means `docker-compose.yml`
itself never needs local changes, and a future `curl -O` re-fetch of it
(if you ever need one) is always safe.

### Environment

The published `docker-compose.yml` defaults to `ENVIRONMENT=production`:
session and CSRF cookies are HTTPS-only (browsers accept that on
`http://localhost`, so the local trial still works) and HSTS is on.
`SECRET_KEY` is generated on first start unless you set one in `.env`. An
explicitly set key always wins; the app refuses to start in production
with the built-in default key, which is published in this repository.
Changing the key later logs everyone out and makes stored SMTP/Nextcloud
credentials unreadable -- keep `data/secrets/` (or your own key) with
your backups.

### HTTPS in production

Put Nginx (or Caddy, or any reverse proxy) with Let's Encrypt on the
same host, proxying to `127.0.0.1:8000`:

```nginx
server {
    listen 443 ssl;
    server_name verwaltung.myassociation.example;
    location / {
        proxy_pass http://localhost:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        # Needed for login throttling and the signup API's rate limit to
        # see the real client address (the compose file already runs
        # uvicorn with --proxy-headers). $remote_addr, not
        # $proxy_add_x_forwarded_for: that would keep a client-supplied
        # header, and uvicorn would believe the client's made-up IP.
        proxy_set_header X-Forwarded-For $remote_addr;
        proxy_set_header X-Forwarded-Proto $scheme;
    }
}
```

---

## Database structure

The core tables. Each module's own tables are described in its `docs/module-*.md`.

```
users                         – application users (not club members)
invitations                   – email invitation tokens
members                       – club members
member_phones                 – n phone numbers per member
member_emails                 – n email addresses per member
parcels                       – garden parcels
member_parcels                – m:n member <-> parcel assignment (with metadata)
club_settings                 – key-value store for club master data
work_hours_configuration      – year-based hours/rate configuration
club_roles                    – club offices (board, extended board, etc.)
member_club_roles             – member -> club role assignment (year-based)
work_sessions                 – standard and special work sessions
session_participations        – who attended which session (with hours)
sponsorships                  – area responsibilities (flat-rate hour credit)
change_history                 – generic audit log for field changes
metering_points, meters,
meter_readings                 – water/electricity metering
insurances, insurance_packages,
insurance_package_prices,
insurance_contracts,
insurance_contract_persons      – insurances, yearly prices, contracts per parcel
helpdesk_conversation_links     – helpdesk conversation cross-reference (see docs/module-support.md)
helpdesk_customer_ids           – member <-> customer id, per helpdesk
purchase_requests,
purchase_request_approvals      – purchase requests with two-person approval
```
