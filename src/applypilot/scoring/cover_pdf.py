"""Render a plain-text cover letter as a one-page business letter PDF.

The resume renderer (``scoring.pdf``) parses its input into resume sections,
so it cannot lay out a letter: it treats the salutation as a name heading and
drops most of the body.  This module keeps the letter's own paragraphs and
sign-off exactly as written.
"""

from __future__ import annotations

import logging
import re
from html import escape
from pathlib import Path

log = logging.getLogger(__name__)

_CSS = """
@page { size: Letter; margin: 0; }
html, body { margin: 0; padding: 0; }
body { font-family: Arial, Helvetica, sans-serif; font-size: 11pt; line-height: 1.42; color: #111;
       padding: 0.9in 1in 0.9in 1in; }
p { margin: 0 0 11pt 0; text-align: left; }
p.signoff { margin-top: 16pt; }
"""


def build_letter_html(text: str) -> str:
    blocks = [b.strip("\n") for b in re.split(r"\n\s*\n", text.strip()) if b.strip()]
    paragraphs: list[str] = []
    for index, block in enumerate(blocks):
        lines = [re.sub(r"[ \t]+", " ", line).strip() for line in block.split("\n")]
        body = "<br>".join(escape(line) for line in lines if line)
        is_signoff = bool(re.match(r"(sincerely|regards|best regards|respectfully|thank you)\b", lines[0], re.I)) \
            and index >= len(blocks) - 2
        paragraphs.append(f'<p class="signoff">{body}</p>' if is_signoff else f"<p>{body}</p>")
    return f"<!DOCTYPE html><html><head><meta charset=\"utf-8\"><style>{_CSS}</style></head><body>{''.join(paragraphs)}</body></html>"


def render_cover_letter_pdf(text_path: Path, output_path: Path | None = None) -> Path:
    """Render *text_path* to a Letter-size PDF; raises if it does not fit on one page."""
    from playwright.sync_api import sync_playwright

    text_path = Path(text_path)
    out = Path(output_path) if output_path else text_path.with_suffix(".pdf")
    html = build_letter_html(text_path.read_text(encoding="utf-8"))
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 816, "height": 1056})
        page.emulate_media(media="print")
        page.set_content(html, wait_until="networkidle")
        height = page.evaluate("document.body.scrollHeight")
        page.pdf(path=str(out), format="Letter", margin={"top": "0", "right": "0", "bottom": "0", "left": "0"},
                 print_background=True)
        browser.close()
    if height > 1056:
        out.unlink(missing_ok=True)
        raise ValueError(
            f"Cover letter does not fit on one Letter page (content height {height}px of 1056px); shorten it."
        )
    log.info("Cover letter PDF generated: %s", out)
    return out
