# Documentation

This documentation accompanies the development of the Gartenmanager
association-management software and is extended continuously with every
new feature -- not added afterwards at the end, but written while the
decisions and reasoning are still fresh.

## Modules

- [Members & Parcels](./module-members-parcels.md) -- core module, always active
- [Work Hours](./module-work-hours.md) -- work sessions, sponsorships, club roles
- [Metering (Water & Electricity)](./module-metering.md) -- shared codebase for both media
- [Insurance](./module-insurance.md) -- configurable insurances per parcel, billed in advance
- [Support (helpdesk)](./module-support.md) -- links helpdesk conversations (FreeScout, Zammad, Znuny, osTicket, Zendesk, Freshdesk) to members, parcels, and the task board
- [Purchase Requests](./module-purchase-requests.md) -- two-person approval principle for club expenses
- [Calendar](./module-calendar.md) -- community calendar, birthdays, council presence/absence, ICS export
- [Public Signup API](./module-public-api.md) -- CMS-agnostic public API for external site connectors (WordPress plugin included)
- [Finances](./module-finances.md) -- annual invoicing, payments, dunning reminders, bookkeeping categories
- [Applicants](./module-applicants.md) -- applications for free garden plots, from the website form or entered by hand
- [External contacts](./module-external-contacts.md) -- suppliers, craftsmen, authorities; linkable from incoming invoices and purchase requests
- [Reporting](./module-reporting.md) -- club figures over time as charts (members, plots, applicants, work hours, electricity)
- [Notes](./module-notes.md) -- Markdown notes (meetings and more) with a club-wide taxonomy; the .md file in the cloud is the master
- [Processes](./module-processes.md) -- club-defined process templates (stages with their own fields), run for a plot, a member or an applicant
- [Custom fields](./module-custom-fields.md) -- club-defined fields (and yes/no groups with sub-fields) on members and parcels, set up by a system admin
- [Signatures](./module-signatures.md) -- documents sent for an electronic signature via a signing service (DocuSeal), prefilled from and written back to member data

## Cross-cutting topics

- [User documentation](../user-docs/STYLE.md) -- the end-user guide (published at docs.parcella.org); how to write and update it

- [Architecture overview](./architecture.svg) -- one-page diagram of clients, app layers, storage, modules and external services
- [Application architecture](./architecture-application.svg) -- request lifecycle, module map (router, templates, API, domain logic, models), shared layers and background loops
- [Architecture Decisions](./ADR/README.md) -- why certain things are built the way they are
- [Operations](./operations.md) -- Docker, migrations, SMTP setup, troubleshooting
- [Release policy](./release-policy.md) -- patch/minor/major per change, release schedule, merge windows
- [Security](./security.md) -- what protects the app, what a review fixed, what's still open
- [Automated Tests](./testing.md) -- testing philosophy, execution, known limits
- [Website Plugin Protocol](./website-plugin-protocol.md) -- how a CMS plugin receives drafts from Parcella
- [Publishing the CMS plugins](./cms-plugins-publishing.md) -- Drupal, Joomla, TYPO3, Contao and WordPress marketplaces
- [i18n & l10n](./i18n-l10n.md) -- languages, region/currency, how to add a new one
- [Responsive Design](./responsive-design.md) -- mobile layout patterns for new templates

## For new modules

The following pattern has proven itself when building a new module (see
Architecture Decisions for details):

1. Models in the module's file under `app/models/` (a new file for a new
   module), re-exported from `app/models/__init__.py` (ADR 0146); enum
   values **always uppercase** (see the
   lesson learned from several bugs around this)
2. Migration in `migrations/versions/`, revision name under 32 characters
3. Router with `dependencies=[Depends(require_module("<name>"))]` -- both
   the web UI and the REST API from the start (API-first rule)
4. Entry in `app/module_flags.py` (`MODULE_DEFAULTS`) -- default `True`
   unless the module opens a new public/unauthenticated attack surface
   (e.g. a public write endpoint), in which case default `False` and
   require an explicit opt-in (see the public signup API for why)
5. Entry in `app/routers/admin/settings.py` (`MODULE_FIELDS`) for the enable/disable UI
6. Navigation block in `app/templates/base.html` as a collapsible `nav-group`
7. If the module has something worth a headline number (open items, a
   count needing attention), a dashboard stat card in `app/main.py` +
   `app/templates/dashboard.html` -- gated on the module flag, matching
   the list page's own default filter exactly (see
   [Architecture Decisions](./ADR/0019-dashboard-stat-cards-the-pattern-new-modules-should-follow.md) for the pattern
   and a real bug that came from not doing this)
8. Translation keys in **all 7** `app/translations/*.json` files (de, en,
   pl, cs, sk, fr, nl) -- not just German -- see
   [i18n & l10n](./i18n-l10n.md). Any money value uses the `money` filter,
   any multi-column table gets a `.table-responsive` wrapper (see
   [Responsive Design](./responsive-design.md))
9. `tests/test_<module>.py` with at least one happy-path test
10. Write a new page here in `docs/` while the decisions are still fresh
11. If the module involved a cross-cutting architectural decision (not
    just domain logic for that module), add it as a new numbered file
    in [`docs/ADR/`](./ADR/README.md) rather than folding it into the
    module page -- one file per decision, listed in the ADR index
12. If the module (or a new connector/external service) changes the big
    picture, update [`docs/architecture.svg`](./architecture.svg) -- it is
    hand-maintained plain SVG, edit it in any text editor. Every new module
    also gets a row in the module map of
    [`docs/architecture-application.svg`](./architecture-application.svg):
    add it to `rows` in `docs/tools/architecture_application_svg.py` and
    re-run the script (the SVG is generated, don't edit it by hand)
13. Write the **user** documentation chapter in
    [`../user-docs/docs/modules/`](../user-docs/STYLE.md) -- every screen,
    field and button, with a screenshot manifest entry in
    `user-docs/tools/screens/<module>.yml` -- and add it to the `nav` in
    `user-docs/mkdocs.yml`. Published at <https://docs.parcella.org>.
