"""
Issue #443 (ADR 0147): custom fields on members and parcels, set up by a
system admin. A group is a yes/no whose sub-fields only count while it
is ticked; fields are archived, never deleted; a field's type is locked
once values exist.
"""
import base64
from decimal import Decimal

from sqlalchemy import select

from app.database import AsyncSessionLocal
from app.models import CustomField, CustomFieldValue, Member, Parcel
from tests.test_announcements import web_login


async def _field(target: str, label: str) -> CustomField:
    async with AsyncSessionLocal() as db:
        return (await db.scalars(select(CustomField).where(CustomField.target == target, CustomField.label == label))).one()


async def _add(client, target, label, kind, **extra):
    r = await client.post("/admin/custom-fields", data={"target": target, "label": label, "kind": kind, **extra})
    assert r.status_code == 303 and "error=" not in r.headers["location"], r.headers.get("location")
    return await _field(target, label)


async def _values(**owner):
    async with AsyncSessionLocal() as db:
        rows = (await db.scalars(select(CustomFieldValue).filter_by(**owner))).all()
        return {r.field_id: r for r in rows}


async def test_member_text_field_end_to_end(client, admin_user):
    await web_login(client, "admin@example.com")
    occupation = await _add(client, "MEMBER", "Occupation", "TEXT")
    assert occupation.key == "occupation"
    async with AsyncSessionLocal() as db:
        member = Member(first_name="Erika", last_name="Muster")
        db.add(member)
        await db.commit()
        member_id = member.id

    form = await client.get(f"/members/{member_id}/edit")
    assert f'name="cf_{occupation.id}"' in form.text and 'name="custom_fields_present"' in form.text

    r = await client.post(f"/members/{member_id}/edit", data={
        "first_name": "Erika", "last_name": "Muster", "custom_fields_present": "1", f"cf_{occupation.id}": "Gardener",
    })
    assert r.status_code == 302
    detail = await client.get(f"/members/{member_id}")
    assert "Further details" in detail.text and "Gardener" in detail.text

    # A post without the marker (an older form) leaves the value alone.
    await client.post(f"/members/{member_id}/edit", data={"first_name": "Erika", "last_name": "Muster"})
    assert (await _values(member_id=member_id))[occupation.id].value_text == "Gardener"


async def test_parcel_group_with_sub_fields(client, admin_user):
    await web_login(client, "admin@example.com")
    pool = await _add(client, "PARCEL", "Pool", "GROUP")
    diameter = await _add(client, "PARCEL", "Diameter", "NUMBER", parent_id=pool.id, unit="cm", required="true")
    winter = await _add(client, "PARCEL", "Removed in winter", "CHECKBOX", parent_id=pool.id)
    kind = await _add(client, "PARCEL", "Pool type", "CHOICE", parent_id=pool.id, options="Frame\nInflatable\n")
    assert kind.options == ["Frame", "Inflatable"]
    async with AsyncSessionLocal() as db:
        parcel = Parcel(plot_number="CF-1")
        db.add(parcel)
        await db.commit()
        parcel_id = parcel.id
    base = {"plot_number": "CF-1", "custom_fields_present": "1"}

    # Group ticked but its required sub-field empty: refused, nothing saved.
    r = await client.post(f"/parcels/{parcel_id}/edit", data={**base, f"cf_{pool.id}": "1"})
    assert r.status_code == 400 and "“Diameter” is required." in r.text
    assert await _values(parcel_id=parcel_id) == {}

    # Not a number: refused too.
    r = await client.post(f"/parcels/{parcel_id}/edit", data={**base, f"cf_{pool.id}": "1", f"cf_{diameter.id}": "wide"})
    assert r.status_code == 400 and "“Diameter” must be a number." in r.text

    r = await client.post(f"/parcels/{parcel_id}/edit", data={
        **base, f"cf_{pool.id}": "1", f"cf_{diameter.id}": "3,5", f"cf_{winter.id}": "1", f"cf_{kind.id}": "Frame",
    })
    assert r.status_code == 302
    values = await _values(parcel_id=parcel_id)
    assert values[pool.id].value_bool is True and values[diameter.id].value_number == Decimal("3.50")
    assert values[winter.id].value_bool is True and values[kind.id].value_text == "Frame"
    detail = (await client.get(f"/parcels/{parcel_id}")).text
    assert "Pool" in detail and "3.5 cm" in detail and "Frame" in detail

    # A choice that isn't offered is refused.
    r = await client.post(f"/parcels/{parcel_id}/edit", data={**base, f"cf_{pool.id}": "1", f"cf_{diameter.id}": "3", f"cf_{kind.id}": "Jacuzzi"})
    assert r.status_code == 400

    # Unticking the group clears its sub-fields: no pool, no pool data.
    r = await client.post(f"/parcels/{parcel_id}/edit", data={**base, f"cf_{diameter.id}": "9"})
    assert r.status_code == 302
    assert await _values(parcel_id=parcel_id) == {}


async def test_archive_keeps_values_and_kind_locks(client, admin_user):
    await web_login(client, "admin@example.com")
    shed = await _add(client, "PARCEL", "Summer house", "GROUP")
    area = await _add(client, "PARCEL", "Area", "NUMBER", parent_id=shed.id, unit="m²")
    async with AsyncSessionLocal() as db:
        parcel = Parcel(plot_number="CF-2")
        db.add(parcel)
        await db.commit()
        parcel_id = parcel.id
    await client.post(f"/parcels/{parcel_id}/edit", data={
        "plot_number": "CF-2", "custom_fields_present": "1", f"cf_{shed.id}": "1", f"cf_{area.id}": "12",
    })

    # The type is locked once a value exists; the label can still change.
    r = await client.post(f"/admin/custom-fields/{area.id}/edit", data={"label": "Floor area", "kind": "TEXT", "unit": "m²"})
    assert "error=" in r.headers["location"]
    r = await client.post(f"/admin/custom-fields/{area.id}/edit", data={"label": "Floor area", "unit": "m²"})
    assert r.status_code == 303 and (await _field("PARCEL", "Floor area")).key == "area"

    # Archiving the group hides it with its sub-field; saving the parcel
    # meanwhile doesn't touch the hidden values; restoring brings them back.
    assert (await client.post(f"/admin/custom-fields/{shed.id}/archive")).status_code == 303
    form = (await client.get(f"/parcels/{parcel_id}/edit")).text
    assert f"cf_{shed.id}" not in form and f"cf_{area.id}" not in form
    await client.post(f"/parcels/{parcel_id}/edit", data={"plot_number": "CF-2", "custom_fields_present": "1"})
    assert len(await _values(parcel_id=parcel_id)) == 2
    # Gone from "Further details"; its change history stays readable.
    assert '<dt class="col-sm-5 fw-normal ps-4">Floor area</dt>' not in (await client.get(f"/parcels/{parcel_id}")).text
    await client.post(f"/admin/custom-fields/{shed.id}/restore")
    restored = (await client.get(f"/parcels/{parcel_id}")).text
    assert '<dt class="col-sm-5 fw-normal ps-4">Floor area</dt>' in restored and "12 m²" in restored


async def test_admin_rules(client, admin_user):
    await web_login(client, "admin@example.com")
    first = await _add(client, "MEMBER", "Hobby", "TEXT")
    await client.post("/admin/custom-fields", data={"target": "MEMBER", "label": "Hobby", "kind": "TEXT"})
    async with AsyncSessionLocal() as db:  # keys stay unique per area
        second = (await db.scalars(select(CustomField).where(CustomField.key == "hobby-2"))).one()
    group = await _add(client, "MEMBER", "Allotment history", "GROUP")
    r = await client.post("/admin/custom-fields", data={"target": "MEMBER", "label": "Inner", "kind": "GROUP", "parent_id": group.id})
    assert "error=" in r.headers["location"]  # no group in a group
    r = await client.post("/admin/custom-fields", data={"target": "MEMBER", "label": "Size", "kind": "CHOICE", "options": " \n"})
    assert "error=" in r.headers["location"]  # a choice needs choices

    await client.post(f"/admin/custom-fields/{second.id}/move", data={"direction": "up"})
    page = (await client.get("/admin/custom-fields?target=MEMBER")).text
    assert page.index(f"/admin/custom-fields/{second.id}/edit") < page.index(f"/admin/custom-fields/{first.id}/edit")
    assert (await client.get("/admin/custom-fields?target=SOMETHING")).status_code == 404


async def test_only_system_admins_define_fields(client, admin_user, board_user):
    await web_login(client, "vorstand@example.com")
    assert (await client.get("/admin/custom-fields")).status_code == 403
    r = await client.post("/admin/custom-fields", data={"target": "MEMBER", "label": "Sneaky", "kind": "TEXT"})
    assert r.status_code == 403
    async with AsyncSessionLocal() as db:
        assert (await db.scalars(select(CustomField))).first() is None


async def test_list_filter_by_custom_field(client, admin_user):
    from app.member_filters import MemberListFilter
    from tests.conftest import auth_header, login
    from tests.test_announcements import _enable_module
    await _enable_module(client, auth_header(await login(client, "admin@example.com")))
    await web_login(client, "admin@example.com")
    occupation = await _add(client, "MEMBER", "Occupation", "TEXT")
    pool = await _add(client, "PARCEL", "Pool", "GROUP")
    pool_kind = await _add(client, "PARCEL", "Pool type", "CHOICE", parent_id=pool.id, options="Frame\nInflatable")
    async with AsyncSessionLocal() as db:
        anna, bert = Member(first_name="Anna", last_name="Gärtner"), Member(first_name="Bert", last_name="Bäcker")
        with_pool, without = Parcel(plot_number="CF-P1"), Parcel(plot_number="CF-P2")
        db.add_all([anna, bert, with_pool, without])
        await db.commit()
        anna_id, with_pool_id = anna.id, with_pool.id
    await client.post(f"/members/{anna_id}/edit", data={
        "first_name": "Anna", "last_name": "Gärtner", "custom_fields_present": "1", f"cf_{occupation.id}": "Landscape gardener",
    })
    await client.post(f"/parcels/{with_pool_id}/edit", data={
        "plot_number": "CF-P1", "custom_fields_present": "1", f"cf_{pool.id}": "1", f"cf_{pool_kind.id}": "Frame",
    })

    page = (await client.get("/members/", params={"cf_field": occupation.id, "cf_value": "garden"})).text
    assert "Gärtner, Anna" in page and "Bäcker, Bert" not in page
    assert 'name="cf_field" value="' + occupation.id in page  # carried into the pick form for export / write to
    # Picking only the field shows its value control, without filtering yet.
    page = (await client.get("/members/", params={"cf_field": occupation.id})).text
    assert 'placeholder="contains …"' in page and "Bäcker, Bert" in page and "Gärtner, Anna" in page
    page = (await client.get("/members/", params={"cf_field": occupation.id, "cf_value": "__no__"})).text
    assert "Gärtner, Anna" not in page and "Bäcker, Bert" in page
    export = await client.get("/members/export/csv", params={"cf_field": occupation.id, "cf_value": "garden"})
    assert "Gärtner" in export.text and "Bäcker" not in export.text
    # A stored announcement filter keeps it (MemberListFilter is JSON in the DB).
    stored = MemberListFilter.from_dict(MemberListFilter.from_query(cf_field=occupation.id, cf_value="__yes__").to_dict())
    assert stored.cf_field == occupation.id and stored.cf_value == "__yes__"
    # A field picked without a value is no filter -- so not a "targeted" message to everybody.
    assert MemberListFilter.from_query(cf_field=occupation.id, cf_value="").is_empty()

    page = (await client.get("/parcels/", params={"cf_field": pool.id, "cf_value": "__yes__"})).text
    assert "CF-P1" in page and "CF-P2" not in page
    page = (await client.get("/parcels/", params={"cf_field": pool_kind.id, "cf_value": "=Inflatable"})).text
    assert "CF-P1" not in page
    page = (await client.get("/parcels/", params={"cf_field": pool.id, "cf_value": "__no__"})).text
    assert "CF-P1" not in page and "CF-P2" in page
    notice = await client.get("/announcements/new", params={
        "audience_kind": "parcels", "all_matching": "1", "cf_field": pool.id, "cf_value": "__yes__",
    })
    assert "Notice to the leaseholders of 1 parcel(s)" in notice.text


def _b64(text: str) -> str:
    import base64
    return base64.b64encode(text.encode("utf-8")).decode("ascii")


async def test_csv_export_and_import(client, admin_user):
    from urllib.parse import unquote
    await web_login(client, "admin@example.com")
    occupation = await _add(client, "MEMBER", "Occupation", "TEXT")
    pool = await _add(client, "PARCEL", "Pool", "GROUP")
    diameter = await _add(client, "PARCEL", "Diameter", "NUMBER", parent_id=pool.id, unit="cm")
    async with AsyncSessionLocal() as db:
        existing = Parcel(plot_number="CF-E1")
        db.add(existing)
        await db.commit()
        existing_id = existing.id

    # Members: a mapped custom-field column is imported on create.
    r = await client.post("/members/import/finalize", data={
        "csv_content_b64": _b64("Vorname;Nachname;Occupation\nIda;Import;Beekeeper\n"), "delimiter": ";",
        "map_0": "first_name", "map_1": "last_name", "map_2": f"cf:{occupation.id}",
    }, follow_redirects=False)
    assert r.status_code == 302
    async with AsyncSessionLocal() as db:
        ida = (await db.scalars(select(Member).where(Member.last_name == "Import"))).one()
    assert (await _values(member_id=ida.id))[occupation.id].value_text == "Beekeeper"
    export = (await client.get("/members/export/csv")).text
    assert export.splitlines()[0].endswith(";Occupation") and "Beekeeper" in export

    # The preview offers the custom fields as targets and guesses them from the header.
    preview = await client.post("/parcels/import/preview", files={
        "file": ("p.csv", "Gartennummer;Pool: Diameter\nCF-E1;250\n".encode(), "text/csv"),
    })
    assert f'value="cf:{diameter.id}" selected' in " ".join(preview.text.split())

    # Parcels: an existing parcel keeps its own fields but gets the custom
    # values; a filled sub-field ticks its group; a bad number is reported.
    r = await client.post("/parcels/import/finalize", data={
        "csv_content_b64": _b64("Gartennummer;Diameter\nCF-E1;250\nCF-N1;3,5\nCF-N2;wide\n"), "delimiter": ";",
        "map_0": "plot_number", "map_1": f"cf:{diameter.id}",
    }, follow_redirects=False)
    message = unquote(r.headers["location"])
    assert "1 existing parcel(s) got custom field values" in message and "Row 4: “Diameter” must be a number." in message
    values = await _values(parcel_id=existing_id)
    assert values[pool.id].value_bool is True and values[diameter.id].value_number == Decimal("250.00")
    export = (await client.get("/parcels/export/csv")).text
    header = export.splitlines()[0]
    assert header.endswith(";Pool;Pool: Diameter")
    assert "CF-E1;" in export and export.split("CF-E1;")[1].splitlines()[0].endswith(";Ja;250")

    # A group set to "Nein" clears its sub-fields.
    await client.post("/parcels/import/finalize", data={
        "csv_content_b64": _b64("Gartennummer;Pool\nCF-E1;Nein\n"), "delimiter": ";",
        "map_0": "plot_number", "map_1": f"cf:{pool.id}",
    })
    assert await _values(parcel_id=existing_id) == {}


async def test_rest_api(client, admin_user):
    from tests.conftest import auth_header, login
    await web_login(client, "admin@example.com")
    occupation = await _add(client, "MEMBER", "Occupation", "TEXT")
    pool = await _add(client, "PARCEL", "Pool", "GROUP")
    await _add(client, "PARCEL", "Diameter", "NUMBER", parent_id=pool.id, unit="cm", required="true")
    await _add(client, "PARCEL", "Built", "DATE")
    headers = auth_header(await login(client, "admin@example.com"))
    async with AsyncSessionLocal() as db:
        member, parcel = Member(first_name="Api", last_name="Tester"), Parcel(plot_number="CF-API")
        db.add_all([member, parcel])
        await db.commit()
        member_id, parcel_id = member.id, parcel.id

    defs = (await client.get("/api/v1/custom-fields", params={"target": "PARCEL"}, headers=headers)).json()
    assert [d["key"] for d in defs] == ["pool", "diameter", "built"]
    assert defs[1]["group"] == "pool" and defs[1]["unit"] == "cm" and defs[1]["required"] is True

    r = await client.put(f"/api/v1/members/{member_id}/custom-fields", json={"occupation": "Carpenter"}, headers=headers)
    assert r.status_code == 200 and r.json() == {"occupation": "Carpenter"}
    assert (await _values(member_id=member_id))[occupation.id].value_text == "Carpenter"

    # A sub-field ticks its group; a JSON number is taken exactly.
    r = await client.put(f"/api/v1/parcels/{parcel_id}/custom-fields", json={"diameter": 1.25, "built": "2019-05-01"}, headers=headers)
    assert r.status_code == 200 and r.json() == {"pool": True, "diameter": "1.25", "built": "2019-05-01"}
    # The required sub-field can't be cleared while the group is on ...
    r = await client.put(f"/api/v1/parcels/{parcel_id}/custom-fields", json={"diameter": None}, headers=headers)
    assert r.status_code == 422 and "Diameter" in r.json()["detail"]
    # ... but switching the group off clears it.
    r = await client.put(f"/api/v1/parcels/{parcel_id}/custom-fields", json={"pool": False}, headers=headers)
    assert r.json() == {"pool": False, "diameter": None, "built": "2019-05-01"}

    for bad in ({"nope": 1}, {"pool": "yes"}, {"built": "soon"}):
        assert (await client.put(f"/api/v1/parcels/{parcel_id}/custom-fields", json=bad, headers=headers)).status_code == 422
    assert (await client.get("/api/v1/parcels/00000000-0000-0000-0000-000000000000/custom-fields", headers=headers)).status_code == 404
    assert (await client.get(f"/api/v1/parcels/{parcel_id}/custom-fields")).status_code == 401


async def test_delete_removes_field_values_and_sub_fields(client, admin_user, board_user):
    await web_login(client, "admin@example.com")
    pool = await _add(client, "PARCEL", "Pool", "GROUP")
    depth = await _add(client, "PARCEL", "Depth", "NUMBER", parent_id=pool.id)
    other = await _add(client, "PARCEL", "Hedge", "TEXT")
    async with AsyncSessionLocal() as db:
        parcel = Parcel(plot_number="CF-D1")
        db.add(parcel)
        await db.commit()
        parcel_id = parcel.id
    await client.post(f"/parcels/{parcel_id}/edit", data={
        "plot_number": "CF-D1", "custom_fields_present": "1",
        f"cf_{pool.id}": "1", f"cf_{depth.id}": "1,2", f"cf_{other.id}": "Beech",
    })
    page = (await client.get("/admin/custom-fields?target=PARCEL")).text
    assert "with all its fields for good? 2 value(s) are deleted too" in page  # the group's own + its sub-field's

    # Not for board members (no system admin).
    await web_login(client, "vorstand@example.com")
    assert (await client.post(f"/admin/custom-fields/{pool.id}/delete")).status_code == 403

    await web_login(client, "admin@example.com")
    assert (await client.post(f"/admin/custom-fields/{pool.id}/delete")).status_code == 303
    async with AsyncSessionLocal() as db:
        left = (await db.scalars(select(CustomField))).all()
    assert [f.label for f in left] == ["Hedge"]  # the sub-field went with its group, not up to the top level
    values = await _values(parcel_id=parcel_id)
    assert list(values) == [other.id] and values[other.id].value_text == "Beech"


async def test_year_field(client, admin_user):
    from tests.conftest import auth_header, login
    await web_login(client, "admin@example.com")
    shed = await _add(client, "PARCEL", "Summer house", "GROUP")
    built = await _add(client, "PARCEL", "Built in", "YEAR", parent_id=shed.id)
    async with AsyncSessionLocal() as db:
        parcel = Parcel(plot_number="CF-Y1")
        db.add(parcel)
        await db.commit()
        parcel_id = parcel.id
    base = {"plot_number": "CF-Y1", "custom_fields_present": "1", f"cf_{shed.id}": "1"}

    form = (await client.get(f"/parcels/{parcel_id}/edit")).text
    assert 'inputmode="numeric"' in form and 'placeholder="e.g. 2019"' in form
    for bad in ("19", "2019-05-01", "²⁰¹⁹", "0999"):
        r = await client.post(f"/parcels/{parcel_id}/edit", data={**base, f"cf_{built.id}": bad})
        assert r.status_code == 400 and "must be a year with four digits" in r.text, bad
    r = await client.post(f"/parcels/{parcel_id}/edit", data={**base, f"cf_{built.id}": " 2019 "})
    assert r.status_code == 302
    assert "2019" in (await client.get(f"/parcels/{parcel_id}")).text
    assert (await client.get(f"/parcels/{parcel_id}/edit")).text.count('value="2019"') == 1
    export = (await client.get("/parcels/export/csv")).text
    assert export.split("CF-Y1;")[1].splitlines()[0].endswith(";Ja;2019")

    headers = auth_header(await login(client, "admin@example.com"))
    url = f"/api/v1/parcels/{parcel_id}/custom-fields"
    assert (await client.get(url, headers=headers)).json()["built-in"] == 2019
    assert (await client.put(url, json={"built-in": 2021}, headers=headers)).json()["built-in"] == 2021
    assert (await client.put(url, json={"built-in": "1998"}, headers=headers)).json()["built-in"] == 1998
    assert (await client.put(url, json={"built-in": 19.5}, headers=headers)).status_code == 422


async def test_changes_go_into_the_change_history(client, admin_user):
    from app.models import ChangeHistory
    from tests.conftest import auth_header, login
    await web_login(client, "admin@example.com")
    pool = await _add(client, "PARCEL", "Pool", "GROUP")
    diameter = await _add(client, "PARCEL", "Diameter", "NUMBER", parent_id=pool.id, unit="cm")
    occupation = await _add(client, "MEMBER", "Occupation", "TEXT")
    async with AsyncSessionLocal() as db:
        parcel, member = Parcel(plot_number="CF-H1"), Member(first_name="Hans", last_name="History")
        db.add_all([parcel, member])
        await db.commit()
        parcel_id, member_id = parcel.id, member.id
    base = {"plot_number": "CF-H1", "custom_fields_present": "1"}

    async def history(entity_type, owner_id):
        async with AsyncSessionLocal() as db:
            rows = (await db.scalars(select(ChangeHistory).where(
                ChangeHistory.entity_type == entity_type, ChangeHistory.entity_id == owner_id,
                ChangeHistory.field_name.startswith("cf:"),
            ).order_by(ChangeHistory.changed_at, ChangeHistory.field_name))).all()
            return [(r.field_name, r.old_value, r.new_value, r.changed_by_id) for r in rows]

    await client.post(f"/parcels/{parcel_id}/edit", data={**base, f"cf_{pool.id}": "1", f"cf_{diameter.id}": "300"})
    # Saving again unchanged logs nothing.
    await client.post(f"/parcels/{parcel_id}/edit", data={**base, f"cf_{pool.id}": "1", f"cf_{diameter.id}": "300"})
    assert sorted(await history("Parcel", parcel_id)) == [
        ("cf:diameter", None, "300", admin_user.id), ("cf:pool", None, "true", admin_user.id),
    ]
    await client.post(f"/parcels/{parcel_id}/edit", data={**base, f"cf_{pool.id}": "1", f"cf_{diameter.id}": "350"})
    await client.post(f"/parcels/{parcel_id}/edit", data=base)  # untick the group: both cleared
    entries = await history("Parcel", parcel_id)
    assert ("cf:diameter", "300", "350", admin_user.id) in entries
    assert ("cf:diameter", "350", None, admin_user.id) in entries and ("cf:pool", "true", None, admin_user.id) in entries

    page = " ".join((await client.get(f"/parcels/{parcel_id}")).text.split())
    assert "Diameter (cm)" in page and "cf:diameter" not in page
    assert "Yes" in page  # the group's old value

    # The CSV import and the API log too, with who did it.
    await client.post("/parcels/import/finalize", data={
        "csv_content_b64": _b64("Gartennummer;Diameter\nCF-H1;280\n"), "delimiter": ";",
        "map_0": "plot_number", "map_1": f"cf:{diameter.id}",
    })
    headers = auth_header(await login(client, "admin@example.com"))
    await client.put(f"/api/v1/members/{member_id}/custom-fields", json={"occupation": "Baker"}, headers=headers)
    entries = await history("Parcel", parcel_id)
    assert ("cf:diameter", None, "280", admin_user.id) in entries and ("cf:pool", None, "true", admin_user.id) in entries
    assert await history("Member", member_id) == [("cf:occupation", None, "Baker", admin_user.id)]


async def test_cards_follow_the_club_language(client, admin_user):
    """The macros are imported `with context`: without it t() can't see the
    request and every custom-field text came out in English on a German page."""
    from app.models import ClubSetting
    await web_login(client, "admin@example.com")
    shed = await _add(client, "PARCEL", "Gartenlaube", "GROUP")
    async with AsyncSessionLocal() as db:
        db.add(ClubSetting(key="language", value="de", description="test"))
        parcel = Parcel(plot_number="CF-DE")
        db.add(parcel)
        await db.commit()
        parcel_id = parcel.id
    await client.post(f"/parcels/{parcel_id}/edit", data={"plot_number": "CF-DE", "custom_fields_present": "1", f"cf_{shed.id}": "1"})
    detail = (await client.get(f"/parcels/{parcel_id}")).text
    assert "Weitere Angaben" in detail and "Further details" not in detail and ">Ja</dd>" in detail
    assert "Weitere Angaben" in (await client.get(f"/parcels/{parcel_id}/edit")).text
    assert "– eigenes Feld –" in (await client.get("/parcels/")).text


async def test_external_contacts_have_custom_fields(client, admin_user):
    """Issue #522: form, page, list filter, picking, CSV both ways, API and merging."""
    from app.models import ExternalContact
    from tests.conftest import auth_header, login
    await web_login(client, "admin@example.com")
    assert "target=EXTERNAL_CONTACT" in (await client.get("/admin/custom-fields")).text
    number = await _add(client, "EXTERNAL_CONTACT", "Customer number", "TEXT")
    contract = await _add(client, "EXTERNAL_CONTACT", "Framework contract", "GROUP")
    year = await _add(client, "EXTERNAL_CONTACT", "Since", "YEAR", parent_id=contract.id)

    def form(name, **custom):
        return {"kind": "COMPANY", "company_name": name, "custom_fields_present": "1", **custom}

    # A value that doesn't fit: nothing is created, everything typed stays.
    refused = await client.post("/contacts/new", data=form(
        "Hedge Ltd", **{f"cf_{number.id}": "K-17", f"cf_{contract.id}": "1", f"cf_{year.id}": "soon"}))
    assert refused.status_code == 400 and "four digits" in refused.text
    assert 'value="Hedge Ltd"' in refused.text and 'value="K-17"' in refused.text and 'value="soon"' in refused.text
    async with AsyncSessionLocal() as db:
        assert (await db.scalars(select(ExternalContact))).all() == []

    r = await client.post("/contacts/new", data=form(
        "Hedge Ltd", **{f"cf_{number.id}": "K-17", f"cf_{contract.id}": "1", f"cf_{year.id}": "2019"}))
    assert r.status_code == 302
    hedge = r.headers["location"].split("/")[-1]
    page = (await client.get(f"/contacts/{hedge}")).text
    assert "Customer number" in page and "K-17" in page and "2019" in page
    other = (await client.post("/contacts/new", data=form("Pump Ltd"))).headers["location"].split("/")[-1]
    refused = await client.post(f"/contacts/{hedge}/edit", data={**form("Renamed"), f"cf_{contract.id}": "1", f"cf_{year.id}": "x"})
    assert refused.status_code == 400 and "Hedge Ltd" in (await client.get("/contacts/")).text

    # The filter: list, export of what it matches, page links.
    query = {"cf_field": number.id, "cf_value": "K-1"}
    listed = (await client.get("/contacts/", params=query)).text
    assert "Hedge Ltd" in listed and "Pump Ltd" not in listed and f'name="cf_field" value="{number.id}"' in listed
    assert "Pump Ltd" in (await client.get("/contacts/", params={"cf_field": number.id})).text  # no value yet: no filter
    export = (await client.get("/contacts/export/csv", params={**query, "all_matching": "1"})).text
    assert "Customer number;Framework contract;Framework contract: Since" in export
    assert "K-17;Ja;2019" in export and "Pump Ltd" not in export

    # The import fills in the other company; a bad value is reported.
    csv_file = "Firma;Customer number;Framework contract: Since\nPump Ltd;P-3;2021\nBad Ltd;;never\n"
    preview = (await client.post("/contacts/import/preview", files={"file": ("c.csv", csv_file.encode(), "text/csv")})).text
    assert "Framework contract: Since" in preview and f'<option value="cf:{year.id}" selected>' in preview
    done = await client.post("/contacts/import/finalize", data={
        "csv_content_b64": base64.b64encode(csv_file.encode()).decode(), "delimiter": ";",
        "map_0": "company_name", "map_1": f"cf:{number.id}", "map_2": f"cf:{year.id}",
    })
    assert "Row%203" in done.headers["location"]

    headers = auth_header(await login(client, "admin@example.com"))
    url = f"/api/v1/external-contacts/{other}/custom-fields"
    assert (await client.get(url, headers=headers)).json() == {
        "customer-number": "P-3", "framework-contract": True, "since": 2021}
    assert (await client.put(url, headers=headers, json={"framework-contract": False})).json()["since"] is None
    assert (await client.put(url, headers=headers, json={"nope": 1})).status_code == 422
    keys = (await client.get("/api/v1/custom-fields?target=EXTERNAL_CONTACT", headers=headers)).json()
    assert [f["key"] for f in keys] == ["customer-number", "framework-contract", "since"]

    # Merging keeps the target's value and takes over what it doesn't have.
    await client.post(f"/contacts/{hedge}/merge", data={"target_id": other})
    assert (await client.get(url, headers=headers)).json() == {
        "customer-number": "P-3", "framework-contract": True, "since": 2019}


async def test_contact_fields_need_the_contacts_permission(client):
    from app.auth import hash_password
    from app.models import User, UserRole
    from tests.conftest import auth_header, login
    async with AsyncSessionLocal() as db:
        db.add(User(email="plain@example.com", name="Plain", role=UserRole.READONLY, is_active=True,
                    password_hash=hash_password("testpasswort123")))
        await db.commit()
    headers = auth_header(await login(client, "plain@example.com"))
    assert (await client.get("/api/v1/custom-fields?target=EXTERNAL_CONTACT", headers=headers)).status_code == 403
    assert (await client.get("/api/v1/custom-fields?target=APPLICANT", headers=headers)).status_code == 403
    assert (await client.get("/api/v1/custom-fields?target=MEMBER", headers=headers)).status_code == 200


async def test_applicants_have_custom_fields(client, admin_user):
    """Issue #523: form, page with history, list filter, API; all gone with the applicant."""
    from app.models import Applicant, ChangeHistory
    from tests.conftest import auth_header, login
    await web_login(client, "admin@example.com")
    assert "target=APPLICANT" in (await client.get("/admin/custom-fields")).text
    size = await _add(client, "APPLICANT", "Wanted size", "NUMBER", unit="m²")
    district = await _add(client, "APPLICANT", "District", "CHOICE", options="North\nSouth")

    def form(email, **custom):
        return {"email": email, "custom_fields_present": "1", **custom}

    # A value that doesn't fit: nothing is created, everything typed stays.
    refused = await client.post("/applicants/new", data=form("anna@example.org", **{f"cf_{size.id}": "big"}))
    assert refused.status_code == 400 and "“Wanted size” must be a number." in refused.text
    assert 'value="anna@example.org"' in refused.text and 'value="big"' in refused.text
    async with AsyncSessionLocal() as db:
        assert (await db.scalars(select(Applicant))).all() == []

    r = await client.post("/applicants/new", data=form(
        "anna@example.org", **{f"cf_{size.id}": "250", f"cf_{district.id}": "North"}))
    anna = r.headers["location"].split("/")[-1]
    await client.post("/applicants/new", data=form("bert@example.org"))
    page = (await client.get(f"/applicants/{anna}")).text
    assert 'value="250"' in page and "District:" in page  # the form, and the history below

    refused = await client.post(f"/applicants/{anna}/edit", data={
        **form("typed@example.org"), "status": "CONTACTED", f"cf_{size.id}": "x"})
    assert refused.status_code == 400 and 'value="typed@example.org"' in refused.text
    assert '<option value="CONTACTED" selected>' in refused.text
    # An invalid address refuses the custom fields too.
    refused = await client.post(f"/applicants/{anna}/edit", data=form("nonsense", **{f"cf_{size.id}": "999"}))
    assert refused.status_code == 400
    r = await client.post(f"/applicants/{anna}/edit", data=form(
        "anna@example.org", **{f"cf_{size.id}": "300", f"cf_{district.id}": "North"}))
    assert r.status_code == 303

    query = {"cf_field": district.id, "cf_value": "=North"}
    listed = (await client.get("/applicants/", params={"filter": "all", **query})).text
    assert "anna@example.org" in listed and "bert@example.org" not in listed
    assert f"filter=open&amp;cf_field={district.id}&amp;cf_value=%3DNorth" in listed  # kept by the status buttons
    assert "bert@example.org" in (await client.get("/applicants/", params={"filter": "all", "cf_field": district.id})).text

    headers = auth_header(await login(client, "admin@example.com"))
    url = f"/api/v1/applicants/{anna}/custom-fields"
    assert (await client.get(url, headers=headers)).json() == {"wanted-size": "300", "district": "North"}
    assert (await client.put(url, headers=headers, json={"district": "South"})).json()["district"] == "South"
    assert len((await client.get("/api/v1/custom-fields?target=APPLICANT", headers=headers)).json()) == 2

    # Deleting an applicant leaves nothing of them behind (ADR 0091).
    assert (await client.post(f"/applicants/{anna}/delete")).status_code == 303
    async with AsyncSessionLocal() as db:
        assert (await db.scalars(select(CustomFieldValue))).all() == []
        assert (await db.scalars(select(ChangeHistory).where(ChangeHistory.entity_id == anna))).all() == []
