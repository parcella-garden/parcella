"""
"/" links in task descriptions and comments (issue #455): the picker in
app/templates/tasks/board.html inserts a plain Markdown link
`[label](/same/site/path)` into the text. Nothing else is stored -- this
module renders those links and searches the things that can be linked.
"""
import re
from typing import Dict, List, Tuple
from urllib.parse import quote

from markupsafe import Markup, escape
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Announcement, CalendarEvent, HelpdeskConversationLink, InventoryItem, WorkSession

# Only same-site paths with a whitelisted character set become links: no
# "//host" or "/\host" (protocol-relative), no "javascript:", no quotes.
LINK_RE = re.compile(r"\[([^\[\]\n]{1,200})\]\((/[A-Za-z0-9_\-.~%?=&#+/]*)\)")
_UNSAFE_START = ("//", "/\\")

SEARCH_LIMIT = 20

# kind -> module flag that has to be on for it to be offered.
KIND_MODULES = {
    "support": "freescout_bridge",
    "calendar": "calendar",
    "announcement": "announcements",
    "inventory": "inventory",
    "work_session": "work_hours",
    "cloud_file": "cloud_storage",
}


def _links(text: str):
    for m in LINK_RE.finditer(text or ""):
        if not m.group(2).startswith(_UNSAFE_START):
            yield m


def extract_links(text: str) -> List[Tuple[str, str]]:
    return [(m.group(1), m.group(2)) for m in _links(text)]


def linkify(text: str) -> Markup:
    """The text escaped, with every safe `[label](/path)` as an <a>."""
    text = text or ""
    out, pos = [], 0
    for m in _links(text):
        out.append(escape(text[pos:m.start()]))
        out.append(Markup('<a href="{}">{}</a>').format(m.group(2), m.group(1)))
        pos = m.end()
    out.append(escape(text[pos:]))
    return Markup("").join(out)


def cloud_file_url(folder: str, name: str) -> str:
    return f"/tasks/cloud-file?path={quote(folder, safe='')}&name={quote(name, safe='')}"


def _label(text: str) -> str:
    # Square brackets would end the Markdown label early.
    return text.replace("[", "(").replace("]", ")").replace("\n", " ").strip()[:200]


async def search_link_targets(db: AsyncSession, kind: str, q: str) -> List[Dict[str, str]]:
    q = q.strip()
    if kind == "support":
        col, stmt = HelpdeskConversationLink.subject, select(HelpdeskConversationLink)
        order = HelpdeskConversationLink.external_updated_at.desc()
        row = lambda r: (r.subject, f"/support/{r.id}")
    elif kind == "calendar":
        col, stmt = CalendarEvent.title, select(CalendarEvent)
        order = CalendarEvent.start_date.desc()
        row = lambda r: (
            f"{r.title} ({r.start_date.isoformat()})",
            (f"/calendar/custom/{r.calendar_id}" if r.calendar_id else "/calendar/community") + f"#event-{r.id}",
        )
    elif kind == "announcement":
        col, stmt = Announcement.title, select(Announcement)
        order = Announcement.created_at.desc()
        row = lambda r: (r.title, f"/announcements/{r.id}/edit")
    elif kind == "inventory":
        col, stmt = InventoryItem.name, select(InventoryItem)
        order = InventoryItem.name
        row = lambda r: (r.name, f"/inventory/{r.id}")
    elif kind == "work_session":
        col, stmt = WorkSession.title, select(WorkSession)
        order = WorkSession.date.desc()
        row = lambda r: (f"{r.title} ({r.date.isoformat()})", f"/work-hours/sessions/{r.id}")
    else:
        return []
    if q:
        stmt = stmt.where(col.icontains(q, autoescape=True))
    rows = (await db.execute(stmt.order_by(order).limit(SEARCH_LIMIT))).scalars().all()
    return [{"label": _label(label), "url": url} for label, url in map(row, rows)]
