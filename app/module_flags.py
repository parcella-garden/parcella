"""
Module flags: showing/hiding optional feature areas.

Concept:
- Every optional module has a key "modul_<name>" in the ClubSettings
  table (e.g. "modul_work_hours").
- If the key is missing (e.g. on existing installations without an
  explicit setting), the default in MODULE_DEFAULTS applies
  (deliberately True, so existing users don't lose anything).
- The flags are loaded once per request in a middleware and stored
  under request.state.module_flags -- templates and router
  dependencies read from there without querying the DB again.

Adding a new module:
1. Entry in MODULE_DEFAULTS with a descriptive name and default value.
2. Entry in MODULE_FIELDS (admin.py) for the settings page.
3. Guard the router with `dependencies=[Depends(require_module("<name>"))]`.
4. Wrap the nav entry in base.html with `{% if request.state.module_flags.<name> %}`.
"""
from typing import Dict

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.models import ClubSetting

# Default state per module, if no explicit value is set in the DB.
# Deliberately True for existing modules, so an update doesn't "break" anything.
MODULE_DEFAULTS: Dict[str, bool] = {
    "work_hours": True,
    "water": True,
    "electricity": True,
    "insurance": True,
    "purchase_requests": True,
    "calendar": True,
    "inventory": True,
    "tasks": True,
    # The board's view of plot applications (docs/module-applicants.md).
    # On by default: by itself it opens nothing to the public -- the
    # submit endpoints have their own flag, public_applicant_api, below.
    "applicants": True,
    # Unlike the modules above, this defaults to False: it opens a public,
    # unauthenticated-write HTTP endpoint (see app/routers/api_public.py),
    # which is a deliberate security-relevant choice a club must opt into,
    # not something that should silently turn on for existing installs.
    "public_signup_api": False,
    # Same reasoning, kept as its own separate flag rather than folded into
    # public_signup_api above: it opens a second, independent public write
    # endpoint (a contact-form-to-ticket bridge), and a club should be able
    # to enable one bridge without the other.
    "public_contact_api": False,
    # Third public write endpoint (plot applications from the website),
    # same reasoning as the two above -- and its own flag, so a club can
    # use the applicants list for manual entries only.
    "public_applicant_api": False,
    # Also defaults to False: it stores outbound credentials (a
    # Nextcloud/cloud storage app password) and, once configured, lets
    # board members upload and download real member paperwork. A club
    # must opt in deliberately rather than have this silently available.
    "cloud_storage": False,
    # Also defaults to False, for the same reason: it stores outbound
    # credentials (WordPress application password) and, once used, can
    # send an email to every member with email_info=True. A club should
    # opt in deliberately rather than have this silently available.
    "announcements": False,
    # Also defaults to False: it handles member financial data and sends
    # bulk documents (annual invoices, see docs/ADR and issue #55) --
    # a club must opt in deliberately, same reasoning as cloud_storage/
    # announcements above.
    "finances": False,
    # Also defaults to False, same reasoning as cloud_storage/announcements/
    # finances above: it stores outbound credentials (a FreeScout API key)
    # and, once configured, surfaces a cross-reference of member
    # communications inside Parcella -- a club must opt in deliberately.
    "freescout_bridge": False,
    # Also defaults to False, same reasoning as cloud_storage/freescout_bridge
    # above: it stores outbound credentials (a Nextcloud Deck app password)
    # and, once configured, pulls external content (Deck cards) into the
    # task board automatically via a background poller -- a club must opt
    # in deliberately.
    "deck_sync": False,
    # Suppliers, craftsmen, authorities (docs/module-external-contacts.md).
    # On by default: internal data only, no public endpoint, no outbound
    # credentials.
    "external_contacts": True,
    # Club figures over time as charts (docs/module-reporting.md). On by
    # default: read-only aggregates of internal data, no public endpoint,
    # no outbound credentials.
    "reporting": True,
    # Markdown notes (docs/module-notes.md, issue #286). On by default:
    # internal data, no public endpoint, and the cloud folder it writes
    # to needs the off-by-default cloud_storage module anyway.
    "notes": True,
    # Club-defined process templates (issue #331, docs/module-processes.md).
    # No public endpoint, so on by default.
    "processes": True,
    # Parcel inspections (issue #469, docs/module-inspections.md). Board
    # only, no public endpoint, so on by default.
    "inspections": True,
    # MCP connector for AI clients (issue #307, ADR 0132). Off by default:
    # it hands club notes to a third-party AI service, so a club opts in
    # deliberately -- and even then only notes released for AI go out.
    "mcp": False,
    # Documents for an electronic signature via a signing service such as
    # DocuSeal (issue #282, ADR 0149). Off by default: it stores outbound
    # credentials and opens a public webhook the service calls back on.
    "signatures": False,
    # Deposits of a parcel's leaseholders (issue #570, ADR 0165). Off by
    # default: many clubs don't take one (kermie, 2027-01-02).
    "deposits": False,
}


def _value_to_bool(value: str) -> bool:
    return value.strip().lower() in ("true", "1", "ja", "an")


async def load_module_flags(db: AsyncSession) -> Dict[str, bool]:
    """Loads all module flags from the database, filled in with defaults."""
    result = await db.execute(
        select(ClubSetting).where(ClubSetting.key.like("modul_%"))
    )
    stored = {e.key: e.value for e in result.scalars().all()}

    flags = dict(MODULE_DEFAULTS)
    for name in MODULE_DEFAULTS:
        value = stored.get(f"modul_{name}")
        if value is not None:
            flags[name] = _value_to_bool(value)
    return flags


def require_module(module_name: str):
    """
    Dependency factory for routers: locks every endpoint of a router if
    the module is disabled. Reads from request.state.module_flags (set
    by the middleware), does NOT query the database again.
    """

    async def checker(request: Request):
        flags = getattr(request.state, "module_flags", {})
        if not flags.get(module_name, MODULE_DEFAULTS.get(module_name, True)):
            from app.i18n import t_for  # issue #364: was hard-coded German
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=t_for(request, "errors.module_disabled"),
            )

    return checker
