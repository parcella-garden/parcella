"""
Task board activity report (Markdown export) -- lets a board member pull
"what happened on the task board" for a date range into a file they can
feed to an AI to draft the monthly minutes the articles of association
require (see docs/ADR/0152). See app/routers/tasks.py for the route and
app/templates/tasks/board.html for the export button/modal.

Grouped by card: every card with activity in the window (created, a
ChangeHistory row -- ADR 0085/0152 -- or a comment) gets its current
state plus a chronological timeline of changes and full comment texts.
Cards deleted since are not included:
their history rows are orphaned and their comments cascade away.

Monthly reminder: the board writes minutes once a month, so from the 1st
the Tasks nav entry and the "Export report" button carry a red bubble
until someone exports a report that month (club-wide, one ClubSetting).
"""
from datetime import date, datetime, time, timedelta, timezone
from typing import Optional

from fastapi import Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.i18n import t_for
from app.models import ChangeHistory, ClubSetting, Task, TaskAssignee, TaskComment, TaskList

LAST_EXPORT_KEY = "tasks_report_last_export"


def previous_month(today: date) -> tuple[date, date]:
    """First and last day of the month before `today`: the export's default period."""
    last = today.replace(day=1) - timedelta(days=1)
    return last.replace(day=1), last


async def report_reminder_due(db: AsyncSession) -> bool:
    """True until a report was exported in the current month."""
    last = await db.scalar(select(ClubSetting.value).where(ClubSetting.key == LAST_EXPORT_KEY))
    return not last or last < date.today().replace(day=1).isoformat()


async def record_report_export(db: AsyncSession) -> None:
    entry = await db.scalar(select(ClubSetting).where(ClubSetting.key == LAST_EXPORT_KEY))
    if entry is None:
        entry = ClubSetting(key=LAST_EXPORT_KEY, description="Date of the last task board report export")
        db.add(entry)
    entry.value = date.today().isoformat()
    await db.commit()


def _period_bounds(date_from: date, date_to: date) -> tuple[datetime, datetime]:
    """Inclusive [date_from, date_to] as UTC datetime bounds, upper bound
    exclusive, for comparing against the DateTime(timezone=True) columns
    (Task.created_at/updated_at, TaskComment.created_at)."""
    start = datetime.combine(date_from, time.min, tzinfo=timezone.utc)
    end = datetime.combine(date_to + timedelta(days=1), time.min, tzinfo=timezone.utc)
    return start, end


def _priority_label(request: Request, task: Task) -> str:
    if not task.priority:
        return "—"
    return t_for(request, "tasks.form.priority_" + task.priority.value.lower())


def _assignee_names(task: Task) -> str:
    names = [assignee.user.name for assignee in task.assignees]
    return ", ".join(names) if names else "—"


# ChangeHistory.field_name -> the card form's label for that field.
_FIELD_LABEL_KEYS = {
    "title": "tasks.form.label_title",
    "description": "tasks.form.label_description",
    "due_date": "tasks.form.label_due_date",
    "priority": "tasks.form.label_priority",
    "tags": "tasks.form.label_tags",
    "assignees": "tasks.form.label_assigned_to",
    "list_id": "tasks.form.label_list",
    "completed_at": "tasks.form.label_completed",
}


def _one_line(value: Optional[str]) -> str:
    return " ".join(value.split()) if value and value.strip() else "—"


def _quote(text: str) -> str:
    """Multi-line free text as a Markdown blockquote, nested under a list item."""
    return "\n".join("  > " + line for line in text.strip().splitlines())


def _stamp(value: datetime) -> str:
    return value.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M")


def _change_line(request: Request, entry: ChangeHistory, list_names: dict) -> str:
    def shown(value: Optional[str]) -> str:
        if entry.field_name == "list_id" and value:
            return list_names.get(value, "?")
        if entry.field_name == "priority" and value:
            return t_for(request, "tasks.form.priority_" + value.lower())
        return _one_line(value)

    if entry.field_name == "description":
        # The card's current description is printed above; repeating long
        # texts old -> new would bury the timeline.
        return t_for(request, "tasks.export.event_description_edited")
    label_key = _FIELD_LABEL_KEYS.get(entry.field_name)
    label = t_for(request, label_key) if label_key else entry.field_name
    return f"**{label}:** {shown(entry.old_value)} → {shown(entry.new_value)}"


def _card_section(request: Request, task: Task, events: list, list_names: dict) -> str:
    unknown = t_for(request, "tasks.form.unknown_author")
    state = [
        f"{t_for(request, 'tasks.form.label_list')}: {list_names.get(task.list_id, '?')}",
        f"{t_for(request, 'tasks.form.label_assigned_to')}: {_assignee_names(task)}",
    ]
    if task.tags:
        state.append(f"{t_for(request, 'tasks.form.label_tags')}: {', '.join(tag.name for tag in task.tags)}")
    if task.priority:
        state.append(f"{t_for(request, 'tasks.form.label_priority')}: {_priority_label(request, task)}")
    if task.due_date:
        state.append(f"{t_for(request, 'tasks.form.label_due_date')}: {task.due_date.isoformat()}")
    if task.completed_at:
        state.append(f"{t_for(request, 'tasks.form.label_completed')}: {task.completed_at.date().isoformat()}")

    lines = [f"### {_one_line(task.title)}", "", " · ".join(state), ""]
    if task.description and task.description.strip():
        lines += [f"{t_for(request, 'tasks.form.label_description')}:", "", _quote(task.description).replace("  > ", "> "), ""]

    for when, kind, item in sorted(events, key=lambda event: event[0]):
        if kind == "created":
            who = task.created_by.name if task.created_by else unknown
            lines.append(f"- {_stamp(when)} — {who}: {t_for(request, 'tasks.export.event_created')}")
        elif kind == "change":
            if _one_line(item.old_value) == _one_line(item.new_value):
                continue  # whitespace-only, e.g. CRLF vs LF from older web saves
            who = item.changed_by.name if item.changed_by else unknown
            lines.append(f"- {_stamp(when)} — {who}: {_change_line(request, item, list_names)}")
        else:
            who = item.created_by.name if item.created_by else unknown
            lines.append(f"- {_stamp(when)} — {who}, {t_for(request, 'tasks.export.event_comment')}:")
            lines.append(_quote(item.content))
    return "\n".join(lines)


async def build_report_markdown(
    db: AsyncSession, request: Request, date_from: date, date_to: date,
) -> str:
    period_start, period_end = _period_bounds(date_from, date_to)

    lists_result = await db.execute(select(TaskList).order_by(TaskList.position))
    lists_by_id = {task_list.id: task_list for task_list in lists_result.scalars().all()}
    list_names = {list_id: task_list.name for list_id, task_list in lists_by_id.items()}

    tasks_result = await db.execute(
        select(Task)
        .options(
            selectinload(Task.assignees).selectinload(TaskAssignee.user),
            selectinload(Task.created_by),
            selectinload(Task.tags),
        )
        .order_by(Task.list_id, Task.position)
    )
    all_tasks = tasks_result.scalars().all()
    tasks_by_id = {task.id: task for task in all_tasks}

    events: dict[str, list] = {}
    for task in all_tasks:
        if period_start <= task.created_at < period_end:
            events.setdefault(task.id, []).append((task.created_at, "created", None))

    history_result = await db.execute(
        select(ChangeHistory)
        .options(selectinload(ChangeHistory.changed_by))
        .where(
            ChangeHistory.entity_type == "Task",
            ChangeHistory.changed_at >= period_start, ChangeHistory.changed_at < period_end,
        )
    )
    for entry in history_result.scalars().all():
        if entry.entity_id in tasks_by_id:  # orphaned rows of deleted cards are skipped
            events.setdefault(entry.entity_id, []).append((entry.changed_at, "change", entry))

    comments_result = await db.execute(
        select(TaskComment)
        .options(selectinload(TaskComment.created_by))
        .where(TaskComment.created_at >= period_start, TaskComment.created_at < period_end)
    )
    for comment in comments_result.scalars().all():
        events.setdefault(comment.task_id, []).append((comment.created_at, "comment", comment))

    active_tasks = [task for task in all_tasks if task.id in events]
    activity = "\n\n".join(
        _card_section(request, task, events[task.id], list_names) for task in active_tasks
    ) or t_for(request, "tasks.export.no_activity")

    club_name = getattr(request.state, "club_name", "Parcella")
    generated_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")

    return (
        f"# {t_for(request, 'tasks.export.report_title', club_name=club_name)}\n\n"
        f"{t_for(request, 'tasks.export.period_label', date_from=date_from.isoformat(), date_to=date_to.isoformat())}\n"
        f"{t_for(request, 'tasks.export.generated_label', generated_at=generated_at)}\n\n"
        f"> {t_for(request, 'tasks.export.caveat_note')}\n\n"
        f"## {t_for(request, 'tasks.export.section_activity')}\n\n{activity}\n"
    )
