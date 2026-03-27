from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

from .guards import compile_guard


def parse_markdown_table(md_path: Path) -> list[dict[str, str]]:
    lines = [line.strip() for line in md_path.read_text(encoding="utf-8").splitlines()]
    rows = [line for line in lines if line.startswith("|") and line.endswith("|")]
    if len(rows) < 3:
        raise ValueError("Transition markdown must contain header + separator + rows")
    header = [cell.strip() for cell in rows[0].strip("|").split("|")]
    if header != ["from_state", "to_state", "guard"]:
        raise ValueError("Unexpected transition table header")
    result: list[dict[str, str]] = []
    for row in rows[2:]:
        match = re.match(r"^\|\s*(.*?)\s*\|\s*(.*?)\s*\|\s*(.*?)\s*\|$", row)
        if not match:
            raise ValueError(f"Malformed row: {row}")
        cells = [match.group(1), match.group(2), match.group(3)]
        if cells[2].lower() != "true":
            compile_guard(cells[2])
        result.append(
            {
                "from_state": cells[0],
                "to_state": cells[1],
                "guard": cells[2],
            }
        )
    return result


def sync(md_path: Path, json_path: Path) -> dict:
    rows = parse_markdown_table(md_path)
    payload = {
        "version": 1,
        "source": str(md_path),
        "transitions": rows,
    }
    json_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return payload


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Sync transition table from markdown source to JSON artifact."
    )
    parser.add_argument("--source", default="eval_framework/transitions.md")
    parser.add_argument("--output", default="eval_framework/transitions.generated.json")
    args = parser.parse_args()
    payload = sync(Path(args.source), Path(args.output))
    print(json.dumps({"transitions": len(payload["transitions"]), "output": args.output}))


if __name__ == "__main__":
    main()
