"""
Signatures (issue #282, ADR 0149, docs/module-signatures.md): sending a
prefilled document via DocuSeal, the signed webhook, filing the signed PDF,
Email consent, values coming back (fill empty, offer differences), an
applicant's values waiting for "Assign a parcel", and that nothing shows
while the module is off or not set up.
"""
import hashlib
import hmac
import json
import time
from datetime import date, timedelta
from html import unescape

import httpx
import pytest
from sqlalchemy import delete, select
from sqlalchemy.orm import selectinload

from app.database import AsyncSessionLocal
from app.models import (
    ParcelAgreement,
    Applicant, ClubSetting, Member, MemberEmail, MemberParcel, Parcel, ParcelStatus, SignatureAudience,
    SignatureDocument, SignatureRequest, SignatureRequestStatus as S,
)
from app.services import signatures as svc
from app.services.applicants import delete_applicant
from app.services.parcel_handover import hand_over_parcel, plan_handover
from app.signatures.base import SignatureError, TemplateInfo
from app.signatures.docuseal import DocuSealProvider
from app.signatures.registry import SIGNATURES
from tests.conftest import auth_header, login
from tests.test_admin_integrations_incoming_folder import web_login

BASE = "https://sign.example.org"
SECRET = "whsec_dGVzdHNlY3JldHRlc3RzZWNyZXQ="
PDF = b"%PDF-1.4\n% signed\n"
API_TOKEN = "api-token-value-9f3e"


@pytest.fixture(autouse=True)
def _private_dir(tmp_path, monkeypatch):
    """Never write into the real uploads directory."""
    monkeypatch.setattr(svc, "LOCAL_DIR", tmp_path / "signatures")
    monkeypatch.setattr(svc, "LOCAL_TEMPLATES_DIR", tmp_path / "signature_templates")


@pytest.fixture
def fake_docuseal(monkeypatch):
    """DocuSeal's network calls replaced; webhook verification stays real."""
    sent = []

    async def send(self, template_id, *, email, name, values, request_id):
        sent.append({"template_id": template_id, "email": email, "name": name, "values": values,
                     "request_id": request_id})
        return str(900 + len(sent))

    async def download(self, url):
        if not url.startswith(BASE):
            raise SignatureError("wrong host")
        return PDF

    async def get_template(self, template_id):
        return TemplateInfo(id=str(template_id), name="Email consent", fields=["Name", "E-Mail"])

    async def list_templates(self):
        return [TemplateInfo(id="7", name="Email consent", fields=["Name", "E-Mail"])]

    async def clone_template(self, template_id, name):
        sent.append({"clone": template_id, "name": name})
        return "77"

    async def configure_template(self, template_id, roles, fields):
        sent.append({"configure": template_id, "roles": roles, "fields": fields})

    async def send_signers(self, template_id, signers):
        sent.append({"send_signers": template_id, "signers": signers})
        return "950"

    async def archive_template(self, template_id):
        sent.append({"archive": template_id})

    monkeypatch.setattr(DocuSealProvider, "clone_template", clone_template)
    monkeypatch.setattr(DocuSealProvider, "configure_template", configure_template)
    monkeypatch.setattr(DocuSealProvider, "send_signers", send_signers)
    monkeypatch.setattr(DocuSealProvider, "archive_template", archive_template)
    monkeypatch.setattr(DocuSealProvider, "send", send)
    monkeypatch.setattr(DocuSealProvider, "download", download)
    monkeypatch.setattr(DocuSealProvider, "get_template", get_template)
    monkeypatch.setattr(DocuSealProvider, "list_templates", list_templates)
    return sent


async def _enable(*, configured=True):
    async with AsyncSessionLocal() as db:
        db.add(ClubSetting(key="modul_signatures", value="true", description="test"))
        await db.flush()
        if configured:
            await SIGNATURES.save_config(db, "docuseal", {
                "base_url": BASE, "api_token": API_TOKEN, "webhook_secret": SECRET,
            })
        await db.commit()


async def _document(field_map, *, consent=False, audience=SignatureAudience.BOTH) -> str:
    async with AsyncSessionLocal() as db:
        document = SignatureDocument(name="Email consent", provider="docuseal", template_id="7",
                                     audience=audience, field_map=field_map, sets_email_consent=consent)
        db.add(document)
        await db.commit()
        return document.id


async def _member(**kw) -> str:
    async with AsyncSessionLocal() as db:
        member = Member(first_name="Max", last_name="Muster", email_notifications=False, **kw)
        parcel = Parcel(plot_number="12")
        db.add_all([member, parcel])
        await db.flush()
        db.add_all([
            MemberEmail(member_id=member.id, address="max@example.com", is_primary=True),
            MemberParcel(member_id=member.id, parcel_id=parcel.id, is_invoice_address=True),
        ])
        await db.commit()
        return member.id


def _signed(body: bytes, secret: str = SECRET, ts: int = None) -> dict:
    ts = ts or int(time.time())
    digest = hmac.new(secret.encode(), f"{ts}.".encode() + body, hashlib.sha256).hexdigest()
    return {"X-Docuseal-Signature": f"{ts}.{digest}", "Content-Type": "application/json"}


def _completed(request_id, values, submission_id="901"):
    return json.dumps({
        "event_type": "form.completed", "timestamp": "2026-11-28T12:00:00Z",
        "data": {
            "id": 1, "submission_id": int(submission_id), "external_id": request_id, "email": "x@example.com",
            "values": [{"field": k, "value": v} for k, v in values.items()],
            "documents": [{"name": "consent", "url": f"{BASE}/file/doc"}],
            "audit_log_url": f"{BASE}/file/log",
            "submission": {"id": int(submission_id)},
        },
    }).encode()


async def _requests():
    async with AsyncSessionLocal() as db:
        return (await db.scalars(select(SignatureRequest))).all()


# -- the DocuSeal provider on its own ------------------------------------------------

async def test_docuseal_verifies_its_webhook_signature():
    provider = DocuSealProvider(BASE, "tok", SECRET)
    body = b'{"event_type":"form.completed"}'
    assert provider.verify_webhook({"x-docuseal-signature": _signed(body)["X-Docuseal-Signature"]}, body)
    # Wrong secret, changed body, too old, garbage: all refused.
    assert not provider.verify_webhook({"x-docuseal-signature": _signed(body, "whsec_other")["X-Docuseal-Signature"]}, body)
    assert not provider.verify_webhook({"x-docuseal-signature": _signed(body)["X-Docuseal-Signature"]}, body + b" ")
    old = _signed(body, ts=int(time.time()) - 600)["X-Docuseal-Signature"]
    assert not provider.verify_webhook({"x-docuseal-signature": old}, body)
    assert not provider.verify_webhook({"x-docuseal-signature": "nonsense"}, body)
    assert not provider.verify_webhook({}, body)


async def test_docuseal_sends_one_prefilled_signer():
    seen = {}

    def handler(request: httpx.Request):
        seen["path"], seen["token"] = request.url.path, request.headers.get("x-auth-token")
        seen["json"] = json.loads(request.content)
        return httpx.Response(200, json=[{"id": 5, "submission_id": 42, "email": "max@example.com"}])

    provider = DocuSealProvider(BASE, "tok", SECRET, client=httpx.AsyncClient(transport=httpx.MockTransport(handler)))
    submission = await provider.send("7", email="max@example.com", name="Max Muster", values={"Name": "Max Muster"},
                                     request_id="req-1")
    assert submission == "42"
    assert seen["path"] == "/api/submissions" and seen["token"] == "tok"
    assert seen["json"]["template_id"] == 7 and seen["json"]["send_email"] is True
    assert seen["json"]["submitters"] == [
        {"email": "max@example.com", "external_id": "req-1", "values": {"Name": "Max Muster"}, "name": "Max Muster"}
    ]


async def test_docuseal_rejected_token_is_a_signature_error():
    provider = DocuSealProvider(BASE, "bad", SECRET, client=httpx.AsyncClient(
        transport=httpx.MockTransport(lambda r: httpx.Response(401, json={"error": "Not authenticated"}))))
    with pytest.raises(SignatureError):
        await provider.test_connection()


async def test_docuseal_parses_completed_declined_expired():
    provider = DocuSealProvider(BASE, "tok", SECRET)
    event = provider.parse_webhook(json.loads(_completed("req-1", {"Name": "Max", "Sig": None})))
    assert event.kind == "signed" and event.signer == "main"
    assert event.request_id == "req-1" and event.submission_id == "901"
    assert event.values == {"Name": "Max", "Sig": ""}
    assert event.downloads == [("document", f"{BASE}/file/doc"), ("audit_log", f"{BASE}/file/log")]
    declined = provider.parse_webhook({"event_type": "form.declined", "data": {"external_id": "req-1"}})
    assert declined.kind == "declined" and not declined.downloads
    expired = provider.parse_webhook({"event_type": "submission.expired",
                                      "data": {"id": 901, "submitters": [{"external_id": "req-1"}]}})
    assert expired.kind == "expired" and expired.request_id == "req-1" and expired.submission_id == "901"
    assert provider.parse_webhook({"event_type": "form.viewed", "data": {}}) is None
    board = provider.parse_webhook({"event_type": "form.completed", "data": {"external_id": "req-1#board"}})
    assert board.kind == "signed" and board.signer == "board" and board.request_id == "req-1"
    done = provider.parse_webhook({"event_type": "submission.completed",
                                   "data": {"id": 901, "submitters": [{"external_id": "req-1"}, {"external_id": "req-1#board"}]}})
    assert done.kind == "completed" and done.request_id == "req-1" and done.submission_id == "901"


async def test_docuseal_downloads_only_from_its_own_host():
    provider = DocuSealProvider(BASE, "tok", SECRET, client=httpx.AsyncClient(
        transport=httpx.MockTransport(lambda r: httpx.Response(200, content=PDF))))
    assert await provider.download(f"{BASE}/file/doc") == PDF
    with pytest.raises(SignatureError):
        await provider.download("https://evil.example.com/file/doc")


# -- nothing shows while it isn't set up ----------------------------------------------

async def test_module_off_shows_nothing_and_the_webhook_is_closed(client, admin_user):
    member_id = await _member()
    await web_login(client)
    page = await client.get(f"/members/{member_id}")
    assert page.status_code == 200 and 'id="signatures"' not in page.text
    body = _completed("x", {})
    assert (await client.post("/api/v1/signatures/webhook/docuseal", content=body, headers=_signed(body))).status_code == 404
    integrations = await client.get("/admin/integrations")
    assert "Switch on the Signatures module first." in integrations.text


async def test_unconfigured_module_hints_only_admins(client, admin_user, board_user):
    await _enable(configured=False)
    member_id = await _member()
    await web_login(client)
    page = await client.get(f"/members/{member_id}")
    assert "No signing service is set up yet." in page.text
    assert "Send for signature" not in page.text

    await client.get("/auth/logout")
    await web_login(client, "vorstand@example.com")
    page = await client.get(f"/members/{member_id}")
    assert page.status_code == 200 and 'id="signatures"' not in page.text


# -- a member: send, sign, file, take values back ---------------------------------------

async def test_member_flow_send_sign_file_and_differences(client, admin_user, fake_docuseal):
    await _enable()
    member_id = await _member()
    document_id = await _document(
        {"Name": "full_name", "E-Mail": "email", "Parzelle": "plot_numbers", "Straße": "street",
         "Geburtsdatum": "date_of_birth"},
        consent=True,
    )
    await web_login(client)

    page = await client.get(f"/members/{member_id}")
    assert "Send for signature" in page.text and "Email consent" in page.text

    response = await client.post(f"/signatures/members/{member_id}/send", data={"document_id": document_id})
    assert response.status_code == 303 and "signature_sent=1" in response.headers["location"]
    # Prefilled with what Parcella has; empty fields aren't sent.
    assert fake_docuseal[0]["values"] == {"Name": "Max Muster", "E-Mail": "max@example.com", "Parzelle": "12"}
    (request,) = await _requests()
    assert request.status == S.SENT and request.provider_submission_id == "901"
    assert fake_docuseal[0]["request_id"] == request.id

    # A forged webhook changes nothing.
    body = _completed(request.id, {"Straße": "Fake 1"})
    bad = await client.post("/api/v1/signatures/webhook/docuseal", content=body, headers=_signed(body, "whsec_x"))
    assert bad.status_code == 401
    huge = b"{" + b" " * (3 * 1024 * 1024) + b"}"
    assert (await client.post("/api/v1/signatures/webhook/docuseal", content=huge, headers=_signed(huge))).status_code == 413
    assert (await _requests())[0].status == S.SENT

    body = _completed(request.id, {
        "Name": "Max Muster", "E-Mail": "max.new@example.com", "Straße": "Gartenweg 1", "Geburtsdatum": "1970-05-01",
    })
    assert (await client.post("/api/v1/signatures/webhook/docuseal", content=body, headers=_signed(body))).status_code == 200

    (request,) = await _requests()
    assert request.status == S.COMPLETED
    assert [f["kind"] for f in request.files] == ["document", "audit_log"]
    assert all("email-consent" in f["name"] for f in request.files)
    assert all(f["storage"] == "LOCAL" for f in request.files)
    async with AsyncSessionLocal() as db:
        member = await db.scalar(select(Member).where(Member.id == member_id).options(selectinload(Member.email_addresses)))
        # Empty fields filled, consent switched on, the differing email left for the board.
        assert member.street == "Gartenweg 1" and member.date_of_birth == date(1970, 5, 1)
        assert member.email_notifications is True
        assert [e.address for e in member.email_addresses] == ["max@example.com"]

    # The same delivery again changes nothing.
    files_before = request.files
    assert (await client.post("/api/v1/signatures/webhook/docuseal", content=body, headers=_signed(body))).status_code == 200
    assert (await _requests())[0].files == files_before

    page = await client.get(f"/members/{member_id}")
    assert "max.new@example.com" in page.text and "Apply" in page.text

    download = await client.get(f"/signatures/requests/{request.id}/files/0")
    assert download.status_code == 200 and download.content == PDF
    assert download.headers["content-type"] == "application/pdf"

    applied = await client.post(f"/signatures/requests/{request.id}/differences/email", data={"action": "apply"})
    assert applied.status_code == 303
    async with AsyncSessionLocal() as db:
        addresses = (await db.scalars(select(MemberEmail.address).where(MemberEmail.member_id == member_id))).all()
        assert sorted(addresses) == ["max.new@example.com", "max@example.com"]
    page = await client.get(f"/members/{member_id}")
    assert "the signed form says" not in page.text


async def test_file_names_spell_out_umlauts():
    assert svc._slug("Einverständniserklärung Straße") == "einverstaendniserklaerung-strasse"
    assert svc._slug("Pachtvertrag – Garten Nr. 7") == "pachtvertrag-garten-nr-7"


async def test_declined_and_unknown_requests(client, admin_user, fake_docuseal):
    await _enable()
    member_id = await _member()
    document_id = await _document({"Name": "full_name"})
    await web_login(client)
    await client.post(f"/signatures/members/{member_id}/send", data={"document_id": document_id})
    (request,) = await _requests()

    unknown = _completed("no-such-request", {"Name": "x"}, submission_id="12345")
    assert (await client.post("/api/v1/signatures/webhook/docuseal", content=unknown, headers=_signed(unknown))).status_code == 200

    body = json.dumps({"event_type": "form.declined", "data": {"external_id": request.id}}).encode()
    assert (await client.post("/api/v1/signatures/webhook/docuseal", content=body, headers=_signed(body))).status_code == 200
    assert (await _requests())[0].status == S.DECLINED


async def test_member_only_document_isnt_offered_to_applicants(client, admin_user, fake_docuseal):
    await _enable()
    document_id = await _document({"Name": "full_name"}, audience=SignatureAudience.MEMBER)
    async with AsyncSessionLocal() as db:
        applicant = Applicant(email="neu@example.com", first_name="Nina", last_name="Neu")
        db.add(applicant)
        await db.commit()
    await web_login(client)
    response = await client.post(f"/signatures/applicants/{applicant.id}/send", data={"document_id": document_id})
    assert "signature_error=signatures.errors.document_not_offered" in response.headers["location"]
    assert not fake_docuseal and not await _requests()


# -- an applicant: values wait for "Assign a parcel" ---------------------------------------

async def test_applicant_values_go_into_the_new_member_at_handover(client, admin_user, fake_docuseal):
    await _enable()
    document_id = await _document(
        {"Name": "full_name", "Straße": "street", "PLZ": "postal_code", "Ort": "city", "Geburtsdatum": "date_of_birth"},
        consent=True,
    )
    async with AsyncSessionLocal() as db:
        parcel = Parcel(plot_number="7", status=ParcelStatus.TERMINATED)
        applicant = Applicant(email="nina@example.com", first_name="Nina", last_name="Neu")
        db.add_all([parcel, applicant])
        await db.commit()
        parcel_id, applicant_id = parcel.id, applicant.id

    await web_login(client)
    await client.post(f"/signatures/applicants/{applicant_id}/send", data={"document_id": document_id})
    assert fake_docuseal[0]["values"] == {"Name": "Nina Neu"} and fake_docuseal[0]["email"] == "nina@example.com"
    (request,) = await _requests()
    body = _completed(request.id, {"Name": "Nina Neu", "Straße": "Rosenweg 3", "PLZ": "04157", "Ort": "Leipzig",
                                   "Geburtsdatum": "1985-02-03"})
    assert (await client.post("/api/v1/signatures/webhook/docuseal", content=body, headers=_signed(body))).status_code == 200

    page = await client.get(f"/applicants/{applicant_id}")
    assert "From signed documents" in page.text and "Rosenweg 3" in page.text
    preview = await client.get(f"/applicants/{applicant_id}/assign-parcel",
                               params={"parcel_id": parcel_id, "handover_date": date.today().isoformat()})
    assert "Rosenweg 3" in preview.text

    async with AsyncSessionLocal() as db:
        plan = await plan_handover(db, parcel_id=parcel_id, applicant_ids=[applicant_id], handover_date=date.today())
        (member,) = await hand_over_parcel(db, plan, acting_user=admin_user)
        member_id = member.id
    async with AsyncSessionLocal() as db:
        member = await db.get(Member, member_id)
        assert (member.street, member.postal_code, member.city) == ("Rosenweg 3", "04157", "Leipzig")
        assert member.date_of_birth == date(1985, 2, 3) and member.email_notifications is True
        moved = await db.get(SignatureRequest, request.id)
        assert moved.member_id == member_id and moved.applicant_id is None


async def test_deleting_an_applicant_deletes_their_signature_requests(admin_user, fake_docuseal):
    await _enable()
    document_id = await _document({"Name": "full_name"})
    async with AsyncSessionLocal() as db:
        applicant = Applicant(email="weg@example.com", first_name="Wim", last_name="Weg")
        db.add(applicant)
        await db.flush()
        db.add(SignatureRequest(document_id=document_id, applicant_id=applicant.id, email=applicant.email,
                                status=S.COMPLETED, returned_values=[{"field": "Straße", "value": "x", "source": "street"}]))
        await db.commit()
        await delete_applicant(db, applicant)
    assert not await _requests()


# -- admin setup and the API -----------------------------------------------------------------

async def test_admin_sets_up_a_document_from_a_template(client, admin_user, fake_docuseal):
    await _enable()
    await web_login(client)
    page = await client.get("/admin/signatures/documents/new", params={"template_id": "7"})
    assert page.status_code == 200 and "E-Mail" in page.text
    response = await client.post("/admin/signatures/documents/save", data={
        "template_id": "7", "name": "Email consent", "audience": "BOTH",
        "map_0": "full_name", "map_1": "iban",  # unknown source: dropped
        "sets_email_consent": "1",
    })
    assert response.status_code == 303
    async with AsyncSessionLocal() as db:
        (document,) = (await db.scalars(select(SignatureDocument))).all()
        assert document.field_map == {"Name": "full_name"} and document.sets_email_consent
    integrations = await client.get("/admin/integrations")
    assert "Email consent" in integrations.text and "/api/v1/signatures/webhook/docuseal" in integrations.text


async def test_api_lists_documents_and_a_members_requests(client, admin_user, fake_docuseal):
    await _enable()
    member_id = await _member()
    document_id = await _document({"Name": "full_name"})
    await web_login(client)
    await client.post(f"/signatures/members/{member_id}/send", data={"document_id": document_id})
    token = await login(client, "admin@example.com")
    documents = await client.get("/api/v1/signatures/documents", headers=auth_header(token))
    assert [d["name"] for d in documents.json()] == ["Email consent"]
    requests = await client.get("/api/v1/signatures/requests", params={"member_id": member_id}, headers=auth_header(token))
    assert requests.status_code == 200 and requests.json()[0]["status"] == "SENT"
    settings = await client.get("/api/v1/signatures", headers=auth_header(token))
    assert settings.status_code == 200 and API_TOKEN not in settings.text and SECRET not in settings.text


# -- processes: a checkbox ticked by a signature (part 2) --------------------------------

from app.models import ProcessEvent, ProcessEventKind, ProcessFieldKind as K, User  # noqa: E402
from app.services import processes as process_svc  # noqa: E402
from app.services.errors import ServiceError  # noqa: E402


async def _process(member_id, document_id, *, second_required=False):
    """Stage 1: 'Consent signed' (required checkbox, ticked by the document)
    and optionally a second required text field; stage 2: 'Done'."""
    async with AsyncSessionLocal() as db:
        admin = await db.scalar(select(User).where(User.email == "admin@example.com"))
        template = await process_svc.create_template(db, admin, name="New member", subject_kind="MEMBER")
        template = await process_svc.get_template(db, template.id)
        stage = await process_svc.add_stage(db, template, admin, name="Paperwork")
        template = await process_svc.get_template(db, template.id)
        await process_svc.add_field(db, template, stage.id, admin, kind="CHECKBOX", label="Consent signed",
                                    required=True, signature_document_id=document_id)
        if second_required:
            template = await process_svc.get_template(db, template.id)
            await process_svc.add_field(db, template, stage.id, admin, kind="TEXT", label="Key number", required=True)
        template = await process_svc.get_template(db, template.id)
        await process_svc.add_stage(db, template, admin, name="Done")
        process = await process_svc.start_process(db, admin, template_id=template.id, subject_id=member_id)
        field = next(f for f in process.stages[0].fields if f.label == "Consent signed")
        return process.id, field.id


async def test_only_checkboxes_can_be_ticked_by_a_signature(admin_user):
    document_id = await _document({"Name": "full_name"})
    async with AsyncSessionLocal() as db:
        template = await process_svc.create_template(db, admin_user, name="T", subject_kind="MEMBER")
        template = await process_svc.get_template(db, template.id)
        stage = await process_svc.add_stage(db, template, admin_user, name="S")
        template = await process_svc.get_template(db, template.id)
        text = await process_svc.add_field(db, template, stage.id, admin_user, kind="TEXT", label="x",
                                           signature_document_id=document_id)
        assert text.signature_document_id is None
        template = await process_svc.get_template(db, template.id)
        with pytest.raises(ServiceError):
            await process_svc.add_field(db, template, stage.id, admin_user, kind="CHECKBOX", label="y",
                                        signature_document_id="00000000-0000-0000-0000-000000000000")


async def test_signing_ticks_the_checkbox_and_moves_the_process_on(client, admin_user, fake_docuseal):
    await _enable()
    member_id = await _member()
    document_id = await _document({"Name": "full_name"}, consent=True)
    process_id, field_id = await _process(member_id, document_id)
    await web_login(client)

    page = await client.get(f"/processes/{process_id}")
    assert f"/signatures/process-fields/{field_id}/send" in page.text
    response = await client.post(f"/signatures/process-fields/{field_id}/send")
    assert response.status_code == 303 and response.headers["location"].startswith(f"/processes/{process_id}?signature_sent=1")
    (request,) = await _requests()
    assert request.process_field_id == field_id and request.member_id == member_id

    body = _completed(request.id, {"Name": "Max Muster"})
    assert (await client.post("/api/v1/signatures/webhook/docuseal", content=body, headers=_signed(body))).status_code == 200
    async with AsyncSessionLocal() as db:
        process = await process_svc.get_process(db, process_id)
        assert process.stages[0].fields[0].value_bool is True
        assert process.current_position == process.stages[1].position  # moved on to "Done"
        events = (await db.scalars(select(ProcessEvent).where(ProcessEvent.process_id == process_id)
                                   .order_by(ProcessEvent.created_at))).all()
        advanced = [e for e in events if e.kind == ProcessEventKind.ADVANCED]
        assert advanced and advanced[-1].user_id is None and advanced[-1].note == "✓ Email consent"


async def test_signing_ticks_but_waits_while_something_else_is_missing(client, admin_user, fake_docuseal):
    await _enable()
    member_id = await _member()
    document_id = await _document({"Name": "full_name"})
    process_id, field_id = await _process(member_id, document_id, second_required=True)
    await web_login(client)
    await client.post(f"/signatures/process-fields/{field_id}/send")
    (request,) = await _requests()
    body = _completed(request.id, {"Name": "Max Muster"})
    await client.post("/api/v1/signatures/webhook/docuseal", content=body, headers=_signed(body))
    async with AsyncSessionLocal() as db:
        process = await process_svc.get_process(db, process_id)
        assert process.stages[0].fields[0].value_bool is True
        assert process.current_position == process.stages[0].position  # "Key number" is still missing


async def test_process_checkbox_is_plain_while_the_module_is_off(client, admin_user):
    member_id = await _member()
    document_id = await _document({"Name": "full_name"})
    process_id, field_id = await _process(member_id, document_id)
    await web_login(client)
    page = await client.get(f"/processes/{process_id}")
    assert page.status_code == 200 and "/signatures/process-fields/" not in page.text
    assert (await client.post(f"/signatures/process-fields/{field_id}/send")).status_code == 404


# -- part 3: forms written as Markdown ------------------------------------------------------

from app.models import SignatureKind, SignatureSource  # noqa: E402
from app.pdf_chrome import OrgFooterContext  # noqa: E402
from app.signatures import markdown as M  # noqa: E402

CONSENT_MD = """# Einwilligung

Ich, {{full_name}}, wohnhaft {{street:8cm}}, {{postal_code}} {{city}}, willige ein.

{{date}} {{signature}}
"""
LEASE_MD = """# Pachtvertrag

Parzelle {{plot_number}}

{{#leaseholders}}
**Pächter:** {{full_name}}, geboren {{date_of_birth}}

{{signature}}
{{/leaseholders}}

Für den Verein: {{board_signature}}
"""


def _footer():
    return OrgFooterContext(club_name="KGV Test", address_lines=["Weg 1"], register_court=None, register_number=None,
                            bank_name=None, bank_iban=None, bank_bic=None, bank_account_owner=None, board_members=[])


async def test_markdown_render_places_fields_and_hides_slots():
    rendered = M.render_template("Pachtvertrag", LEASE_MD + "{{nonsense}}", _footer(), None, "en", slots=3)
    assert rendered.pdf.startswith(b"%PDF") and rendered.problems == ["Unknown placeholder {{nonsense}}"]
    keys = [(f["key"], f["slot"]) for f in rendered.layout if f["key"] != "label"]
    assert ("plot_number", None) in keys and ("board_signature", None) in keys
    assert [s for k, s in keys if k == "signature"] == [1, 2, 3]
    labels = [f["text"] for f in rendered.layout if f["key"] == "label" and f["slot"] == 1]
    assert "Pächter:" in labels and not any("PHTOKEN" in t for t in labels)
    for f in rendered.layout:
        assert 0 <= f["x"] < 1 and 0 <= f["y"] < 1 and f["w"] > 0 and f["h"] > 0
    # Stable for the same input; a text change changes it, a field change shows up as such.
    assert M.render_template("Pachtvertrag", LEASE_MD, _footer(), None, "en", slots=3).fingerprint == \
        M.render_template("Pachtvertrag", LEASE_MD, _footer(), None, "en", slots=3).fingerprint
    other = M.render_template("Pachtvertrag", LEASE_MD.replace("geboren {{date_of_birth}}", "x"), _footer(), None, "en", slots=3)
    assert M.field_changes(rendered.layout, other.layout)["removed"] == ["date_of_birth"]


CONFIRM = ("Ich habe den Vertrag vollständig gelesen und weiß, dass ich gemeinsam mit allen anderen Pächtern "
           "für die gesamte Pacht und alle weiteren Pflichten aus diesem Vertrag hafte.")


async def test_wrapped_slot_text_is_placed_line_by_line():
    """Issue #558: an anchor only covers a text run's first line."""
    note = "{{#leaseholders}}\n{{confirm}} " + CONFIRM + "\n\n{{signature}}\n{{/leaseholders}}\n"
    layout = M.render_template("L", note, _footer(), None, "de", slots=2).layout
    for slot in (1, 2):
        lines = [f for f in layout if f["key"] == "label" and f["slot"] == slot]
        assert len(lines) == 2 and " ".join(f["text"] for f in lines) == CONFIRM
        assert lines[0]["y"] < lines[1]["y"] and all(f["x"] + f["w"] < 1 for f in lines)
        (box,) = [f for f in layout if f["key"] == "confirm" and f["slot"] == slot]
        assert box["type"] == "checkbox" and box["x"] + box["w"] <= lines[0]["x"] + 0.001


async def test_every_leaseholder_block_keeps_its_own_text():
    """Issue #562: a second block's text was placed over the first one's."""
    note = ("{{#leaseholders}}\n\nAnschrift: {{street}}\n\n{{/leaseholders}}\n\nDazwischen.\n\n{{#leaseholders}}\n\n"
            "| Pächter | Unterschrift |\n|---|---|\n| {{full_name:5cm}} | {{signature:6cm}} |\n\n{{/leaseholders}}\n")
    rendered = M.render_template("L", note, _footer(), None, "en", slots=2)
    assert rendered.problems == []
    for slot in (1, 2):
        at = {f.get("text") or f["key"]: f for f in rendered.layout if f["slot"] == slot}
        assert set(at) == {"Anschrift:", "street", "Pächter", "Unterschrift", "full_name", "signature"}
        assert at["Anschrift:"]["y"] == at["street"]["y"] < at["Pächter"]["y"] == at["Unterschrift"]["y"] < at["signature"]["y"]
        assert at["Pächter"]["x"] < at["Unterschrift"]["x"]


async def test_slot_text_keeps_bold():
    """Issue #564: bold text and table headings were printed like any other text."""
    note = ("{{#leaseholders}}\n\n**Telefon:** {{phone}} oder so\n\n| Pächter |\n|---|\n| {{signature}} |\n\n"
            "{{/leaseholders}}\n")
    layout = M.render_template("L", note, _footer(), None, "en", slots=1).layout
    assert {f["text"]: f.get("bold", False) for f in layout if f["key"] == "label"} == {
        "Telefon:": True, "oder so": False, "Pächter": True}


async def test_gaps_after_short_values_are_closed():
    """Issue #566: every value kept the full width reserved in the form."""
    note = ("{{#leaseholders}}\n\n{{full_name}}, **geb. am** {{date_of_birth}} in {{city:4cm}}\n\n"
            "{{street}} und {{phone}}\n\n| {{full_name:5cm}} | {{signature}} |\n|---|---|\n| a | b |\n\n{{/leaseholders}}\n")
    layout = M.render_template("L", note, _footer(), None, "en", slots=1).layout
    values = {"full_name": "Anna Neu", "date_of_birth": "1980-03-04", "city": "Leipzig", "street": None, "signature": None}
    closed = M.close_gaps(layout, values)
    assert [f["key"] for f in closed] == [f["key"] for f in layout]
    first = sorted((f for f in closed if f["line"] == min(f["line"] for f in closed)), key=lambda f: f["x"])
    assert [f.get("text") or f["key"] for f in first] == ["full_name", ",", "geb. am", "date_of_birth", "in", "city"]
    for left, right in zip(first, first[1:]):
        assert -0.015 < right["x"] - left["x"] - left["w"] < 0.01  # next to each other
    assert 0.05 < first[0]["w"] < 0.12 and first[-1]["w"] > 0.18  # the last one keeps its room
    # Empty values keep their room, columns their place.
    before, after = ([f for f in items if f["line"] > first[0]["line"]] for items in (layout, closed))
    assert before == after
    assert M.close_gaps([{k: v for k, v in f.items() if k != "line"} for f in layout], values) == [
        {k: v for k, v in f.items() if k != "line"} for f in layout]  # a form uploaded earlier


async def test_slot_text_after_a_line_break_stays_on_its_line():
    note = "{{#leaseholders}}\n{{street:9cm}} {{city:8cm}}\nTelefon: {{phone}}\n{{signature}}\n{{/leaseholders}}\n"
    layout = M.render_template("L", note, _footer(), None, "en", slots=1).layout
    at = {f.get("text") or f["key"]: f for f in layout}
    assert at["Telefon:"]["y"] == at["phone"]["y"] > at["city"]["y"] and at["Telefon:"]["w"] > 0.05


async def test_leaseholder_block_in_a_table_or_indented_is_reported():
    for note, problem in (
            ("| A |\n|---|\n| {{#leaseholders}}{{signature}}{{/leaseholders}} |\n", "doesn't work inside a table"),
            ("    {{#leaseholders}}\n        {{signature}}\n    {{/leaseholders}}\n", "is indented")):
        (found,) = M.render_template("L", note, _footer(), None, "en", slots=1).problems
        assert problem in found


async def test_markdown_render_never_fetches_urls_from_the_note():
    """Security review: a note can't make the server fetch a URL (blind SSRF).
    The render's fetcher only serves data: URIs; a URL from the note is refused."""
    from weasyprint import HTML as RealHTML
    seen = {}

    class Spy(RealHTML):
        def __init__(self, *args, **kwargs):
            seen["fetcher"] = kwargs.get("url_fetcher")
            super().__init__(*args, **kwargs)

    original, M.HTML = M.HTML, Spy
    try:
        rendered = M.render_template("T", "![x](http://127.0.0.1:1/probe)\n\n{{signature}}", _footer(), None, "en")
    finally:
        M.HTML = original
    assert rendered.pdf.startswith(b"%PDF") and seen["fetcher"] is not None
    with pytest.raises(Exception):
        seen["fetcher"]("http://127.0.0.1:1/probe")


def _template_file(body=CONSENT_MD, name="einwilligung.md") -> str:
    """No cloud storage in tests: the form lives in the local templates folder."""
    svc.LOCAL_TEMPLATES_DIR.mkdir(parents=True, exist_ok=True)
    (svc.LOCAL_TEMPLATES_DIR / name).write_text(body, encoding="utf-8")
    return name


async def _markdown_document(client, template_file, **extra):
    response = await client.post("/admin/signatures/documents/markdown/save", data={
        "name": "Einwilligung", "template_file": template_file, "audience": "BOTH", "sets_email_consent": "1", **extra})
    assert response.status_code == 303, response.text
    return response.headers["location"].split("?")[0].rsplit("/", 1)[-1]


async def _upload(client, document_id):
    page = await client.get(f"/admin/signatures/documents/{document_id}")
    version = page.text.split('name="fingerprint" value="')[1].split('"')[0]
    pdf = await client.get(f"/admin/signatures/documents/{document_id}/master.pdf")
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF") and version in pdf.headers["content-disposition"]
    return await client.post(f"/admin/signatures/documents/{document_id}/uploaded",
                             data={"template_id": "7", "fingerprint": version})


async def test_markdown_document_upload_flow_and_hint(client, admin_user, fake_docuseal):
    await _enable()
    template_file = _template_file()
    await web_login(client)
    document_id = await _markdown_document(client, template_file)
    page = await client.get(f"/admin/signatures/documents/{document_id}")
    assert "Not uploaded to DocuSeal yet." in page.text
    assert (await _upload(client, document_id)).status_code == 303
    async with AsyncSessionLocal() as db:
        document = await db.get(SignatureDocument, document_id)
        assert document.source == SignatureSource.MARKDOWN and document.template_id == "7"
        assert {f["key"] for f in document.layout} >= {"full_name", "street", "signature", "date"}
    page = await client.get(f"/admin/signatures/documents/{document_id}")
    assert "Up to date" in page.text

    # The file changes: the card and the page say an upload is due; a stale confirmation is refused.
    _template_file(CONSENT_MD.replace("{{date}} ", "{{phone}} {{date}} "))
    integrations = await client.get("/admin/integrations")
    assert "upload needed" in integrations.text
    page = await client.get(f"/admin/signatures/documents/{document_id}")
    assert "The form has changed since the last upload." in page.text and "phone" in page.text
    stale = await client.post(f"/admin/signatures/documents/{document_id}/uploaded",
                              data={"template_id": "8", "fingerprint": "00000000"})
    assert stale.status_code == 409


async def test_markdown_page_preselects_the_uploaded_file_and_the_matching_template(
        client, admin_user, fake_docuseal, monkeypatch):
    await _enable()
    await web_login(client)
    document_id = await _markdown_document(client, _template_file())
    url = f"/admin/signatures/documents/{document_id}"
    version = (await client.get(url)).text.split('name="fingerprint" value="')[1].split('"')[0]

    async def list_templates(self):
        return [TemplateInfo(id="7", name="einwilligung-00000000", fields=[]),
                TemplateInfo(id="8", name=f"einwilligung-{version}", fields=[])]

    monkeypatch.setattr(DocuSealProvider, "list_templates", list_templates)
    page = await client.get(url)
    assert '<option value="8" selected>' in page.text and '<option value="7" selected>' not in page.text

    # Another file uploaded: preselected, and no PDF of the old one on offer until it's saved.
    response = await client.post("/admin/signatures/templates/upload", data={"document_id": document_id},
                                 files={"file": ("neu.md", CONSENT_MD.encode(), "text/markdown")})
    page = await client.get(response.headers["location"])
    assert '<option value="neu.md" selected>' in page.text
    assert "Save step 2 first." in page.text and "master.pdf" not in page.text
    # A name that isn't in the folder is ignored.
    page = await client.get(f"{url}?file=nope.md")
    assert '<option value="einwilligung.md" selected>' in page.text and "master.pdf" in page.text


async def test_markdown_send_copies_the_master_and_places_fields(client, admin_user, fake_docuseal):
    await _enable()
    member_id = await _member(street="Gartenweg 1")
    template_file = _template_file()
    await web_login(client)
    document_id = await _markdown_document(client, template_file)
    await _upload(client, document_id)
    response = await client.post(f"/signatures/members/{member_id}/send", data={"document_id": document_id})
    assert "signature_sent=1" in response.headers["location"]
    clone, configure, send = fake_docuseal[0], fake_docuseal[1], fake_docuseal[2]
    assert clone["clone"] == "7" and configure["configure"] == "77" and configure["roles"] == [("Signer", 0)]
    assert {f["name"] for f in configure["fields"]} >= {"full_name", "street", "signature"}
    (signer,) = send["signers"]
    assert signer["values"]["full_name"] == "Max Muster" and signer["values"]["street"] == "Gartenweg 1"
    (request,) = await _requests()
    assert request.provider_template_id == "77" and request.provider_submission_id == "950"
    assert signer["external_id"] == request.id

    body = _completed(request.id, {"full_name": "Max Muster", "city": "Leipzig"}, submission_id="950")
    assert (await client.post("/api/v1/signatures/webhook/docuseal", content=body, headers=_signed(body))).status_code == 200
    (request,) = await _requests()
    assert request.status == S.COMPLETED and {"archive": "77"} in fake_docuseal
    async with AsyncSessionLocal() as db:
        assert (await db.get(Member, member_id)).city == "Leipzig"  # empty field filled


async def test_markdown_with_board_waits_for_the_board(client, admin_user, fake_docuseal):
    await _enable()
    member_id = await _member()
    template_file = _template_file(CONSENT_MD + "\n{{board_signature}}\n")
    await web_login(client)
    document_id = await _markdown_document(client, template_file, board_signs="1")

    # No board address yet: refused.
    await _upload(client, document_id)
    response = await client.post(f"/signatures/members/{member_id}/send", data={"document_id": document_id})
    assert "signatures.errors.no_board_email" in response.headers["location"]
    async with AsyncSessionLocal() as db:
        db.add(ClubSetting(key="board_signing_email", value="vorstand@example.org", description="test"))
        await db.commit()

    await client.post(f"/signatures/members/{member_id}/send", data={"document_id": document_id})
    send = next(x for x in fake_docuseal if "send_signers" in x)
    configure = next(x for x in fake_docuseal if "configure" in x)
    assert configure["roles"] == [("Signer", 0), ("Board", 1)]
    assert [(s["role"], s["order"], s["email"]) for s in send["signers"]][1] == ("Board", 1, "vorstand@example.org")
    (request,) = await _requests()

    member_signed = _completed(request.id, {"full_name": "Max Muster"}, submission_id="950")
    await client.post("/api/v1/signatures/webhook/docuseal", content=member_signed, headers=_signed(member_signed))
    assert (await _requests())[0].status == S.SENT  # the board hasn't signed yet
    board_signed = json.dumps({"event_type": "form.completed", "data": {"external_id": f"{request.id}#board",
                                                                         "submission_id": 950}}).encode()
    await client.post("/api/v1/signatures/webhook/docuseal", content=board_signed, headers=_signed(board_signed))
    assert (await _requests())[0].status == S.SENT
    done = json.dumps({"event_type": "submission.completed", "data": {
        "id": 950, "submitters": [{"external_id": request.id}, {"external_id": f"{request.id}#board"}],
        "documents": [{"name": "x", "url": f"{BASE}/file/doc"}], "audit_log_url": f"{BASE}/file/log"}}).encode()
    await client.post("/api/v1/signatures/webhook/docuseal", content=done, headers=_signed(done))
    (request,) = await _requests()
    assert request.status == S.COMPLETED and len(request.files) == 2


async def test_markdown_form_uploaded_into_parcella_without_cloud(client, admin_user, fake_docuseal):
    await _enable()
    await web_login(client)
    response = await client.post("/admin/signatures/templates/upload",
                                 files={"file": ("Einverständnis Ä.md", CONSENT_MD.encode(), "text/markdown")})
    assert response.status_code == 303
    assert response.headers["location"].endswith("source=MARKDOWN&file=einverstaendnis-ae.md")
    assert (svc.LOCAL_TEMPLATES_DIR / "einverstaendnis-ae.md").read_text(encoding="utf-8") == CONSENT_MD
    page = await client.get("/admin/signatures/documents/new?source=MARKDOWN")
    assert "einverstaendnis-ae.md" in page.text and "No cloud storage is set up" in page.text
    integrations = await client.get("/admin/integrations")
    assert 'action="/admin/integrations/signatures/folder"' not in integrations.text  # no cloud, no results folder
    for name, content in (("evil.exe", b"MZ"), ("big.md", b"x" * (svc.MAX_TEMPLATE_BYTES + 1)), ("latin.md", b"\xff\xfe")):
        refused = await client.post("/admin/signatures/templates/upload", files={"file": (name, content, "text/plain")})
        assert refused.status_code == 400
    # Only a file from the folder can be picked; no path tricks.
    bad = await client.post("/admin/signatures/documents/markdown/save", data={
        "name": "X", "template_file": "../../../etc/passwd.md", "audience": "BOTH"})
    assert bad.status_code == 400
    assert await svc.read_template(None, "../einverstaendnis-ae.md") is None


async def test_markdown_form_read_from_any_cloud_folder(client, admin_user, fake_docuseal, monkeypatch):
    from app.cloud_storage import CloudFileEntry

    seen = []

    class FakeStorage:
        async def list_files(self, path):
            seen.append(path)
            return [CloudFileEntry("consent.md", False), CloudFileEntry("notes.txt", False),
                    CloudFileEntry("sub.md", True)]

        async def download_file(self, path, filename):
            seen.append(f"{path}/{filename}")
            return CONSENT_MD.encode()

        async def aclose(self):
            pass

    async def storage(db):
        return FakeStorage()

    monkeypatch.setattr(svc, "templates_storage", storage)
    await _enable()
    await web_login(client)
    response = await client.post("/admin/integrations/signatures/templates-folder", data={"relative_path": "/Board/Forms/"})
    assert response.status_code == 303
    assert (await client.post("/admin/integrations/signatures/templates-folder",
                              data={"relative_path": "../x"})).headers["location"].count("signatures_error")
    page = await client.get("/admin/signatures/documents/new?source=MARKDOWN")
    assert "consent.md" in page.text and "notes.txt" not in page.text and "sub.md" not in page.text
    document_id = await _markdown_document(client, "consent.md")
    page = await client.get(f"/admin/signatures/documents/{document_id}")
    assert "Not uploaded to DocuSeal yet." in page.text and "Board/Forms/consent.md" in seen


async def test_templates_folder_picked_by_browsing_the_cloud(client, admin_user, fake_docuseal, monkeypatch):
    from app.cloud_storage import CloudFileEntry

    class Listing:
        async def list_files(self, path):
            return [CloudFileEntry("Forms", True), CloudFileEntry("x.md", False)]

        async def aclose(self):
            pass

    async def provider(db):
        return Listing()

    monkeypatch.setattr("app.parcel_cloud_folders.get_cloud_storage_provider", provider)
    await _enable()
    async with AsyncSessionLocal() as db:
        db.add(ClubSetting(key="modul_cloud_storage", value="true", description="test"))
        await db.commit()
    await web_login(client)
    page = await client.get("/admin/integrations")
    assert "templates_pick=1" in page.text  # the Browse button
    page = await client.get("/admin/integrations?templates_pick=1&pick_path=Board#signatures")
    assert "pick_path=Board/Forms" in page.text and "x.md" not in page.text
    assert 'action="/admin/integrations/signatures/templates-folder"' in page.text
    page = await client.get("/admin/integrations?results_pick=1&pick_path=Board#signatures")
    assert "results_pick=1&pick_path=Board/Forms" in page.text
    assert 'action="/admin/integrations/signatures/folder"' in page.text


async def test_document_deleted_with_its_sendings(client, admin_user, fake_docuseal):
    await _enable()
    member_id = await _member()
    await web_login(client)
    unused = await _markdown_document(client, _template_file())
    used = await _markdown_document(client, _template_file(name="other.md"))
    await _upload(client, used)
    await client.post(f"/signatures/members/{member_id}/send", data={"document_id": used})
    (request,) = await _requests()
    local_copy = svc.LOCAL_DIR / request.id
    local_copy.mkdir(parents=True)
    (local_copy / "signed.pdf").write_bytes(b"%PDF")
    integrations = await client.get("/admin/integrations")
    assert f"/admin/signatures/documents/{unused}/delete" in integrations.text
    assert "with all its sendings (1)" in integrations.text

    for document_id in (unused, used):
        assert (await client.post(f"/admin/signatures/documents/{document_id}/delete")).status_code == 303
    async with AsyncSessionLocal() as db:
        assert await db.get(SignatureDocument, unused) is None and await db.get(SignatureDocument, used) is None
    assert await _requests() == [] and not local_copy.exists()
    # DocuSeal reporting on the deleted sending later is ignored, not an error.
    body = _completed(request.id, {"full_name": "Max Muster"}, submission_id="950")
    assert (await client.post("/api/v1/signatures/webhook/docuseal", content=body, headers=_signed(body))).status_code == 200


# -- part 3: leases (all leaseholders + the board, one contract) ---------------------------

from app.models import SignatureSigner, SignerRole  # noqa: E402

LEASE_NOTE = """# Pachtvertrag

Parzelle {{plot_number}}

{{#leaseholders}}
**Pächter:** {{full_name}}

Anschrift: {{street}}

{{signature}}
{{/leaseholders}}

Für den Verein: {{board_signature}}
"""


async def _lease_document(client, *, slots=3, note=LEASE_NOTE) -> str:
    template_file = _template_file(note, "pachtvertrag.md")
    response = await client.post("/admin/signatures/documents/markdown/save", data={
        "name": "Pachtvertrag", "template_file": template_file, "audience": "BOTH", "kind": "LEASE",
        "max_signers": str(slots), "board_signs": "1"})
    assert response.status_code == 303, response.text
    document_id = response.headers["location"].split("?")[0].rsplit("/", 1)[-1]
    assert (await _upload(client, document_id)).status_code == 303
    async with AsyncSessionLocal() as db:
        db.add(ClubSetting(key="board_signing_email", value="vorstand@example.org", description="test"))
        await db.commit()
    return document_id


async def _plot_with_tenants(n: int) -> tuple[str, list]:
    async with AsyncSessionLocal() as db:
        parcel = Parcel(plot_number="12")
        db.add(parcel)
        await db.flush()
        ids = []
        for i in range(n):
            member = Member(first_name=f"P{i + 1}", last_name="Pächter")
            db.add(member)
            await db.flush()
            db.add_all([MemberEmail(member_id=member.id, address=f"p{i + 1}@example.com", is_primary=True),
                        MemberParcel(member_id=member.id, parcel_id=parcel.id, is_invoice_address=i == 0)])
            ids.append(member.id)
        await db.commit()
        return parcel.id, ids


async def test_lease_from_the_plot_fills_exactly_n_slots_then_the_board(client, admin_user, fake_docuseal):
    await _enable()
    await web_login(client)
    document_id = await _lease_document(client, slots=3)
    parcel_id, member_ids = await _plot_with_tenants(2)

    page = await client.get(f"/parcels/{parcel_id}")
    assert 'id="lease"' in page.text and "Send lease for signature" in page.text
    response = await client.post(f"/signatures/parcels/{parcel_id}/lease", data={"document_id": document_id})
    assert "signature_sent=1" in response.headers["location"]

    configure = next(x for x in fake_docuseal if "configure" in x)
    assert configure["roles"] == [("Leaseholder 1", 0), ("Leaseholder 2", 0), ("Board", 1)]
    names = {f["name"] for f in configure["fields"]}
    assert {"full_name 1", "full_name 2", "signature 1", "signature 2", "board_signature", "plot_number"} <= names
    assert not any(n.endswith(" 3") for n in names)  # slot 3 stays blank paper
    plot = next(f for f in configure["fields"] if f["name"] == "plot_number")
    assert plot["readonly"] and plot["default_value"] == "12"
    assert any(f["readonly"] and f.get("default_value") == "Pächter:" for f in configure["fields"])
    send = next(x for x in fake_docuseal if "send_signers" in x)
    (request,) = await _requests()
    assert [(s["role"], s["order"], s["external_id"]) for s in send["signers"]] == [
        ("Leaseholder 1", 0, f"{request.id}#s1"), ("Leaseholder 2", 0, f"{request.id}#s2"),
        ("Board", 1, f"{request.id}#board")]
    assert send["signers"][1]["values"]["full_name 2"] == "P2 Pächter"

    def signed(position, values):
        return json.dumps({"event_type": "form.completed", "data": {
            "external_id": f"{request.id}#s{position}", "submission_id": 950,
            "values": [{"field": k, "value": v} for k, v in values.items()]}}).encode()

    for position, street in ((1, "Weg 1"), (2, "Weg 2")):
        body = signed(position, {f"street {position}": street})
        await client.post("/api/v1/signatures/webhook/docuseal", content=body, headers=_signed(body))
    async with AsyncSessionLocal() as db:
        signers = (await db.scalars(select(SignatureSigner).order_by(SignatureSigner.position))).all()
        assert [(s.role, s.status) for s in signers] == [
            (SignerRole.BOARD, S.SENT), (SignerRole.LEASEHOLDER, S.COMPLETED), (SignerRole.LEASEHOLDER, S.COMPLETED)]
        assert (await db.get(Member, member_ids[1])).street == "Weg 2"  # into the right person's record
    assert (await _requests())[0].status == S.SENT  # the board hasn't signed
    done = json.dumps({"event_type": "submission.completed", "data": {
        "id": 950, "submitters": [{"external_id": f"{request.id}#s1"}],
        "documents": [{"name": "x", "url": f"{BASE}/file/doc"}], "audit_log_url": f"{BASE}/file/log"}}).encode()
    await client.post("/api/v1/signatures/webhook/docuseal", content=done, headers=_signed(done))
    (request,) = await _requests()
    assert request.status == S.COMPLETED and len(request.files) == 2
    page = await client.get(f"/members/{member_ids[0]}")
    assert "Lease" in page.text and "Plot 12" in page.text


PLOT_NOTE = LEASE_NOTE.replace("{{plot_number}}", "{{plot_number}}, {{plot_area}} m², ab {{lease_start}}")


def _plot_fields(calls) -> dict:
    fields = [x for x in calls if "configure" in x][-1]["fields"]
    return {f["name"]: f["default_value"] for f in fields if f["name"] in M.PLOT_KEYS and f["readonly"]}


async def test_lease_prints_area_and_start_or_isnt_sent(client, admin_user, fake_docuseal):
    """Issue #556: a missing area, or a missing or ambiguous start, is refused instead of left blank."""
    await _enable()
    await web_login(client)
    document_id = await _lease_document(client, note=PLOT_NOTE)
    parcel_id, member_ids = await _plot_with_tenants(2)

    async def send(area, *starts) -> str:
        async with AsyncSessionLocal() as db:
            (await db.get(Parcel, parcel_id)).area_sqm = area
            for member_id, start in zip(member_ids, starts):
                (await db.scalar(select(MemberParcel).where(MemberParcel.member_id == member_id))).assigned_from = start
            await db.commit()
        response = await client.post(f"/signatures/parcels/{parcel_id}/lease", data={"document_id": document_id})
        return response.headers["location"]

    day, other = date(2026, 3, 1), date(2026, 4, 1)
    assert "signatures.errors.no_plot_area" in await send(None, day, day)
    assert "signatures.errors.no_lease_start" in await send(250, None, None)
    assert "signatures.errors.no_lease_start" in await send(250, day, other)
    assert "signatures.errors.no_lease_start" in await send(250, day, None)
    assert not await _requests() and not any("clone" in x for x in fake_docuseal)
    assert "signature_sent=1" in await send(1250.5, day, day)
    assert _plot_fields(fake_docuseal) == {"plot_number": "12", "plot_area": "1.250,50", "lease_start": "01.03.2026"}
    assert "signature_sent=1" in await send(250, day, day)
    assert _plot_fields(fake_docuseal)["plot_area"] == "250"


async def test_lease_start_is_the_handover_date(client, admin_user, fake_docuseal):
    await _enable()
    await web_login(client)
    document_id = await _lease_document(client, note=PLOT_NOTE)
    async with AsyncSessionLocal() as db:
        parcel = Parcel(plot_number="7", area_sqm=300, status=ParcelStatus.TERMINATED)
        anna = Applicant(email="anna@example.com", first_name="Anna", last_name="Neu")
        db.add_all([parcel, anna])
        await db.commit()
        parcel_id, anna_id = parcel.id, anna.id
    response = await client.post(f"/signatures/handover/{anna_id}/lease", data={
        "parcel_id": parcel_id, "handover_date": "2030-05-01", "document_id": document_id})
    assert "signature_sent=1" in response.headers["location"]
    assert _plot_fields(fake_docuseal) == {"plot_number": "7", "plot_area": "300", "lease_start": "01.05.2030"}


async def test_signature_stays_on_the_page_of_its_name():
    """Issue #568: a table row was split between two pages. Issue #574: so was
    the table, with one board member on each page."""
    table = ("\n\n| Name | Vorstand |\n|---|---|\n| {{board_name}} | {{board_signature}} |\n"
             "| {{board_name_2}} | {{board_signature_2}} |\n")
    for lines in range(20, 40):
        layout = M.render_template("L", "Zeile\n\n" * lines + table, _footer(), None, "en", slots=1).layout
        assert len(layout) == 4 and len({f["page"] for f in layout}) == 1, lines


async def test_heading_and_introduction_stay_with_their_text():
    """Issue #574: § 11 and its first sentence stood alone at the end of a page."""
    section = "\n\n## § 11 {{plot_number}}\n\nVereinbart wird {{lease_start}}:\n\n{{agreements}}\n"
    for lines in range(20, 40):
        layout = M.render_template("L", "Zeile\n\n" * lines + section, _footer(), None, "en", slots=1).layout
        assert len(layout) == 3 and len({f["page"] for f in layout}) == 1, lines


async def test_lease_prints_the_plots_agreements(client, admin_user, fake_docuseal):
    """Issue #568: they live on the plot; a lease only prints them."""
    await _enable()
    await web_login(client)
    document_id = await _lease_document(client)
    parcel_id, _ = await _plot_with_tenants(2)
    url = f"/signatures/parcels/{parcel_id}/lease"

    async def agree(text, **dates):
        async with AsyncSessionLocal() as db:
            await db.execute(delete(ParcelAgreement))
            db.add(ParcelAgreement(parcel_id=parcel_id, text=text, **{"valid_from": date.today(), **dates}))
            await db.commit()

    await agree("x")
    assert "don't print the special agreements" in unescape((await client.get(f"/parcels/{parcel_id}")).text)
    async with AsyncSessionLocal() as db:
        document = await db.get(SignatureDocument, document_id)
        document.layout = [*document.layout, *(
            f for f in M.render_template("L", "- {{agreements}}", _footer(), None, "en").layout)]
        await db.commit()
    assert "don't print the special agreements" not in unescape((await client.get(f"/parcels/{parcel_id}")).text)
    for too_long in ("\n".join(["Zeile"] * 9), "Der Kirschbaum darf bleiben. " * 40, "x" * 200):
        await agree(too_long)
        refused = await client.post(url, data={"document_id": document_id})
        assert "signatures.errors.agreements_too_long" in refused.headers["location"]
    assert not await _requests() and not any("clone" in x for x in fake_docuseal)

    await agree("Der <b>Kirschbaum</b> darf bleiben.\n\nKaution:\t 200 € ")
    assert "signature_sent=1" in (await client.post(url, data={"document_id": document_id})).headers["location"]
    (field,) = [f for f in fake_docuseal[-2]["fields"] if f["name"] == "agreements"]
    assert field["readonly"] and field["multiline"]
    assert field["default_value"] == "Der <b>Kirschbaum</b> darf bleiben.\n\nKaution: 200 €"

    end = date.today() + timedelta(days=90)
    await agree("Bis zum Frühjahr.", ended_on=end)
    await client.post(url, data={"document_id": document_id})
    assert _plot_fields(fake_docuseal)["agreements"] == f"Bis zum Frühjahr. (– {end:%d.%m.%Y})"
    await agree("Vorbei.", valid_from=date.today() - timedelta(days=9), ended_on=date.today())
    await client.post(url, data={"document_id": document_id})
    assert _plot_fields(fake_docuseal)["agreements"] == "None."


async def test_lease_prints_the_agreed_deposit(client, admin_user, fake_docuseal):
    """Issue #570: for an existing tenancy only the recorded amount, never a calculated guess."""
    await _enable()
    await web_login(client)
    document_id = await _lease_document(client, note=LEASE_NOTE + "\nKaution: {{deposit}}\n")
    parcel_id, _ = await _plot_with_tenants(2)
    url = f"/signatures/parcels/{parcel_id}/lease"
    async with AsyncSessionLocal() as db:
        db.add_all([ClubSetting(key="deposit_per_parcel", value="200.00"), ClubSetting(key="modul_deposits", value="true")])
        await db.commit()
    assert "signatures.errors.no_deposit" in (await client.post(url, data={"document_id": document_id})).headers["location"]
    assert not await _requests()
    await client.post(f"/parcels/{parcel_id}/deposits", data={"amount": "1250"})
    assert "signature_sent=1" in (await client.post(url, data={"document_id": document_id})).headers["location"]
    assert _plot_fields(fake_docuseal)["deposit"] == "1.250,00\xa0€"


async def test_plot_placeholders_are_reported_in_a_personal_form(client, admin_user, fake_docuseal):
    await _enable()
    await web_login(client)
    document_id = await _markdown_document(client, _template_file(CONSENT_MD + "\n{{lease_start}}\n"))
    page = await client.get(f"/admin/signatures/documents/{document_id}")
    assert "plot_number, plot_area, lease_start, deposit and agreements belong in leases only." in page.text


async def test_lease_refuses_more_leaseholders_than_slots(client, admin_user, fake_docuseal):
    await _enable()
    await web_login(client)
    document_id = await _lease_document(client, slots=2)
    parcel_id, _ = await _plot_with_tenants(3)
    response = await client.post(f"/signatures/parcels/{parcel_id}/lease", data={"document_id": document_id})
    assert "signatures.errors.too_many_leaseholders" in response.headers["location"]
    assert not any("send_signers" in x for x in fake_docuseal) and not await _requests()


async def test_lease_from_the_handover_reaches_the_new_members(client, admin_user, fake_docuseal):
    await _enable()
    await web_login(client)
    document_id = await _lease_document(client, slots=3)
    async with AsyncSessionLocal() as db:
        parcel = Parcel(plot_number="7", status=ParcelStatus.TERMINATED)
        anna = Applicant(email="anna@example.com", first_name="Anna", last_name="Neu")
        bernd = Applicant(email="bernd@example.com", first_name="Bernd", last_name="Neu")
        db.add_all([parcel, anna, bernd])
        await db.commit()
        parcel_id, anna_id, bernd_id = parcel.id, anna.id, bernd.id

    params = {"parcel_id": parcel_id, "handover_date": date.today().isoformat(), "co_applicant_ids": bernd_id}
    preview = await client.get(f"/applicants/{anna_id}/assign-parcel", params=params)
    assert f"/signatures/handover/{anna_id}/lease" in preview.text
    response = await client.post(f"/signatures/handover/{anna_id}/lease", data={**params, "document_id": document_id})
    assert "signature_sent=1" in response.headers["location"] and "assign-parcel" in response.headers["location"]
    send = next(x for x in fake_docuseal if "send_signers" in x)
    assert [s["email"] for s in send["signers"]] == ["anna@example.com", "bernd@example.com", "vorstand@example.org"]
    (request,) = await _requests()
    for position, street in ((1, "Rosenweg 3"), (2, "Rosenweg 3")):
        body = json.dumps({"event_type": "form.completed", "data": {
            "external_id": f"{request.id}#s{position}", "submission_id": 950,
            "values": [{"field": f"street {position}", "value": street}]}}).encode()
        await client.post("/api/v1/signatures/webhook/docuseal", content=body, headers=_signed(body))

    async with AsyncSessionLocal() as db:
        plan = await plan_handover(db, parcel_id=parcel_id, applicant_ids=[anna_id, bernd_id], handover_date=date.today())
        new_members = await hand_over_parcel(db, plan, acting_user=admin_user)
        member_ids = [m.id for m in new_members]
    async with AsyncSessionLocal() as db:
        for member_id in member_ids:
            assert (await db.get(Member, member_id)).street == "Rosenweg 3"
        signers = (await db.scalars(select(SignatureSigner).where(SignatureSigner.role == SignerRole.LEASEHOLDER))).all()
        assert sorted(s.member_id for s in signers) == sorted(member_ids) and all(s.applicant_id is None for s in signers)


async def test_handover_lease_download_needs_applicants_read(client, admin_user, fake_docuseal):
    """Security review: a lease sent at a handover carries applicants' data;
    a user without applicants read can't download it (members/plots read,
    which every user has, isn't enough)."""
    from app.auth import hash_password
    from app.models import User, UserRole
    await _enable()
    await web_login(client)
    document_id = await _lease_document(client, slots=2)
    async with AsyncSessionLocal() as db:
        parcel = Parcel(plot_number="7", status=ParcelStatus.TERMINATED)
        anna = Applicant(email="anna@example.com", first_name="Anna", last_name="Neu")
        db.add_all([parcel, anna])
        await db.commit()
        parcel_id, anna_id = parcel.id, anna.id
    await client.post(f"/signatures/handover/{anna_id}/lease", data={
        "parcel_id": parcel_id, "handover_date": date.today().isoformat(), "document_id": document_id})
    (request,) = await _requests()
    async with AsyncSessionLocal() as db:
        row = await db.get(SignatureRequest, request.id)
        row.files = [{"kind": "document", "storage": "LOCAL", "folder": None, "name": "x.pdf"}]
        db.add(User(email="reader@example.com", name="reader", password_hash=hash_password("testpasswort123"),
                    role=UserRole.READONLY))
        await db.commit()
    # A plot lease (members only) is governed by members read, which the reader has.
    parcel_id_2, _ = await _plot_with_tenants(1)
    await client.post(f"/signatures/parcels/{parcel_id_2}/lease", data={"document_id": document_id})
    plot_request = next(r for r in await _requests() if r.parcel_id == parcel_id_2)
    async with AsyncSessionLocal() as db:
        (await db.get(SignatureRequest, plot_request.id)).files = [
            {"kind": "document", "storage": "LOCAL", "folder": None, "name": "x.pdf"}]
        await db.commit()
    await client.get("/auth/logout")
    await web_login(client, "reader@example.com")
    assert (await client.get(f"/signatures/requests/{request.id}/files/0")).status_code == 403
    # Allowed through; the dummy file just doesn't exist.
    assert (await client.get(f"/signatures/requests/{plot_request.id}/files/0")).status_code == 404


# -- several board members on one document (issue #550) ------------------------------------

TWO_BOARD = "\n{{board_date}} {{board_signature}}\n\n{{board_date_2}} {{board_signature_2}}\n"


async def _board_addresses(value: str):
    async with AsyncSessionLocal() as db:
        await db.merge(ClubSetting(key="board_signing_email", value=value, description="test"))
        await db.commit()


async def test_board_places_must_be_numbered_without_gaps(client, admin_user, fake_docuseal):
    await _enable()
    await web_login(client)
    for body, ok in ((TWO_BOARD, True), ("{{board_signature}} {{board_signature_3}}", False),
                     ("{{board_signature}} {{board_date_2}}", False), ("{{board_signature}} {{board_name_2}}", False)):
        document_id = await _markdown_document(client, _template_file(CONSENT_MD + "\n" + body), board_signs="1")
        page = await client.get(f"/admin/signatures/documents/{document_id}")
        assert ("without gaps" not in page.text) is ok, body


async def test_sender_chooses_which_board_members_sign(client, admin_user, fake_docuseal):
    await _enable()
    member_id = await _member()
    await web_login(client)
    document_id = await _markdown_document(client, _template_file(CONSENT_MD + TWO_BOARD), board_signs="1")
    await _upload(client, document_id)

    async def send(*board_emails):
        response = await client.post(f"/signatures/members/{member_id}/send",
                                     data={"document_id": document_id, "board_emails": list(board_emails)})
        return response.headers["location"]

    await _board_addresses("a@example.org")
    assert "errors.too_few_board_emails" in await send()
    await _board_addresses("a@example.org, b@example.org; c@example.org")
    page = await client.get(f"/members/{member_id}")
    assert "Choose 2." in page.text and 'name="board_emails" value="c@example.org"' in page.text
    assert "errors.choose_board" in await send("a@example.org")
    # Only addresses from the setting, never one made up in the form.
    assert "errors.choose_board" in await send("a@example.org", "evil@example.com")
    assert not await _requests()

    assert "signature_sent=1" in await send("c@example.org", "a@example.org")
    configure = next(x for x in fake_docuseal if "configure" in x)
    assert configure["roles"] == [("Signer", 0), ("Board", 1), ("Board 2", 1)]
    fields = {f["name"]: (f["role"], f["type"]) for f in configure["fields"]}
    assert fields["board_signature"] == ("Board", "signature") and fields["board_date"] == ("Board", "date")
    assert fields["board_signature_2"] == ("Board 2", "signature") and fields["board_date_2"] == ("Board 2", "date")
    (request,) = await _requests()
    signers = next(x for x in fake_docuseal if "send_signers" in x)["signers"]
    assert [(s["email"], s["order"], s["external_id"]) for s in signers[1:]] == [
        ("a@example.org", 1, f"{request.id}#board"), ("c@example.org", 1, f"{request.id}#board2")]

    # The person and one board member signed: still waiting for the other.
    for body in (_completed(request.id, {}, submission_id="950"), _completed(f"{request.id}#board2", {}, submission_id="950")):
        await client.post("/api/v1/signatures/webhook/docuseal", content=body, headers=_signed(body))
    assert (await _requests())[0].status == S.SENT

    # As many addresses as places: nothing to choose.
    await _board_addresses("a@example.org b@example.org")
    assert "Who signs for the board?" not in (await client.get(f"/members/{member_id}")).text
    assert "signature_sent=1" in await send()


async def test_lease_and_process_ask_who_signs_for_the_board(client, admin_user, fake_docuseal):
    await _enable()
    await web_login(client)
    lease_id = await _lease_document(client)
    await _board_addresses("a@example.org, b@example.org")
    parcel_id, member_ids = await _plot_with_tenants(1)
    assert "Choose 1." in (await client.get(f"/parcels/{parcel_id}")).text
    url = f"/signatures/parcels/{parcel_id}/lease"
    response = await client.post(url, data={"document_id": lease_id})
    assert "errors.choose_board" in response.headers["location"]
    response = await client.post(url, data={"document_id": lease_id, "board_emails": "b@example.org"})
    assert "signature_sent=1" in response.headers["location"]
    async with AsyncSessionLocal() as db:
        board = (await db.scalars(select(SignatureSigner).where(SignatureSigner.role == SignerRole.BOARD))).all()
        assert [s.email for s in board] == ["b@example.org"]

    document_id = await _markdown_document(client, _template_file(CONSENT_MD + "\n{{board_signature}}\n"), board_signs="1")
    await _upload(client, document_id)
    process_id, field_id = await _process(member_ids[0], document_id)
    page = await client.get(f"/processes/{process_id}")
    assert f'name="board-{field_id}" value="a@example.org"' in page.text
    response = await client.post(f"/signatures/process-fields/{field_id}/send", data={f"board-{field_id}": "a@example.org"})
    assert "signature_sent=1" in response.headers["location"]


async def test_board_name_is_the_members_or_typed_by_the_signer(client, admin_user, fake_docuseal):
    """Issue #560: printed only if exactly one active member has the address, never guessed."""
    await _enable()
    await web_login(client)
    named = TWO_BOARD.replace("{{board_date}}", "{{board_date}} {{board_name}}").replace(
        "{{board_date_2}}", "{{board_date_2}} {{board_name_2}}")
    member_id = await _member()
    form_id = await _markdown_document(client, _template_file(CONSENT_MD + named), board_signs="1")
    await _upload(client, form_id)
    lease_id = await _lease_document(client, note=LEASE_NOTE + named.replace("{{board_signature}}", ""))
    async with AsyncSessionLocal() as db:
        parcel_id = (await db.scalar(select(Parcel))).id
        for first_name, address, until in (("Petra", "Petra@example.org", None), ("Old", "petra@example.org", date(2020, 1, 1)),
                                           ("Uwe", "shared@example.org", None), ("Ute", "shared@example.org", None)):
            member = Member(first_name=first_name, last_name="Vorstand", member_until=until)
            db.add(member)
            await db.flush()
            db.add(MemberEmail(member_id=member.id, address=address, is_primary=True))
        await db.commit()

    for second in ("shared@example.org", "nobody@example.org"):
        await _board_addresses(f"petra@example.org, {second}")
        for url, document_id in ((f"/signatures/members/{member_id}/send", form_id),
                                 (f"/signatures/parcels/{parcel_id}/lease", lease_id)):
            response = await client.post(url, data={"document_id": document_id})
            assert "signature_sent=1" in response.headers["location"]
            fields = {f["name"]: f for f in [x for x in fake_docuseal if "configure" in x][-1]["fields"]}
            first, other = fields["board_name"], fields["board_name_2"]
            assert (first["role"], first["readonly"], first["default_value"]) == ("Board", True, "Petra Vorstand")
            assert (other["role"], other["readonly"], other["required"]) == ("Board 2", False, True)
            assert "default_value" not in other


# -- a request must not hang on "Sent" when a webhook is missing (issue #552) ---------

def _submission_api(monkeypatch, data, status_code=200):
    async def request(self, method, path, **kwargs):
        if status_code != 200:
            raise SignatureError(f"DocuSeal returned HTTP {status_code}")
        if path.endswith("/documents"):
            return httpx.Response(200, json={"documents": [{"name": "x", "url": f"{BASE}/file/doc"}]})
        assert (method, path) == ("GET", "/api/submissions/950")
        return httpx.Response(200, json={"id": 950, "audit_log_url": f"{BASE}/file/log", **data})

    monkeypatch.setattr(DocuSealProvider, "_request", request)


async def _sent_with_board(client) -> tuple:
    await _enable()
    async with AsyncSessionLocal() as db:
        db.add(ClubSetting(key="board_signing_email", value="vorstand@example.org", description="test"))
        await db.commit()
    member_id = await _member()
    await web_login(client)
    document_id = await _markdown_document(client, _template_file(CONSENT_MD + "\n{{board_signature}}\n"), board_signs="1")
    await _upload(client, document_id)
    await client.post(f"/signatures/members/{member_id}/send", data={"document_id": document_id})
    (request,) = await _requests()
    assert request.status == S.SENT
    return member_id, request.id


async def test_boards_signature_completes_without_submission_completed(client, admin_user, fake_docuseal):
    _, request_id = await _sent_with_board(client)

    async def signed(external_id, status):
        body = json.dumps({"event_type": "form.completed", "data": {
            "external_id": external_id, "submission_id": 950, "submission": {"id": 950, "status": status},
            "documents": [{"name": "x", "url": f"{BASE}/file/doc"}], "audit_log_url": f"{BASE}/file/log"}}).encode()
        await client.post("/api/v1/signatures/webhook/docuseal", content=body, headers=_signed(body))
        return (await _requests())[0]

    assert (await signed(request_id, "pending")).status == S.SENT
    assert (await signed(f"{request_id}#board", "pending")).status == S.SENT  # another board member still signs
    request = await signed(f"{request_id}#board2", "completed")
    assert request.status == S.COMPLETED and len(request.files) == 2


async def test_check_status_recovers_a_request_whose_webhooks_never_came(
        client, admin_user, fake_docuseal, monkeypatch):
    member_id, request_id = await _sent_with_board(client)
    url = f"/signatures/requests/{request_id}/check"
    assert url in (await client.get(f"/members/{member_id}")).text
    main = {"external_id": request_id, "completed_at": "2026-12-30T12:00:00Z",
            "values": [{"field": "city", "value": "Leipzig"}]}
    board = {"external_id": f"{request_id}#board", "completed_at": None}

    _submission_api(monkeypatch, {}, status_code=500)
    assert "signatures.errors.check_failed" in (await client.post(url)).headers["location"]

    _submission_api(monkeypatch, {"status": "pending", "submitters": [main, board]})
    response = await client.post(url)
    assert response.headers["location"] == f"/members/{member_id}?signature_open=1#signatures"
    assert "not everyone has signed yet" in (await client.get(response.headers["location"])).text
    assert (await _requests())[0].status == S.SENT

    _submission_api(monkeypatch, {"status": "completed", "submitters": [
        main, {**board, "completed_at": "2026-12-30T13:00:00Z"}]})
    assert "signature_saved=1" in (await client.post(url)).headers["location"]
    (request,) = await _requests()
    assert request.status == S.COMPLETED and [f["kind"] for f in request.files] == ["document", "audit_log"]
    async with AsyncSessionLocal() as db:
        assert (await db.get(Member, member_id)).city == "Leipzig"  # what the member entered came back
    assert url not in (await client.get(f"/members/{member_id}")).text


async def test_check_status_reports_a_declined_request(client, admin_user, fake_docuseal, monkeypatch):
    _, request_id = await _sent_with_board(client)
    _submission_api(monkeypatch, {"status": "declined", "submitters": [
        {"external_id": request_id, "completed_at": "2026-12-30T12:00:00Z", "values": []},
        {"external_id": f"{request_id}#board", "declined_at": "2026-12-30T13:00:00Z"}]})
    await client.post(f"/signatures/requests/{request_id}/check")
    assert (await _requests())[0].status == S.DECLINED and {"archive": "77"} in fake_docuseal


async def test_check_status_recovers_a_lease_and_needs_write_access(client, admin_user, fake_docuseal, monkeypatch):
    await _enable()
    await web_login(client)
    document_id = await _lease_document(client, slots=3)
    parcel_id, member_ids = await _plot_with_tenants(2)
    await client.post(f"/signatures/parcels/{parcel_id}/lease", data={"document_id": document_id})
    (request,) = await _requests()
    url = f"/signatures/requests/{request.id}/check"
    assert url in (await client.get(f"/parcels/{parcel_id}")).text
    at = {"completed_at": "2026-12-30T12:00:00Z"}
    _submission_api(monkeypatch, {"status": "completed", "submitters": [
        {"external_id": f"{request.id}#s1", "values": [{"field": "street 1", "value": "Weg 1"}], **at},
        {"external_id": f"{request.id}#s2", "values": [{"field": "street 2", "value": "Weg 2"}], **at},
        {"external_id": f"{request.id}#board", **at}]})
    client.cookies.clear()
    assert (await client.post(url)).status_code in (302, 303, 401, 403)
    assert (await _requests())[0].status == S.SENT
    await web_login(client)
    assert (await client.post(url)).headers["location"] == f"/parcels/{parcel_id}?signature_saved=1#lease"
    assert (await _requests())[0].status == S.COMPLETED
    async with AsyncSessionLocal() as db:
        assert [(await db.get(Member, m)).street for m in member_ids] == ["Weg 1", "Weg 2"]


# -- each leaseholder for themselves (issue #558) ------------------------------------------

async def test_docuseal_requires_checkboxes_and_what_it_is_told_to(monkeypatch):
    sent = {}

    async def request(self, method, path, **kw):
        sent.update(kw.get("json") or {})
        return httpx.Response(200, json={"documents": [{"uuid": "d"}]})

    monkeypatch.setattr(DocuSealProvider, "_request", request)
    provider = DocuSealProvider(BASE, API_TOKEN, SECRET)
    spot = {"role": "A", "page": 0, "x": 0, "y": 0, "w": 1, "h": 1}
    await provider.configure_template("7", [("A", 0)], [
        {"name": "confirm", "type": "checkbox", **spot}, {"name": "signature", "type": "signature", **spot},
        {"name": "phone", "type": "text", "required": True, **spot}, {"name": "city", "type": "text", **spot},
        {"name": "date", "type": "date", **spot},
        {"name": "agreements", "type": "text", "multiline": True, "readonly": True, "required": False, **spot},
        {"name": "label 1.1", "type": "text", "label": True, "bold": True, "readonly": True, "required": False, **spot},
        {"name": "label 1.2", "type": "text", "label": True, "bold": False, "readonly": True, "required": False, **spot}])
    await provider.aclose()
    assert {f["name"]: f["required"] for f in sent["template"]["fields"]} == {
        "confirm": True, "signature": True, "phone": True, "city": False, "date": False,
        "label 1.1": False, "label 1.2": False, "agreements": False}
    assert {f["name"]: f["preferences"] for f in sent["template"]["fields"] if "preferences" in f} == {
        "date": {"format": "DD.MM.YYYY"}, "agreements": {"font_size": 11, "valign": "top"},
        "label 1.1": {"font_size": 11, "font_type": "bold"}, "label 1.2": {"font_size": 11}}


async def test_lease_needs_phone_confirmation_and_an_address_per_person(client, admin_user, fake_docuseal):
    note = LEASE_NOTE.replace("{{signature}}", "{{phone}}\n\n{{confirm}} Gelesen.\n\n{{signature}}")
    await _enable()
    await web_login(client)
    document_id = await _lease_document(client, note=note)
    parcel_id, member_ids = await _plot_with_tenants(2)

    async def set_address(address):
        async with AsyncSessionLocal() as db:
            (await db.scalar(select(MemberEmail).where(MemberEmail.member_id == member_ids[1]))).address = address
            await db.commit()
        response = await client.post(f"/signatures/parcels/{parcel_id}/lease", data={"document_id": document_id})
        return response.headers["location"]

    assert "signatures.errors.shared_email" in await set_address("P1@example.com")
    assert not await _requests() and not any("clone" in x for x in fake_docuseal)
    assert "signature_sent=1" in await set_address("p2@example.com")
    fields = {f["name"]: f for f in next(x for x in fake_docuseal if "configure" in x)["fields"]}
    for k in (1, 2):
        assert fields[f"phone {k}"]["required"] and fields[f"confirm {k}"]["type"] == "checkbox"
        assert fields[f"confirm {k}"]["role"] == f"Leaseholder {k}"
    signers = next(x for x in fake_docuseal if "send_signers" in x)["signers"]
    assert not any(name.startswith("confirm") for s in signers for name in s.get("values", {}))  # never pre-ticked


async def test_confirmation_outside_the_leaseholder_block_is_reported(client, admin_user, fake_docuseal):
    await _enable()
    await web_login(client)
    response = await client.post("/admin/signatures/documents/markdown/save", data={
        "name": "L", "template_file": _template_file(LEASE_NOTE + "\n{{confirm}} Gelesen.\n"), "audience": "BOTH",
        "kind": "LEASE", "max_signers": "2", "board_signs": "1"})
    page = await client.get(response.headers["location"])
    assert "otherwise only the first leaseholder confirms" in page.text
