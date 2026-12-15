"""
Task board e-mails (issue #510, ADR 0159): newly assigned users and newly
@mentioned users get an e-mail; the actor, unchanged re-saves and users
who can't open the card get none.
"""
import re

import pytest
from markupsafe import Markup

from app.auth import hash_password
from app.database import AsyncSessionLocal
from app.models import Group, GroupMembership, GroupModulePermission, Task, User, UserRole
from app.task_notifications import find_mentions, highlight_mentions
from tests.conftest import auth_header, login
from tests.test_tasks import _enable_module, _seed_lists, web_login


@pytest.fixture
def sent(monkeypatch):
    mails = []

    async def fake_send_email(recipient, subject, html_body, text_body=None, db=None, attachments=None):
        mails.append((recipient, subject, html_body))
        return True

    monkeypatch.setattr("app.task_notifications.send_email", fake_send_email)
    return mails


async def _users():
    async with AsyncSessionLocal() as db:
        alice = User(email="alice@example.com", name="Alice Smith", role=UserRole.BOARD,
                     password_hash=hash_password("testpasswort123"))
        bob = User(email="bob@example.com", name="Bob", role=UserRole.BOARD,
                   password_hash=hash_password("testpasswort123"))
        # A tasks-group member: sees only own/assigned cards (ADR 0151).
        gina = User(email="gina@example.com", name="Gina", role=UserRole.READONLY,
                    password_hash=hash_password("testpasswort123"))
        group = Group(name="Water")
        db.add_all([alice, bob, gina, group])
        await db.flush()
        db.add(GroupMembership(user_id=gina.id, group_id=group.id))
        db.add(GroupModulePermission(group_id=group.id, module="tasks", can_read=True, can_write=True))
        await db.commit()
        return alice.id, bob.id, gina.id


async def _setup(client):
    token = await login(client, "admin@example.com")
    await _enable_module(client, auth_header(token))
    await _seed_lists()
    ids = await _users()
    await web_login(client, "admin@example.com")
    return token, ids


async def _task_id(title):
    async with AsyncSessionLocal() as db:
        from sqlalchemy import select
        return (await db.execute(select(Task.id).where(Task.title == title))).scalar_one()


def test_find_mentions_prefers_longest_name_and_ignores_case():
    anna = User(id="1", name="Anna", email="a@x")
    anna_maria = User(id="2", name="Anna Maria", email="b@x")
    assert [u.id for u in find_mentions("thanks @anna maria!", [anna, anna_maria])] == ["2"]
    assert {u.id for u in find_mentions("@Anna and @Anna Maria", [anna, anna_maria])} == {"1", "2"}
    # An e-mail address is not a mention.
    assert find_mentions("write to x@Anna.de", [anna]) == []


def test_highlight_mentions_keeps_text_escaped():
    html = highlight_mentions(Markup("&lt;b&gt;hi&lt;/b&gt; @Bob &amp; @O&#39;Neil"), ["Bob", "O'Neil", "<script>"])
    assert "&lt;b&gt;" in html and "<script>" not in html
    assert '<span class="badge text-bg-success fw-normal">@Bob</span>' in html
    assert '<span class="badge text-bg-success fw-normal">@O&#39;Neil</span>' in html


async def test_assignment_mails_new_assignees_only(client, admin_user, sent):
    _, (alice, bob, _) = await _setup(client)
    admin_id = admin_user.id

    await client.post("/tasks/new", data={"title": "Fix the pump", "assigned_to_ids": [alice, admin_id]})
    assert [m[0] for m in sent] == ["alice@example.com"]  # not the admin who assigned themselves
    assert "Fix the pump" in sent[0][1]
    task_id = await _task_id("Fix the pump")
    assert f"/tasks/{task_id}/edit" in sent[0][2]

    sent.clear()
    await client.post(f"/tasks/{task_id}/edit", data={"title": "Fix the pump", "assigned_to_ids": [alice, admin_id]})
    assert sent == []  # unchanged re-save

    await client.post(f"/tasks/{task_id}/edit", data={"title": "Fix the pump", "assigned_to_ids": [alice, bob]})
    assert [m[0] for m in sent] == ["bob@example.com"]


async def test_mentions_in_description_and_comment(client, admin_user, sent):
    _, (alice, bob, gina) = await _setup(client)

    await client.post("/tasks/new", data={"title": "Order seeds", "description": "@Alice Smith please, also @Gina"})
    # Gina (group user) can't open a card she neither created nor is assigned to.
    assert [m[0] for m in sent] == ["alice@example.com"]
    task_id = await _task_id("Order seeds")

    edit_page = (await client.get(f"/tasks/{task_id}/edit")).text
    names = re.search(r"const NAMES = (\[.*?\]);", edit_page).group(1)
    assert "Alice Smith" in names and "Gina" not in names

    sent.clear()
    await client.post(f"/tasks/{task_id}/edit", data={"title": "Order seeds", "description": "@Alice Smith please, also @Gina"})
    assert sent == []  # mention already there

    await client.post(f"/tasks/{task_id}/edit", data={"title": "Order seeds", "description": "@Alice Smith and @Bob"})
    assert [m[0] for m in sent] == ["bob@example.com"]

    sent.clear()
    # Assigned now, so Gina can be mentioned; the quote in the mail is escaped.
    await client.post(f"/tasks/{task_id}/edit", data={"title": "Order seeds", "description": "@Alice Smith and @Bob", "assigned_to_ids": [gina]})
    sent.clear()
    await client.post(f"/tasks/{task_id}/comments", data={"content": "@gina <b>look</b>"})
    assert [m[0] for m in sent] == ["gina@example.com"]
    assert "&lt;b&gt;look&lt;/b&gt;" in sent[0][2]

    page = (await client.get(f"/tasks/{task_id}/edit")).text
    assert '<span class="badge text-bg-success fw-normal">@gina</span> &lt;b&gt;look&lt;/b&gt;' in page


async def test_api_comment_and_assignment_send_mail(client, admin_user, sent):
    token, (alice, bob, _) = await _setup(client)
    headers = auth_header(token)

    created = (await client.post("/api/v1/tasks", json={"title": "Mow", "assigned_to_ids": [bob]}, headers=headers)).json()
    assert [m[0] for m in sent] == ["bob@example.com"]

    sent.clear()
    await client.put(f"/api/v1/tasks/{created['id']}", json={"title": "Mow the lawn"}, headers=headers)
    assert sent == []

    await client.post(f"/api/v1/tasks/{created['id']}/comments", json={"content": "ping @Alice Smith"}, headers=headers)
    assert [m[0] for m in sent] == ["alice@example.com"]
