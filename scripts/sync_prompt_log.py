#!/usr/bin/env python3
"""
Rebuild the consolidated section of data/prompt.md from all Cursor agent transcripts
for this workspace (every parent chat / agent session).

Transcript location (default): ~/.cursor/projects/<workspace-slug>/agent-transcripts/
Override: export CURSOR_AGENT_TRANSCRIPTS=/path/to/agent-transcripts

Usage (from repo root): python scripts/sync_prompt_log.py
"""

from __future__ import annotations

import json
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

BEGIN = "<!-- BEGIN_PROMPT_LOG_SYNC -->"
END = "<!-- END_PROMPT_LOG_SYNC -->"

USER_QUERY_RE = re.compile(
    r"<user_query>\s*(.*?)\s*</user_query>", re.DOTALL | re.IGNORECASE
)


def repo_root() -> Path:
    return Path(__file__).resolve().parents[1]


def cursor_workspace_slug(workspace: Path) -> str:
    p = workspace.resolve().as_posix().lstrip("/")
    return p.replace("/", "-")


def default_transcripts_dir(workspace: Path) -> Path:
    env = os.environ.get("CURSOR_AGENT_TRANSCRIPTS", "").strip()
    if env:
        return Path(env).expanduser()
    slug = cursor_workspace_slug(workspace)
    return Path.home() / ".cursor/projects" / slug / "agent-transcripts"


def extract_user_text(message: dict) -> str | None:
    if message.get("role") != "user":
        return None
    raw = message.get("message", {}).get("content")
    if not raw or not isinstance(raw, list):
        return None
    parts: list[str] = []
    for block in raw:
        if isinstance(block, dict) and block.get("type") == "text":
            t = block.get("text")
            if isinstance(t, str):
                parts.append(t)
    if not parts:
        return None
    combined = "\n".join(parts).strip()
    m = USER_QUERY_RE.search(combined)
    if m:
        return m.group(1).strip()
    return combined or None


def load_prompts_from_jsonl(path: Path) -> list[str]:
    out: list[str] = []
    with path.open(encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                obj = json.loads(line)
            except json.JSONDecodeError:
                continue
            text = extract_user_text(obj)
            if text:
                out.append(text)
    return out


def collect_all_transcripts(transcripts_root: Path) -> list[tuple[Path, str, list[str]]]:
    """
    Returns list of (jsonl_path, conversation_id, prompts) sorted by file mtime ascending.
    """
    rows: list[tuple[Path, str, list[str], float]] = []
    if not transcripts_root.is_dir():
        return []

    for jsonl in sorted(transcripts_root.rglob("*.jsonl")):
        conv_id = jsonl.parent.name
        prompts = load_prompts_from_jsonl(jsonl)
        if not prompts:
            continue
        mtime = jsonl.stat().st_mtime
        rows.append((jsonl, conv_id, prompts, mtime))

    rows.sort(key=lambda r: r[3])
    return [(p, cid, pr) for p, cid, pr, _ in rows]


def build_sync_body(rows: list[tuple[Path, str, list[str]]]) -> str:
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    lines = [
        f"*Consolidated from Cursor agent transcripts. Last sync: {now}*",
        "",
    ]
    n = 0
    for _path, conv_id, prompts in rows:
        short_id = conv_id[:8] if len(conv_id) >= 8 else conv_id
        for body in prompts:
            n += 1
            lines.append(f"## Prompt {n}")
            lines.append("")
            lines.append(f"**Source:** Cursor agent • conversation `{short_id}` (full id: `{conv_id}`)")
            lines.append("")
            lines.append(body)
            lines.append("")
            lines.append("---")
            lines.append("")
    if n == 0:
        lines.append(
            "*No user prompts found in transcripts. "
            "Set `CURSOR_AGENT_TRANSCRIPTS` if your Cursor data lives elsewhere.*"
        )
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def default_preamble() -> str:
    return f"""# Project prompts log

This file lists **user prompts from every Cursor agent / chat session** tied to this workspace, not only the current conversation.

## How to refresh

From the repository root:

```bash
python scripts/sync_prompt_log.py
```

Cursor stores transcripts under `~/.cursor/projects/<workspace-slug>/agent-transcripts/`. The script derives `<workspace-slug>` from this repo’s path. Override with:

```bash
export CURSOR_AGENT_TRANSCRIPTS=/path/to/agent-transcripts
```

The block between the HTML comments below is **overwritten** on each sync.

**Ordering:** conversations are sorted by transcript file time (oldest first); within each conversation, prompts follow send order.

"""


def read_existing_preamble_and_postamble(prompt_path: Path) -> tuple[str, str]:
    if not prompt_path.is_file():
        return default_preamble(), ""
    text = prompt_path.read_text(encoding="utf-8")
    if BEGIN not in text or END not in text:
        return default_preamble(), ""
    before, rest = text.split(BEGIN, 1)
    _mid, after = rest.split(END, 1)
    return before, after


def main() -> int:
    root = repo_root()
    prompt_path = root / "data" / "prompt.md"
    transcripts_root = default_transcripts_dir(root)

    rows = collect_all_transcripts(transcripts_root)
    sync_body = build_sync_body(rows)

    preamble, postamble = read_existing_preamble_and_postamble(prompt_path)
    if BEGIN not in (prompt_path.read_text(encoding="utf-8") if prompt_path.is_file() else ""):
        preamble = default_preamble()

    out = f"{preamble.rstrip()}\n\n{BEGIN}\n\n{sync_body}\n{END}{postamble}"
    prompt_path.parent.mkdir(parents=True, exist_ok=True)
    prompt_path.write_text(out, encoding="utf-8")

    print(f"Wrote {prompt_path} ({sum(len(r[2]) for r in rows)} prompts from {len(rows)} conversations)")
    print(f"Transcripts root: {transcripts_root}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
