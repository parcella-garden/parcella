# The REST API reference lives on docs.parcella.org

**Context:** Every instance served Swagger UI at `/api/docs` and ReDoc at
`/api/redoc`, linked from the admin menu. FastAPI's built-in pages load
their JavaScript and CSS from cdn.jsdelivr.net, and the
Content-Security-Policy added with the security headers
(`script-src 'self' 'unsafe-inline'`) blocks that. Both pages have
rendered blank since then, while the server still answered 200, so
nothing flagged it.

**Decision:**

- The reference is published at **https://docs.parcella.org/api/**: a
  docs page (`user-docs/docs/api/index.md`) with ReDoc embedded, pinned
  with an SRI hash. It started as a standalone HTML page, but that page
  had no docs header or menu, so readers lost their way back; as a
  normal docs page it keeps the header, tabs and language switcher, and
  sits in the Administration section next to API tokens. The User docs workflow exports `openapi.json` from
  the app (`app.openapi()`, no database needed) before every build, so
  PR builds fail if the export breaks, and the published reference
  matches the release tag the docs are built from. The export is
  gitignored, not committed.
- **ReDoc, not Swagger UI:** "Try it out" can't reach anybody's
  instance from the docs site, so Swagger's one advantage is gone, and
  ReDoc reads better.
- Instances turn off `/api/docs` and `/api/redoc` (`docs_url=None`,
  `redoc_url=None`). The admin menu has **no API documentation entry**
  any more: the reference is documentation, so it belongs to the docs
  site (menu Administration → REST API reference, and the home page),
  not to the app's administration. (For a few days after #486 the admin
  entry linked to the docs site; kermie had it removed.)
- **`/api/openapi.json` stays** on every instance, public as before,
  for API clients and code generators. It describes the instance's own
  version, which may differ from the latest release on the docs site.

**Rejected:**

- Vendoring the Swagger/ReDoc assets into `app/static/vendor/` so the
  CSP allows them: it keeps a third-party UI to update in every
  instance, for a page few clubs open, and the docs site is where
  people already look for documentation.
- Loosening the CSP for jsdelivr: one more script origin on every
  authenticated page, for the same little gain.
