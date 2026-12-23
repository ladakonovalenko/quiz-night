"""Runs the load-test matrix N times per configuration and prints medians and spread.

The servers must already run (see docs/LOAD_TEST.md, "How to reproduce"):
    one instance  -> --one  (default http://localhost:8081, nginx in front of one instance)
    two instances -> --two  (default http://localhost:8080, nginx in front of both)
    --metrics     -> each instance's own /metrics (direct, not through nginx), for the
                     server's view of every rejected answer

Usage:
    python loadtest/run_matrix.py --out results/2026-12-23 --runs 3
    python loadtest/run_matrix.py --configs 30:1,150:2 --runs 1     # a quick subset

Every configuration uses the same fixed scenario: 3 questions of 10 s, every team answers
2 s before the deadline, the same per-team jitter (--seed). Writes <out>/summary.json
and <out>/summary.md; the raw Locust CSVs stay next to them.
"""

import argparse
import csv
import json
import os
import platform
import statistics
import subprocess
import sys
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
SCENARIO = {"questions": 3, "answer_time": 10, "before": 2.0, "seed": 1}


def hardware() -> dict[str, Any]:
    cpu = "unknown"
    try:
        for line in Path("/proc/cpuinfo").read_text().splitlines():
            if line.startswith("model name"):
                cpu = line.split(":", 1)[1].strip()
                break
    except OSError:
        cpu = platform.processor() or "unknown"
    memory_gb = None
    try:
        for line in Path("/proc/meminfo").read_text().splitlines():
            if line.startswith("MemTotal"):
                memory_gb = round(int(line.split()[1]) / 1024 / 1024, 1)
    except OSError:
        pass
    return {
        "cpu": cpu,
        "cpus": os.cpu_count(),
        "memory_gb": memory_gb,
        "os": platform.platform(),
        "python": platform.python_version(),
    }


def run_once(name: str, url: str, teams: int, out: Path, metrics: str) -> dict[str, Any]:
    prefix = out / name
    command = [
        sys.executable, "-m", "locust", "-f", str(HERE / "locustfile.py"),
        "--headless", "-u", str(teams), "-r", str(teams), "--host", url,
        "--questions", str(SCENARIO["questions"]),
        "--answer-time", str(SCENARIO["answer_time"]),
        "--before", str(SCENARIO["before"]),
        "--seed", str(SCENARIO["seed"]),
        "--metrics-urls", metrics,
        "--only-summary", "--run-time", "8m", "--csv", str(prefix),
    ]  # fmt: skip
    with open(f"{prefix}.log", "w", encoding="utf-8") as log:
        subprocess.run(command, stdout=log, stderr=subprocess.STDOUT, check=False)
    stats = {}
    with open(f"{prefix}_stats.csv", encoding="utf-8") as file:
        for row in csv.DictReader(file):
            stats[row["Name"]] = row
    answers = json.loads(Path(f"{prefix}_answers.json").read_text(encoding="utf-8"))
    ack = stats.get("submit -> accepted", {})
    fan_out = stats.get("question_started fan-out", {})
    return {
        "answers": answers,
        "ack_p50_ms": float(ack.get("50%") or 0),
        "ack_p95_ms": float(ack.get("95%") or 0),
        "fan_out_p95_ms": float(fan_out.get("95%") or 0),
    }


def spread(values: list[float]) -> dict[str, float]:
    return {"median": statistics.median(values), "min": min(values), "max": max(values)}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--out", required=True)
    parser.add_argument("--runs", type=int, default=3)
    parser.add_argument("--configs", default="30:1,30:2,150:1,150:2,300:1,300:2")
    parser.add_argument("--one", default="http://localhost:8081")
    parser.add_argument("--two", default="http://localhost:8080")
    parser.add_argument(
        "--metrics", default="http://localhost:8011/metrics,http://localhost:8012/metrics"
    )
    args = parser.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    summary: dict[str, Any] = {"hardware": hardware(), "scenario": SCENARIO, "configs": {}}
    for config in args.configs.split(","):
        teams, instances = (int(part) for part in config.split(":"))
        url = args.one if instances == 1 else args.two
        runs = []
        for number in range(1, args.runs + 1):
            name = f"t{teams}_i{instances}_r{number}"
            print(f"running {name} ...", flush=True)
            runs.append(run_once(name, url, teams, out, args.metrics))
        accepted = [r["answers"]["outcomes"].get("accepted", 0) for r in runs]
        summary["configs"][config] = {
            "teams": teams,
            "instances": instances,
            "expected": runs[0]["answers"]["expected"],
            "accepted": spread(accepted),
            "ack_p95_ms": spread([r["ack_p95_ms"] for r in runs]),
            "fan_out_p95_ms": spread([r["fan_out_p95_ms"] for r in runs]),
            "runs": runs,
        }
        print(json.dumps(summary["configs"][config]["accepted"]), flush=True)

    (out / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    (out / "summary.md").write_text(markdown(summary), encoding="utf-8")
    print(markdown(summary))
    return 0


def markdown(summary: dict[str, Any]) -> str:
    hw = summary["hardware"]
    lines = [
        f"Hardware: {hw['cpu']}, {hw['cpus']} CPUs, {hw['memory_gb']} GB RAM, {hw['os']}",
        "",
        "| Teams | Instances | Accepted (median, min–max) | Ack p95 ms (median, min–max) "
        "| Outcomes of the median run |",
        "|---|---|---|---|---|",
    ]
    for config in summary["configs"].values():
        acc, ack = config["accepted"], config["ack_p95_ms"]
        middle = sorted(config["runs"], key=lambda r: r["answers"]["outcomes"].get("accepted", 0))[
            len(config["runs"]) // 2
        ]
        outcomes = ", ".join(
            f"{k} {v}" for k, v in sorted(middle["answers"]["outcomes"].items()) if v
        )
        lines.append(
            f"| {config['teams']} | {config['instances']} "
            f"| {acc['median']:.0f} / {config['expected']} ({acc['min']:.0f}–{acc['max']:.0f}) "
            f"| {ack['median']:.0f} ({ack['min']:.0f}–{ack['max']:.0f}) | {outcomes} |"
        )
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    sys.exit(main())
