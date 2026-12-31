# Task 2: Data File Parser Package and CLI

A Python tool for Devamalai Small Tea Growers' Co-operative (fictional). It
reads the KOLUNTHULOG KL-3 leaf-scale export files from all eight village
collection centres, checks every bag line against `FORMAT-SPEC.md`, and
writes one clean data file plus a list of the broken lines with reasons.

## Explanation

Start it from this folder with `python -m klparse exports --growers growers.csv --out out`. One loop reads all 32 `.kl3` files in the `exports` folder, sorted by file name. For every bag line it checks, in the spec's order, the field count, the checksum, the field formats, duplicate tokens, the grower register, and the quantity, FLC and moisture ranges. It also handles comma decimals, pounds-to-kilograms conversion, lower-case grower codes, cancelled bags, byte order marks, both date formats and unknown line types. Good bags go to `out/collections.jsonl`, and every broken or cancelled line goes to `out/rejects.csv` with its reason, while `out/summary.json` holds the totals. On the 32 files in this repository it accepted 1738 records (39541.94 kg) and found 61 broken or cancelled lines, with 15 unknown lines ignored.

## How to run

```bash
python -m klparse exports --growers growers.csv --out out
```

Output of that run:

```text
Read 32 files: 1738 records accepted (39541.94 kg), 61 lines rejected, 15 lines ignored.
  malformed: 6
  bad_checksum: 12
  duplicate_token: 8
  unknown_grower: 6
  inactive_grower: 4
  qty_out_of_range: 5
  flc_out_of_range: 5
  moisture_out_of_range: 4
  cancelled: 11
  truncated files: C07_2026-11-15_E.kl3
  count mismatch files: C03_2026-11-14_E.kl3
Wrote collections.jsonl, rejects.csv and summary.json to out/
```

This writes three files into `out/`:

- `collections.jsonl` — one JSON object per accepted bag, sorted by centre,
  date, shift (morning first), then token.
- `rejects.csv` — header `source_file,line_no,reason,raw_line`, one row per
  rejected or cancelled line, sorted by file name and line number. Every
  broken line has a reason.
- `summary.json` — files read, records accepted, total kilograms, reject
  counts by reason, ignored lines, and the truncated / count-mismatch
  file names.

Only Python 3.9 or newer is needed; the tool uses only the standard library.
Run it from this repository folder so Python can find the `klparse` package
(or set `PYTHONPATH` to this folder when running from somewhere else — the
exports, growers and out paths can then point anywhere).

## Tests

```bash
python -m unittest discover -s tests -v
```

```text
test_one_changed_digit_changes_checksum (test_checksum.ChecksumTests.test_one_changed_digit_changes_checksum) ... ok
test_real_line_from_sample (test_checksum.ChecksumTests.test_real_line_from_sample) ... ok
test_spec_worked_example (test_checksum.ChecksumTests.test_spec_worked_example) ... ok
test_byte_order_mark_and_crlf_are_accepted (test_rules.RuleTests.test_byte_order_mark_and_crlf_are_accepted) ... ok
test_cancelled_bag_moves_to_rejects (test_rules.RuleTests.test_cancelled_bag_moves_to_rejects) ... ok
test_comma_decimals_are_accepted (test_rules.RuleTests.test_comma_decimals_are_accepted) ... ok
test_duplicate_token_keeps_first_and_rejects_later (test_rules.RuleTests.test_duplicate_token_keeps_first_and_rejects_later) ... ok
test_file_with_no_end_line_is_truncated_but_keeps_records (test_rules.RuleTests.test_file_with_no_end_line_is_truncated_but_keeps_records) ... ok
test_flc_boundaries_depend_on_leaf_type (test_rules.RuleTests.test_flc_boundaries_depend_on_leaf_type) ... ok
test_lb_file_is_converted_to_kg_before_validating (test_rules.RuleTests.test_lb_file_is_converted_to_kg_before_validating) ... ok
test_lower_case_grower_code_is_output_upper_case (test_rules.RuleTests.test_lower_case_grower_code_is_output_upper_case) ... ok
test_one_changed_digit_gives_bad_checksum (test_rules.RuleTests.test_one_changed_digit_gives_bad_checksum) ... ok
test_slash_date_format_is_accepted (test_rules.RuleTests.test_slash_date_format_is_accepted) ... ok
test_unknown_and_inactive_growers_are_rejected (test_rules.RuleTests.test_unknown_and_inactive_growers_are_rejected) ... ok
test_accepted_records_match_expected (test_sample.SampleFileTests.test_accepted_records_match_expected) ... ok
test_growers_loaded (test_sample.SampleFileTests.test_growers_loaded) ... ok
test_header (test_sample.SampleFileTests.test_header) ... ok
test_no_warnings_on_clean_file (test_sample.SampleFileTests.test_no_warnings_on_clean_file) ... ok
test_rejects_match_expected (test_sample.SampleFileTests.test_rejects_match_expected) ... ok

----------------------------------------------------------------------
Ran 19 tests in 0.011s

OK
```

The 8 provided tests (3 checksum + 5 worked-example) pass, plus 11 tests of
my own in `tests/test_rules.py`, one small `.kl3` file per rule: comma
decimals, an `LB` file, a byte order mark with CRLF endings, the
`YYYY/MM/DD` date, a lower-case grower code, a cancelled bag, a duplicate
token, a file with no `#END` line, a changed digit giving `bad_checksum`,
the FLC boundaries for clonal and seedling leaf, and unknown / inactive
growers.

## Output checker

```bash
python tools/check_output.py out
```

```text
PASS  collections.jsonl exists
PASS  rejects.csv exists
PASS  summary.json exists
PASS  every line of collections.jsonl is valid JSON
PASS  every record has exactly the agreed keys, in order
PASS  dates are YYYY-MM-DD
PASS  shift is M or E
PASS  grower codes are upper case G + 4 digits
PASS  leaf is clonal or seedling
PASS  kg, flc and moisture are JSON numbers, not strings
PASS  all kg values are inside 0.50-120.00
PASS  no two records share centre + date + shift + token
PASS  records are sorted by centre, date, shift (M first), token
PASS  rejects.csv has the agreed header
PASS  every reject has a known reason code
PASS  summary.json has exactly the agreed keys
PASS  summary records_accepted equals lines in collections.jsonl
PASS  summary rejected counts add up to the rows in rejects.csv
PASS  summary kg_accepted equals the sum of kg in collections.jsonl

All shape checks passed.
```

## Missing folder

```bash
python -m klparse no-such-folder --growers growers.csv --out out
```

prints one clear line and exits with code 1 (no traceback):

```text
Error: exports folder not found: no-such-folder
```

The same happens for a missing growers file:
`Error: growers file not found: <path>`, exit code 1.

## Problems I found in the files

One example file and line for each kind of problem (line numbers are the
physical line in that file):

- Damaged line, checksum does not match (`bad_checksum`, 12 lines) —
  `C02_2026-11-14_E.kl3` line 32.
- Malformed line, for example `--` instead of a number, a missing field,
  a bad time or a wrong leaf code (`malformed`, 6 lines) —
  `C01_2026-11-15_M.kl3` line 56.
- Same bag sent twice after a power cut (`duplicate_token`, 8 lines) —
  `C01_2026-11-14_E.kl3` line 30.
- Grower code not in `growers.csv` (`unknown_grower`, 6 lines) —
  `C03_2026-11-14_M.kl3` line 33.
- Grower who has left the co-operative (`inactive_grower`, 4 lines) —
  `C02_2026-11-15_M.kl3` line 11.
- Quantity outside 0.50-120.00 kg (`qty_out_of_range`, 5 lines) —
  `C01_2026-11-15_E.kl3` line 48 (199.99 kg).
- FLC outside the range for its leaf type (`flc_out_of_range`, 5 lines) —
  `C01_2026-11-15_E.kl3` line 26 (clonal FLC 96.5, top is 95.0).
- Moisture outside 0.5-20.0 (`moisture_out_of_range`, 4 lines) —
  `C02_2026-11-14_M.kl3` line 22 (0.3, probe not in the leaf).
- Bag cancelled by the operator with an `X` line (`cancelled`, 11 lines) —
  `C01_2026-11-14_E.kl3` line 21, cancelled by the `X|0013|RE-WEIGH` line
  at line 23; the bag is removed from the accepted records and written to
  `rejects.csv` with reason `cancelled`.
- Unknown line types from newer firmware, ignored but counted (15 lines) —
  `C08_2026-11-14_M.kl3` line 61 (`H|11:18|94`) and line 68
  (`P|11:25|MAINS-ON`); all 15 are in the C08 files.
- Truncated file with no `#END` line — `C07_2026-11-15_E.kl3` (the good
  records in it are still kept).
- `#END` count does not match the number of `R` lines —
  `C03_2026-11-14_E.kl3` says `#END 0055` but has 54 `R` lines.
- Comma decimal separators from firmware 2.0.11 — `C05_2026-11-14_M.kl3`
  line 8 (`11,54` means 11.54); all C05 files use commas.
- One centre weighs in pounds (`#UNIT LB`) — `C06_2026-11-14_M.kl3` line 5;
  quantities are converted with kg = pounds x 0.4536 (round half up)
  before the 120.00 kg limit is checked, so the kilograms after
  conversion are compared, not the number written in the file.
- Byte order mark and Windows CRLF line endings — `C04_2026-11-14_M.kl3`
  line 1; all C04 files have both.
- Old date format `YYYY/MM/DD` — `C02_2026-11-14_M.kl3` line 3
  (`#DATE 2026/11/14`); all C02 files use it.
- Lower-case grower codes — `C03_2026-11-14_M.kl3` line 8 (`g0075`),
  output as `G0075`.

## Large files

The largest real exports are 83 lines (`C08_2026-11-14_M.kl3`) and
2899 bytes (`C03_2026-11-14_M.kl3`). This command makes a test file about 100 times
larger (8000 valid records, 312078 bytes) by repeating valid records with
unique tokens; the large file is not stored in the repository:

```bash
python tools/make_large_file.py /tmp/large.kl3 8000
```

Time and memory were measured with `time.perf_counter()` (best and average
of 5 runs of `parse_file()` on that file) and `tracemalloc` (peak), and the
slowest parts were found with `cProfile`. The profile showed the time is
spread over the per-line checks (number parsing, checksum, decimal
rounding); no single part dominates. The one improvement I made was memory:
the parser first read the whole file into a list of lines, and now it
streams the file twice (headers first, then records), so a large file is
never held in memory as a list of lines.

| Version | Best time | Average time | Peak memory (tracemalloc) |
| --- | --- | --- | --- |
| Before (whole file read into a list) | 0.0897 s | 0.1001 s | 7638.5 KiB |
| After (streamed, two passes) | 0.0877 s | 0.0928 s | 6961.3 KiB |

8000 records parse in under 0.1 seconds with under 7 MB peak memory, and
all 8000 records were accepted with no rejects, so this is fast and small
enough for files far larger than a real weighment round.

## Repository layout

- `klparse/` — the package: `parser.py` (the 9 validation rules),
  `checksum.py` and `models.py` (provided, unchanged), `__main__.py`
  (the command-line tool).
- `tests/` — provided tests plus `tests/test_rules.py` (my 11 tests) and
  the worked-example data in `tests/data/`.
- `exports/` — the 32 KL-3 export files; `growers.csv` — the grower register.
- `out/` — `collections.jsonl`, `rejects.csv`, `summary.json` from the run
  above.
- `tools/check_output.py` — the provided output shape checker;
  `tools/make_large_file.py` — makes the large test file.
- `FORMAT-SPEC.md` — the format and validation rules the parser follows.
