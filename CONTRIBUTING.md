# Contributing to Gartenmanager

Thanks for your interest in this project! It's intended as open-source
software for allotment garden associations -- generic enough to be useful
beyond the association it originated from.

## License and what that means for you

This project is licensed under the **GNU Affero General Public License
v3.0 (AGPL-3.0)**. In short:

- You may freely use, modify, and redistribute the code.
- If you run a modified version **as a network service** (e.g. SaaS for
  other associations), you must make the source code of your version
  publicly available -- even without classic redistribution.
- Derivative works must likewise be licensed under AGPL-3.0 (copyleft).

By contributing (pull request), you agree that your code is licensed
under the same terms (AGPL-3.0).

**Exception: the CMS and helpdesk plugins in `integrations/`** are
licensed **GPL-2.0-or-later** (each has its own `LICENSE` file), because
the CMS marketplaces require it (drupal.org only hosts GPL-2.0-or-later
code; WordPress.org, Joomla's JED and the TYPO3 TER expect
GPL-compatible extensions). They talk to Parcella only over HTTP, so
they're separate works from Parcella itself (ADR 0108). Contributions to
`integrations/` are licensed GPL-2.0-or-later.

## How you can contribute

1. **Issues**: found a bug or have an idea? Open an issue before starting
   larger changes -- this avoids duplicate work.
2. **Fork & branch**: create a fork, work in a feature branch
   (`git checkout -b feature/my-change`).
3. **Pull request**: briefly describe what changes and why, and link
   the issue (`Fixes #123`). The template asks for the rest. CI runs the
   full test suite on every PR and has to pass before it can be merged;
   `main` only changes through pull requests, the maintainers' included
   (ADR 0119).

## Development environment

```bash
git clone <your-fork-url>
cd parcella
cp .env.example .env
docker compose -f docker-compose.dev.yml build web
docker compose -f docker-compose.dev.yml run --rm --entrypoint alembic web upgrade head
docker compose -f docker-compose.dev.yml up -d
```

The app then runs at http://localhost:8000, its OpenAPI schema at
http://localhost:8000/api/openapi.json (the rendered API reference is
https://docs.parcella.org/api/).

## Code conventions

- **Language**: this is an open-source project meant for adoption by any
  allotment garden association, in any country -- **English is the one
  and only base/authoring language**, for code and prose alike. Technical
  identifiers (class/table/column names, function names, URLs, API
  endpoints) are in English, as always. User-facing UI text (labels,
  error messages, email content) is now also written in **English
  first**, then translated into the other supported languages (German,
  Polish, Czech, Slovak, French, Dutch) via the i18n system; see
  [i18n & l10n](./docs/i18n-l10n.md) for how that works and what a new
  module needs. Code comments and docstrings should be written in
  **English** too going forward. A fair amount of existing German-language
  comments/docstrings remain from before this policy and are being
  translated incrementally rather than in one disruptive sweep -- if
  you're touching a file for another reason, translating its comments to
  English while you're in there is welcome, but not required just to make
  an unrelated change (see
  [Architecture Decisions](./docs/ADR/0020-english-becomes-the-one-and-only-base-authoring-language.md) for the
  history of this policy and the identifier-vs-UI-text split it grew out
  of).
- **Genericity**: new fields/functions should, where sensible, not only
  fit the originating association but allotment garden associations in
  general (e.g. configurable area types instead of hard-coded A/B/C
  logic, in case other associations need different categories).
- **Migrations**: every model change in `app/models/` needs an
  accompanying Alembic migration:
  ```bash
  docker compose -f docker-compose.dev.yml run --rm web alembic revision --autogenerate -m "Short description"
  ```
  Always review a migration manually before committing it --
  autogenerate occasionally misses things (e.g. renames are detected as
  drop+create).
- **API schemas**: new/changed models should get matching Pydantic
  schemas in `app/schemas.py`, so they're available via the REST API.
- **Tests**: new modules should come with a `tests/test_<module>.py` file
  with at least one happy-path test (see [docs/testing.md](./docs/testing.md)
  for the testing philosophy and how to run the suite).

## Releasing (maintainers)

1. Bump `app_version` in `app/config.py` to the new version number, in a
   pull request like any other change, and merge it.
2. On the updated `main`: `git tag vX.Y.Z` (must match `app_version`
   exactly) and `git push origin vX.Y.Z`.

Pushing the tag triggers `.github/workflows/release.yml`: it runs the full
test suite (the same `ci.yml` job every PR runs), then (only if that passes and the tag matches `app_version`)
builds and pushes `ghcr.io/parcella-garden/parcella:X.Y.Z` and `:latest`. See
[ADR 0068](./docs/ADR/0068-publish-web-image-to-ghcr-prod-compose-split.md).

## What helps us most

- Translating module UI text into English (the i18n foundation exists --
  one language per installation, switchable in admin settings -- but not
  every module's UI text is fully translated yet; some still show German
  text even when English is selected; see `app/i18n.py` and
  `app/translations/`)
- Documentation for additional deployment scenarios
- Accessibility (a11y) of the templates
- Additional language translations (adding a new `app/translations/<code>.json`)

If you have questions: open an issue, we'll take a look.
