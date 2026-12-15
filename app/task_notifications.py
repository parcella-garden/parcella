"""
Task board e-mails (issue #510, docs/ADR/0159): a user newly assigned to a
card, or newly @mentioned in a card's description or a comment, gets an
e-mail with a link to the card.

A mention is "@" followed by a registered, active user's display name,
exactly as the "@" picker in app/templates/tasks/board.html inserts it.
No separate username: the name is what people see on the board already.
Only users who can open the card can be mentioned (ADR 0151); mentioning
never changes who sees a card.

Called from the web and API routes only, never from create_task() or
set_task_assignees() themselves, so cards that Deck sync or the helpdesk
bridge create or update send no e-mail.
"""
import re
from typing import Iterable, List, Optional

from markupsafe import Markup, escape
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.email_service import send_email
from app.i18n import translate
from app.models import Task, TaskAssignee, User
from app.permissions import get_user_permissions, has_permission, is_full_access_user


async def can_see_task(db: AsyncSession, user: User, task: Optional[Task]) -> bool:
    """Same rule as the board (app/routers/tasks.py::_visible_to): full
    access sees every card, a `tasks` group member only cards they created
    or are assigned to. `task` None = a card not created yet."""
    if not user.is_active:
        return False
    if await is_full_access_user(db, user):
        return True
    if task is None or not has_permission(await get_user_permissions(db, user), "tasks", "read"):
        return False
    if task.created_by_id == user.id:
        return True
    # Query, not task.assignees: that collection can be stale right after
    # set_task_assignees() added rows in the same session.
    return await db.scalar(
        select(TaskAssignee.id).where(TaskAssignee.task_id == task.id, TaskAssignee.user_id == user.id)
    ) is not None


async def mention_candidates(db: AsyncSession, task: Optional[Task]) -> List[User]:
    """Active users who can open `task`, sorted by name -- the "@" picker's list."""
    users = (await db.execute(select(User).where(User.is_active == True).order_by(User.name))).scalars().all()  # noqa: E712
    return [u for u in users if await can_see_task(db, u, task)]


def find_mentions(text: Optional[str], users: Iterable[User]) -> List[User]:
    """Users whose "@Name" appears in `text` (case ignored). Longest names
    first, and a match is blanked out, so "@Anna Maria" doesn't also
    count as a mention of a user called "Anna"."""
    text = text or ""
    found = []
    for user in sorted(users, key=lambda u: len(u.name), reverse=True):
        if not user.name.strip():
            continue
        pattern = re.compile(r"(?<!\w)@" + re.escape(user.name) + r"(?!\w)", re.IGNORECASE)
        if pattern.search(text):
            found.append(user)
            text = pattern.sub(lambda m: " " * len(m.group(0)), text)
    return found


def highlight_mentions(html: Markup, names: Iterable[str]) -> Markup:
    """Jinja filter: wraps every "@Name" of `names` in already-escaped
    `html` (the output of the task_links filter) in a badge. Names are
    escaped before matching, so they match the escaped text."""
    escaped = sorted({str(escape(n)) for n in names if n.strip()}, key=len, reverse=True)
    if not escaped:
        return html
    pattern = re.compile(r"(?<!\w)@(?:" + "|".join(re.escape(n) for n in escaped) + r")(?!\w)", re.IGNORECASE)
    return Markup(pattern.sub(lambda m: f'<span class="badge text-bg-success fw-normal">{m.group(0)}</span>', str(html)))


def _one_line(value: str) -> str:
    # The title is user input and ends up in a mail header: no line breaks.
    return " ".join(value.split())


def _email_html(body: str, link: str, lang: str, quote: Optional[str] = None) -> str:
    quoted = ""
    if quote:
        quoted = (
            '<blockquote style="border-left: 3px solid #ccc; margin: 0; padding-left: 12px;">'
            f'{escape(quote).replace(chr(10), Markup("<br>"))}</blockquote>'
        )
    return f"""
    <html><body style="font-family: sans-serif;">
    <p>{escape(body)}</p>
    {quoted}
    <p><a href="{escape(link)}" style="background: #2d6a4f; color: white; padding: 10px 20px;
    text-decoration: none; border-radius: 4px;">{escape(translate("email.task_notification.button", lang))}</a></p>
    </body></html>
    """


async def notify_assigned(
    db: AsyncSession, task: Task, user_ids: Iterable[str], *, actor: User, base_url: str, lang: str,
) -> int:
    """E-mails every user in `user_ids` (the newly added assignees) except
    `actor`. Caller has committed. Returns how many e-mails went out."""
    ids = set(user_ids) - {actor.id}
    if not ids:
        return 0
    users = (await db.execute(select(User).where(User.id.in_(ids), User.is_active == True))).scalars().all()  # noqa: E712
    title = _one_line(task.title)
    subject = translate("email.task_assigned.subject", lang, title=title)
    body = translate("email.task_assigned.body", lang, actor=actor.name, title=title, app_name=settings.app_name)
    html = _email_html(body, f"{base_url}/tasks/{task.id}/edit", lang)
    sent = 0
    for user in users:
        if user.email and await send_email(user.email, subject, html, db=db):
            sent += 1
    return sent


async def notify_mentioned(
    db: AsyncSession, task: Task, text: Optional[str], *, actor: User, base_url: str, lang: str,
    old_text: Optional[str] = None,
) -> int:
    """E-mails users mentioned in `text` but not already in `old_text`
    (a description edit re-sends nothing), who can open the card, except
    `actor`. Caller has committed. Returns how many e-mails went out."""
    candidates = await mention_candidates(db, task)
    already = {u.id for u in find_mentions(old_text, candidates)}
    users = [u for u in find_mentions(text, candidates) if u.id not in already and u.id != actor.id]
    if not users:
        return 0
    title = _one_line(task.title)
    subject = translate("email.task_mentioned.subject", lang, actor=_one_line(actor.name), title=title)
    body = translate("email.task_mentioned.body", lang, actor=actor.name, title=title, app_name=settings.app_name)
    html = _email_html(body, f"{base_url}/tasks/{task.id}/edit", lang, quote=text)
    sent = 0
    for user in users:
        if user.email and await send_email(user.email, subject, html, db=db):
            sent += 1
    return sent
