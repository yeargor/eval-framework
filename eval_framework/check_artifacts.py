from __future__ import annotations

import argparse
import json
from pathlib import Path


def check_artifact_directory(path: Path) -> dict:
    if not path.exists():
        return {
            "exists": False,
            "files": 0,
            "decision_packets": 0,
            "full_logs": 0,
            "baseline_live_reports": 0,
        }
    files = [p for p in path.iterdir() if p.is_file()]
    decision_packets = [p for p in files if p.name.endswith(".decision_packet.json")]
    full_logs = [p for p in files if p.name.endswith(".full_log.json")]
    baseline_live_reports = [
        p for p in files if p.name.endswith(".baseline_live_report.json")
    ]
    return {
        "exists": True,
        "files": len(files),
        "decision_packets": len(decision_packets),
        "full_logs": len(full_logs),
        "baseline_live_reports": len(baseline_live_reports),
    }


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Check eval-framework artifact directory health."
    )
    parser.add_argument("--path", default="eval_framework/artifacts")
    args = parser.parse_args()
    payload = check_artifact_directory(Path(args.path))
    print(json.dumps(payload))


if __name__ == "__main__":
    main()
