"""Make one very large .kl3 test file by repeating valid records.

Usage:  python tools/make_large_file.py [output_path] [record_count]

The largest real export has 83 lines, so the default 8000 records make a
file about 100 times larger. The large file itself is not stored in the
repository; this command makes it whenever it is needed.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from klparse.checksum import kl3_checksum  # noqa: E402
from klparse.parser import load_growers  # noqa: E402


def main() -> int:
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("/tmp/large.kl3")
    count = int(sys.argv[2]) if len(sys.argv) > 2 else 8000
    growers = [code for code, status in
               load_growers(Path(__file__).parent.parent / "growers.csv").items()
               if status == "active"]
    lines = ["#KL3 2.1", "#CENTRE C01 VELLAIKUNDU", "#DATE 14-11-2026",
             "#SHIFT M", "#UNIT KG"]
    for i in range(1, count + 1):
        grower = growers[i % len(growers)]
        body = f"R|{i:04d}|{grower}|10:{i % 60:02d}|25.50|70.0|4.0|C"
        lines.append(f"{body}|{kl3_checksum(body)}")
    lines.append(f"#END {count:04d}")
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Wrote {count} records to {out} ({out.stat().st_size} bytes)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
