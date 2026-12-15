"""
Task board router (web UI): a general-purpose kanban board for club
business that isn't tied to a work session (see app/models/ for the
distinction from WorkTask). Admin/board only for both viewing and
editing, per explicit product decision. Columns are user-configurable
`TaskList` rows (issue #100, see ADR 0043) -- both cards and lists are
managed here.
"""
from datetime import date
from typing import Optional
from urllib.parse import quote as urlquote

from babel.dates import get_month_names
from fastapi import APIRouter, Request, Form, Depends, HTTPException
from fastapi.responses import HTMLResponse, RedirectResponse, JSONResponse, Response
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import func, or_, select
from sqlalchemy.orm import selectinload

from app.database import get_db
from app.models import (
    ChangeHistory, HelpdeskConversationLink, Task, TaskAssignee, TaskComment, TaskList, TaskPriority, TaskTag, User,
    TASK_TAG_COLORS, TASK_TAG_DEFAULT_COLOR,
)
from app.auth import require_admin
from app.change_tracker import ChangeTracker
from app.i18n import t_for, DEFAULT_LANGUAGE
from app.module_flags import require_module
from app.permissions import jinja_has_perm, jinja_is_full_access, require_permission
from app.task_board import (
    next_position, move_task, close_gap_after_delete,
    next_list_position, move_list, delete_list, create_task,
    set_completed, set_done_list,
    TagError, UnknownTagsError, list_task_tags, create_tag, update_tag, tags_by_ids, set_task_tags, set_task_assignees,
)
from app.helpdesk import get_helpdesk
from app.task_report import build_report_markdown, previous_month, record_report_export
from app.task_links import KIND_MODULES, cloud_file_url, search_link_targets
from app.cloud_storage import CloudStorageError, get_cloud_storage_provider
from app.parcel_cloud_folders import sanitize_browse_subpath
from app.security_headers import content_disposition
from app.task_notifications import mention_candidates, notify_assigned, notify_mentioned

# Scalar fields tracked in the change-history table (app/models/'s
# ChangeHistory, see docs/ADR/0085) -- list_id is tracked separately,
# directly inside app/task_board.py's move_task(), since that's the
# single funnel every list change (web + API, drag-and-drop + form)
# goes through. tags too, by set_task_tags() -- a relationship since
# issue #259, which ChangeTracker can't diff -- and assignees by
# set_task_assignees() (ADR 0152).
TASK_TRACKED_FIELDS = ["title", "description", "due_date", "priority"]

router = APIRouter(
    prefix="/tasks",
    tags=["tasks"],
    dependencies=[Depends(require_module("tasks"))],
)
from app.templating import templates

# Maps task_board.delete_list()'s short ValueError codes to translation keys.
_LIST_DELETE_ERROR_KEYS = {
    "last_list": "tasks.errors.delete_list_last_list",
    "missing_target": "tasks.errors.delete_list_missing_target",
    "target_not_found": "tasks.errors.delete_list_target_not_found",
}

# Maps task_board.TagError's short codes to translation keys (issue #259).
_TAG_ERROR_KEYS = {
    "name_required": "tasks.tags.error_name_required",
    "name_taken": "tasks.tags.error_name_taken",
    "invalid_color": "tasks.tags.error_invalid_color",
}


async def _board_user(request: Request, db: AsyncSession, level: str = "read") -> tuple[User, bool]:
    """Issue #456: the board is open to anyone with the `tasks` group
    permission. Returns (user, full_access): full access (admin/board)
    sees every card, everyone else only cards they created or are
    assigned to -- see _visible_to()."""
    user = await require_permission(request, db, "tasks", level)
    return user, jinja_is_full_access(request)


def _visible_to(user: User):
    return or_(Task.created_by_id == user.id, Task.assignees.any(TaskAssignee.user_id == user.id))


async def _get_task_or_404(
    db: AsyncSession, task_id: str, request: Request, user: Optional[User] = None,
) -> Task:
    """`user` given (a non-full-access viewer): a card they can't see is a 404, not a 403."""
    result = await db.execute(
        select(Task)
        .options(
            selectinload(Task.assignees),
            selectinload(Task.comments).selectinload(TaskComment.created_by),
            selectinload(Task.external_link),
            selectinload(Task.tags),
        )
        .where(Task.id == task_id, *([_visible_to(user)] if user else []))
    )
    task = result.scalar_one_or_none()
    if not task:
        raise HTTPException(status_code=404, detail=t_for(request, "tasks.errors.task_not_found"))
    return task


async def _get_comment_or_404(db: AsyncSession, task_id: str, comment_id: str, request: Request) -> TaskComment:
    result = await db.execute(
        select(TaskComment).where(TaskComment.id == comment_id, TaskComment.task_id == task_id)
    )
    comment = result.scalar_one_or_none()
    if not comment:
        raise HTTPException(status_code=404, detail=t_for(request, "tasks.errors.comment_not_found"))
    return comment


async def _get_list_or_404(db: AsyncSession, list_id: str, request: Request) -> TaskList:
    result = await db.execute(select(TaskList).where(TaskList.id == list_id))
    task_list = result.scalar_one_or_none()
    if not task_list:
        raise HTTPException(status_code=404, detail=t_for(request, "tasks.errors.list_not_found"))
    return task_list


async def _all_lists(db: AsyncSession):
    result = await db.execute(select(TaskList).order_by(TaskList.position))
    return result.scalars().all()


def _mail_context(request: Request) -> dict:
    """base_url/lang for the task e-mails (issue #510)."""
    return {
        "base_url": str(request.base_url).rstrip("/"),
        "lang": getattr(request.state, "language", DEFAULT_LANGUAGE),
    }


def _form_text(value: str):
    """Browsers post textarea line breaks as CRLF; store LF like the API and
    Deck do, or the first web save logs a whitespace-only description change."""
    return value.replace("\r\n", "\n").strip() or None


async def _active_users(db: AsyncSession):
    result = await db.execute(select(User).where(User.is_active == True).order_by(User.name))
    return result.scalars().all()


async def _change_history(db: AsyncSession, task_id: str):
    result = await db.execute(
        select(ChangeHistory)
        .options(selectinload(ChangeHistory.changed_by))
        .where(ChangeHistory.entity_type == "Task", ChangeHistory.entity_id == task_id)
        .order_by(ChangeHistory.changed_at.desc())
    )
    return result.scalars().all()


async def _tags_from_form(db: AsyncSession, request: Request, tag_ids: list[str]) -> list[TaskTag]:
    """Checkbox values -> predefined tags; anything else is a 400
    (issue #259: no tags but the predefined ones)."""
    try:
        return await tags_by_ids(db, tag_ids)
    except UnknownTagsError:
        raise HTTPException(status_code=400, detail=t_for(request, "tasks.errors.unknown_tags"))


async def _helpdesk_answer_link(db: AsyncSession, task_id: str) -> Optional[dict]:
    """Where to answer the conversation a card came from: in the helpdesk
    itself, never from Parcella (ADR 0111). None if the card has none or
    that helpdesk isn't the active one."""
    link = await db.scalar(
        select(HelpdeskConversationLink).where(HelpdeskConversationLink.task_id == task_id).limit(1)
    )
    if link is None:
        return None
    provider = await get_helpdesk(db)
    if provider is None or provider.type != link.provider:
        return None
    try:
        url = provider.conversation_url(link.external_id)
    finally:
        await provider.aclose()
    return {"label": provider.label, "url": url} if url else None


async def _render_board(
    request: Request, db: AsyncSession, *,
    open_task: Optional[Task] = None, is_new: bool = False,
):
    """Shared render path for the board itself and for "opening" a card
    (create or edit): both a plain `/tasks/` view and `/tasks/new` /
    `/tasks/{id}/edit` render this same template -- the latter two just
    also render the #taskModal pre-opened on top of it. This gives every
    task a real, unique, bookmarkable/refreshable URL while presenting
    as a modal rather than a separate page -- see docs/ADR/0084."""
    user, full_access = await _board_user(request, db)
    # Read-only render: the filtered collection is never written back.
    tasks_rel = TaskList.tasks if full_access else TaskList.tasks.and_(_visible_to(user))

    result = await db.execute(
        select(TaskList)
        .options(
            selectinload(tasks_rel).selectinload(Task.assignees).selectinload(TaskAssignee.user),
            selectinload(tasks_rel).selectinload(Task.comments),
            selectinload(tasks_rel).selectinload(Task.external_link),
            selectinload(tasks_rel).selectinload(Task.tags),
        )
        .order_by(TaskList.position)
    )
    lists = result.scalars().all()

    # Search/filter (issue #119): filtering happens client-side (see
    # board.html) over data attributes rendered on each card, so drag-
    # and-drop keeps working without a round trip -- these two option
    # lists just populate the tag/assignee dropdowns with what's
    # actually on the board right now, not every tag/user that's ever
    # existed.
    assignee_options: dict[str, str] = {}
    tag_options: dict[str, str] = {}
    due_year_months: set[tuple[int, int]] = set()
    for task_list in lists:
        for task in task_list.tasks:
            for assignee in task.assignees:
                assignee_options[assignee.user_id] = assignee.user.name
            tag_options.update((tag.id, tag.name) for tag in task.tags)
            if task.due_date:
                due_year_months.add((task.due_date.year, task.due_date.month))

    # Due month/year filter (issue #119): a dropdown of only the
    # year/month combinations actually present among current due dates
    # ("July 2026", not a raw month/year picker), localized to the
    # viewer's language. context="stand-alone" matters for languages
    # with grammatical case: Polish/Czech/Slovak's default "format"
    # context gives the genitive ("5th of March"), not the nominative
    # month name a heading needs.
    language = getattr(request.state, "language", DEFAULT_LANGUAGE)
    month_names = get_month_names("wide", context="stand-alone", locale=language)
    due_month_options = [
        (f"{year:04d}-{month:02d}", f"{month_names[month]} {year}")
        for year, month in sorted(due_year_months)
    ]

    context = {
        "request": request, "user": user,
        "lists": lists,
        "today": date.today(),
        "list_error": request.query_params.get("list_error"),
        "assignee_options": sorted(assignee_options.items(), key=lambda kv: kv[1].lower()),
        "tag_options": sorted(tag_options.items(), key=lambda kv: kv[1].lower()),
        "due_month_options": due_month_options,
        # Dashboard "Overdue Tasks" card (issue #127) links here with
        # ?overdue=1 -- pre-checks the board's own "Overdue only" filter
        # checkbox rather than being a separate one-off code path, so
        # the dashboard count and what you land on are the same filter
        # (see docs/ADR/0019's "stat query must match the list page's
        # own default filter" rule).
        "overdue_prefilter": request.query_params.get("overdue") == "1",
        "export_default_period": previous_month(date.today()),
        "open_task": open_task,
        "is_new_task_open": is_new,
        "full_access": full_access,
        "can_write": jinja_has_perm(request, "tasks", "write"),
        "can_delete": jinja_has_perm(request, "tasks", "delete"),
    }
    if open_task or is_new:
        context["active_users"] = await _active_users(db)
        context["priorities"] = list(TaskPriority)
        context["all_tags"] = await list_task_tags(db)
    if open_task or is_new:
        # The "@" picker offers only who can open the card (issue #510).
        context["mention_names"] = [u.name for u in await mention_candidates(db, open_task)]
    if open_task:
        context["task_history"] = await _change_history(db, open_task.id)
        context["helpdesk_answer"] = await _helpdesk_answer_link(db, open_task.id)

    return templates.TemplateResponse(request, "tasks/board.html", context)


@router.get("/", response_class=HTMLResponse)
async def board(request: Request, db: AsyncSession = Depends(get_db)):
    return await _render_board(request, db)


@router.get("/export")
async def export_report(request: Request, db: AsyncSession = Depends(get_db)):
    """Downloadable Markdown activity report for a date range -- see
    app/task_report.py. Registered before the "/{task_id}/..." routes
    below (same reasoning as "/new" and "/lists/..." above) so this
    literal path segment isn't swallowed by a {task_id} path param."""
    await require_admin(request, db)

    q = request.query_params
    default_from, default_to = previous_month(date.today())
    date_from_str = q.get("date_from", "").strip()
    date_to_str = q.get("date_to", "").strip()
    date_from = date.fromisoformat(date_from_str) if date_from_str else default_from
    date_to = date.fromisoformat(date_to_str) if date_to_str else default_to

    markdown = await build_report_markdown(db, request, date_from, date_to)
    await record_report_export(db)
    return Response(
        content=markdown,
        media_type="text/markdown",
        headers={"Content-Disposition": f'attachment; filename="tasks_report_{date_from}_{date_to}.md"'},
    )


def _require_link_kind(request: Request, kind: str) -> None:
    module = KIND_MODULES.get(kind)
    if not module or not request.state.module_flags.get(module):
        raise HTTPException(status_code=404)


@router.get("/link-search")
async def link_search(request: Request, kind: str, q: str = "", db: AsyncSession = Depends(get_db)):
    """JSON for the "/" link picker (issue #455): [{label, url}]."""
    await require_admin(request, db)
    _require_link_kind(request, kind)
    return await search_link_targets(db, kind, q)


@router.get("/cloud-browse")
async def cloud_browse(request: Request, path: str = "", db: AsyncSession = Depends(get_db)):
    """One cloud folder for the "/" picker: its subfolders, and its files with link URLs."""
    await require_admin(request, db)
    _require_link_kind(request, "cloud_file")
    folder = sanitize_browse_subpath(path)
    provider = await get_cloud_storage_provider(db)
    if provider is None:
        raise HTTPException(status_code=400, detail=t_for(request, "parcels.detail.cloud_not_configured"))
    try:
        entries = await provider.list_files(folder)
    except CloudStorageError as e:
        raise HTTPException(status_code=502, detail=str(e))
    finally:
        await provider.aclose()
    entries = sorted(entries, key=lambda e: (not e.is_directory, e.name.lower()))
    return {
        "path": folder,
        "folders": [e.name for e in entries if e.is_directory],
        "files": [{"label": e.name, "url": cloud_file_url(folder, e.name)} for e in entries if not e.is_directory],
    }


@router.get("/cloud-file")
async def cloud_file(request: Request, name: str, path: str = "", db: AsyncSession = Depends(get_db)):
    """Downloads a cloud file linked from a task, through Parcella so it works for every backend."""
    await require_admin(request, db)
    _require_link_kind(request, "cloud_file")
    if not name or "/" in name or "\\" in name or name in (".", ".."):
        raise HTTPException(status_code=400)
    provider = await get_cloud_storage_provider(db)
    if provider is None:
        raise HTTPException(status_code=400, detail=t_for(request, "parcels.detail.cloud_not_configured"))
    try:
        content = await provider.download_file(sanitize_browse_subpath(path), name)
    except CloudStorageError as e:
        raise HTTPException(status_code=502, detail=str(e))
    finally:
        await provider.aclose()
    return Response(
        content=content, media_type="application/octet-stream",
        headers={"Content-Disposition": content_disposition(name)},
    )


@router.get("/new", response_class=HTMLResponse)
async def task_new_page(request: Request, db: AsyncSession = Depends(get_db)):
    await _board_user(request, db, "write")
    return await _render_board(request, db, is_new=True)


@router.post("/new")
async def task_create(
    request: Request,
    title: str = Form(...),
    description: str = Form(""),
    due_date: str = Form(""),
    priority: str = Form(""),
    tag_ids: list[str] = Form([]),
    assigned_to_ids: list[str] = Form([]),
    list_id: str = Form(""),
    completed: str = Form(""),
    db: AsyncSession = Depends(get_db),
):
    user, _ = await _board_user(request, db, "write")
    tags = await _tags_from_form(db, request, tag_ids)

    lists = await _all_lists(db)
    target_list_id = list_id.strip() or lists[0].id

    task = await create_task(
        db,
        title=title.strip(),
        description=_form_text(description),
        due_date=date.fromisoformat(due_date) if due_date.strip() else None,
        priority=TaskPriority(priority.strip()) if priority.strip() else None,
        tags=tags,
        list_id=target_list_id,
        assigned_to_ids=assigned_to_ids,
        created_by_id=user.id,
    )
    # A card created straight into a done list is already done
    # (create_task); the checkbox can additionally mark one done anywhere.
    if completed and task.completed_at is None:
        set_completed(task, True, db)
    await db.commit()
    await notify_assigned(db, task, assigned_to_ids, actor=user, **_mail_context(request))
    await notify_mentioned(db, task, task.description, actor=user, **_mail_context(request))
    return RedirectResponse("/tasks/", status_code=302)


# ---------------------------------------------------------------------------
# Predefined tags (issue #259, docs/ADR/0116) -- admin/board only, like
# the rest of this router. Registered before the "/{task_id}/..." routes.
# ---------------------------------------------------------------------------

def _tags_redirect(request: Request, error: Optional[TagError] = None) -> RedirectResponse:
    if error is None:
        return RedirectResponse("/tasks/tags", status_code=303)
    message = urlquote(t_for(request, _TAG_ERROR_KEYS[str(error)]))
    return RedirectResponse(f"/tasks/tags?error={message}", status_code=303)


async def _get_tag_or_404(db: AsyncSession, tag_id: str, request: Request) -> TaskTag:
    tag = await db.get(TaskTag, tag_id)
    if tag is None:
        raise HTTPException(status_code=404, detail=t_for(request, "tasks.errors.tag_not_found"))
    return tag


@router.get("/tags", response_class=HTMLResponse)
async def tags_page(request: Request, db: AsyncSession = Depends(get_db)):
    user = await require_admin(request, db)
    tags = await list_task_tags(db)
    result = await db.execute(
        select(TaskTag.id, func.count(Task.id)).join(TaskTag.tasks).group_by(TaskTag.id)
    )
    return templates.TemplateResponse(request, "tasks/tags.html", {
        "request": request, "user": user,
        "tags": tags, "task_counts": dict(result.all()), "colors": TASK_TAG_COLORS,
    })


@router.post("/tags/new")
async def tag_create(
    request: Request, name: str = Form(""), color: str = Form(""), db: AsyncSession = Depends(get_db),
):
    await require_admin(request, db)
    try:
        await create_tag(db, name, color or TASK_TAG_DEFAULT_COLOR)
    except TagError as e:
        await db.rollback()
        return _tags_redirect(request, e)
    await db.commit()
    return _tags_redirect(request)


@router.post("/tags/{tag_id}/edit")
async def tag_update(
    tag_id: str, request: Request, name: str = Form(""), color: str = Form(""), db: AsyncSession = Depends(get_db),
):
    await require_admin(request, db)
    tag = await _get_tag_or_404(db, tag_id, request)
    try:
        await update_tag(db, tag, name=name, color=color or tag.color)
    except TagError as e:
        await db.rollback()
        return _tags_redirect(request, e)
    await db.commit()
    return _tags_redirect(request)


@router.post("/tags/{tag_id}/delete")
async def tag_delete(tag_id: str, request: Request, db: AsyncSession = Depends(get_db)):
    """Removes the tag from every card (link rows cascade) -- no history
    row per card, same as a list delete's bulk reassignment."""
    await require_admin(request, db)
    tag = await _get_tag_or_404(db, tag_id, request)
    await db.delete(tag)
    await db.commit()
    return _tags_redirect(request)


@router.post("/lists/new")
async def list_create(request: Request, name: str = Form(...), db: AsyncSession = Depends(get_db)):
    await require_admin(request, db)

    task_list = TaskList(name=name.strip(), position=await next_list_position(db))
    db.add(task_list)
    await db.commit()
    return RedirectResponse("/tasks/", status_code=302)


@router.post("/lists/{list_id}/move")
async def list_move(list_id: str, request: Request, db: AsyncSession = Depends(get_db)):
    await require_admin(request, db)
    task_list = await _get_list_or_404(db, list_id, request)

    body = await request.json()
    try:
        new_position = int(body["position"])
    except (KeyError, ValueError):
        raise HTTPException(status_code=400, detail=t_for(request, "tasks.errors.invalid_move"))

    await move_list(db, task_list, new_position)
    return JSONResponse({"ok": True})


@router.post("/lists/{list_id}/edit")
async def list_rename(list_id: str, request: Request, name: str = Form(...), db: AsyncSession = Depends(get_db)):
    await require_admin(request, db)
    task_list = await _get_list_or_404(db, list_id, request)

    task_list.name = name.strip()
    await db.commit()
    return RedirectResponse("/tasks/", status_code=302)


@router.post("/lists/{list_id}/done")
async def list_set_done(
    list_id: str, request: Request, is_done_list: str = Form(""), db: AsyncSession = Depends(get_db),
):
    """Issue #257: flags/unflags a list as a done list (column dropdown)."""
    await require_admin(request, db)
    task_list = await _get_list_or_404(db, list_id, request)

    await set_done_list(db, task_list, bool(is_done_list))
    await db.commit()
    return RedirectResponse("/tasks/", status_code=302)


@router.post("/lists/{list_id}/delete")
async def list_delete(
    list_id: str, request: Request,
    move_to_list_id: str = Form(""),
    db: AsyncSession = Depends(get_db),
):
    await require_admin(request, db)
    task_list = await _get_list_or_404(db, list_id, request)

    try:
        await delete_list(db, task_list, move_to_list_id.strip() or None)
    except ValueError as e:
        message = urlquote(t_for(request, _LIST_DELETE_ERROR_KEYS[str(e)]))
        return RedirectResponse(f"/tasks/?list_error={message}", status_code=303)

    return RedirectResponse("/tasks/", status_code=302)


@router.get("/{task_id}/edit", response_class=HTMLResponse)
async def task_edit_page(task_id: str, request: Request, db: AsyncSession = Depends(get_db)):
    user, full_access = await _board_user(request, db)
    task = await _get_task_or_404(db, task_id, request, None if full_access else user)
    return await _render_board(request, db, open_task=task)


@router.post("/{task_id}/edit")
async def task_update(
    task_id: str,
    request: Request,
    title: str = Form(...),
    description: str = Form(""),
    due_date: str = Form(""),
    priority: str = Form(""),
    tag_ids: list[str] = Form([]),
    assigned_to_ids: list[str] = Form([]),
    list_id: str = Form(""),
    completed: str = Form(""),
    db: AsyncSession = Depends(get_db),
):
    user, full_access = await _board_user(request, db, "write")
    task = await _get_task_or_404(db, task_id, request, None if full_access else user)
    tags = await _tags_from_form(db, request, tag_ids)

    tracker = ChangeTracker(task, "Task", TASK_TRACKED_FIELDS)
    old_description = task.description

    task.title = title.strip()
    task.description = _form_text(description)
    task.due_date = date.fromisoformat(due_date) if due_date.strip() else None
    task.priority = TaskPriority(priority.strip()) if priority.strip() else None
    set_task_tags(db, task, tags, user.id)
    if list_id.strip() and list_id.strip() != task.list_id:
        # A list change decides done/not done by itself (issue #257:
        # into a done list = done, out of one = not done), so the
        # checkbox only applies when the card stays in its list.
        await move_task(
            db, task, list_id.strip(), await next_position(db, list_id.strip()),
            changed_by_id=user.id,
        )
    else:
        set_completed(task, bool(completed), db, user.id)

    # Always resync assignees to what was actually submitted.
    added_ids = await set_task_assignees(db, task, assigned_to_ids, user.id)

    await tracker.commit(db, user.id)
    await db.commit()
    await notify_assigned(db, task, added_ids, actor=user, **_mail_context(request))
    await notify_mentioned(
        db, task, task.description, old_text=old_description, actor=user, **_mail_context(request),
    )
    return RedirectResponse("/tasks/", status_code=302)


@router.post("/{task_id}/move")
async def task_move(task_id: str, request: Request, db: AsyncSession = Depends(get_db)):
    user, full_access = await _board_user(request, db, "write")
    task = await _get_task_or_404(db, task_id, request, None if full_access else user)

    body = await request.json()
    try:
        new_list_id = str(body["list_id"])
        new_position = int(body["position"])
    except (KeyError, ValueError):
        raise HTTPException(status_code=400, detail=t_for(request, "tasks.errors.invalid_move"))

    if not full_access:
        new_position = await _absolute_position(db, user, task, new_list_id, new_position)
    await move_task(db, task, new_list_id, new_position, changed_by_id=user.id)
    return JSONResponse({"ok": True})


async def _absolute_position(db: AsyncSession, user: User, task: Task, list_id: str, visible_index: int) -> int:
    """The drag-and-drop index a filtered board sends counts only the
    viewer's own cards; move_task() wants the index among all cards. Drop
    in front of the visible card at that index, or right after the last
    visible one."""
    others = (await db.execute(
        select(Task.id, _visible_to(user)).where(Task.list_id == list_id, Task.id != task.id).order_by(Task.position)
    )).all()
    visible = [i for i, (_, is_visible) in enumerate(others) if is_visible]
    if visible_index < len(visible):
        return visible[max(visible_index, 0)]
    return visible[-1] + 1 if visible else len(others)


@router.post("/{task_id}/delete")
async def task_delete(task_id: str, request: Request, db: AsyncSession = Depends(get_db)):
    user, full_access = await _board_user(request, db, "delete")
    task = await _get_task_or_404(db, task_id, request, None if full_access else user)
    if not full_access and task.created_by_id != user.id:
        raise HTTPException(status_code=403, detail=t_for(request, "errors.no_permission"))

    list_id, position = task.list_id, task.position
    await db.delete(task)
    await db.commit()
    await close_gap_after_delete(db, list_id, position)

    return RedirectResponse("/tasks/", status_code=302)


@router.post("/{task_id}/adopt")
async def task_adopt(task_id: str, request: Request, db: AsyncSession = Depends(get_db)):
    """Detaches a card synced from an external task source (see
    app/deck_sync.py, docs/ADR/0086) -- deletes its ExternalTaskLink row
    only, never the Task itself. From then on it's a normal task,
    editable like any other, and untouched by future syncs (unless it
    happens to get re-linked, which nothing does automatically -- a
    detached task is not re-matched against Deck cards)."""
    await require_admin(request, db)
    task = await _get_task_or_404(db, task_id, request)

    if task.external_link is not None:
        await db.delete(task.external_link)
        await db.commit()

    return RedirectResponse(f"/tasks/{task_id}/edit", status_code=302)


@router.post("/{task_id}/comments")
async def comment_create(
    task_id: str, request: Request, content: str = Form(...), db: AsyncSession = Depends(get_db),
):
    user, full_access = await _board_user(request, db)
    task = await _get_task_or_404(db, task_id, request, None if full_access else user)

    stripped = content.strip()
    if stripped:
        comment = TaskComment(task_id=task.id, content=stripped, created_by_id=user.id)
        db.add(comment)
        await db.commit()
        await notify_mentioned(db, task, stripped, actor=user, **_mail_context(request))
    return RedirectResponse(f"/tasks/{task_id}/edit", status_code=302)


@router.post("/{task_id}/comments/{comment_id}/delete")
async def comment_delete(
    task_id: str, comment_id: str, request: Request, db: AsyncSession = Depends(get_db),
):
    user, full_access = await _board_user(request, db)
    await _get_task_or_404(db, task_id, request, None if full_access else user)
    comment = await _get_comment_or_404(db, task_id, comment_id, request)
    if not full_access and comment.created_by_id != user.id:
        raise HTTPException(status_code=403, detail=t_for(request, "errors.no_permission"))

    await db.delete(comment)
    await db.commit()
    return RedirectResponse(f"/tasks/{task_id}/edit", status_code=302)
