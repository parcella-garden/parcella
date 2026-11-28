"""DocuSeal (https://www.docuseal.com), checked against the open-source
Community Edition (ADR 0149). Templates are built in DocuSeal's own editor
(creating them through the API is a Pro feature); Parcella lists them,
sends a template prefilled to one signer and files the result.

API: header `X-Auth-Token`; GET /api/templates, GET /api/templates/{id},
POST /api/submissions (answers with the list of signers),
GET /api/submissions/{id}/documents. Webhooks are set up in DocuSeal under
Settings -> Webhooks and signed with `X-Docuseal-Signature:
<unix ts>.<hex HMAC-SHA256(secret, "<ts>.<raw body>")>`, the secret being
the whole `whsec_...` string (lib/webhook_urls/signatures.rb).
"""
import hashlib
import hmac
import time
from typing import Dict, List, Mapping, Optional
from urllib.parse import urlsplit

import httpx

from app.provider_registry import ConfigField
from app.signatures.base import SignatureError, SignatureEvent, SignatureProvider, TemplateInfo

SIGNATURE_HEADER = "x-docuseal-signature"
# Same window as DocuSeal's own verify(): five minutes either way.
TOLERANCE_SECONDS = 5 * 60
# Field types the signer fills in but that carry no member data.
_NON_DATA_TYPES = {"signature", "initials", "stamp", "image", "file", "payment", "heading", "verification", "kba"}


class DocuSealProvider(SignatureProvider):
    type = "docuseal"
    label = "DocuSeal"
    config_fields = [
        ConfigField("base_url", kind="url", required=True, placeholder="https://sign.example.org"),
        ConfigField("api_token", kind="secret", required=True, hint=True),
        ConfigField("webhook_secret", kind="secret", required=True, hint=True),
    ]

    def __init__(self, base_url: str, api_token: str, webhook_secret: str, client: Optional[httpx.AsyncClient] = None):
        self.base_url = base_url.rstrip("/")
        self.api_token = api_token
        self.webhook_secret = webhook_secret
        self._client = client
        self._owns_client = client is None

    @classmethod
    async def build(cls, config: dict, db) -> "DocuSealProvider":
        return cls(config["base_url"], config["api_token"], config["webhook_secret"])

    # -- HTTP ------------------------------------------------------------

    async def _get_client(self) -> httpx.AsyncClient:
        if self._client is None:
            self._client = httpx.AsyncClient(timeout=20.0)
        return self._client

    async def aclose(self) -> None:
        if self._owns_client and self._client is not None:
            await self._client.aclose()
            self._client = None

    async def _request(self, method: str, path: str, **kwargs) -> httpx.Response:
        client = await self._get_client()
        try:
            response = await client.request(
                method, f"{self.base_url}{path}", headers={"X-Auth-Token": self.api_token}, **kwargs,
            )
        except httpx.HTTPError as e:
            raise SignatureError(f"Could not reach DocuSeal: {e.__class__.__name__}") from e
        if response.status_code in (401, 403):
            raise SignatureError(f"DocuSeal rejected the API token (HTTP {response.status_code}).")
        if response.status_code >= 400:
            raise SignatureError(f"DocuSeal returned HTTP {response.status_code}: {response.text[:200]}")
        return response

    @staticmethod
    def _json(response: httpx.Response):
        try:
            return response.json()
        except ValueError as e:
            raise SignatureError("DocuSeal sent an answer that isn't JSON.") from e

    # -- templates ---------------------------------------------------------

    @staticmethod
    def _template(raw: dict) -> TemplateInfo:
        names: List[str] = []
        for f in raw.get("fields") or []:
            name = (f.get("name") or "").strip()
            if name and f.get("type") not in _NON_DATA_TYPES and name not in names:
                names.append(name)
        return TemplateInfo(id=str(raw.get("id")), name=raw.get("name") or f"#{raw.get('id')}", fields=names)

    async def test_connection(self) -> None:
        await self._request("GET", "/api/templates", params={"limit": 1})

    async def list_templates(self) -> List[TemplateInfo]:
        data = self._json(await self._request("GET", "/api/templates", params={"limit": 100}))
        items = data.get("data", []) if isinstance(data, dict) else data
        return [self._template(t) for t in items or [] if not t.get("archived_at")]

    async def get_template(self, template_id: str) -> TemplateInfo:
        return self._template(self._json(await self._request("GET", f"/api/templates/{template_id}")))

    # -- sending -------------------------------------------------------------

    async def send(
        self, template_id: str, *, email: str, name: Optional[str], values: Dict[str, str], request_id: str,
    ) -> str:
        submitter = {"email": email, "external_id": request_id, "values": values}
        if name:
            submitter["name"] = name
        data = self._json(await self._request("POST", "/api/submissions", json={
            "template_id": int(template_id) if str(template_id).isdigit() else template_id,
            "send_email": True,
            "submitters": [submitter],
        }))
        signers = data if isinstance(data, list) else data.get("submitters", [])
        if not signers or signers[0].get("submission_id") is None:
            raise SignatureError("DocuSeal didn't return a submission.")
        return str(signers[0]["submission_id"])

    # -- webhooks --------------------------------------------------------------

    def verify_webhook(self, headers: Mapping[str, str], body: bytes, now: Optional[float] = None) -> bool:
        header = headers.get(SIGNATURE_HEADER) or ""
        timestamp, _, signature = header.partition(".")
        if not timestamp.isdigit() or not signature or not self.webhook_secret:
            return False
        if abs((now if now is not None else time.time()) - int(timestamp)) > TOLERANCE_SECONDS:
            return False
        expected = hmac.new(
            self.webhook_secret.encode(), timestamp.encode() + b"." + body, hashlib.sha256,
        ).hexdigest()
        return hmac.compare_digest(expected, signature)

    def parse_webhook(self, payload: dict) -> Optional[SignatureEvent]:
        event_type = payload.get("event_type")
        data = payload.get("data") or {}
        if event_type in ("form.completed", "form.declined"):
            submission = data.get("submission") or {}
            downloads = [("document", d["url"]) for d in data.get("documents") or [] if d.get("url")]
            if data.get("audit_log_url"):
                downloads.append(("audit_log", data["audit_log_url"]))
            values = {
                str(v.get("field")): "" if v.get("value") is None else str(v.get("value"))
                for v in data.get("values") or [] if v.get("field") and not isinstance(v.get("value"), (list, dict))
            }
            return SignatureEvent(
                kind="completed" if event_type == "form.completed" else "declined",
                request_id=data.get("external_id"),
                submission_id=str(data.get("submission_id") or submission.get("id") or "") or None,
                values=values if event_type == "form.completed" else {},
                downloads=downloads if event_type == "form.completed" else [],
            )
        if event_type == "submission.expired":
            signers = data.get("submitters") or []
            return SignatureEvent(
                kind="expired",
                request_id=next((s.get("external_id") for s in signers if s.get("external_id")), None),
                submission_id=str(data.get("id")) if data.get("id") is not None else None,
            )
        return None

    # -- files -------------------------------------------------------------------

    async def download(self, url: str) -> bytes:
        # Only from DocuSeal itself (same host as the configured address):
        # the webhook is verified, but a link to anywhere else is never
        # fetched. The links are signed and need no API token, so none is sent.
        parts, own = urlsplit(url), urlsplit(self.base_url)
        if parts.scheme not in ("http", "https") or parts.netloc.lower() != own.netloc.lower():
            raise SignatureError("Download link doesn't point to DocuSeal.")
        client = await self._get_client()
        try:
            response = await client.get(url, follow_redirects=True)
        except httpx.HTTPError as e:
            raise SignatureError(f"Could not download from DocuSeal: {e.__class__.__name__}") from e
        if response.status_code >= 400:
            raise SignatureError(f"DocuSeal returned HTTP {response.status_code} for a download.")
        return response.content

    async def fresh_downloads(self, submission_id: str) -> List[tuple]:
        data = self._json(await self._request("GET", f"/api/submissions/{submission_id}/documents"))
        downloads = [("document", d["url"]) for d in data.get("documents") or [] if d.get("url")]
        submission = self._json(await self._request("GET", f"/api/submissions/{submission_id}"))
        if submission.get("audit_log_url"):
            downloads.append(("audit_log", submission["audit_log_url"]))
        return downloads
