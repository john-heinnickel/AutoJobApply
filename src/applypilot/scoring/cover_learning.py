"""Persistent learning from human-corrected cover letters.

Two inputs shape every new letter, both under the ApplyPilot directory:

* ``cover_letter_guidance.md``: short standing rules the author wrote or
  distilled from past corrections (structure, naming employers, phrasing).
* ``cover_letters/.history/<letter>/``: tool-managed history.  ``generated.txt``
  is the original machine draft; letters revised with ``revise-cover --learn``
  also get ``final.txt`` and a ``LEARN`` marker.  The closest few learned
  letters are shown as *style* exemplars so new drafts match the author's
  voice, paragraph shape and level of specificity.  Users never edit this
  folder by hand.

Both are style input only.  Facts must still come from the verified sources,
so a claim in an old letter cannot leak into an unrelated one.
"""

from __future__ import annotations

import re
from pathlib import Path

from applypilot.config import APP_DIR, COVER_LETTER_DIR

GUIDANCE_PATH = APP_DIR / "cover_letter_guidance.md"
HISTORY_DIR = COVER_LETTER_DIR / ".history"

_WORD = re.compile(r"[a-z][a-z0-9+#.\-]{3,}")


def _tokens(text: str) -> set[str]:
    return set(_WORD.findall(text.casefold()))


def _read(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8").strip()
    except OSError:
        return ""


def load_guidance(path: Path = GUIDANCE_PATH) -> str:
    return _read(path)


def letter_name(live_path: Path) -> str:
    name = live_path.name
    for suffix in ("_CL.txt", ".txt"):
        if name.endswith(suffix):
            return name[: -len(suffix)]
    return name


def history_dir(live_path: Path, root: Path | None = None) -> Path:
    return (root or HISTORY_DIR) / letter_name(live_path)


def snapshot_generated(live_path: Path, root: Path | None = None) -> Path:
    """Keep the first machine-generated text, once, before any revision replaces it."""
    folder = history_dir(live_path, root)
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / "generated.txt"
    if not target.exists():
        target.write_text(_read(live_path) + "\n", encoding="utf-8")
    return target


def mark_learned(live_path: Path, root: Path | None = None) -> Path:
    """Record the live letter as a style exemplar for future letters."""
    folder = history_dir(live_path, root)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "final.txt").write_text(_read(live_path) + "\n", encoding="utf-8")
    (folder / "LEARN").write_text("learned\n", encoding="utf-8")
    return folder


def select_exemplars(job_text: str, limit: int = 3, root: Path | None = None) -> list[tuple[str, str]]:
    """Return up to *limit* (name, text) learned letters, most similar to the job first."""
    base = root or HISTORY_DIR
    if limit <= 0 or not base.is_dir():
        return []
    job_tokens = _tokens(job_text)
    scored: list[tuple[float, float, str, str]] = []
    for folder in base.iterdir():
        final = folder / "final.txt"
        if not (folder / "LEARN").is_file() or not final.is_file():
            continue
        text = _read(final)
        if not text:
            continue
        overlap = len(job_tokens & _tokens(text)) / max(1, len(_tokens(text)))
        scored.append((overlap, final.stat().st_mtime, folder.name, text))
    scored.sort(reverse=True)
    return [(name, text) for _, _, name, text in scored[:limit]]


def learning_prompt_block(job_text: str, limit: int = 3) -> str:
    """Prompt section combining standing guidance and style exemplars ('' if none)."""
    parts: list[str] = []
    guidance = load_guidance()
    if guidance:
        parts.append(
            "## AUTHOR'S STANDING GUIDANCE\n"
            "These rules come from the author's corrections of earlier letters. Follow them.\n\n"
            + guidance
        )
    examples = select_exemplars(job_text, limit=limit)
    if examples:
        rendered = "\n\n".join(f"--- EXAMPLE {i}: {name} ---\n{text}" for i, (name, text) in enumerate(examples, 1))
        parts.append(
            "## STYLE EXEMPLARS (the author's own finished letters)\n"
            "Match their voice, sentence rhythm, paragraph shape, level of detail and way of naming "
            "employers and projects as closely as you can. They are STYLE REFERENCES ONLY: never "
            "copy a factual claim, tool, metric or employer from them unless the same fact appears "
            "in VERIFIED CANDIDATE SOURCES, and never mention the employers or roles they were written for.\n\n"
            + rendered
        )
    return "\n\n".join(parts)
