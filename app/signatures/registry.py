"""Which signing service is active -- one at a time, through the shared
ProviderRegistry (app/provider_registry.py): the ClubSetting
`signature_provider` holds the type, fields live in
`signature_<type>_<field>` (secrets encrypted).

Adding a service: a SignatureProvider subclass in app/signatures/, one
entry below, and its `signatures.providers.<type>.*` translations.
"""
from typing import Optional

from sqlalchemy.ext.asyncio import AsyncSession

from app.provider_registry import ProviderRegistry
from app.signatures.base import SignatureProvider
from app.signatures.docuseal import DocuSealProvider

SIGNATURES = ProviderRegistry(
    active_key="signature_provider", setting_prefix="signature", i18n_prefix="signatures.providers",
    providers=(DocuSealProvider,), label="signing service",
)


async def get_signature_provider(db: AsyncSession) -> Optional[SignatureProvider]:
    """The active, fully configured signing service, or None."""
    return await SIGNATURES.get_active(db)
