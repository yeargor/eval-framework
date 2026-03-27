from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TARGET_PATH = os.getenv("TARGET_PATH", "agent/prompt.py").strip() or "agent/prompt.py"

FILES = [
    ROOT / "docs" / "operations" / "configuration.md",
    ROOT / "docs" / "operations" / "development.md",
    ROOT / "docs" / "evals" / "index.md",
]


def _replace_target_default(text: str) -> str:
    text = text.replace("`TARGET_PATH` (default: `agent/prompt.py`)", f"`TARGET_PATH` (default: `{TARGET_PATH}`)")
    text = text.replace("TARGET_PATH=agent/prompt.py", f"TARGET_PATH={TARGET_PATH}")
    return text


def main() -> None:
    for path in FILES:
        if not path.exists():
            continue
        original = path.read_text(encoding="utf-8")
        updated = _replace_target_default(original)
        if updated != original:
            path.write_text(updated, encoding="utf-8")
            print(f"updated: {path}")
        else:
            print(f"ok: {path}")


if __name__ == "__main__":
    main()
