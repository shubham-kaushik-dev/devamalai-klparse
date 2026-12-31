"""Parser for KOLUNTHULOG KL-3 export files.

Follows FORMAT-SPEC.md (version 2.1) exactly: header lines are the source
of truth, every ``R`` line is checked against the 9 cooperative validation
rules in the order given in section 7, and the first rule that fails is the
reject reason.
"""
from __future__ import annotations

import csv
import re
from datetime import datetime
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

from .checksum import kl3_checksum, split_body_and_checksum
from .models import FileResult, Record, Reject

# A valid decimal number (spec section 3): digits, optionally followed by
# one decimal separator ("." or ",") and more digits. Nothing else.
_NUMBER_RE = re.compile(r"\d+(?:[.,]\d+)?\Z")
_TOKEN_RE = re.compile(r"\d{4}\Z")
_GROWER_RE = re.compile(r"[Gg]\d{4}\Z")
_TIME_RE = re.compile(r"(?:[01]\d|2[0-3]):[0-5]\d\Z")

_LB_TO_KG = Decimal("0.4536")
_TWO_PLACES = Decimal("0.01")
_ONE_PLACE = Decimal("0.1")


def load_growers(path: str | Path) -> dict[str, str]:
    """Read growers.csv and return {grower_code: status}.

    Example: {"G0026": "active", "G0412": "left", ...}
    """
    growers: dict[str, str] = {}
    with open(path, newline="", encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            code = (row.get("grower_code") or "").strip().upper()
            status = (row.get("status") or "").strip()
            if code:
                growers[code] = status
    return growers


def parse_date(text: str) -> str:
    """Turn '14-11-2026' or '2026/11/14' into '2026-11-14'. Raise ValueError otherwise."""
    text = text.strip()
    if re.fullmatch(r"\d{2}-\d{2}-\d{4}", text):
        fmt = "%d-%m-%Y"
    elif re.fullmatch(r"\d{4}/\d{2}/\d{2}", text):
        fmt = "%Y/%m/%d"
    else:
        raise ValueError(f"unknown date format: {text!r}")
    return datetime.strptime(text, fmt).date().isoformat()


def to_decimal(text: str) -> Decimal:
    """Turn '12.40' or '12,40' into Decimal('12.40'). Raise ValueError for anything else."""
    if not _NUMBER_RE.fullmatch(text):
        raise ValueError(f"not a valid decimal number: {text!r}")
    return Decimal(text.replace(",", "."))


def _read_header(lines, result: FileResult) -> int | None:
    """Fill centre/date/shift/unit on ``result``; return the #END count or None."""
    end_count: int | None = None
    for line in lines:
        if not line.startswith("#"):
            continue
        parts = line.split()
        if len(parts) < 2:
            continue
        key, value = parts[0], parts[1]
        if key == "#CENTRE":
            result.centre_id = value
        elif key == "#DATE":
            try:
                result.date = parse_date(value)
            except ValueError:
                result.date = ""
        elif key == "#SHIFT":
            result.shift = value
        elif key == "#UNIT":
            result.unit = value.upper()
        elif key == "#END":
            try:
                end_count = int(value)
            except ValueError:
                end_count = None
        # Any other header line (#KL3, #FW, #OPERATOR, ...) is ignored.
    return end_count


def parse_file(path: str | Path, growers: dict[str, str]) -> FileResult:
    """Parse one .kl3 file and validate every record against the spec.

    Returns a FileResult with:
      - records:  accepted records, in file order
      - rejects:  rejected and cancelled lines, sorted by line number
      - ignored_lines, truncated, count_mismatch: see spec sections 6 and 8
    """
    path = Path(path)
    result = FileResult(source_file=path.name)

    # utf-8-sig accepts (and removes) a byte order mark, and text mode
    # handles both LF and Windows CRLF line endings. The file is read
    # as a stream, twice (headers first, then records), so a very large
    # file is never held in memory as a list of lines.
    with open(path, encoding="utf-8-sig") as f:
        end_count = _read_header((line.strip() for line in f), result)
    result.truncated = end_count is None

    seen_tokens: set[str] = set()          # tokens that passed rules 1-3
    accepted: dict[str, Record] = {}       # token -> accepted record
    accepted_raw: dict[str, tuple[int, str]] = {}  # token -> (line_no, raw)
    r_line_count = 0

    def reject(line_no: int, reason: str, raw: str) -> None:
        result.rejects.append(Reject(path.name, line_no, reason, raw))

    with open(path, encoding="utf-8-sig") as f:
        for line_no, raw_line in enumerate(f, 1):
            # Strip spaces and the line ending from both ends (spec
            # section 1) and skip blank lines.
            line = raw_line.strip()
            if not line or line.startswith("#"):
                continue

            if line.startswith("X|"):
                # Cancellation (spec section 6): remove the accepted record
                # with this token and report it as a cancelled reject, using
                # the line number and text of the original R line. If there
                # is no such accepted record, ignore the X line.
                parts = line.split("|")
                if len(parts) >= 2:
                    token = parts[1]
                    if token in accepted:
                        del accepted[token]
                        orig_no, orig_raw = accepted_raw.pop(token)
                        reject(orig_no, "cancelled", orig_raw)
                continue

            if not line.startswith("R|") and line != "R":
                # Unknown line type (spec section 6): has a "|" and starts
                # with something other than R or X. Ignore it, but count it.
                if "|" in line:
                    result.ignored_lines += 1
                continue

            # --- an R line -------------------------------------------------
            r_line_count += 1
            fields = line.split("|")

            # Rule 1: exactly 9 fields.
            if len(fields) != 9:
                reject(line_no, "malformed", line)
                continue

            # Rule 2: checksum must match the body.
            body, checksum = split_body_and_checksum(line)
            if checksum.upper() != kl3_checksum(body):
                reject(line_no, "bad_checksum", line)
                continue

            (_tag, token, grower, time, qty_text, flc_text,
             moisture_text, leaf_code, _chk) = fields

            # Rule 3: every field must match the format in spec section 3.
            try:
                qty = to_decimal(qty_text)
                flc = to_decimal(flc_text)
                moisture = to_decimal(moisture_text)
            except ValueError:
                reject(line_no, "malformed", line)
                continue
            if (not _TOKEN_RE.fullmatch(token)
                    or not _GROWER_RE.fullmatch(grower)
                    or not _TIME_RE.fullmatch(time)
                    or leaf_code not in ("C", "S")):
                reject(line_no, "malformed", line)
                continue

            # Rule 4: duplicate token (an earlier R line in this file that
            # passed rules 1-3 already used this token). Keep the first.
            if token in seen_tokens:
                reject(line_no, "duplicate_token", line)
                continue
            seen_tokens.add(token)

            grower_code = grower.upper()

            # Rule 5: grower must be in the register.
            if grower_code not in growers:
                reject(line_no, "unknown_grower", line)
                continue

            # Rule 6: grower must not have left.
            if growers[grower_code] == "left":
                reject(line_no, "inactive_grower", line)
                continue

            # Convert pounds to kilograms before validating (spec section 5):
            # kg = pounds x 0.4536, rounded to 2 decimal places, half up.
            if result.unit == "LB":
                kg = (qty * _LB_TO_KG).quantize(_TWO_PLACES, rounding=ROUND_HALF_UP)
            else:
                kg = qty.quantize(_TWO_PLACES, rounding=ROUND_HALF_UP)

            # Rule 7: kilograms (after conversion) between 0.50 and 120.00.
            if kg < Decimal("0.50") or kg > Decimal("120.00"):
                reject(line_no, "qty_out_of_range", line)
                continue

            # Rule 8: FLC range depends on leaf type (end points included).
            if leaf_code == "C":
                flc_ok = Decimal("40.0") <= flc <= Decimal("95.0")
            else:
                flc_ok = Decimal("30.0") <= flc <= Decimal("90.0")
            if not flc_ok:
                reject(line_no, "flc_out_of_range", line)
                continue

            # Rule 9: moisture between 0.5 and 20.0 (end points included).
            if moisture < Decimal("0.5") or moisture > Decimal("20.0"):
                reject(line_no, "moisture_out_of_range", line)
                continue

            record = Record(
                centre_id=result.centre_id,
                date=result.date,
                shift=result.shift,
                token=token,
                grower_code=grower_code,
                time=time,
                kg=kg,
                flc=flc.quantize(_ONE_PLACE, rounding=ROUND_HALF_UP),
                moisture=moisture.quantize(_ONE_PLACE, rounding=ROUND_HALF_UP),
                leaf="clonal" if leaf_code == "C" else "seedling",
                source_file=path.name,
                line_no=line_no,
            )
            accepted[token] = record
            accepted_raw[token] = (line_no, line)

    # Accepted records stay in file order (dict keeps insertion order,
    # and a cancelled record has already been removed).
    result.records = list(accepted.values())
    result.rejects.sort(key=lambda r: r.line_no)

    # File-level warnings (spec section 8): they never reject records.
    result.count_mismatch = (
        end_count is not None and end_count != r_line_count
    )
    return result
