"""Signature forms written as Markdown (issue #282 part 3, ADR 0150).

A note in the "signature templates" folder is rendered with the club
letterhead into a master PDF. Placeholders become empty boxes in it, and the
same render tells us where each box sits (WeasyPrint's `page.anchors`), as
page fractions -- the format DocuSeal wants. The admin uploads the PDF to the
signing service once per version; for each sending Parcella copies that
template and places the fields itself (app/services/signatures.py).

Placeholders: `{{first_name}}` ... (see PERSON_KEYS), optionally with a width,
`{{street:9cm}}`; `{{confirm}}` (a checkbox the signer must tick);
`{{signature}}`, `{{date}}`; for leases `{{plot_number}}`, `{{plot_area}}`
and `{{lease_start}}`;
`{{board_signature}}`, `{{board_date}}`, `{{board_name}}`, for further board members numbered
`{{board_signature_2}}`, `{{board_date_2}}` ...; and the leaseholder slot block
`{{#leaseholders}} ... {{/leaseholders}}`, repeated `slots` times, hidden in
the master: Parcella fills the slots it needs at send time, the rest stays
blank paper.
"""
import hashlib
import json
import re
from dataclasses import dataclass, field
from html import escape
from html.parser import HTMLParser
from pathlib import Path
from typing import List, Optional

from weasyprint import HTML

from app.announcement_utils import render_markdown_to_html
from app.i18n import translate
from app.pdf_chrome import OrgFooterContext, org_footer_html, page_css, wrap_document
from app.pdf_utils import data_uri_only_fetcher
from app.signatures.fields import SOURCE_KEYS

PERSON_KEYS = tuple(k for k in SOURCE_KEYS if k != "plot_numbers") + ("signature", "date", "confirm")
BOARD_KEYS = ("board_signature", "board_date", "board_name")  # + "_2" ... "_9", see board_place()
PLOT_KEYS = ("plot_number", "plot_area", "lease_start", "deposit", "agreements")  # leases only, read-only
ALL_KEYS = PERSON_KEYS + BOARD_KEYS + PLOT_KEYS
FIELD_TYPES = {"confirm": "checkbox", "signature": "signature", "board_signature": "signature",
               "date": "date", "board_date": "date",
               "date_of_birth": "date"}
DEFAULT_WIDTH = {"confirm": "0.45cm", "signature": "7cm", "board_signature": "7cm",
                 "date": "3.5cm", "board_date": "3.5cm",
                 "postal_code": "2.5cm", "date_of_birth": "3.5cm", "plot_number": "2.5cm",
                 "plot_area": "2.5cm", "lease_start": "3.5cm", "deposit": "2.2cm", "agreements": "100%"}
HEIGHT = {"signature": "2cm", "board_signature": "2cm", "confirm": "0.45cm", "agreements": "4.35cm"}
AGREEMENT_LINES = 8  # what fits into that height: DocuSeal's lines are 15 pt high

# DocuSeal's font against ours, measured: values 6 % narrower to 1.4 % wider, bold text 5 to 20 % narrower.
_FONT_RATIO, _BOLD_RATIO = 1.005, 0.95
_MARGIN = 0.002  # of the page's width: DocuSeal starts a value a little inside its box
_BOX_SLACK = 0.006  # of the page's width: room in a value's box, so that it never wraps

_PLACEHOLDER = re.compile(r"\{\{\s*([#/]?[a-z0-9_]+)\s*(?::\s*(\d+(?:\.\d+)?\s*(?:cm|mm)))?\s*\}\}")
_BOLD_TAGS = ("strong", "b", "th", "h1", "h2", "h3", "h4", "h5", "h6")
_INLINE_TAGS = ("span", "strong", "b", "em", "i", "u", "s", "del", "a", "code", "sub", "sup")
_BLOCK_OPEN, _BLOCK_CLOSE = "#leaseholders", "/leaseholders"
_BLOCK_MARKER = re.compile(r"(\{\{\s*[#/]leaseholders\s*\}\})")
_BOARD_KEY = re.compile(r"(board_signature|board_date|board_name)(?:_([2-9]))?")


def board_place(key: str) -> Optional[int]:
    """Which board member a placeholder belongs to: 1 for "board_date", 2 for
    "board_date_2"; None if it isn't the board's."""
    match = _BOARD_KEY.fullmatch(key)
    return int(match.group(2) or 1) if match else None


def _base(key: str) -> str:
    """"board_date_2" looks and behaves like "board_date"."""
    match = _BOARD_KEY.fullmatch(key)
    return match.group(1) if match else key

EXTRA_CSS = """
.ph { display: inline-block; height: 1.3em; border-bottom: 0.6pt dotted #9ca3af; vertical-align: bottom; }
.ph-signature { border-bottom: 0.8pt solid #374151; }
.slot { visibility: hidden; margin-bottom: 0.4cm; page-break-inside: avoid; }
"""
# Leases only: any change here makes every form that has it "upload needed".
LEASE_CSS = """
tr, table:has(.ph-signature) { page-break-inside: avoid; }
h1 + p, h2 + p, h3 + p, h4 + p { page-break-after: avoid; }
"""  # a signature stays with its name and the others', an introduction with its text


@dataclass
class Rendered:
    pdf: bytes
    layout: List[dict]
    fingerprint: str
    problems: List[str] = field(default_factory=list)


def _tokenize(markdown: str, scope: str, problems: List[str], counter: list) -> tuple[str, dict]:
    """Placeholders -> plain tokens that survive Markdown and the sanitizer."""
    tokens = {}

    def replace(match):
        key, width = match.group(1), match.group(2)
        if _base(key) not in ALL_KEYS:
            problems.append(f"Unknown placeholder {{{{{key}}}}}")
            return match.group(0)
        counter[0] += 1
        token = f"PHTOKEN{counter[0]}X"
        tokens[token] = {"key": key, "width": (width or DEFAULT_WIDTH.get(_base(key), "6cm")).replace(" ", ""), "scope": scope}
        return token

    return _PLACEHOLDER.sub(replace, markdown), tokens


def _spans(html: str, tokens: dict, suffix: str) -> str:
    for token, info in tokens.items():
        key = _base(info["key"])
        kind = "signature" if key in ("signature", "board_signature") else "field"
        border = {"confirm": ";border:0.8pt solid #374151", "agreements": ";border:none"}.get(key, "")
        span = (f'<span class="ph ph-{kind}" id="ph-{escape(token)}{suffix}" '
                f'style="width:{escape(info["width"])};height:{HEIGHT.get(key, "1.3em")}{border}"></span>')
        html = html.replace(token, span)
    return html


class _LabelWrapper(HTMLParser):
    """Wraps every visible text run of a leaseholder slot in a span with an
    id, so its position is known and it can be placed as read-only text for
    the slots actually used. Every word gets one too: an anchor only covers a
    run's first line, so wrapped text is put together again per line.
    `first`: labels this slot already has from earlier blocks. `runs`: the
    ids of fields and labels that follow each other in one paragraph or cell."""

    def __init__(self, slot: int, first: int):
        super().__init__(convert_charrefs=True)
        self.slot, self.first, self.out, self.labels = slot, first, [], []
        self.bold = 0  # open tags that print bold
        self.runs: List[List[str]] = [[]]

    def _end_run(self, tag):
        if tag not in _INLINE_TAGS:
            self.runs.append([])

    def handle_starttag(self, tag, attrs):
        self._end_run(tag)
        self.bold += tag in _BOLD_TAGS
        if (field_id := dict(attrs).get("id") or "").startswith("ph-"):
            self.runs[-1].append(field_id)
        self.out.append(self.get_starttag_text())

    def handle_startendtag(self, tag, attrs):
        self._end_run(tag)
        self.out.append(self.get_starttag_text())

    def handle_endtag(self, tag):
        self._end_run(tag)
        self.bold -= tag in _BOLD_TAGS
        self.out.append(f"</{tag}>")

    def handle_data(self, data):
        text = data.strip()
        if not text:
            self.out.append(escape(data))
            return
        label_id = f"lbl-{self.slot}-{self.first + len(self.labels)}"
        self.labels.append({"id": label_id, "text": text, "data": data, "bold": bool(self.bold)})
        self.runs[-1].append(label_id)
        words = (part if part.isspace() else f'<span id="{label_id}-w{i}">{escape(part)}</span>'
                 for i, part in enumerate(re.split(r"(\s+)", data)) if part)
        self.out.append(f'<span id="{label_id}">{"".join(words)}</span>')


def _label_lines(label: dict, anchors: dict) -> List[dict]:
    """A label as it was laid out: one entry per line."""
    words = [(anchors[key], word) for i, word in enumerate(re.split(r"(\s+)", label["data"]))
             if (key := f"{label['id']}-w{i}") in anchors]
    lines: List[list] = []
    for word in words:
        if lines and (lines[-1][0][0]["page"], lines[-1][0][0]["y"]) == (word[0]["page"], word[0]["y"]):
            lines[-1].append(word)
        else:
            lines.append([word])
    return [{"text": " ".join(word for _, word in line), **line[0][0],
             "w": round(line[-1][0]["x"] + line[-1][0]["w"] - line[0][0]["x"], 5)} for line in lines]


def _number_lines(runs: List[List[str]], placed: dict) -> None:
    """Marks what was printed on one line of a paragraph or cell, for close_gaps()."""
    number = 0
    for run in runs:
        number, previous = number + 1, None
        for item in (item for item_id in run for item in placed.get(item_id, [])):
            if previous and (item["page"] != previous["page"] or item["x"] <= previous["x"]):
                number += 1
            item["line"], previous = number, item


def _text_widths(texts: List[str]) -> List[float]:
    """Printed widths as a share of the page's width."""
    rows = "".join(f'<div><span id="t{i}" style="white-space:nowrap">{escape(text)}</span></div>'
                   for i, text in enumerate(texts))
    html_doc = f"<style>{page_css('en')}</style>{rows}"
    return [(box[2] - box[0]) / page.width
            for page in HTML(string=html_doc, url_fetcher=data_uri_only_fetcher()).render().pages
            for _, box in sorted(page.anchors.items(), key=lambda anchor: int(anchor[0][1:]))]


def agreements_fit(text: str, width: float) -> bool:
    """Whether DocuSeal can print `text` into the {{agreements}} box of that
    width (share of the page's). Its lines are laid out with our font, a
    little narrower to be on the safe side."""
    width = (width - _BOX_SLACK) / 1.02
    if max(_text_widths(text.split()), default=0) > width:
        return False  # a word wider than the box
    css = (f"{page_css('en')} @page {{ size: 21cm 500cm }} "
           f"#a {{ width: {width * 21:.3f}cm; line-height: 10pt; white-space: pre-wrap }}")
    document = HTML(string=f'<style>{css}</style><div id="a">{escape(text)}</div>',
                    url_fetcher=data_uri_only_fetcher()).render()
    x1, y1, x2, y2 = document.pages[0].anchors["a"]
    return len(document.pages) == 1 and round((y2 - y1) * 0.75 / 10) <= AGREEMENT_LINES


def close_gaps(items: List[dict], values: dict) -> List[dict]:
    """One slot's layout with every known value ({key: text}) as wide as its
    text, and what follows on the same line moved up to it. The last one on a
    line keeps its width, as do signatures, checkboxes and empty fields."""
    known = {key: "00.00.0000" if FIELD_TYPES.get(key) == "date" else text for key, text in values.items()
             if text and key not in HEIGHT}
    widths = dict(zip(known, _text_widths(list(known.values()))))
    lines: dict = {}
    for item in (items := [dict(item) for item in items]):
        if "line" in item:  # not in forms uploaded before 7.4.0
            lines.setdefault(item["line"], []).append(item)
    for line in lines.values():
        line.sort(key=lambda item: item["x"])
        shift = 0.0
        for item in line:
            item["x"] = round(item["x"] - shift, 5)
            if item is line[-1]:
                break
            width = item["w"]
            if item["key"] in widths:
                shift += max(0.0, width - widths[item["key"]] * _FONT_RATIO - _MARGIN)
                item["w"] = round(min(width, widths[item["key"]] * 1.02 + _BOX_SLACK), 5)
            elif item.get("bold"):
                shift += width * (1 - _BOLD_RATIO)
    return items


def _body_html(markdown: str, slots: int, problems: List[str], language: str) -> tuple[str, dict, list, list]:
    counter = [0]
    if any("|" in line and _BLOCK_MARKER.search(line) for line in markdown.splitlines()):
        problems.append(translate("signatures.errors.slots_in_table", language))
    parts = _BLOCK_MARKER.split(markdown)
    html_parts, tokens, labels, runs, inside = [], {}, [], [], False
    for part in parts:
        marker = _PLACEHOLDER.fullmatch(part.strip()) if part.strip().startswith("{{") else None
        if marker and marker.group(1) == _BLOCK_OPEN:
            if inside:
                problems.append("{{#leaseholders}} opened twice")
            inside = True
            continue
        if marker and marker.group(1) == _BLOCK_CLOSE:
            if not inside:
                problems.append("{{/leaseholders}} without {{#leaseholders}}")
            inside = False
            continue
        if not inside:
            text, found = _tokenize(part, "main", problems, counter)
            tokens.update(found)
            html_parts.append(_spans(render_markdown_to_html(text, allow_tables=True), found, ""))
            continue
        text, found = _tokenize(part, "slot", problems, counter)
        for token, info in found.items():
            if info["key"] not in PERSON_KEYS:
                problems.append(f"{{{{{info['key']}}}}} doesn't belong inside {{{{#leaseholders}}}}")
        slot_html = render_markdown_to_html(text, allow_tables=True)
        if "<pre" in slot_html:
            problems.append(translate("signatures.errors.slots_indented", language))
        for slot in range(1, slots + 1):
            # Fields first, then wrap the remaining text runs (the labels).
            wrapper = _LabelWrapper(slot, sum(label["slot"] == slot for label in labels))
            wrapper.feed(_spans(slot_html, found, f"-{slot}"))
            labels.extend({**label, "slot": slot} for label in wrapper.labels)
            runs.extend(wrapper.runs)
            html_parts.append(f'<div class="slot" id="slot-{slot}">{"".join(wrapper.out)}</div>')
            for token, info in found.items():
                tokens[f"{token}-{slot}"] = {**info, "slot": slot}
    if inside:
        problems.append("{{#leaseholders}} isn't closed")
    return "".join(html_parts), tokens, labels, runs


def render_template(
    title: str, markdown: str, footer_context: OrgFooterContext, logo_path: Optional[Path], language: str,
    *, slots: int = 0,
) -> Rendered:
    """The master PDF, where every field goes (`layout`), and a fingerprint
    that changes when the form would look or work differently."""
    problems: List[str] = []
    body, tokens, labels, runs = _body_html(markdown, max(0, slots), problems, language)
    if "<h1" not in body:
        body = f"<h1>{escape(title)}</h1>{body}"
    html_doc = wrap_document(body, footer_context.club_name, logo_path, org_footer_html(footer_context, language),
                             language, extra_css=EXTRA_CSS + (LEASE_CSS if slots else ""))
    # Embedded data only, never a URL from the note (blind SSRF, see app/pdf_utils.py).
    document = HTML(string=html_doc, url_fetcher=data_uri_only_fetcher()).render()
    anchors = {}
    for index, page in enumerate(document.pages):
        for anchor_id, (x1, y1, x2, y2) in page.anchors.items():
            anchors[anchor_id] = {"page": index, "x": round(x1 / page.width, 5), "y": round(y1 / page.height, 5),
                                  "w": round((x2 - x1) / page.width, 5), "h": round((y2 - y1) / page.height, 5)}
    placed = {}
    for token, info in tokens.items():
        position = anchors.get(f"ph-{token}")  # slot tokens already carry their "-<slot>" suffix
        if position:
            placed[f"ph-{token}"] = [{"key": info["key"], "type": FIELD_TYPES.get(_base(info["key"]), "text"),
                                      "slot": info.get("slot"), **position}]
    for label in labels:
        bold = {"bold": True} if label["bold"] else {}
        placed[label["id"]] = [{"key": "label", "type": "text", "slot": label["slot"], **bold, **line}
                               for line in _label_lines(label, anchors)]
    _number_lines(runs, placed)
    layout = [item for items in placed.values() for item in items]
    layout.sort(key=lambda f: (f["slot"] or 0, f["page"], f["y"], f["x"]))
    digest = hashlib.sha256((html_doc + json.dumps(layout, sort_keys=True)).encode()).hexdigest()
    return Rendered(pdf=document.write_pdf(), layout=layout, fingerprint=digest, problems=problems)


def field_changes(old: Optional[List[dict]], new: List[dict]) -> dict:
    """What a new version changes about the fields (for the upload hint):
    placeholders added or removed, or the same ones in other places."""
    def keys(layout):
        return sorted((f["key"], f.get("slot") or 0) for f in layout or [] if f["key"] != "label")

    old_keys, new_keys = keys(old), keys(new)
    added = sorted({k for k, _ in new_keys} - {k for k, _ in old_keys})
    removed = sorted({k for k, _ in old_keys} - {k for k, _ in new_keys})
    moved = not added and not removed and [(f["key"], f["page"], f["x"], f["y"]) for f in old or [] if f["key"] != "label"] \
        != [(f["key"], f["page"], f["x"], f["y"]) for f in new if f["key"] != "label"]
    return {"added": added, "removed": removed, "moved": bool(moved)}
