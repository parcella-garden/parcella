"""Payment request for a deposit (issue #571, ADR 0166): a letter, not an
invoice -- no invoice number, no line items, no income. One copy per address,
like an invoice (issue #396)."""
from decimal import Decimal
from pathlib import Path
from typing import List, Optional

from markupsafe import Markup, escape
from weasyprint import HTML

from app.i18n import translate
from app.invoice_pdf import EXTRA_CSS
from app.l10n import format_money
from app.pdf_chrome import OrgFooterContext, org_footer_html, sender_line, wrap_document
from app.pdf_utils import data_uri_only_fetcher


def render_deposit_request_pdf(
    *, copies: List[dict], plot_number: str, reference: str, agreed: Decimal, received: Decimal, issued: str,
    footer_context: OrgFooterContext, logo_path: Optional[Path], region: str, currency: str, language: str,
) -> bytes:
    def t(key: str, **kwargs) -> Markup:
        return escape(translate(f"parcels.deposit.request.{key}", language, **kwargs))

    def money(amount: Decimal) -> str:
        return format_money(amount, region, currency)

    rows = [(t("agreed"), money(agreed))] + ([(t("received"), money(-received))] if received else [])
    bank = [(t("account_holder"), footer_context.bank_account_owner or footer_context.club_name),
            ("IBAN", footer_context.bank_iban), ("BIC", footer_context.bank_bic),
            (t("bank"), footer_context.bank_name), (t("reference"), reference)]
    body = Markup("").join(Markup("""
    <div class="invoice-block">
        <div class="meta-block">
            <div class="address-window">
                <div class="sender-line">{sender}</div>
                <div class="recipient">{names}<br>{address}</div>
            </div>
            <div class="din-info"><table class="invoice-meta"><tr><td>{date_label}</td><td>{issued}</td></tr></table></div>
        </div>
        <h1>{title}</h1>
        <p>{intro}</p>
        <table class="items"><tbody>{rows}</tbody>
            <tfoot><tr><td>{due_label}</td><td class="num">{due}</td></tr></tfoot></table>
        <p class="footer-text">{transfer}</p>
        <table class="items"><tbody>{bank}</tbody></table>
        <p class="footer-text">{closing}</p>
    </div>""").format(
        sender=sender_line(footer_context.club_name, footer_context.address_lines),
        names=copy["names"], address=copy["address"],
        date_label=translate("finances.pdf.date", language), issued=issued,
        title=t("title", plot_number=plot_number), intro=t("intro", plot_number=plot_number),
        rows=Markup("").join(Markup('<tr><td>{}</td><td class="num">{}</td></tr>').format(*row) for row in rows),
        due_label=t("due"), due=money(agreed - received), transfer=t("transfer"),
        bank=Markup("").join(Markup("<tr><td>{}</td><td><strong>{}</strong></td></tr>").format(*row) for row in bank if row[1]),
        closing=t("closing"),
    ) for copy in copies)
    html = wrap_document(str(body), footer_context.club_name, logo_path, org_footer_html(footer_context, language),
                         language, extra_css=EXTRA_CSS, din_marks=True)
    return HTML(string=html, url_fetcher=data_uri_only_fetcher()).write_pdf()
