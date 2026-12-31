"""My own tests: one small .kl3 file per rule (FORMAT-SPEC.md).

Each test builds its own tiny export file in a temporary folder and checks
one rule: comma decimals, an LB file, a byte order mark, the YYYY/MM/DD
date, a lower-case grower code, a cancelled bag, a duplicate token and a
file with no #END line (plus checksum and FLC boundary checks).
"""
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path

from klparse import parse_file
from klparse.checksum import kl3_checksum

GROWERS = {"G0026": "active", "G0028": "active", "G0412": "left"}


def record(token="0001", grower="G0026", time="10:05", qty="16.64",
           flc="63.6", moisture="3.9", leaf="C"):
    """Build one correct R line, with its real checksum."""
    body = f"R|{token}|{grower}|{time}|{qty}|{flc}|{moisture}|{leaf}"
    return f"{body}|{kl3_checksum(body)}"


def make_file(lines, unit="KG", date="14-11-2026", end=True, bom=False,
              newline="\n"):
    """Write a small .kl3 file (headers + given lines) and return its path."""
    header = ["#KL3 2.1", "#CENTRE C01 VELLAIKUNDU", f"#DATE {date}",
              "#SHIFT M", f"#UNIT {unit}"]
    body = header + lines
    if end:
        r_count = sum(1 for line in lines if line.startswith("R|"))
        body.append(f"#END {r_count:04d}")
    text = newline.join(body) + newline
    folder = tempfile.mkdtemp()
    path = Path(folder) / "C01_2026-11-14_M.kl3"
    data = text.encode("utf-8")
    if bom:
        data = b"\xef\xbb\xbf" + data
    path.write_bytes(data)
    return path


class RuleTests(unittest.TestCase):
    def test_comma_decimals_are_accepted(self):
        # Firmware 2.0.11 writes 12,40 instead of 12.40 (spec section 3).
        path = make_file([record(qty="12,40", flc="70,5", moisture="4,5")])
        result = parse_file(path, GROWERS)
        self.assertEqual(result.rejects, [])
        self.assertEqual(len(result.records), 1)
        self.assertEqual(result.records[0].kg, Decimal("12.40"))
        self.assertEqual(result.records[0].flc, Decimal("70.5"))

    def test_lb_file_is_converted_to_kg_before_validating(self):
        # 200 lb is 90.72 kg, so it is accepted even though the number
        # written in the file is above 120. 300 lb is 136.08 kg, so it
        # is rejected. The kilograms after conversion are compared.
        path = make_file(
            [record(token="0001", qty="200.00"),
             record(token="0002", qty="300.00")],
            unit="LB",
        )
        result = parse_file(path, GROWERS)
        self.assertEqual(result.unit, "LB")
        self.assertEqual(len(result.records), 1)
        self.assertEqual(result.records[0].kg, Decimal("90.72"))
        self.assertEqual([r.reason for r in result.rejects],
                         ["qty_out_of_range"])

    def test_byte_order_mark_and_crlf_are_accepted(self):
        # Some centre PCs add a UTF-8 BOM and use Windows line endings.
        path = make_file([record()], bom=True, newline="\r\n")
        result = parse_file(path, GROWERS)
        self.assertEqual(result.centre_id, "C01")
        self.assertEqual(len(result.records), 1)
        self.assertEqual(result.rejects, [])

    def test_slash_date_format_is_accepted(self):
        # Older firmware writes YYYY/MM/DD (spec section 2).
        path = make_file([record()], date="2026/11/14")
        result = parse_file(path, GROWERS)
        self.assertEqual(result.date, "2026-11-14")
        self.assertEqual(result.records[0].date, "2026-11-14")

    def test_lower_case_grower_code_is_output_upper_case(self):
        path = make_file([record(grower="g0026")])
        result = parse_file(path, GROWERS)
        self.assertEqual(len(result.records), 1)
        self.assertEqual(result.records[0].grower_code, "G0026")

    def test_cancelled_bag_moves_to_rejects(self):
        # X cancels token 0001; the bag is re-weighed as token 0002.
        path = make_file([
            record(token="0001"),
            "X|0001|WRONG CODE",
            record(token="0002", qty="37.96"),
        ])
        result = parse_file(path, GROWERS)
        self.assertEqual([r.token for r in result.records], ["0002"])
        self.assertEqual(len(result.rejects), 1)
        self.assertEqual(result.rejects[0].reason, "cancelled")
        # The reject uses the line number of the original R line (line 6).
        self.assertEqual(result.rejects[0].line_no, 6)

    def test_duplicate_token_keeps_first_and_rejects_later(self):
        line = record(token="0001")
        path = make_file([line, line])
        result = parse_file(path, GROWERS)
        self.assertEqual(len(result.records), 1)
        self.assertEqual([r.reason for r in result.rejects],
                         ["duplicate_token"])

    def test_file_with_no_end_line_is_truncated_but_keeps_records(self):
        path = make_file([record()], end=False)
        result = parse_file(path, GROWERS)
        self.assertTrue(result.truncated)
        self.assertFalse(result.count_mismatch)
        self.assertEqual(len(result.records), 1)

    def test_one_changed_digit_gives_bad_checksum(self):
        good = record(flc="63.6")
        damaged = good.replace("63.6", "63.7")  # checksum no longer matches
        path = make_file([damaged])
        result = parse_file(path, GROWERS)
        self.assertEqual(result.records, [])
        self.assertEqual([r.reason for r in result.rejects], ["bad_checksum"])

    def test_flc_boundaries_depend_on_leaf_type(self):
        # Clonal FLC 95.0 is the top of its range: accepted.
        # Seedling FLC 92.0 is above its 90.0 top: rejected.
        path = make_file([
            record(token="0001", flc="95.0", leaf="C"),
            record(token="0002", flc="92.0", leaf="S"),
        ])
        result = parse_file(path, GROWERS)
        self.assertEqual([r.token for r in result.records], ["0001"])
        self.assertEqual([r.reason for r in result.rejects],
                         ["flc_out_of_range"])

    def test_unknown_and_inactive_growers_are_rejected(self):
        path = make_file([
            record(token="0001", grower="G9999"),   # not in the register
            record(token="0002", grower="G0412"),   # status is "left"
        ])
        result = parse_file(path, GROWERS)
        self.assertEqual(result.records, [])
        self.assertEqual([r.reason for r in result.rejects],
                         ["unknown_grower", "inactive_grower"])


if __name__ == "__main__":
    unittest.main()
