"""
Tests for the task board module. Focus: the card-ordering algorithm
(app/task_board.py) -- cross-list moves, same-list reordering, and that
deleting a card doesn't leave a gap in `position` -- list (column)
management (create/rename/reorder/delete-with-reassignment, issue #100)
-- and the admin/board-only permission boundary on both the web UI and
the API.
"""
from sqlalchemy import select

from app.database import AsyncSessionLocal
from app.models import TaskList
from tests.conftest import login, auth_header


async def _enable_module(client, headers):
    response = await client.put(
        "/api/v1/club-settings/modul_tasks", json={"value": "true"}, headers=headers,
    )
    assert response.status_code == 200, response.text


async def _seed_lists(names=("To Do", "In Progress", "Done")):
    """Mirrors migration 0054_task_lists's seed data -- the test DB is
    built straight from models via create_all (see conftest.py), not
    Alembic, so tests seed their own lists. Returns {name: id}."""
    ids = {}
    async with AsyncSessionLocal() as session:
        for position, name in enumerate(names):
            task_list = TaskList(name=name, position=position)
            session.add(task_list)
            await session.flush()
            ids[name] = task_list.id
        await session.commit()
    return ids


async def _seed_tags(*names, color="grey"):
    """Predefined task tags (issue #259) -- cards can't carry any other.
    Returns {name: id}."""
    from app.models import TaskTag

    ids = {}
    async with AsyncSessionLocal() as session:
        for name in names:
            tag = TaskTag(name=name, color=color)
            session.add(tag)
            await session.flush()
            ids[name] = tag.id
        await session.commit()
    return ids


async def web_login(client, email: str, password: str = "testpasswort123") -> None:
    response = await client.post("/auth/login", data={"email": email, "password": password})
    assert response.status_code in (302, 303)


async def test_create_defaults_to_first_list_at_end(client, admin_user):
    token = await login(client, "admin@example.com")
    headers = auth_header(token)
    await _enable_module(client, headers)
    lists = await _seed_lists()

    first = (await client.post("/api/v1/tasks", json={"title": "First"}, headers=headers)).json()
    second = (await client.post("/api/v1/tasks", json={"title": "Second"}, headers=headers)).json()

    assert first["list_id"] == lists["To Do"]
    assert first["position"] == 0
    assert second["list_id"] == lists["To Do"]
    assert second["position"] == 1


async def test_move_to_different_list_appends_and_compacts_old_list(client, admin_user):
    token = await login(client, "admin@example.com")
    headers = auth_header(token)
    await _enable_module(client, headers)
    lists = await _seed_lists()

    a = (await client.post("/api/v1/tasks", json={"title": "A"}, headers=headers)).json()
    b = (await client.post("/api/v1/tasks", json={"title": "B"}, headers=headers)).json()
    c = (await client.post("/api/v1/tasks", json={"title": "C"}, headers=headers)).json()

    moved = (await client.post(
        f"/api/v1/tasks/{a['id']}/move",
        json={"list_id": lists["In Progress"], "position": 0}, headers=headers,
    )).json()
    assert moved["list_id"] == lists["In Progress"]
    assert moved["position"] == 0

    todo = (await client.get("/api/v1/tasks", params={"list_id": lists["To Do"]}, headers=headers)).json()
    todo_ids_in_order = [t["id"] for t in sorted(todo, key=lambda t: t["position"])]
    assert todo_ids_in_order == [b["id"], c["id"]]
    assert [t["position"] for t in sorted(todo, key=lambda t: t["position"])] == [0, 1]


async def test_reorder_within_same_list(client, admin_user):
    token = await login(client, "admin@example.com")
    headers = auth_header(token)
    await _enable_module(client, headers)
    lists = await _seed_lists()

    a = (await client.post("/api/v1/tasks", json={"title": "A"}, headers=headers)).json()
    b = (await client.post("/api/v1/tasks", json={"title": "B"}, headers=headers)).json()
    c = (await client.post("/api/v1/tasks", json={"title": "C"}, headers=headers)).json()

    # Move C (currently position 2) to the front of "To Do"
    await client.post(
        f"/api/v1/tasks/{c['id']}/move", json={"list_id": lists["To Do"], "position": 0}, headers=headers,
    )

    todo = (await client.get("/api/v1/tasks", params={"list_id": lists["To Do"]}, headers=headers)).json()
    ordered = [t["id"] for t in sorted(todo, key=lambda t: t["position"])]
    assert ordered == [c["id"], a["id"], b["id"]]


async def test_delete_closes_gap_in_remaining_list(client, admin_user):
    token = await login(client, "admin@example.com")
    headers = auth_header(token)
    await _enable_module(client, headers)
    lists = await _seed_lists()

    a = (await client.post("/api/v1/tasks", json={"title": "A"}, headers=headers)).json()
    b = (await client.post("/api/v1/tasks", json={"title": "B"}, headers=headers)).json()
    c = (await client.post("/api/v1/tasks", json={"title": "C"}, headers=headers)).json()

    delete_response = await client.delete(f"/api/v1/tasks/{b['id']}", headers=headers)
    assert delete_response.status_code == 204

    todo = (await client.get("/api/v1/tasks", params={"list_id": lists["To Do"]}, headers=headers)).json()
    ordered = sorted(todo, key=lambda t: t["position"])
    assert [t["id"] for t in ordered] == [a["id"], c["id"]]
    assert [t["position"] for t in ordered] == [0, 1]


async def test_update_task_fields(client, admin_user):
    token = await login(client, "admin@example.com")
    headers = auth_header(token)
    await _enable_module(client, headers)
    await _seed_lists()

    task = (await client.post("/api/v1/tasks", json={"title": "Original"}, headers=headers)).json()

    updated = (await client.put(
        f"/api/v1/tasks/{task['id']}",
        json={"title": "Renamed", "description": "Details", "due_date": "2026-12-01"},
        headers=headers,
    )).json()

    assert updated["title"] == "Renamed"
    assert updated["description"] == "Details"
    assert updated["due_date"] == "2026-12-01"


async def test_task_priority_set_update_and_clear_via_api(client, admin_user):
    token = await login(client, "admin@example.com")
    headers = auth_header(token)
    await _enable_module(client, headers)
    await _seed_lists()

    no_priority = (await client.post("/api/v1/tasks", json={"title": "Unprioritized"}, headers=headers)).json()
    assert no_priority["priority"] is None

    created = (await client.post(
        "/api/v1/tasks", json={"title": "Fix the roof", "priority": "HIGH"}, headers=headers,
    )).json()
    assert created["priority"] == "HIGH"

    updated = (await client.put(
        f"/api/v1/tasks/{created['id']}", json={"priority": "LOW"}, headers=headers,
    )).json()
    assert updated["priority"] == "LOW"

    cleared = (await client.put(
        f"/api/v1/tasks/{created['id']}", json={"priority": None}, headers=headers,
    )).json()
    assert cleared["priority"] is None


async def test_task_tags_set_update_and_clear_via_api(client, admin_user):
    token = await login(client, "admin@example.com")
    headers = auth_header(token)
    await _enable_module(client, headers)
    await _seed_lists()

    await _seed_tags("urgent", "outdoor")

    untagged = (await client.post("/api/v1/tasks", json={"title": "Untagged"}, headers=headers)).json()
    assert untagged["tags"] == []

    # Names match ignoring case and spaces; the response lists the tags'
    # own spelling, sorted by name (issue #259).
    created = (await client.post(
        "/api/v1/tasks", json={"title": "Fix the roof", "tags": ["URGENT ", "outdoor"]}, headers=headers,
    )).json()
    assert created["tags"] == ["outdoor", "urgent"]
    fetched = (await client.get(f"/api/v1/tasks/{created['id']}", headers=headers)).json()
    assert fetched["tags"] == ["outdoor", "urgent"]

    updated = (await client.put(
        f"/api/v1/tasks/{created['id']}", json={"tags": ["outdoor"]}, headers=headers,
    )).json()
    assert updated["tags"] == ["outdoor"]

    cleared = (await client.put(
        f"/api/v1/tasks/{created['id']}", json={"tags": []}, headers=headers,
    )).json()
    assert cleared["tags"] == []


async def test_create_task_with_multiple_assignees(client, admin_user):
    from app.models import User, UserRole
    from app.auth import hash_password

    token = await login(client, "admin@example.com")
    headers = auth_header(token)
    await _enable_module(client, headers)
    await _seed_lists()

    async with AsyncSessionLocal() as session:
        alice = User(
            email="alice@example.com", name="Alice",
            password_hash=hash_password("testpasswort123"), role=UserRole.BOARD,
        )
        bob = User(
            email="bob@example.com", name="Bob",
            password_hash=hash_password("testpasswort123"), role=UserRole.BOARD,
        )
        session.add_all([alice, bob])
        await session.commit()
        await session.refresh(alice)
        await session.refresh(bob)

    created = (await client.post(
        "/api/v1/tasks",
        json={"title": "Repaint the fence", "assigned_to_ids": [alice.id, bob.id]},
        headers=headers,
    )).json()
    assert sorted(created["assigned_to_ids"]) == sorted([alice.id, bob.id])

    fetched = (await client.get(f"/api/v1/tasks/{created['id']}", headers=headers)).json()
    assert sorted(fetched["assigned_to_ids"]) == sorted([alice.id, bob.id])


async def test_update_task_resyncs_assignees(client, admin_user):
    from app.models import User, UserRole
    from app.auth import hash_password

    token = await login(client, "admin@example.com")
    headers = auth_header(token)
    await _enable_module(client, headers)
    await _seed_lists()

    async with AsyncSessionLocal() as session:
        alice = User(
            email="alice2@example.com", name="Alice Two",
            password_hash=hash_password("testpasswort123"), role=UserRole.BOARD,
        )
        bob = User(
            email="bob2@example.com", name="Bob Two",
            password_hash=hash_password("testpasswort123"), role=UserRole.BOARD,
        )
        session.add_all([alice, bob])
        await session.commit()
        await session.refresh(alice)
        await session.refresh(bob)

    created = (await client.post(
        "/api/v1/tasks", json={"title": "Order supplies", "assigned_to_ids": [alice.id]}, headers=headers,
    )).json()
    assert created["assigned_to_ids"] == [alice.id]

    updated = (await client.put(
        f"/api/v1/tasks/{created['id']}", json={"assigned_to_ids": [bob.id]}, headers=headers,
    )).json()
    assert updated["assigned_to_ids"] == [bob.id]

    # Omitting assigned_to_ids entirely from the PUT body leaves the
    # existing assignees untouched (exclude_unset semantics, same as
    # every other partial-update field on this endpoint).
    untouched = (await client.put(
        f"/api/v1/tasks/{created['id']}", json={"description": "Restocked"}, headers=headers,
    )).json()
    assert untouched["assigned_to_ids"] == [bob.id]

    cleared = (await client.put(
        f"/api/v1/tasks/{created['id']}", json={"assigned_to_ids": []}, headers=headers,
    )).json()
    assert cleared["assigned_to_ids"] == []


async def test_readonly_member_cannot_access_api(client, admin_user):
    from app.models import User, UserRole
    from app.auth import hash_password

    token = await login(client, "admin@example.com")
    headers = auth_header(token)
    await _enable_module(client, headers)

    async with AsyncSessionLocal() as session:
        session.add(User(
            email="readonly@example.com", name="Readonly",
            password_hash=hash_password("testpasswort123"), role=UserRole.READONLY,
        ))
        await session.commit()

    readonly_token = await login(client, "readonly@example.com")
    response = await client.get("/api/v1/tasks", headers=auth_header(readonly_token))
    assert response.status_code == 403


async def test_readonly_member_gets_403_on_web_board(client, admin_user):
    from app.models import User, UserRole
    from app.auth import hash_password

    token = await login(client, "admin@example.com")
    headers = auth_header(token)
    await _enable_module(client, headers)

    async with AsyncSessionLocal() as session:
        session.add(User(
            email="readonly2@example.com", name="Readonly Two",
            password_hash=hash_password("testpasswort123"), role=UserRole.READONLY,
        ))
        await session.commit()

    await web_login(client, "readonly2@example.com")
    response = await client.get("/tasks/")
    assert response.status_code == 403


async def test_web_board_renders_and_create_edit_delete_flow(client, admin_user):
    from app.models import User, UserRole
    from app.auth import hash_password

    token = await login(client, "admin@example.com")
    headers = auth_header(token)
    await _enable_module(client, headers)
    lists = await _seed_lists()

    # Assigned to a *different* user than the logged-in one on purpose: if
    # it were the same user, SQLAlchemy could resolve the relationship from
    # the session's identity map without a real lazy-load query, masking a
    # missing selectinload() on the board query (this happened once -- see
    # docs/module-tasks.md).
    async with AsyncSessionLocal() as session:
        board_member = User(
            email="board-member@example.com", name="Board Member",
            password_hash=hash_password("testpasswort123"), role=UserRole.BOARD,
        )
        session.add(board_member)
        await session.commit()
        await session.refresh(board_member)

    tags = await _seed_tags("urgent", "outdoor")
    await web_login(client, "admin@example.com")

    create_response = await client.post(
        "/tasks/new",
        data={
            "title": "Fix the gate lock", "description": "Squeaky hinge", "due_date": "2026-08-01",
            "priority": "HIGH", "tag_ids": [tags["urgent"], tags["outdoor"], tags["urgent"]],
            "assigned_to_ids": [board_member.id],
        },
    )
    assert create_response.status_code in (302, 303)

    board_response = await client.get("/tasks/")
    assert board_response.status_code == 200
    assert "Fix the gate lock" in board_response.text
    assert "UndefinedError" not in board_response.text
    assert board_member.name in board_response.text
    # The exact rendered badge markup, not a bare "kanban-card-priority-high"
    # substring check -- that also matches board.html's <style> block CSS
    # selector, which is always present regardless of any card's priority.
    assert 'class="kanban-card-priority kanban-card-priority-high"' in board_response.text
    # "urgent" submitted twice collapses to one badge.
    assert board_response.text.count('class="task-tag task-tag-grey"') == 2
    assert '<span class="task-tag task-tag-grey">urgent</span>' in board_response.text
    assert '<span class="task-tag task-tag-grey">outdoor</span>' in board_response.text

    import re
    m = re.search(r'/tasks/([a-f0-9-]+)/edit', board_response.text)
    assert m, "no edit link found on board"
    task_id = m.group(1)

    edit_page = await client.get(f"/tasks/{task_id}/edit")
    assert edit_page.status_code == 200
    assert "Fix the gate lock" in edit_page.text
    assert edit_page.text.count('name="tag_ids"') == 2
    assert f'id="tag-{tags["urgent"]}" checked>' in edit_page.text
    assert f'id="tag-{tags["outdoor"]}" checked>' in edit_page.text

    edit_response = await client.post(
        f"/tasks/{task_id}/edit",
        data={"title": "Fix the gate lock (urgent)", "description": "Squeaky hinge", "due_date": ""},
    )
    assert edit_response.status_code in (302, 303)

    board_response2 = await client.get("/tasks/")
    assert "Fix the gate lock (urgent)" in board_response2.text
    # Priority and tags form fields were both omitted on the edit POST --
    # same "" default as an explicit clear, so both should be gone.
    assert 'class="kanban-card-priority kanban-card-priority-high"' not in board_response2.text
    assert 'class="task-tag task-tag-grey"' not in board_response2.text
    # assigned_to_ids was also omitted -- the web form always resyncs to
    # exactly what was submitted, so the assignee is cleared too.
    assert board_member.name not in board_response2.text

    move_response = await client.post(
        f"/tasks/{task_id}/move",
        json={"list_id": lists["Done"], "position": 0},
    )
    assert move_response.status_code == 200
    assert move_response.json()["ok"] is True

    delete_response = await client.post(f"/tasks/{task_id}/delete")
    assert delete_response.status_code in (302, 303)

    board_response3 = await client.get("/tasks/")
    assert "Fix the gate lock" not in board_response3.text


async def test_web_form_supports_multiple_assignees(client, admin_user):
    from app.models import User, UserRole
    from app.auth import hash_password

    token = await login(client, "admin@example.com")
    headers = auth_header(token)
    await _enable_module(client, headers)
    await _seed_lists()

    async with AsyncSessionLocal() as session:
        alice = User(
            email="alice3@example.com", name="Alice Three",
            password_hash=hash_password("testpasswort123"), role=UserRole.BOARD,
        )
        bob = User(
            email="bob3@example.com", name="Bob Three",
            password_hash=hash_password("testpasswort123"), role=UserRole.BOARD,
        )
        session.add_all([alice, bob])
        await session.commit()
        await session.refresh(alice)
        await session.refresh(bob)

    await web_login(client, "admin@example.com")

    create_response = await client.post(
        "/tasks/new",
        data={"title": "Water the new trees", "assigned_to_ids": [alice.id, bob.id]},
    )
    assert create_response.status_code in (302, 303)

    board_response = await client.get("/tasks/")
    assert alice.name in board_response.text
    assert bob.name in board_response.text
    # Each assignee is its own wrapping unit, so many names stay inside the card (#506).
    assert board_response.text.count('class="kanban-card-assignee"') == 2

    import re
    m = re.search(r'/tasks/([a-f0-9-]+)/edit', board_response.text)
    assert m, "no edit link found on board"
    task_id = m.group(1)

    edit_page = await client.get(f"/tasks/{task_id}/edit")
    assert edit_page.status_code == 200
    assert f'id="assignee-{alice.id}"' in edit_page.text
    assert f'id="assignee-{bob.id}"' in edit_page.text

    # Resync down to a single assignee on edit.
    edit_response = await client.post(
        f"/tasks/{task_id}/edit",
        data={"title": "Water the new trees", "due_date": "", "assigned_to_ids": [bob.id]},
    )
    assert edit_response.status_code in (302, 303)

    board_response2 = await client.get("/tasks/")
    assert alice.name not in board_response2.text
    assert bob.name in board_response2.text


async def test_module_disabled_returns_404(client, admin_user):
    token = await login(client, "admin@example.com")
    headers = auth_header(token)
    response = await client.put(
        "/api/v1/club-settings/modul_tasks", json={"value": "false"}, headers=headers,
    )
    assert response.status_code == 200, response.text

    await web_login(client, "admin@example.com")

    response = await client.get("/tasks/")
    assert response.status_code == 404

    api_response = await client.get("/api/v1/tasks", headers=headers)
    assert api_response.status_code == 404


# ---------------------------------------------------------------------------
# Export report -- Markdown activity export (app/task_report.py)
# ---------------------------------------------------------------------------

async def test_export_report_groups_changes_and_comments_by_card(client, admin_user):
    from datetime import datetime, timedelta, timezone
    from app.models import ChangeHistory, Task, TaskComment

    token = await login(client, "admin@example.com")
    headers = auth_header(token)
    await _enable_module(client, headers)
    lists = await _seed_lists()

    now = datetime.now(timezone.utc)
    old = now - timedelta(days=90)

    async with AsyncSessionLocal() as session:
        active = Task(
            title="Active Card", list_id=lists["In Progress"], position=0,
            created_at=old, updated_at=now,
        )
        untouched = Task(
            title="Old Untouched Card", list_id=lists["Done"], position=0,
            created_at=old, updated_at=old,
        )
        session.add_all([active, untouched])
        await session.flush()
        session.add(TaskComment(
            task_id=active.id, content="Discussed in the window\nSecond line kept", created_at=now,
        ))
        session.add(TaskComment(task_id=active.id, content="Too old to show", created_at=old))
        session.add(ChangeHistory(
            entity_type="Task", entity_id=active.id, field_name="list_id",
            old_value=lists["To Do"], new_value=lists["In Progress"], changed_at=now,
        ))
        session.add(ChangeHistory(
            entity_type="Task", entity_id=active.id, field_name="assignees",
            old_value=None, new_value="Anna Admin", changed_at=now,
        ))
        session.add(ChangeHistory(
            entity_type="Task", entity_id=active.id, field_name="title",
            old_value="Same  title", new_value="Same title", changed_at=now,
        ))
        session.add(ChangeHistory(
            entity_type="Task", entity_id=active.id, field_name="description",
            old_value="Long old text", new_value="Long new text", changed_at=now,
        ))
        await session.commit()

    await web_login(client, "admin@example.com")
    date_from = (now - timedelta(days=7)).date().isoformat()
    date_to = now.date().isoformat()
    response = await client.get("/tasks/export", params={"date_from": date_from, "date_to": date_to})

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/markdown")
    assert f'tasks_report_{date_from}_{date_to}.md' in response.headers["content-disposition"]

    activity = response.text
    card = activity.split("### Active Card", 1)[1]
    assert "**List:** To Do → In Progress" in card
    assert "**Assigned to:** — → Anna Admin" in card
    assert "Same title" not in card  # whitespace-only change is noise
    assert ": description edited" in card and "Long old text" not in card
    # Comments keep every line, so an AI can read the whole discussion.
    assert "  > Discussed in the window\n  > Second line kept" in card
    assert "Too old to show" not in card
    assert "Old Untouched Card" not in activity  # no full-board snapshot either


def test_export_default_period_is_the_previous_month():
    from datetime import date
    from app.task_report import previous_month

    assert previous_month(date(2026, 12, 5)) == (date(2026, 11, 1), date(2026, 11, 30))
    assert previous_month(date(2027, 1, 1)) == (date(2026, 12, 1), date(2026, 12, 31))
    assert previous_month(date(2028, 3, 31)) == (date(2028, 2, 1), date(2028, 2, 29))


async def test_monthly_report_reminder_clears_after_export(client, admin_user):
    from datetime import date
    from app.models import ClubSetting
    from app.task_report import LAST_EXPORT_KEY

    token = await login(client, "admin@example.com")
    await _enable_module(client, auth_header(token))
    await _seed_lists()
    async with AsyncSessionLocal() as session:
        # Exported last month: due again from the 1st of this month.
        session.add(ClubSetting(key=LAST_EXPORT_KEY, value="2000-01-31"))
        await session.commit()
    await web_login(client, "admin@example.com")
    reminder = "No activity report exported this month yet"

    board = await client.get("/tasks/")
    assert board.text.count(reminder) == 2  # nav entry + "Export report" button

    assert (await client.get("/tasks/export")).status_code == 200
    assert reminder not in (await client.get("/tasks/")).text
    async with AsyncSessionLocal() as session:
        stored = await session.scalar(select(ClubSetting.value).where(ClubSetting.key == LAST_EXPORT_KEY))
    assert stored == date.today().isoformat()


async def test_assignee_change_is_recorded_in_card_history(client, admin_user):
    from sqlalchemy import select
    from app.models import ChangeHistory

    token = await login(client, "admin@example.com")
    headers = auth_header(token)
    await _enable_module(client, headers)
    lists = await _seed_lists()
    admin = admin_user

    created = (await client.post(
        "/api/v1/tasks", json={"title": "Mow the lawn", "list_id": lists["To Do"]}, headers=headers,
    )).json()
    for _ in range(2):  # the second, identical update must not log again
        response = await client.put(
            f"/api/v1/tasks/{created['id']}", json={"assigned_to_ids": [admin.id]}, headers=headers,
        )
        assert response.status_code == 200

    async with AsyncSessionLocal() as session:
        rows = (await session.execute(
            select(ChangeHistory).where(ChangeHistory.entity_id == created["id"], ChangeHistory.field_name == "assignees")
        )).scalars().all()
    assert [(row.old_value, row.new_value) for row in rows] == [(None, admin.name)]


async def test_export_report_defaults_to_previous_month_without_params(client, admin_user):
    from datetime import date
    from app.task_report import previous_month

    token = await login(client, "admin@example.com")
    headers = auth_header(token)
    await _enable_module(client, headers)
    await _seed_lists()

    await web_login(client, "admin@example.com")
    response = await client.get("/tasks/export")

    assert response.status_code == 200
    expected_from, expected_to = previous_month(date.today())
    assert f'tasks_report_{expected_from}_{expected_to}.md' in response.headers["content-disposition"]


async def test_readonly_member_gets_403_on_export_report(client, admin_user):
    from app.models import User, UserRole
    from app.auth import hash_password

    token = await login(client, "admin@example.com")
    headers = auth_header(token)
    await _enable_module(client, headers)

    async with AsyncSessionLocal() as session:
        session.add(User(
            email="readonly3@example.com", name="Readonly Three",
            password_hash=hash_password("testpasswort123"), role=UserRole.READONLY,
        ))
        await session.commit()

    await web_login(client, "readonly3@example.com")
    response = await client.get("/tasks/export")
    assert response.status_code == 403


# ---------------------------------------------------------------------------
# Modal editing with a real URL, and per-card change history
# (issue #232 follow-ups -- see ADR 0084/0085)
# ---------------------------------------------------------------------------

async def test_edit_route_renders_board_with_modal_open(client, admin_user):
    token = await login(client, "admin@example.com")
    headers = auth_header(token)
    await _enable_module(client, headers)
    await _seed_lists()

    task = (await client.post("/api/v1/tasks", json={"title": "Fix the gate"}, headers=headers)).json()

    await web_login(client, "admin@example.com")
    response = await client.get(f"/tasks/{task['id']}/edit")
    assert response.status_code == 200
    # It's the board (kanban columns), not a standalone page, with the
    # modal rendered open on top of it -- both markers must be present.
    assert "kanban-scroll" in response.text
    assert 'id="taskModal"' in response.text
    assert 'data-auto-open="1"' in response.text
    assert f'action="/tasks/{task["id"]}/edit"' in response.text
    assert "Fix the gate" in response.text
    # Regression guard: the auto-open/close script must run after
    # bootstrap.bundle.min.js has loaded (base.html loads it near the end
    # of <body>, after {% block content %}) -- calling `bootstrap.Modal`
    # any earlier throws a ReferenceError and silently breaks both the
    # auto-open and the close-navigates-back handler. Not directly
    # testable without a browser, but this at least catches someone
    # removing the DOMContentLoaded wrapper again.
    assert "document.addEventListener('DOMContentLoaded'" in response.text
    assert response.text.index("document.addEventListener('DOMContentLoaded'") < response.text.index("new bootstrap.Modal(taskModalEl)")


async def test_plain_board_has_no_task_modal(client, admin_user):
    token = await login(client, "admin@example.com")
    headers = auth_header(token)
    await _enable_module(client, headers)
    await _seed_lists()

    await web_login(client, "admin@example.com")
    response = await client.get("/tasks/")
    assert response.status_code == 200
    assert 'id="taskModal"' not in response.text


async def test_new_route_renders_board_with_empty_modal(client, admin_user):
    token = await login(client, "admin@example.com")
    headers = auth_header(token)
    await _enable_module(client, headers)
    await _seed_lists()

    await web_login(client, "admin@example.com")
    response = await client.get("/tasks/new")
    assert response.status_code == 200
    assert 'id="taskModal"' in response.text
    assert 'action="/tasks/new"' in response.text


async def test_editing_task_fields_creates_history_and_shows_in_modal(client, admin_user):
    from app.models import ChangeHistory

    token = await login(client, "admin@example.com")
    headers = auth_header(token)
    await _enable_module(client, headers)
    await _seed_lists()

    task = (await client.post("/api/v1/tasks", json={"title": "Original title"}, headers=headers)).json()

    await web_login(client, "admin@example.com")
    edit_response = await client.post(
        f"/tasks/{task['id']}/edit",
        data={"title": "Updated title", "due_date": ""},
    )
    assert edit_response.status_code in (302, 303)

    async with AsyncSessionLocal() as session:
        result = await session.execute(
            select(ChangeHistory).where(
                ChangeHistory.entity_type == "Task", ChangeHistory.entity_id == task["id"],
            )
        )
        entries = {e.field_name: e for e in result.scalars().all()}
    assert "title" in entries
    assert entries["title"].old_value == "Original title"
    assert entries["title"].new_value == "Updated title"

    modal_response = await client.get(f"/tasks/{task['id']}/edit")
    assert "Original title" in modal_response.text
    assert "Updated title" in modal_response.text


async def test_moving_task_cross_list_creates_list_id_history_with_list_names(client, admin_user):
    from app.models import ChangeHistory

    token = await login(client, "admin@example.com")
    headers = auth_header(token)
    await _enable_module(client, headers)
    lists = await _seed_lists()

    task = (await client.post("/api/v1/tasks", json={"title": "Water the trees"}, headers=headers)).json()

    await web_login(client, "admin@example.com")
    move_response = await client.post(
        f"/tasks/{task['id']}/move", json={"list_id": lists["In Progress"], "position": 0},
    )
    assert move_response.status_code == 200

    async with AsyncSessionLocal() as session:
        result = await session.execute(
            select(ChangeHistory).where(
                ChangeHistory.entity_type == "Task", ChangeHistory.entity_id == task["id"],
                ChangeHistory.field_name == "list_id",
            )
        )
        entry = result.scalar_one()
    # The raw stored values are ids -- the row itself doesn't resolve names.
    assert entry.old_value == lists["To Do"]
    assert entry.new_value == lists["In Progress"]

    # The modal resolves those ids to names for display.
    modal_response = await client.get(f"/tasks/{task['id']}/edit")
    assert modal_response.status_code == 200
    assert '<td class="text-muted">To Do</td>' in modal_response.text
    assert '<td class="fw-semibold">In Progress</td>' in modal_response.text


async def test_same_list_reorder_does_not_create_history(client, admin_user):
    from app.models import ChangeHistory

    token = await login(client, "admin@example.com")
    headers = auth_header(token)
    await _enable_module(client, headers)
    lists = await _seed_lists()

    a = (await client.post("/api/v1/tasks", json={"title": "A"}, headers=headers)).json()
    (await client.post("/api/v1/tasks", json={"title": "B"}, headers=headers)).json()

    await web_login(client, "admin@example.com")
    move_response = await client.post(
        f"/tasks/{a['id']}/move", json={"list_id": lists["To Do"], "position": 1},
    )
    assert move_response.status_code == 200

    async with AsyncSessionLocal() as session:
        result = await session.execute(
            select(ChangeHistory).where(
                ChangeHistory.entity_type == "Task", ChangeHistory.entity_id == a["id"],
            )
        )
        assert result.scalars().all() == []


async def test_api_update_and_move_create_history_rows(client, admin_user):
    from app.models import ChangeHistory

    token = await login(client, "admin@example.com")
    headers = auth_header(token)
    await _enable_module(client, headers)
    lists = await _seed_lists()

    task = (await client.post("/api/v1/tasks", json={"title": "Original"}, headers=headers)).json()

    update_response = await client.put(
        f"/api/v1/tasks/{task['id']}", json={"title": "Renamed via API"}, headers=headers,
    )
    assert update_response.status_code == 200

    move_response = await client.post(
        f"/api/v1/tasks/{task['id']}/move",
        json={"list_id": lists["Done"], "position": 0}, headers=headers,
    )
    assert move_response.status_code == 200

    async with AsyncSessionLocal() as session:
        result = await session.execute(
            select(ChangeHistory).where(
                ChangeHistory.entity_type == "Task", ChangeHistory.entity_id == task["id"],
            )
        )
        entries = {e.field_name: e for e in result.scalars().all()}
    assert entries["title"].old_value == "Original"
    assert entries["title"].new_value == "Renamed via API"
    assert entries["list_id"].new_value == lists["Done"]


# ---------------------------------------------------------------------------
# List (column) management -- issue #100
# ---------------------------------------------------------------------------

async def test_create_list_appends_at_end(client, admin_user):
    token = await login(client, "admin@example.com")
    headers = auth_header(token)
    await _enable_module(client, headers)
    await _seed_lists()

    created = (await client.post("/api/v1/tasks/lists", json={"name": "Blocked"}, headers=headers)).json()
    assert created["name"] == "Blocked"
    assert created["position"] == 3

    all_lists = (await client.get("/api/v1/tasks/lists", headers=headers)).json()
    assert [l["name"] for l in sorted(all_lists, key=lambda l: l["position"])] == \
        ["To Do", "In Progress", "Done", "Blocked"]


async def test_rename_list(client, admin_user):
    token = await login(client, "admin@example.com")
    headers = auth_header(token)
    await _enable_module(client, headers)
    lists = await _seed_lists()

    renamed = (await client.put(
        f"/api/v1/tasks/lists/{lists['To Do']}", json={"name": "Backlog"}, headers=headers,
    )).json()
    assert renamed["name"] == "Backlog"


async def test_reorder_lists(client, admin_user):
    token = await login(client, "admin@example.com")
    headers = auth_header(token)
    await _enable_module(client, headers)
    lists = await _seed_lists()

    await client.post(
        f"/api/v1/tasks/lists/{lists['Done']}/move", json={"position": 0}, headers=headers,
    )

    all_lists = (await client.get("/api/v1/tasks/lists", headers=headers)).json()
    ordered_names = [l["name"] for l in sorted(all_lists, key=lambda l: l["position"])]
    assert ordered_names == ["Done", "To Do", "In Progress"]


async def test_delete_empty_list(client, admin_user):
    token = await login(client, "admin@example.com")
    headers = auth_header(token)
    await _enable_module(client, headers)
    lists = await _seed_lists()

    response = await client.delete(
        f"/api/v1/tasks/lists/{lists['Done']}", headers=headers,
    )
    assert response.status_code == 204

    all_lists = (await client.get("/api/v1/tasks/lists", headers=headers)).json()
    assert sorted(l["name"] for l in all_lists) == ["In Progress", "To Do"]


async def test_delete_list_with_cards_reassigns_them(client, admin_user):
    token = await login(client, "admin@example.com")
    headers = auth_header(token)
    await _enable_module(client, headers)
    lists = await _seed_lists()

    existing = (await client.post(
        "/api/v1/tasks", json={"title": "Already in progress", "list_id": lists["In Progress"]}, headers=headers,
    )).json()
    a = (await client.post(
        "/api/v1/tasks", json={"title": "A", "list_id": lists["To Do"]}, headers=headers,
    )).json()
    b = (await client.post(
        "/api/v1/tasks", json={"title": "B", "list_id": lists["To Do"]}, headers=headers,
    )).json()

    response = await client.delete(
        f"/api/v1/tasks/lists/{lists['To Do']}",
        params={"move_to_list_id": lists["In Progress"]}, headers=headers,
    )
    assert response.status_code == 204

    remaining = (await client.get(
        "/api/v1/tasks", params={"list_id": lists["In Progress"]}, headers=headers,
    )).json()
    ordered = sorted(remaining, key=lambda t: t["position"])
    assert [t["id"] for t in ordered] == [existing["id"], a["id"], b["id"]]
    assert [t["position"] for t in ordered] == [0, 1, 2]
    assert all(t["list_id"] == lists["In Progress"] for t in ordered)


async def test_delete_only_remaining_list_is_rejected(client, admin_user):
    token = await login(client, "admin@example.com")
    headers = auth_header(token)
    await _enable_module(client, headers)

    only_list = (await client.post("/api/v1/tasks/lists", json={"name": "Solo"}, headers=headers)).json()

    response = await client.delete(f"/api/v1/tasks/lists/{only_list['id']}", headers=headers)
    assert response.status_code == 400


async def test_delete_nonempty_list_without_target_is_rejected(client, admin_user):
    token = await login(client, "admin@example.com")
    headers = auth_header(token)
    await _enable_module(client, headers)
    lists = await _seed_lists()

    await client.post("/api/v1/tasks", json={"title": "A", "list_id": lists["To Do"]}, headers=headers)

    response = await client.delete(f"/api/v1/tasks/lists/{lists['To Do']}", headers=headers)
    assert response.status_code == 400


async def test_readonly_member_cannot_manage_lists_via_api(client, admin_user):
    from app.models import User, UserRole
    from app.auth import hash_password

    token = await login(client, "admin@example.com")
    headers = auth_header(token)
    await _enable_module(client, headers)
    await _seed_lists()

    async with AsyncSessionLocal() as session:
        session.add(User(
            email="readonly3@example.com", name="Readonly Three",
            password_hash=hash_password("testpasswort123"), role=UserRole.READONLY,
        ))
        await session.commit()

    readonly_token = await login(client, "readonly3@example.com")
    response = await client.get("/api/v1/tasks/lists", headers=auth_header(readonly_token))
    assert response.status_code == 403


async def test_web_add_rename_delete_list_flow(client, admin_user):
    token = await login(client, "admin@example.com")
    headers = auth_header(token)
    await _enable_module(client, headers)
    lists = await _seed_lists()

    await web_login(client, "admin@example.com")

    add_response = await client.post("/tasks/lists/new", data={"name": "Blocked"})
    assert add_response.status_code in (302, 303)

    board_response = await client.get("/tasks/")
    assert "Blocked" in board_response.text
    # The rename/delete URLs are assembled by JS from data-list-id on the
    # dropdown items (one shared modal per action), not rendered as a
    # literal href/action per list -- see app/templates/tasks/board.html.
    assert f'data-list-id="{lists["Done"]}"' in board_response.text

    rename_response = await client.post(
        f"/tasks/lists/{lists['Done']}/edit", data={"name": "Finished"},
    )
    assert rename_response.status_code in (302, 303)

    board_response2 = await client.get("/tasks/")
    assert "Finished" in board_response2.text
    assert ">Done<" not in board_response2.text

    delete_response = await client.post(f"/tasks/lists/{lists['In Progress']}/delete")
    assert delete_response.status_code in (302, 303)

    board_response3 = await client.get("/tasks/")
    assert "In Progress" not in board_response3.text


async def test_add_and_list_comment(client, admin_user):
    token = await login(client, "admin@example.com")
    headers = auth_header(token)
    await _enable_module(client, headers)
    await _seed_lists()

    task = (await client.post("/api/v1/tasks", json={"title": "Task"}, headers=headers)).json()

    created = await client.post(
        f"/api/v1/tasks/{task['id']}/comments", json={"content": "Looking into it"}, headers=headers,
    )
    assert created.status_code == 201
    comment = created.json()
    assert comment["content"] == "Looking into it"
    assert comment["task_id"] == task["id"]

    listed = await client.get(f"/api/v1/tasks/{task['id']}/comments", headers=headers)
    assert listed.status_code == 200
    assert [c["id"] for c in listed.json()] == [comment["id"]]


async def test_delete_comment(client, admin_user):
    token = await login(client, "admin@example.com")
    headers = auth_header(token)
    await _enable_module(client, headers)
    await _seed_lists()

    task = (await client.post("/api/v1/tasks", json={"title": "Task"}, headers=headers)).json()
    comment = (await client.post(
        f"/api/v1/tasks/{task['id']}/comments", json={"content": "Temporary"}, headers=headers,
    )).json()

    delete_response = await client.delete(
        f"/api/v1/tasks/{task['id']}/comments/{comment['id']}", headers=headers,
    )
    assert delete_response.status_code == 204

    listed = await client.get(f"/api/v1/tasks/{task['id']}/comments", headers=headers)
    assert listed.json() == []


async def test_comment_on_nonexistent_task_is_404(client, admin_user):
    token = await login(client, "admin@example.com")
    headers = auth_header(token)
    await _enable_module(client, headers)

    response = await client.post(
        "/api/v1/tasks/does-not-exist/comments", json={"content": "Hi"}, headers=headers,
    )
    assert response.status_code == 404


async def test_delete_nonexistent_comment_is_404(client, admin_user):
    token = await login(client, "admin@example.com")
    headers = auth_header(token)
    await _enable_module(client, headers)
    await _seed_lists()

    task = (await client.post("/api/v1/tasks", json={"title": "Task"}, headers=headers)).json()

    response = await client.delete(
        f"/api/v1/tasks/{task['id']}/comments/does-not-exist", headers=headers,
    )
    assert response.status_code == 404


async def test_readonly_member_cannot_manage_comments_via_api(client, admin_user):
    from app.models import User, UserRole
    from app.auth import hash_password

    token = await login(client, "admin@example.com")
    headers = auth_header(token)
    await _enable_module(client, headers)
    await _seed_lists()

    task = (await client.post("/api/v1/tasks", json={"title": "Task"}, headers=headers)).json()

    async with AsyncSessionLocal() as session:
        session.add(User(
            email="readonly4@example.com", name="Readonly Four",
            password_hash=hash_password("testpasswort123"), role=UserRole.READONLY,
        ))
        await session.commit()

    readonly_token = await login(client, "readonly4@example.com")
    readonly_headers = auth_header(readonly_token)

    response = await client.post(
        f"/api/v1/tasks/{task['id']}/comments", json={"content": "Hi"}, headers=readonly_headers,
    )
    assert response.status_code == 403


async def test_web_add_and_delete_comment_flow(client, admin_user):
    token = await login(client, "admin@example.com")
    headers = auth_header(token)
    await _enable_module(client, headers)
    await _seed_lists()

    task = (await client.post("/api/v1/tasks", json={"title": "Task"}, headers=headers)).json()

    await web_login(client, "admin@example.com")

    add_response = await client.post(
        f"/tasks/{task['id']}/comments", data={"content": "Please review"},
    )
    assert add_response.status_code in (302, 303)

    edit_page = await client.get(f"/tasks/{task['id']}/edit")
    assert "Please review" in edit_page.text

    listed = await client.get(f"/api/v1/tasks/{task['id']}/comments", headers=headers)
    comment_id = listed.json()[0]["id"]

    delete_response = await client.post(f"/tasks/{task['id']}/comments/{comment_id}/delete")
    assert delete_response.status_code in (302, 303)

    edit_page2 = await client.get(f"/tasks/{task['id']}/edit")
    assert "Please review" not in edit_page2.text


async def test_board_renders_search_filter_data_attributes(client, admin_user):
    """Issue #119: the board's search/filter is client-side JS over
    data-* attributes on each card, so this only has to verify those
    attributes are actually rendered correctly -- title, description,
    tags, and comment content folded into data-search-text (lowercased),
    plus data-priority/data-tags/data-assignee-ids/data-due-month, and
    that the tag/assignee/due-month filter dropdowns are populated from
    what's actually on the board (the due-month one as a localized
    "Month YYYY" label, not a raw value). Also exercises the board query's
    selectinload(Task.comments) -- a missing eager-load here would trip
    an unawaited-lazy-load error under asyncpg (see CLAUDE.md's
    identity-map sharp edge), not just render an empty attribute."""
    from app.models import User, UserRole
    from app.auth import hash_password

    token = await login(client, "admin@example.com")
    headers = auth_header(token)
    await _enable_module(client, headers)
    await _seed_lists()

    async with AsyncSessionLocal() as session:
        alice = User(
            email="alice-filter@example.com", name="Alice Filterby",
            password_hash=hash_password("testpasswort123"), role=UserRole.BOARD,
        )
        session.add(alice)
        await session.commit()
        await session.refresh(alice)

    tags = await _seed_tags("urgent", "admin")
    await web_login(client, "admin@example.com")

    create_response = await client.post(
        "/tasks/new",
        data={
            "title": "Renew the insurance policy",
            "description": "Talk to the broker about the annual renewal",
            "due_date": "2026-11-15",
            "priority": "HIGH",
            "tag_ids": [tags["urgent"], tags["admin"]],
            "assigned_to_ids": [alice.id],
        },
    )
    assert create_response.status_code in (302, 303)

    await client.post(
        "/tasks/new", data={"title": "Untagged task with no extras"},
    )

    board_response = await client.get("/tasks/")
    assert board_response.status_code == 200
    html = board_response.text

    assert 'data-search-text="renew the insurance policy talk to the broker' in html
    assert 'data-priority="high"' in html
    # Tag ids, not names -- a predefined name may contain a comma
    # (issue #259); sorted by tag name, so "admin" first.
    assert f'data-tags="{tags["admin"]},{tags["urgent"]}"' in html
    assert "talk to the broker about the annual renewal admin urgent" in html
    assert f'data-assignee-ids="{alice.id}"' in html
    assert 'data-due-month="2026-11"' in html

    # Filter dropdowns must be populated from what's actually on the
    # board (the tag/assignee added above), not every tag/user ever
    # created. The due-month dropdown shows a human-readable "Month
    # YYYY" label (localized -- English here), not a raw YYYY-MM value.
    assert f'<option value="{tags["urgent"]}">urgent</option>' in html
    assert f'<option value="{tags["admin"]}">admin</option>' in html
    assert f'<option value="{alice.id}">{alice.name}</option>' in html
    assert '<option value="2026-11">November 2026</option>' in html


async def test_board_search_text_includes_comment_content(client, admin_user):
    token = await login(client, "admin@example.com")
    headers = auth_header(token)
    await _enable_module(client, headers)
    await _seed_lists()
    await web_login(client, "admin@example.com")

    create_response = await client.post("/tasks/new", data={"title": "Fix the fence"})
    assert create_response.status_code in (302, 303)

    board_response = await client.get("/tasks/")
    import re
    m = re.search(r'data-task-id="([a-f0-9-]+)"', board_response.text)
    task_id = m.group(1)

    await client.post(f"/tasks/{task_id}/comments", data={"content": "Ask the neighbor about the broken post"})

    board_response2 = await client.get("/tasks/")
    assert board_response2.status_code == 200
    assert "ask the neighbor about the broken post" in board_response2.text.lower()


async def test_board_page_contains_every_card_of_a_long_list(client, admin_user):
    """Issue #517: infinite scroll only hides cards. Search, filters, sort
    and drag positions run in the browser, so all cards must be sent."""
    token = await login(client, "admin@example.com")
    headers = auth_header(token)
    await _enable_module(client, headers)
    await _seed_lists()
    await web_login(client, "admin@example.com")
    for i in range(25):
        await client.post("/tasks/new", data={"title": f"Card {i}"})

    html = (await client.get("/tasks/")).text
    assert html.count("data-task-id=") == 25


async def test_cards_can_be_dragged_while_filtered(client, admin_user):
    """Issue #554: a search or filter used to switch dragging off. The drag
    itself is browser code, so this only guards the one condition that may
    block it: a non-manual sort."""
    token = await login(client, "admin@example.com")
    await _enable_module(client, auth_header(token))
    await _seed_lists()
    await web_login(client, "admin@example.com")

    html = (await client.get("/tasks/")).text
    guard = html.split("addEventListener('dragstart', (event) => {")[1].split("preventDefault")[0]
    assert "sortActive" in guard and "filter" not in guard.lower()


async def test_board_renders_sort_dropdown(client, admin_user):
    """Issue #120: sort by due date / priority is purely client-side JS
    reordering the same data-priority/data-due-month attributes the
    search/filter feature (issue #119) already renders -- nothing new
    to eager-load or compute server-side, so this just guards that the
    <select id="task-sort"> and its three options are actually present
    on the page (a template typo here would otherwise only surface as
    a silent missing control, not an error)."""
    token = await login(client, "admin@example.com")
    headers = auth_header(token)
    await _enable_module(client, headers)
    await _seed_lists()
    await web_login(client, "admin@example.com")

    board_response = await client.get("/tasks/")
    assert board_response.status_code == 200
    html = board_response.text

    assert 'id="task-sort"' in html
    assert '<option value="due_date">' in html
    assert '<option value="priority">' in html


async def test_dashboard_overdue_tasks_card_and_board_prefilter(client, admin_user):
    """Issue #127: dashboard gets an "Overdue Tasks" card counting tasks
    whose due_date is in the past (across every list; done tasks are
    excluded since issue #257, see the tests below), linking to
    /tasks/?overdue=1. The board pre-checks its own "Overdue only"
    filter checkbox from that query param (ADR 0019: the stat and the
    view it links to must use the exact same definition of the count)."""
    from datetime import date, timedelta

    token = await login(client, "admin@example.com")
    headers = auth_header(token)
    await _enable_module(client, headers)
    await _seed_lists()
    await web_login(client, "admin@example.com")

    past = (date.today() - timedelta(days=5)).isoformat()
    future = (date.today() + timedelta(days=5)).isoformat()

    await client.post("/tasks/new", data={"title": "Overdue task", "due_date": past})
    await client.post("/tasks/new", data={"title": "Future task", "due_date": future})
    await client.post("/tasks/new", data={"title": "Undated task"})

    dashboard_response = await client.get("/")
    assert dashboard_response.status_code == 200
    assert 'href="/tasks/?overdue=1"' in dashboard_response.text

    import re
    m = re.search(r'Overdue Tasks.*?font-weight: 700; color: #b91c1c;">(\d+)<', dashboard_response.text, re.S)
    assert m, "expected an Overdue Tasks stat block on the dashboard"
    assert m.group(1) == "1"

    board_response = await client.get("/tasks/")
    assert board_response.status_code == 200
    assert board_response.text.count('data-overdue="1"') == 1

    prefiltered_response = await client.get("/tasks/?overdue=1")
    assert prefiltered_response.status_code == 200
    assert 'id="task-filter-overdue" checked' in prefiltered_response.text


# ---------------------------------------------------------------------------
# Done lists and completed_at (issue #257)
# ---------------------------------------------------------------------------

async def _seed_lists_with_done_list():
    lists = await _seed_lists()
    async with AsyncSessionLocal() as session:
        done = await session.get(TaskList, lists["Done"])
        done.is_done_list = True
        await session.commit()
    return lists


async def test_moving_into_done_list_marks_done_and_out_unmarks(client, admin_user):
    token = await login(client, "admin@example.com")
    headers = auth_header(token)
    await _enable_module(client, headers)
    lists = await _seed_lists_with_done_list()

    task = (await client.post("/api/v1/tasks", json={"title": "Call the roofer"}, headers=headers)).json()
    assert task["completed_at"] is None

    moved = (await client.post(
        f"/api/v1/tasks/{task['id']}/move", json={"list_id": lists["Done"], "position": 0}, headers=headers,
    )).json()
    assert moved["completed_at"] is not None

    back = (await client.post(
        f"/api/v1/tasks/{task['id']}/move", json={"list_id": lists["In Progress"], "position": 0}, headers=headers,
    )).json()
    assert back["completed_at"] is None


async def test_manual_done_survives_move_between_normal_lists(client, admin_user):
    token = await login(client, "admin@example.com")
    headers = auth_header(token)
    await _enable_module(client, headers)
    lists = await _seed_lists_with_done_list()

    task = (await client.post("/api/v1/tasks", json={"title": "Order seeds"}, headers=headers)).json()
    updated = (await client.put(f"/api/v1/tasks/{task['id']}", json={"completed": True}, headers=headers)).json()
    assert updated["completed_at"] is not None

    moved = (await client.post(
        f"/api/v1/tasks/{task['id']}/move", json={"list_id": lists["In Progress"], "position": 0}, headers=headers,
    )).json()
    assert moved["completed_at"] == updated["completed_at"]

    undone = (await client.put(f"/api/v1/tasks/{task['id']}", json={"completed": False}, headers=headers)).json()
    assert undone["completed_at"] is None


async def test_task_created_in_done_list_is_done(client, admin_user):
    token = await login(client, "admin@example.com")
    headers = auth_header(token)
    await _enable_module(client, headers)
    lists = await _seed_lists_with_done_list()

    task = (await client.post(
        "/api/v1/tasks", json={"title": "Already done", "list_id": lists["Done"]}, headers=headers,
    )).json()
    assert task["completed_at"] is not None


async def test_flagging_done_list_marks_existing_cards_done(client, admin_user):
    token = await login(client, "admin@example.com")
    headers = auth_header(token)
    await _enable_module(client, headers)
    lists = await _seed_lists()

    task = (await client.post(
        "/api/v1/tasks", json={"title": "Old card", "list_id": lists["Done"]}, headers=headers,
    )).json()
    assert task["completed_at"] is None

    updated_list = (await client.put(
        f"/api/v1/tasks/lists/{lists['Done']}", json={"is_done_list": True}, headers=headers,
    )).json()
    assert updated_list["is_done_list"] is True
    assert updated_list["name"] == "Done"

    fetched = (await client.get(f"/api/v1/tasks/{task['id']}", headers=headers)).json()
    assert fetched["completed_at"] is not None


async def test_done_task_is_not_overdue(client, admin_user):
    from datetime import date, timedelta
    import re

    token = await login(client, "admin@example.com")
    headers = auth_header(token)
    await _enable_module(client, headers)
    lists = await _seed_lists_with_done_list()
    await web_login(client, "admin@example.com")

    past = (date.today() - timedelta(days=5)).isoformat()
    await client.post("/tasks/new", data={"title": "Overdue task", "due_date": past})
    await client.post("/tasks/new", data={"title": "Finished late", "due_date": past, "list_id": lists["Done"]})
    await client.post("/tasks/new", data={"title": "Ticked by hand", "due_date": past, "completed": "1"})

    board = await client.get("/tasks/")
    assert board.text.count('data-overdue="1"') == 1
    assert board.text.count("kanban-card-done") >= 2

    dashboard = await client.get("/")
    m = re.search(r'Overdue Tasks.*?font-weight: 700; color: #b91c1c;">(\d+)<', dashboard.text, re.S)
    assert m and m.group(1) == "1"


async def test_web_done_checkbox_and_done_list_toggle(client, admin_user):
    from app.models import Task

    token = await login(client, "admin@example.com")
    headers = auth_header(token)
    await _enable_module(client, headers)
    lists = await _seed_lists()
    await web_login(client, "admin@example.com")

    await client.post("/tasks/new", data={"title": "Fix the gate"})
    async with AsyncSessionLocal() as session:
        task = (await session.execute(select(Task))).scalar_one()
    task_id = task.id

    edit_page = await client.get(f"/tasks/{task_id}/edit")
    assert 'name="completed"' in edit_page.text

    response = await client.post(
        f"/tasks/{task_id}/edit", data={"title": "Fix the gate", "list_id": lists["To Do"], "completed": "1"},
    )
    assert response.status_code == 302
    async with AsyncSessionLocal() as session:
        assert (await session.get(Task, task_id)).completed_at is not None

    response = await client.post(f"/tasks/{task_id}/edit", data={"title": "Fix the gate", "list_id": lists["To Do"]})
    async with AsyncSessionLocal() as session:
        assert (await session.get(Task, task_id)).completed_at is None

    response = await client.post(f"/tasks/lists/{lists['Done']}/done", data={"is_done_list": "1"})
    assert response.status_code == 302
    async with AsyncSessionLocal() as session:
        assert (await session.get(TaskList, lists["Done"])).is_done_list is True
    board = await client.get("/tasks/")
    assert "Unmark as done list" in board.text

    await client.post(f"/tasks/lists/{lists['Done']}/done", data={})
    async with AsyncSessionLocal() as session:
        assert (await session.get(TaskList, lists["Done"])).is_done_list is False


async def test_board_hints_at_missing_done_list(client, admin_user):
    """Issue #257: "only done is done" -- the board says so while no list
    is flagged as a done list, and the hint goes away once one is."""
    token = await login(client, "admin@example.com")
    headers = auth_header(token)
    await _enable_module(client, headers)
    lists = await _seed_lists()
    await web_login(client, "admin@example.com")

    assert 'id="no-done-list-hint"' in (await client.get("/tasks/")).text

    await client.post(f"/tasks/lists/{lists['Done']}/done", data={"is_done_list": "1"})
    assert 'id="no-done-list-hint"' not in (await client.get("/tasks/")).text


# ---------------------------------------------------------------------------
# Predefined, coloured tags (issue #259)
# ---------------------------------------------------------------------------

async def test_unknown_tags_are_rejected(client, admin_user):
    """Predefined tags only -- via the API (a 400 naming the unknown
    tags, never auto-created) and via the web form."""
    from app.models import Task

    token = await login(client, "admin@example.com")
    headers = auth_header(token)
    await _enable_module(client, headers)
    await _seed_lists()
    await _seed_tags("urgent")

    response = await client.post(
        "/api/v1/tasks", json={"title": "Roof", "tags": ["urgent", "made-up"]}, headers=headers,
    )
    assert response.status_code == 400
    assert "made-up" in response.json()["detail"]
    assert (await client.get("/api/v1/tasks/tags", headers=headers)).json()[0]["name"] == "urgent"
    assert len((await client.get("/api/v1/tasks/tags", headers=headers)).json()) == 1

    task = (await client.post("/api/v1/tasks", json={"title": "Roof"}, headers=headers)).json()
    response = await client.put(f"/api/v1/tasks/{task['id']}", json={"tags": ["nope"]}, headers=headers)
    assert response.status_code == 400

    await web_login(client, "admin@example.com")
    response = await client.post("/tasks/new", data={"title": "Fence", "tag_ids": ["not-a-tag-id"]})
    assert response.status_code == 400
    async with AsyncSessionLocal() as session:
        titles = (await session.execute(select(Task.title))).scalars().all()
    assert "Fence" not in titles


async def test_tag_crud_via_api(client, admin_user):
    token = await login(client, "admin@example.com")
    headers = auth_header(token)
    await _enable_module(client, headers)
    await _seed_lists()

    created = await client.post("/api/v1/tasks/tags", json={"name": "Garden", "color": "green"}, headers=headers)
    assert created.status_code == 201
    tag = created.json()
    assert tag["color"] == "green"

    duplicate = await client.post("/api/v1/tasks/tags", json={"name": " garden "}, headers=headers)
    assert duplicate.status_code == 400
    bad_color = await client.post("/api/v1/tasks/tags", json={"name": "Other", "color": "pink"}, headers=headers)
    assert bad_color.status_code == 422

    task = (await client.post("/api/v1/tasks", json={"title": "Weed", "tags": ["garden"]}, headers=headers)).json()
    assert task["tags"] == ["Garden"]

    renamed = (await client.put(
        f"/api/v1/tasks/tags/{tag['id']}", json={"name": "Gardening", "color": "teal"}, headers=headers,
    )).json()
    assert renamed == {"id": tag["id"], "name": "Gardening", "color": "teal"}
    assert (await client.get(f"/api/v1/tasks/{task['id']}", headers=headers)).json()["tags"] == ["Gardening"]

    assert (await client.delete(f"/api/v1/tasks/tags/{tag['id']}", headers=headers)).status_code == 204
    assert (await client.get(f"/api/v1/tasks/{task['id']}", headers=headers)).json()["tags"] == []
    assert (await client.get("/api/v1/tasks/tags", headers=headers)).json() == []


async def test_web_tag_management_and_colours_on_board(client, admin_user):
    token = await login(client, "admin@example.com")
    headers = auth_header(token)
    await _enable_module(client, headers)
    await _seed_lists()
    await web_login(client, "admin@example.com")

    page = await client.get("/tasks/tags")
    assert page.status_code == 200
    assert 'action="/tasks/tags/new"' in page.text

    response = await client.post("/tasks/tags/new", data={"name": "Water", "color": "blue"})
    assert response.status_code == 303
    response = await client.post("/tasks/tags/new", data={"name": "WATER", "color": "red"})
    assert "error=" in response.headers["location"]

    tags = (await client.get("/api/v1/tasks/tags", headers=headers)).json()
    assert [(t["name"], t["color"]) for t in tags] == [("Water", "blue")]
    tag_id = tags[0]["id"]

    await client.post("/tasks/new", data={"title": "Read the meters", "tag_ids": [tag_id]})
    board = await client.get("/tasks/")
    assert '<span class="task-tag task-tag-blue">Water</span>' in board.text
    assert 'href="/tasks/tags"' in board.text

    await client.post(f"/tasks/tags/{tag_id}/edit", data={"name": "Water supply", "color": "purple"})
    board = await client.get("/tasks/")
    assert '<span class="task-tag task-tag-purple">Water supply</span>' in board.text
    assert "1 task(s)" in (await client.get("/tasks/tags")).text

    await client.post(f"/tasks/tags/{tag_id}/delete")
    board = await client.get("/tasks/")
    assert "Water supply" not in board.text
    assert "Read the meters" in board.text


async def test_tag_changes_are_recorded_in_history(client, admin_user):
    from app.models import ChangeHistory

    token = await login(client, "admin@example.com")
    headers = auth_header(token)
    await _enable_module(client, headers)
    await _seed_lists()
    await _seed_tags("b-tag", "a-tag")

    task = (await client.post("/api/v1/tasks", json={"title": "History"}, headers=headers)).json()
    await client.put(f"/api/v1/tasks/{task['id']}", json={"tags": ["b-tag", "a-tag"]}, headers=headers)
    await client.put(f"/api/v1/tasks/{task['id']}", json={"tags": ["b-tag", "a-tag"]}, headers=headers)

    async with AsyncSessionLocal() as session:
        rows = (await session.execute(
            select(ChangeHistory).where(ChangeHistory.entity_id == task["id"], ChangeHistory.field_name == "tags")
        )).scalars().all()
    assert [(r.old_value, r.new_value) for r in rows] == [(None, "a-tag, b-tag")]


async def test_readonly_member_cannot_manage_tags(client, admin_user):
    from app.models import User, UserRole
    from app.auth import hash_password

    token = await login(client, "admin@example.com")
    headers = auth_header(token)
    await _enable_module(client, headers)
    tag_id = (await _seed_tags("secret"))["secret"]

    async with AsyncSessionLocal() as session:
        session.add(User(
            email="readonly-tags@example.com", name="Read Only",
            password_hash=hash_password("testpasswort123"), role=UserRole.READONLY,
        ))
        await session.commit()

    member_headers = auth_header(await login(client, "readonly-tags@example.com"))
    assert (await client.get("/api/v1/tasks/tags", headers=member_headers)).status_code == 403
    assert (await client.post("/api/v1/tasks/tags", json={"name": "x"}, headers=member_headers)).status_code == 403
    assert (await client.delete(f"/api/v1/tasks/tags/{tag_id}", headers=member_headers)).status_code == 403

    await web_login(client, "readonly-tags@example.com")
    assert (await client.get("/tasks/tags")).status_code == 403
    assert (await client.post(f"/tasks/tags/{tag_id}/delete")).status_code == 403
    assert (await client.get("/api/v1/tasks/tags", headers=headers)).json()[0]["name"] == "secret"


# --- "/" links (issue #455) -------------------------------------------------

def test_task_links_only_render_safe_same_site_paths():
    from app.task_links import linkify, extract_links

    text = "See [Mower <b>](/inventory/abc) and [x](//evil.example) [y](/\\evil) [z](javascript:alert(1)) <i>"
    html = str(linkify(text))
    assert '<a href="/inventory/abc">Mower &lt;b&gt;</a>' in html
    assert "evil" in html and 'href="//' not in html and 'href="/\\' not in html
    assert 'href="javascript' not in html
    assert "&lt;i&gt;" in html
    assert extract_links(text) == [("Mower <b>", "/inventory/abc")]


async def test_link_search_finds_inventory_and_respects_module_flags(client, admin_user):
    from app.models import InventoryItem

    token = await login(client, "admin@example.com")
    headers = auth_header(token)
    await _enable_module(client, headers)
    async with AsyncSessionLocal() as session:
        item = InventoryItem(name="Lawnmower [big]")
        session.add(item)
        await session.commit()
        item_id = item.id

    await web_login(client, "admin@example.com")
    response = await client.get("/tasks/link-search", params={"kind": "inventory", "q": "mower"})
    assert response.status_code == 200
    assert response.json() == [{"label": "Lawnmower (big)", "url": f"/inventory/{item_id}"}]

    # cloud_storage is off by default: browsing and downloading are 404.
    assert (await client.get("/tasks/cloud-browse")).status_code == 404
    assert (await client.get("/tasks/cloud-file", params={"name": "a.pdf"})).status_code == 404
    assert (await client.get("/tasks/link-search", params={"kind": "nope"})).status_code == 404


# --- Group access: own and assigned cards only (issue #456) ------------------

async def test_group_member_sees_and_works_on_own_and_assigned_cards_only(client, admin_user):
    from app.auth import hash_password
    from app.models import Group, GroupMembership, GroupModulePermission, Task, TaskAssignee, User, UserRole

    token = await login(client, "admin@example.com")
    await _enable_module(client, auth_header(token))
    lists = await _seed_lists()
    async with AsyncSessionLocal() as db:
        worker = User(email="water@example.com", name="Water Team", role=UserRole.READONLY,
                      password_hash=hash_password("testpasswort123"))
        group = Group(name="Water")
        db.add_all([worker, group])
        await db.flush()
        db.add(GroupMembership(user_id=worker.id, group_id=group.id))
        db.add(GroupModulePermission(group_id=group.id, module="tasks", can_read=True, can_write=True, can_delete=True))
        todo = lists["To Do"]
        foreign = Task(title="Board secret", list_id=todo, position=0)
        assigned = Task(title="Fix the pump", list_id=todo, position=1)
        foreign2 = Task(title="Board other", list_id=todo, position=2)
        db.add_all([foreign, assigned, foreign2])
        await db.flush()
        db.add(TaskAssignee(task_id=assigned.id, user_id=worker.id))
        await db.commit()
        foreign_id, assigned_id, worker_id = foreign.id, assigned.id, worker.id

    await web_login(client, "water@example.com")
    board = (await client.get("/tasks/")).text
    assert "Fix the pump" in board and "Board secret" not in board
    assert "/tasks/export" not in board and "/tasks/lists/new" not in board and "/done\"" not in board
    assert (await client.get(f"/tasks/{foreign_id}/edit")).status_code == 404
    assert (await client.post(f"/tasks/{foreign_id}/comments", data={"content": "x"})).status_code == 404
    assert (await client.post("/tasks/lists/new", data={"name": "Mine"})).status_code == 403
    # Assigned but not created by them: no delete.
    assert (await client.post(f"/tasks/{assigned_id}/delete")).status_code == 403

    # Their own new card: visible, deletable.
    response = await client.post("/tasks/new", data={"title": "Read the meters", "list_id": lists["To Do"]})
    assert response.status_code == 302
    async with AsyncSessionLocal() as db:
        own = (await db.execute(select(Task).where(Task.title == "Read the meters"))).scalar_one()
        assert own.created_by_id == worker_id
        own_id = own.id
    assert "Read the meters" in (await client.get("/tasks/")).text

    # Drag to visible index 0 ("Fix the pump" is the only other visible card):
    # lands in front of it, not at absolute position 0 before "Board secret".
    response = await client.post(f"/tasks/{own_id}/move", json={"list_id": lists["To Do"], "position": 0})
    assert response.status_code == 200
    async with AsyncSessionLocal() as db:
        order = (await db.execute(
            select(Task.title).where(Task.list_id == lists["To Do"]).order_by(Task.position)
        )).scalars().all()
    assert order == ["Board secret", "Read the meters", "Fix the pump", "Board other"]

    assert (await client.post(f"/tasks/{own_id}/delete")).status_code == 302


async def test_user_without_tasks_permission_still_gets_403(client, admin_user):
    from app.auth import hash_password
    from app.models import User, UserRole

    token = await login(client, "admin@example.com")
    await _enable_module(client, auth_header(token))
    async with AsyncSessionLocal() as db:
        db.add(User(email="nogroup@example.com", name="No Group", role=UserRole.READONLY,
                    password_hash=hash_password("testpasswort123")))
        await db.commit()
    await web_login(client, "nogroup@example.com")
    assert (await client.get("/tasks/")).status_code == 403


async def test_link_picker_is_board_only(client, admin_user):
    """#455 x #456: group users see links, but get no "/" picker -- its
    endpoints (ticket subjects, the whole cloud) stay board only."""
    from app.auth import hash_password
    from app.models import Group, GroupMembership, GroupModulePermission, User, UserRole

    token = await login(client, "admin@example.com")
    await _enable_module(client, auth_header(token))
    await _seed_lists()
    async with AsyncSessionLocal() as db:
        worker = User(email="picker@example.com", name="Picker", role=UserRole.READONLY,
                      password_hash=hash_password("testpasswort123"))
        group = Group(name="Pickers")
        db.add_all([worker, group])
        await db.flush()
        db.add(GroupMembership(user_id=worker.id, group_id=group.id))
        db.add(GroupModulePermission(group_id=group.id, module="tasks", can_read=True, can_write=True))
        await db.commit()

    await web_login(client, "picker@example.com")
    assert "data-link-picker" not in (await client.get("/tasks/new")).text
    response = await client.get("/tasks/link-search", params={"kind": "inventory"})
    assert response.status_code == 403
