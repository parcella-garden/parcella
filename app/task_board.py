"""
Card- and list-ordering logic for the task board module (see app/models/
for the Task/TaskList models and the reasoning behind the position field).

Shared between the web router (app/routers/tasks.py) and the REST API
(app/routers/api_tasks.py) so both move cards/lists with identical
semantics.
"""
from datetime import date, datetime, timezone
from typing import Iterable, List, Optional

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import (
    ChangeHistory, Task, TaskAssignee, TaskList, TaskPriority, TaskTag, User,
    TASK_TAG_COLORS, TASK_TAG_DEFAULT_COLOR,
)


# ---------------------------------------------------------------------------
# Predefined tags (issue #259, docs/ADR/0116)
# ---------------------------------------------------------------------------

class TagError(ValueError):
    """Raised with a short code ("name_required", "name_taken",
    "invalid_color") the routers turn into a translated (web) or
    plain-English (API) 400, same scheme as delete_list()'s codes."""


class UnknownTagsError(ValueError):
    """A card was given tags that aren't on the predefined list --
    `.unknown` holds the offending names/ids for the error message."""

    def __init__(self, unknown: List[str]):
        super().__init__("unknown_tags")
        self.unknown = unknown


async def list_task_tags(db: AsyncSession) -> List[TaskTag]:
    result = await db.execute(select(TaskTag).order_by(func.lower(TaskTag.name)))
    return list(result.scalars().all())


async def _check_tag_fields(db: AsyncSession, name: str, color: str, *, exclude_id: Optional[str] = None) -> str:
    name = name.strip()
    if not name:
        raise TagError("name_required")
    if color not in TASK_TAG_COLORS:
        raise TagError("invalid_color")
    query = select(TaskTag.id).where(func.lower(TaskTag.name) == name.lower())
    if exclude_id:
        query = query.where(TaskTag.id != exclude_id)
    if await db.scalar(query):
        raise TagError("name_taken")
    return name


async def create_tag(db: AsyncSession, name: str, color: str = TASK_TAG_DEFAULT_COLOR) -> TaskTag:
    """Caller commits. Names are unique ignoring case."""
    tag = TaskTag(name=await _check_tag_fields(db, name, color), color=color)
    db.add(tag)
    await db.flush()
    return tag


async def update_tag(db: AsyncSession, tag: TaskTag, name: Optional[str] = None, color: Optional[str] = None) -> None:
    """Rename and/or recolour; a rename shows on every card at once,
    since cards link to the tag rather than copying its name. Caller
    commits."""
    new_name = tag.name if name is None else name
    new_color = tag.color if color is None else color
    tag.name = await _check_tag_fields(db, new_name, new_color, exclude_id=tag.id)
    tag.color = new_color


async def tags_by_ids(db: AsyncSession, tag_ids: Iterable[str]) -> List[TaskTag]:
    """Web form: checkbox values -> TaskTag rows. Any id that isn't a
    predefined tag raises UnknownTagsError -- a card can't carry a tag
    that isn't on the list (issue #259). Sorted by name, the order
    Task.tags loads in."""
    wanted = list(dict.fromkeys(i for i in tag_ids if i))
    if not wanted:
        return []
    result = await db.execute(select(TaskTag).where(TaskTag.id.in_(wanted)))
    found = {tag.id: tag for tag in result.scalars().all()}
    missing = [i for i in wanted if i not in found]
    if missing:
        raise UnknownTagsError(missing)
    return sorted(found.values(), key=lambda tag: tag.name)


async def tags_by_names(db: AsyncSession, names: Iterable[str]) -> List[TaskTag]:
    """REST API: tag names -> TaskTag rows, matched ignoring case and
    surrounding spaces. Unknown names raise UnknownTagsError rather than
    creating tags on the fly (kermie's call, issue #259: predefined only,
    also via the API -- a breaking change, see ADR 0116)."""
    wanted = list(dict.fromkeys(n.strip() for n in names if n and n.strip()))
    if not wanted:
        return []
    result = await db.execute(
        select(TaskTag).where(func.lower(TaskTag.name).in_([n.lower() for n in wanted]))
    )
    found = {tag.name.lower(): tag for tag in result.scalars().all()}
    missing = [n for n in wanted if n.lower() not in found]
    if missing:
        raise UnknownTagsError(missing)
    return sorted({tag.id: tag for tag in found.values()}.values(), key=lambda tag: tag.name)


def _tag_names(tags: Iterable[TaskTag]) -> Optional[str]:
    names = sorted((tag.name for tag in tags), key=str.lower)
    return ", ".join(names) if names else None


def set_task_tags(db: AsyncSession, task: Task, tags: List[TaskTag], changed_by_id: Optional[str] = None) -> None:
    """Replaces a card's tags (Task.tags must already be loaded) and logs
    the change as a `tags` ChangeHistory row with the tag names --
    ChangeTracker can't diff a relationship, see docs/ADR/0085."""
    old_value = _tag_names(task.tags)
    task.tags = list(tags)
    new_value = _tag_names(task.tags)
    if old_value != new_value:
        db.add(ChangeHistory(
            entity_type="Task", entity_id=task.id, field_name="tags",
            old_value=old_value, new_value=new_value, changed_by_id=changed_by_id,
        ))


async def set_task_assignees(
    db: AsyncSession, task: Task, user_ids: List[str], changed_by_id: Optional[str] = None,
) -> set:
    """Resyncs a card's assignees (Task.assignees must already be loaded)
    and logs the change as an `assignees` ChangeHistory row with user
    names, same shape as set_task_tags() -- see docs/ADR/0152. Returns
    the newly added user ids, for the assignment e-mail (issue #510).

    uq_task_assignee is a unique constraint, so the deletes must flush
    before re-adding -- otherwise re-selecting an already-assigned user
    inserts before the matching delete lands and trips the constraint."""
    old_ids = {assignee.user_id for assignee in task.assignees}
    new_ids = set(user_ids)
    for assignee in list(task.assignees):
        await db.delete(assignee)
    await db.flush()
    for user_id in user_ids:
        db.add(TaskAssignee(task_id=task.id, user_id=user_id))
    if old_ids == new_ids:
        return set()
    result = await db.execute(select(User.id, User.name).where(User.id.in_(old_ids | new_ids)))
    names = dict(result.all())

    def joined(ids: set) -> Optional[str]:
        return ", ".join(sorted((names.get(i, "?") for i in ids), key=str.lower)) or None

    db.add(ChangeHistory(
        entity_type="Task", entity_id=task.id, field_name="assignees",
        old_value=joined(old_ids), new_value=joined(new_ids), changed_by_id=changed_by_id,
    ))
    return new_ids - old_ids


def _history_timestamp(value: Optional[datetime]) -> Optional[str]:
    return value.strftime("%Y-%m-%d %H:%M") if value else None


def set_completed(task: Task, done: bool, db: AsyncSession, changed_by_id: Optional[str] = None) -> None:
    """Marks a card done (`completed_at` = now) or not done (issue #257),
    writing a ChangeHistory row when the state actually changes. A card
    that's already done keeps its original timestamp."""
    if done == (task.completed_at is not None):
        return
    old_value = task.completed_at
    task.completed_at = datetime.now(timezone.utc) if done else None
    db.add(ChangeHistory(
        entity_type="Task", entity_id=task.id, field_name="completed_at",
        old_value=_history_timestamp(old_value), new_value=_history_timestamp(task.completed_at),
        changed_by_id=changed_by_id,
    ))


async def apply_done_state(
    db: AsyncSession, task: Task, old_list_id: Optional[str], new_list_id: str,
    changed_by_id: Optional[str] = None,
) -> None:
    """Issue #257, docs/ADR/0115: moving a card into a done list marks it
    done; moving it out of a done list into a normal one marks it not
    done again. A move between two normal lists leaves the state alone,
    so a card ticked "Done" by hand stays done until it's unticked."""
    if old_list_id == new_list_id:
        return
    new_list = await db.get(TaskList, new_list_id)
    if new_list is not None and new_list.is_done_list:
        set_completed(task, True, db, changed_by_id)
        return
    old_list = await db.get(TaskList, old_list_id) if old_list_id else None
    if old_list is not None and old_list.is_done_list:
        set_completed(task, False, db, changed_by_id)


async def set_done_list(db: AsyncSession, task_list: TaskList, is_done_list: bool) -> None:
    """Flags/unflags a list as a done list. Flagging marks the cards
    already in it done; unflagging leaves every card as it is -- some
    may have been ticked done by hand. Caller commits."""
    task_list.is_done_list = is_done_list
    if is_done_list:
        result = await db.execute(select(Task).where(Task.list_id == task_list.id))
        for card in result.scalars().all():
            set_completed(card, True, db)


async def next_position(db: AsyncSession, list_id: str) -> int:
    """Position for a brand-new card: appended to the end of its list."""
    result = await db.execute(select(Task).where(Task.list_id == list_id))
    return len(result.scalars().all())


async def create_task(
    db: AsyncSession,
    *,
    title: str,
    description: Optional[str],
    list_id: str,
    due_date: Optional[date],
    priority: Optional[TaskPriority],
    tags: List[TaskTag],
    assigned_to_ids: List[str],
    created_by_id: Optional[str] = None,
) -> Task:
    """
    Builds a card at the end of `list_id` (via `next_position`), flushes,
    adds a `TaskAssignee` row per assignee, and flushes again. Caller
    commits. Shared by the web (app/routers/tasks.py) and REST
    (app/routers/api_tasks.py) create handlers, and by the FreeScout
    bridge's "Create task" action (app/routers/freescout.py), so all
    three build a card the same way instead of each duplicating this
    construction.
    """
    task = Task(
        title=title,
        description=description,
        due_date=due_date,
        priority=priority,
        tags=list(tags),
        list_id=list_id,
        position=await next_position(db, list_id),
        created_by_id=created_by_id,
    )
    target_list = await db.get(TaskList, list_id)
    if target_list is not None and target_list.is_done_list:
        task.completed_at = datetime.now(timezone.utc)
    db.add(task)
    await db.flush()
    for user_id in assigned_to_ids:
        db.add(TaskAssignee(task_id=task.id, user_id=user_id))
    await db.flush()
    return task


async def move_task(
    db: AsyncSession, task: Task, new_list_id: str, new_position: int,
    changed_by_id: Optional[str] = None,
) -> None:
    """
    Moves a card to `new_list_id` at `new_position` (0-based index within
    that list), and fully renumbers the affected list(s) so `position`
    stays a gapless 0..n-1 sequence.

    Works for both cross-list moves and pure reordering within the same
    list: the target list's cards (excluding this one) are fetched, the
    card is reinserted at the clamped target index, and the whole list is
    renumbered in one pass.

    This is the single funnel every list change goes through (web
    drag-and-drop, the edit form's list dropdown, and the API's move
    endpoint), so it's also where a `list_id` ChangeHistory row is
    written when the card actually changes list (not for a same-list
    reorder) -- see docs/ADR/0085 for why this reuses the generic
    ChangeHistory/ChangeTracker mechanism instead of a bespoke table.
    """
    old_list_id = task.list_id

    if old_list_id != new_list_id:
        result = await db.execute(
            select(Task).where(Task.list_id == old_list_id, Task.id != task.id).order_by(Task.position)
        )
        for index, other in enumerate(result.scalars().all()):
            other.position = index

    result = await db.execute(
        select(Task).where(Task.list_id == new_list_id, Task.id != task.id).order_by(Task.position)
    )
    column = result.scalars().all()
    clamped = max(0, min(new_position, len(column)))
    column.insert(clamped, task)

    for index, card in enumerate(column):
        card.position = index
        card.list_id = new_list_id

    if old_list_id != new_list_id:
        db.add(ChangeHistory(
            entity_type="Task", entity_id=task.id, field_name="list_id",
            old_value=old_list_id, new_value=new_list_id, changed_by_id=changed_by_id,
        ))
        await apply_done_state(db, task, old_list_id, new_list_id, changed_by_id)

    await db.commit()


async def close_gap_after_delete(db: AsyncSession, list_id: str, deleted_position: int) -> None:
    """Renumbers a list after a card is removed from it, so `position`
    stays gapless."""
    result = await db.execute(
        select(Task).where(Task.list_id == list_id, Task.position > deleted_position).order_by(Task.position)
    )
    for card in result.scalars().all():
        card.position -= 1
    await db.commit()


async def next_list_position(db: AsyncSession) -> int:
    """Position for a brand-new list: appended to the end of the board."""
    result = await db.execute(select(TaskList))
    return len(result.scalars().all())


async def move_list(db: AsyncSession, task_list: TaskList, new_position: int) -> None:
    """Moves `task_list` to `new_position` among all lists, renumbering
    the whole board in one pass (same reinsert-and-renumber shape as
    `move_task`, minus the cross-column case -- there's only one board)."""
    result = await db.execute(
        select(TaskList).where(TaskList.id != task_list.id).order_by(TaskList.position)
    )
    lists = result.scalars().all()
    clamped = max(0, min(new_position, len(lists)))
    lists.insert(clamped, task_list)

    for index, entry in enumerate(lists):
        entry.position = index

    await db.commit()


async def delete_list(db: AsyncSession, task_list: TaskList, move_to_list_id: Optional[str]) -> None:
    """
    Deletes `task_list`, reassigning its cards to `move_to_list_id` first
    if it has any. Raises `ValueError` with one of the short codes below
    (caught by the routers, which turn each into a localized 400 --
    see app/routers/tasks.py's `_LIST_DELETE_ERROR_KEYS`) if:

    - "last_list": this is the only remaining list -- a board must
      always have at least one column, or
    - "missing_target"/"target_not_found": the list has cards but
      `move_to_list_id` doesn't identify a *different*, existing list
      to move them to.
    """
    result = await db.execute(select(TaskList).order_by(TaskList.position))
    all_lists = result.scalars().all()
    if len(all_lists) <= 1:
        raise ValueError("last_list")

    result = await db.execute(
        select(Task).where(Task.list_id == task_list.id).order_by(Task.position)
    )
    cards = result.scalars().all()

    if cards:
        if not move_to_list_id or move_to_list_id == task_list.id:
            raise ValueError("missing_target")
        target = await db.get(TaskList, move_to_list_id)
        if target is None:
            raise ValueError("target_not_found")

        result = await db.execute(
            select(Task).where(Task.list_id == target.id).order_by(Task.position)
        )
        target_cards = result.scalars().all()
        for index, card in enumerate(target_cards + cards):
            card.position = index
            card.list_id = target.id
        for card in cards:
            await apply_done_state(db, card, task_list.id, target.id)

        # Flush the reassignment before deleting the list: otherwise
        # SQLAlchemy's unit-of-work sees `task_list` still has (or might
        # still have) associated `Task` rows via the `TaskList.tasks`
        # relationship and nulls their `list_id` FK to disassociate them
        # on parent-delete (its default one-to-many behavior, short of
        # cascade="delete") -- which violates the NOT NULL constraint,
        # even though we already reassigned those exact rows above.
        await db.flush()

    await db.delete(task_list)
    await db.flush()

    remaining = [entry for entry in all_lists if entry.id != task_list.id]
    for index, entry in enumerate(remaining):
        entry.position = index

    await db.commit()
