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

import json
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


def _generated_at(live_path: Path) -> str:
    """When the tool generated the current machine draft (from its report), or ''."""
    report = live_path.with_name(live_path.name.removesuffix(".txt") + ".report.json")
    try:
        return str(json.loads(report.read_text(encoding="utf-8")).get("generated_at") or "")
    except (OSError, ValueError):
        return ""


def refresh_lineage(live_path: Path, root: Path | None = None) -> None:
    """Archive the saved original if the tool has since generated a newer machine draft.

    Archived drafts are kept (``generated.<stamp>.txt``); a learned copy stays
    in place because it remains a valid style example.
    """
    folder = history_dir(live_path, root)
    saved, meta = folder / "generated.txt", folder / "generated_at.txt"
    current = _generated_at(live_path)
    if not saved.is_file() or not current:
        return
    previous = _read(meta) if meta.is_file() else ""
    if previous and previous != current:
        stamp = re.sub(r"[^\w.-]+", "_", previous)
        saved.rename(folder / f"generated.{stamp}.txt")
        meta.unlink(missing_ok=True)


def snapshot_generated(live_path: Path, root: Path | None = None) -> Path:
    """Keep the machine-generated text once, before any revision replaces it."""
    refresh_lineage(live_path, root)
    folder = history_dir(live_path, root)
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / "generated.txt"
    if not target.exists():
        target.write_text(_read(live_path) + "\n", encoding="utf-8")
        (folder / "generated_at.txt").write_text(_generated_at(live_path) + "\n", encoding="utf-8")
    return target


def mark_learned(live_path: Path, root: Path | None = None, text: str | None = None) -> Path:
    """Record a human-provided letter (default: the live one) as a style exemplar."""
    folder = history_dir(live_path, root)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "final.txt").write_text((text if text is not None else _read(live_path)).strip() + "\n", encoding="utf-8")
    (folder / "LEARN").write_text("learned\n", encoding="utf-8")
    return folder


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def generated_text(live_path: Path, root: Path | None = None) -> str | None:
    """The original machine draft, or None if the letter has never been revised."""
    path = history_dir(live_path, root) / "generated.txt"
    return _read(path) if path.is_file() else None


def is_human_text(text: str, live_path: Path, root: Path | None = None) -> bool:
    """True if *text* differs from the original machine draft."""
    original = generated_text(live_path, root)
    return original is not None and _norm(text) != _norm(original)


def learned_text(live_path: Path, root: Path | None = None) -> str | None:
    """The learned copy's text while it is active, else None."""
    folder = history_dir(live_path, root)
    return _read(folder / "final.txt") if (folder / "LEARN").is_file() and (folder / "final.txt").is_file() else None


def is_learned(live_path: Path, root: Path | None = None) -> bool:
    return (history_dir(live_path, root) / "LEARN").is_file()


def unlearn(live_path: Path, root: Path | None = None) -> bool:
    """Stop using the learned copy as an example. Its text stays in history. Returns True if revoked."""
    marker = history_dir(live_path, root) / "LEARN"
    existed = marker.is_file()
    marker.unlink(missing_ok=True)
    return existed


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
