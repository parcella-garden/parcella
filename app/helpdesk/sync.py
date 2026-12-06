"""
Helpdesk conversation poller: fetches new/updated conversations from the
active helpdesk and upserts app.models.HelpdeskConversationLink rows.
Called every 5 minutes from app/main.py's lifespan (same
asyncio-loop-in-lifespan pattern as the update-check / cloud-backup
loops -- no Celery, no separate worker). Only runs for a helpdesk with
the INBOX capability.

Idempotent by design: conversations are upserted by (provider,
external_id) -- find-or-create, never a blind insert -- so a re-poll of
an already-seen conversation updates the existing row instead of
duplicating it.

Only conversation *metadata* is persisted here. The actual transcript is
fetched live when a conversation's detail page is opened
(app/routers/support.py) -- never duplicated into this table.
"""
import logging
from datetime import datetime, timedelta, timezone
from typing import Optional, Tuple

from markupsafe import Markup, escape
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import current_tenant_filter
from app.helpdesk.base import (
    ADD_NOTE, HIDDEN_STATUSES, INBOX, SET_STATUS, STATUS_ACTIVE, STATUS_CLOSED, STATUS_DELETED, STATUS_PENDING,
    HelpdeskConversation, HelpdeskError, HelpdeskProvider,
)
from app.helpdesk.registry import HELPDESK, get_helpdesk
from app.i18n import load_current_language, translate
from app.member_matching import find_members_by_email
from app.models import (
    ClubSetting, HelpdeskConversationLink, HelpdeskCustomerId, Member, MemberParcel, Task, TaskComment, TaskList,
)
from app.task_board import create_task

# Hand-over to the task board (ADR 0153): ClubSetting keys.
HANDOVER_DAYS_KEY = "helpdesk_handover_days"
HANDOVER_LIST_KEY = "helpdesk_handover_list_id"
HANDOVER_STATUS_KEY = "helpdesk_handover_status"
HANDOVER_STATUSES = (STATUS_CLOSED, STATUS_PENDING)
# Parcella's own address, remembered when the hand-over settings are saved:
# the background sync has no request to build the card link from.
BASE_URL_KEY = "helpdesk_parcella_base_url"

logger = logging.getLogger(__name__)


async def _current_single_parcel_id(db: AsyncSession, member_id: str) -> Optional[str]:
    result = await db.execute(
        select(MemberParcel.parcel_id).where(MemberParcel.member_id == member_id, current_tenant_filter())
    )
    parcel_ids = result.scalars().all()
    return parcel_ids[0] if len(parcel_ids) == 1 else None


async def remember_customer_id(db: AsyncSession, member_id: str, provider: str, customer_id: Optional[str]) -> None:
    """Stores the member's customer id in this helpdesk, unless the member
    already has one there or the id already belongs to someone."""
    if not customer_id:
        return
    existing = await db.scalar(select(HelpdeskCustomerId.id).where(
        ((HelpdeskCustomerId.member_id == member_id) & (HelpdeskCustomerId.provider == provider))
        | ((HelpdeskCustomerId.provider == provider) & (HelpdeskCustomerId.customer_id == customer_id))
    ))
    if existing is None:
        db.add(HelpdeskCustomerId(member_id=member_id, provider=provider, customer_id=customer_id))


async def customer_id_for(db: AsyncSession, member_id: str, provider: str) -> Optional[str]:
    return await db.scalar(select(HelpdeskCustomerId.customer_id).where(
        HelpdeskCustomerId.member_id == member_id, HelpdeskCustomerId.provider == provider,
    ))


async def _resolve_member_and_parcel(
    db: AsyncSession, provider: str, customer_id: Optional[str], customer_email: Optional[str],
) -> Tuple[Optional[str], Optional[str]]:
    """Matching hierarchy (docs/module-support.md):
    1. A stored HelpdeskCustomerId for this helpdesk -- exact, persisted.
    2. Else find_members_by_email() -- exactly one match auto-associates
       and stores the customer id for next time; more than one
       (ambiguous) or zero (no match) leaves it unassociated. Never
       guesses.
    Parcel is auto-set only when the resolved member has exactly one
    *current* parcel; left None (shown as a selector in the UI) otherwise.
    """
    member: Optional[Member] = None

    if customer_id:
        result = await db.execute(
            select(Member).join(HelpdeskCustomerId, HelpdeskCustomerId.member_id == Member.id).where(
                HelpdeskCustomerId.provider == provider, HelpdeskCustomerId.customer_id == customer_id,
                Member.deleted_at.is_(None),
            )
        )
        member = result.scalar_one_or_none()

    if member is None and customer_email:
        candidates = await find_members_by_email(db, customer_email)
        if len(candidates) == 1:
            member = candidates[0]
            await remember_customer_id(db, member.id, provider, customer_id)
        # len == 0 (no match) or > 1 (ambiguous): leave unassociated,
        # surfaced in the staff UI for manual association -- never guess.

    if member is None:
        return None, None
    return member.id, await _current_single_parcel_id(db, member.id)


async def sync_helpdesk_conversations(db: AsyncSession, provider: HelpdeskProvider) -> int:
    """Fetches conversations updated since the last successful sync of
    this helpdesk and upserts them, then reconciles deletions. Returns
    the number of conversations upserted this run."""
    if not provider.can(INBOX):
        return 0
    last_updated = await db.scalar(
        select(func.max(HelpdeskConversationLink.external_updated_at))
        .where(HelpdeskConversationLink.provider == provider.type)
    )
    # Rows synced before issue #467 lack their creation date: one full
    # re-sync per helpdesk fills it in, then the flag stops it.
    backfill_key = f"helpdesk_created_at_filled_{provider.type}"
    needs_backfill = await db.get(ClubSetting, backfill_key) is None
    conversations = await provider.list_conversations(updated_since=None if needs_backfill else last_updated)
    for conversation in conversations:
        await _upsert_conversation(db, provider.type, conversation)
    if needs_backfill:
        db.add(ClubSetting(key=backfill_key, value="1", description="Helpdesk creation dates filled in (issue #467)"))
    if conversations or needs_backfill:
        await db.commit()

    await _reconcile_deletions(db, provider)
    await hand_over_stale_conversations(db, provider)
    return len(conversations)


async def promote_to_task(
    db: AsyncSession, link: HelpdeskConversationLink, list_id: str, created_by_id: Optional[str], lang: str,
) -> Task:
    """Creates a card pre-filled from the conversation (title = subject,
    description names the helpdesk and the member) and links it. Used by
    the "Create task" button and the automatic hand-over. Caller commits."""
    cls = HELPDESK.get_class(link.provider)
    description_parts = [translate(
        "freescout.task.source_line", lang,
        name=cls.label if cls else link.provider, conversation_id=link.external_id,
    )]
    if link.member_id:
        member = await db.get(Member, link.member_id)
        if member:
            description_parts.append(translate("freescout.task.member_line", lang, name=member.full_name))

    task = await create_task(
        db, title=link.subject, description="\n".join(description_parts),
        due_date=None, priority=None, tags=[], list_id=list_id,
        assigned_to_ids=[], created_by_id=created_by_id,
    )
    link.task_id = task.id
    return task


async def _setting(db: AsyncSession, key: str) -> str:
    return (await db.scalar(select(ClubSetting.value).where(ClubSetting.key == key)) or "").strip()


async def note_card_in_helpdesk(
    db: AsyncSession, provider: Optional[HelpdeskProvider], link: HelpdeskConversationLink, lang: str,
    base_url: Optional[str] = None,
) -> None:
    """Leaves an internal note on the conversation linking to its card, if
    the helpdesk can and Parcella's address is known. A failure is only
    logged: the card exists either way."""
    base_url = (base_url or await _setting(db, BASE_URL_KEY)).rstrip("/")
    if provider is None or not link.task_id or not base_url or not provider.can(ADD_NOTE):
        return
    url = escape(f"{base_url}/tasks/{link.task_id}/edit")
    html = translate("helpdesk.note.card_created", lang, link=Markup(f'<a href="{url}">{url}</a>'))
    try:
        await provider.add_note(link.external_id, html)
    except HelpdeskError as e:
        logger.warning(f"Could not add a note to {provider.label} conversation {link.external_id}: {e}")


async def note_card_with_active_helpdesk(
    db: AsyncSession, link: HelpdeskConversationLink, base_url: Optional[str] = None,
) -> None:
    """note_card_in_helpdesk() for a card made by hand (support page, API)."""
    provider = await get_helpdesk(db)
    if provider is None or provider.type != link.provider:
        return
    try:
        await note_card_in_helpdesk(db, provider, link, await load_current_language(db), base_url)
    finally:
        await provider.aclose()


async def hand_over_stale_conversations(db: AsyncSession, provider: HelpdeskProvider) -> int:
    """Open conversations without an update for N days become task-board
    cards, once each; then, if configured and possible, the conversation
    is closed or set to pending in the helpdesk. Off unless N > 0 and the
    target list exists. Returns the number of cards created."""
    try:
        days = int(await _setting(db, HANDOVER_DAYS_KEY) or 0)
    except ValueError:
        days = 0
    list_id = await _setting(db, HANDOVER_LIST_KEY)
    if days <= 0 or not list_id or await db.get(TaskList, list_id) is None:
        return 0
    new_status = await _setting(db, HANDOVER_STATUS_KEY)
    if new_status not in HANDOVER_STATUSES or not provider.can(SET_STATUS):
        new_status = ""

    result = await db.execute(select(HelpdeskConversationLink).where(
        HelpdeskConversationLink.provider == provider.type,
        HelpdeskConversationLink.task_id.is_(None),
        HelpdeskConversationLink.status.in_((STATUS_ACTIVE, STATUS_PENDING)),
        HelpdeskConversationLink.external_updated_at < datetime.now(timezone.utc) - timedelta(days=days),
    ))
    links = result.scalars().all()
    if not links:
        return 0
    lang = await load_current_language(db)
    for link in links:
        await promote_to_task(db, link, list_id, None, lang)
        # Commit per card: a failing status change below must never lose or duplicate a card.
        await db.commit()
        # Before the status change, so a note can't reopen a ticket that was just closed.
        await note_card_in_helpdesk(db, provider, link, lang)
        if new_status and link.status != new_status:
            try:
                await provider.set_status(link.external_id, new_status)
            except HelpdeskError as e:
                logger.warning(f"Could not set {provider.label} conversation {link.external_id} to {new_status}: {e}")
                continue
            link.status = new_status
            await db.commit()
    logger.info(f"{provider.label}: {len(links)} stale conversation(s) moved to the task board.")
    return len(links)


async def _note_customer_reply(db: AsyncSession, link: HelpdeskConversationLink) -> None:
    """A card's conversation became active again (the customer wrote
    back): say so on the card, so it doesn't happen unnoticed. Answering
    still happens in the helpdesk (ADR 0111)."""
    cls = HELPDESK.get_class(link.provider)
    db.add(TaskComment(task_id=link.task_id, created_by_id=None, content=translate(
        "freescout.task.customer_replied", await load_current_language(db),
        name=cls.label if cls else link.provider, subject=link.subject,
    )))


async def _reconcile_deletions(db: AsyncSession, provider: HelpdeskProvider) -> None:
    """A deleted conversation usually just stops being returned by the
    incremental list rather than being reported as changed, so the sync
    can never notice it there. Instead, re-check every visible local row
    of this helpdesk directly by id -- one lightweight request per row,
    bounded by how many conversations Parcella has synced, which is fine
    at a club's traffic volume."""
    result = await db.execute(
        select(HelpdeskConversationLink).where(
            HelpdeskConversationLink.provider == provider.type,
            HelpdeskConversationLink.status.notin_(HIDDEN_STATUSES),
        )
    )
    changed = False
    for link in result.scalars().all():
        try:
            current = await provider.get_status(link.external_id)
        except HelpdeskError as e:
            logger.warning(f"Could not check {provider.label} conversation {link.external_id}: {e}")
            continue
        current = current or STATUS_DELETED
        if current != link.status:
            link.status = current
            changed = True
    if changed:
        await db.commit()


async def _upsert_conversation(db: AsyncSession, provider: str, conversation: HelpdeskConversation) -> None:
    result = await db.execute(
        select(HelpdeskConversationLink).where(
            HelpdeskConversationLink.provider == provider,
            HelpdeskConversationLink.external_id == conversation.external_id,
        )
    )
    link = result.scalar_one_or_none()

    member_id, parcel_id = (None, None)
    # Only re-run matching for rows that don't already have a member --
    # once staff has associated (or the automation auto-matched) a
    # conversation, a re-poll must never silently re-guess or clobber it.
    if (link is None or link.member_id is None) and conversation.customer_email:
        member_id, parcel_id = await _resolve_member_and_parcel(
            db, provider, conversation.customer_id, conversation.customer_email,
        )

    if link is None:
        db.add(HelpdeskConversationLink(
            provider=provider,
            external_id=conversation.external_id,
            mailbox_id=conversation.mailbox_id,
            subject=(conversation.subject or "")[:255],
            customer_email=conversation.customer_email or "",
            customer_name=conversation.customer_name,
            status=conversation.status,
            message_count=conversation.message_count,
            member_id=member_id,
            parcel_id=parcel_id,
            external_updated_at=conversation.updated_at,
            external_created_at=conversation.created_at,
        ))
    else:
        link.subject = (conversation.subject or link.subject)[:255]
        link.customer_email = conversation.customer_email or link.customer_email
        link.customer_name = conversation.customer_name or link.customer_name
        if link.task_id and conversation.status == STATUS_ACTIVE and link.status != STATUS_ACTIVE:
            await _note_customer_reply(db, link)
        link.status = conversation.status
        if conversation.mailbox_id is not None:
            link.mailbox_id = conversation.mailbox_id
        if conversation.message_count is not None:
            link.message_count = conversation.message_count
        link.external_updated_at = conversation.updated_at
        if conversation.created_at is not None:
            link.external_created_at = conversation.created_at
        if member_id is not None:
            link.member_id = member_id
            link.parcel_id = parcel_id

    await db.flush()
