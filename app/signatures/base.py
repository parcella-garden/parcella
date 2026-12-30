"""What Parcella needs from a signing service (ADR 0149). DocuSeal is the
first provider (app/signatures/docuseal.py); another service is one more
subclass and an entry in app/signatures/registry.py."""
from dataclasses import dataclass, field
from typing import Dict, List, Mapping, Optional

from app.provider_registry import ConfigField  # noqa: F401  (re-exported for providers)


class SignatureError(Exception):
    """The signing service couldn't be reached or refused a request. The
    message is safe to show to an admin (no credentials in it)."""


@dataclass
class TemplateInfo:
    id: str
    name: str
    # The fillable fields' names, in the order the template has them.
    fields: List[str] = field(default_factory=list)


@dataclass
class SignatureEvent:
    """A webhook, reduced to what Parcella acts on."""
    # "signed" (one signer is done), "completed" (everyone is), "declined", "expired"
    kind: str
    request_id: Optional[str]  # our SignatureRequest id (external_id), if the service sends it
    submission_id: Optional[str]
    values: Dict[str, str] = field(default_factory=dict)
    # (kind, url): kind is "document" or "audit_log".
    downloads: List[tuple] = field(default_factory=list)
    # Who signed, for "signed": "main" (the person the request is for) or "board".
    signer: Optional[str] = None
    # For "signed": the service says this was the last signature.
    all_signed: bool = False


class SignatureProvider:
    type: str = ""
    label: str = ""
    config_fields: list = []

    @classmethod
    async def build(cls, config: dict, db) -> "SignatureProvider":
        raise NotImplementedError

    async def test_connection(self) -> None:
        raise NotImplementedError

    async def list_templates(self) -> List[TemplateInfo]:
        raise NotImplementedError

    async def get_template(self, template_id: str) -> TemplateInfo:
        raise NotImplementedError

    async def send(
        self, template_id: str, *, email: str, name: Optional[str], values: Dict[str, str], request_id: str,
    ) -> str:
        """Sends the document for signing by email; returns the service's submission id."""
        raise NotImplementedError

    async def clone_template(self, template_id: str, name: str) -> str:
        """A copy of an uploaded master, for one sending (ADR 0150)."""
        raise NotImplementedError

    async def configure_template(self, template_id: str, roles: List[tuple], fields: List[dict]) -> None:
        """Sets the copy's signers (`roles`: [(name, order)]) and fields
        (`fields`: [{name, role, type, readonly, page, x, y, w, h}], positions
        as page fractions)."""
        raise NotImplementedError

    async def send_signers(self, template_id: str, signers: List[dict]) -> str:
        """Sends to several signers in order (`signers`: [{role, email, name,
        values, external_id, order}]); returns the submission id."""
        raise NotImplementedError

    async def archive_template(self, template_id: str) -> None:
        raise NotImplementedError

    def verify_webhook(self, headers: Mapping[str, str], body: bytes) -> bool:
        raise NotImplementedError

    def parse_webhook(self, payload: dict) -> Optional[SignatureEvent]:
        """None for events Parcella doesn't act on."""
        raise NotImplementedError

    async def submission_events(self, submission_id: str) -> List[SignatureEvent]:
        """Where a submission stands now, as the events its webhooks would
        have sent -- for when one never arrived."""
        raise NotImplementedError

    async def download(self, url: str) -> bytes:
        raise NotImplementedError

    async def fresh_downloads(self, submission_id: str) -> List[tuple]:
        """New download links, for when the webhook's have expired."""
        raise NotImplementedError

    async def aclose(self) -> None:
        """Releases network clients. Safe to call more than once."""
