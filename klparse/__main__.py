"""Command-line entry point:  python -m klparse EXPORTS_DIR --growers growers.csv --out out
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from decimal import Decimal
from pathlib import Path

from .models import REJECT_REASONS
from .parser import load_growers, parse_file


def build_arg_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="klparse", description="Parse KL-3 analyser export files.")
    p.add_argument("exports_dir", type=Path, help="folder that contains the .kl3 files")
    p.add_argument("--growers", type=Path, required=True, help="path to growers.csv")
    p.add_argument("--out", type=Path, default=Path("out"), help="output folder (created if missing)")
    return p


def run(exports_dir: Path, growers_path: Path, out_dir: Path) -> int:
    """Parse every .kl3 file in exports_dir (sorted by name) and write:

      out/collections.jsonl   one JSON object per accepted record, sorted by
                              centre_id, date, shift (M before E), token
      out/rejects.csv         header: source_file,line_no,reason,raw_line
                              sorted by source_file, then line_no
      out/summary.json        see README.md for the exact keys

    Print a short human-readable summary too. Return 0 on success.
    Return 1 (and print a clear message, no traceback) if exports_dir or
    the growers file does not exist.
    """
    if not exports_dir.is_dir():
        print(f"Error: exports folder not found: {exports_dir}")
        return 1
    if not growers_path.is_file():
        print(f"Error: growers file not found: {growers_path}")
        return 1

    growers = load_growers(growers_path)

    # One loop over all 32 export files, sorted by file name.
    files = sorted(exports_dir.glob("*.kl3"))
    results = [parse_file(path, growers) for path in files]

    records = [rec for result in results for rec in result.records]
    records.sort(key=lambda r: (r.centre_id, r.date,
                                0 if r.shift == "M" else 1, r.token))

    rejects = [rej for result in results for rej in result.rejects]
    rejects.sort(key=lambda r: (r.source_file, r.line_no))

    rejected_counts = {reason: 0 for reason in REJECT_REASONS}
    for rej in rejects:
        rejected_counts[rej.reason] += 1

    kg_accepted = sum((rec.kg for rec in records), Decimal("0"))
    summary = {
        "files_read": len(files),
        "records_accepted": len(records),
        "kg_accepted": float(round(kg_accepted, 2)),
        "rejected": rejected_counts,
        "ignored_lines": sum(r.ignored_lines for r in results),
        "truncated_files": sorted(r.source_file for r in results if r.truncated),
        "count_mismatch_files": sorted(
            r.source_file for r in results if r.count_mismatch),
    }

    out_dir.mkdir(parents=True, exist_ok=True)

    with open(out_dir / "collections.jsonl", "w", encoding="utf-8") as f:
        for rec in records:
            f.write(json.dumps(rec.to_json_dict()) + "\n")

    with open(out_dir / "rejects.csv", "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["source_file", "line_no", "reason", "raw_line"])
        for rej in rejects:
            writer.writerow(rej.to_row())

    with open(out_dir / "summary.json", "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2)
        f.write("\n")

    total_rejected = sum(rejected_counts.values())
    print(f"Read {summary['files_read']} files: "
          f"{summary['records_accepted']} records accepted "
          f"({summary['kg_accepted']:.2f} kg), "
          f"{total_rejected} lines rejected, "
          f"{summary['ignored_lines']} lines ignored.")
    for reason in REJECT_REASONS:
        if rejected_counts[reason]:
            print(f"  {reason}: {rejected_counts[reason]}")
    if summary["truncated_files"]:
        print("  truncated files: " + ", ".join(summary["truncated_files"]))
    if summary["count_mismatch_files"]:
        print("  count mismatch files: "
              + ", ".join(summary["count_mismatch_files"]))
    print(f"Wrote collections.jsonl, rejects.csv and summary.json to {out_dir}/")
    return 0


def main(argv: list[str] | None = None) -> int:
    args = build_arg_parser().parse_args(argv)
    return run(args.exports_dir, args.growers, args.out)


if __name__ == "__main__":
    sys.exit(main())
