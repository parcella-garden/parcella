# The settings API follows the admin panel, and request bodies are capped

**Context:** A security review on 2026-12-29. The settings API
(`/api/v1/club-settings`) and the admin panel edit the same
`ClubSetting` rows, but the API used its own, wider permission check.
Extends [ADR 0099](./0099-security-audit-2026-10.md).

**Decision:**

- **Writing a setting over the API needs a system admin**
  (`require_api_system_admin`: the ADMIN role or a `grants_system_admin`
  group, ADR 0041), the same as `/admin/settings` and
  `/admin/integrations`. `ClubSetting` isn't only club master data: it
  also holds server addresses, module flags and backup settings.
- **Reading is an allowlist.** Accounts that aren't system admins get
  `PUBLIC_KEYS` only. A new setting is therefore private until someone
  adds it there.
- **Credentials stay hidden by naming rule** (ADR 0099), now including
  `access_key`. A test walks every provider registry, so a secret field
  the rule doesn't match fails the build.
- **A body cap sits in front of everything that reads a body**
  (`app/body_limit.py`), because the CSRF check buffers form posts before
  anyone is authenticated. 2 MB without a valid session cookie, the size
  of the largest upload (backup restore) with one. It's in the app, not
  left to the reverse proxy, since not every proxy has a default limit.

**Consequences:** An API client that uses a board account to write
settings, or a non-admin account to read e.g. `modul_*`, gets 403 (or a
shorter list) and needs a system admin's token. API requests over 2 MB
are answered with 413; no endpoint takes files over the API today.
