# members_from_source notes

Refreshed 2026-11-14 from a read-only snapshot of Ruiyi's offline US daily tape, after Ruiyi said “再刷一次”. This table is a membership/start-end index only. It does not invent official IPO or delisting dates. Price CSVs were not copied or overwritten, and the Pulsar repo was not touched.

## Snapshot

- snapshot_time: 2026-11-14T19:12:00+08:00 (Asia/Shanghai, UTC+8)
- dataset path: `/Users/xavigo4bright/Downloads/us_stock_daily` (one CSV per ticker)
- files in snapshot: 10,084 (10,084 complete CSV, 0 incomplete download markers, 0 other files, 0 zero-byte CSVs)
- files processed: 10,084
- snapshot total bytes: 2,194,401,644 (2.044 GiB); complete CSV bytes: 2,194,401,644 (2.044 GiB)
- newest file at snapshot: YS.csv
- newest file mtime at snapshot: 2026-11-14T19:04:41+08:00
- newest mtime age at snapshot: 439.4 seconds
- oldest file mtime at snapshot: 2026-11-14T18:07:49+08:00 (AEAC.csv)
- incomplete files at snapshot: none
- folder still growing at snapshot?: **no** — the folder was treated as settled
- Settle evidence, all times Asia/Shanghai (UTC+8):
  - A first check at 2026-11-14T19:06:22+08:00 found 10,084 files, 10,084 complete CSVs, no `.downloading` / `.baiduyun` markers, and newest file YS.csv with mtime 2026-11-14T19:04:41+08:00 (lag ≈101.9 seconds). A lag of about 102 seconds was not treated as settled, because the previous Baidu Yun copy had kept growing after apparent short pauses.
  - After waiting the required 2 minutes, a recheck at 2026-11-14T19:08:36+08:00 found the same file count (10,084 complete CSVs), still no download markers, and the same newest mtime 2026-11-14T19:04:41+08:00, now 235.7 seconds old and not advancing.
  - The snapshot at 2026-11-14T19:12:00+08:00 again found 10,084 complete CSVs, no markers, and the same newest mtime, by then 439.4 seconds old.
- Processing ran from 2026-11-14T19:12:00+08:00 to 2026-11-14T19:13:55+08:00. missing at process time: 0; size changed between snapshot and process: 0; process errors: 0.
- A short follow-up check at end of processing (2026-11-14T19:13:55+08:00 Asia/Shanghai) found 10,084 complete CSVs, no incomplete markers, newest still YS.csv at 2026-11-14T19:04:41+08:00 (lag 554.1 seconds), files that arrived after the snapshot: 0, files that disappeared: 0.
- A later follow-up at 2026-11-14T19:14:44+08:00 still found 10,084 files, no markers, and the same newest mtime (lag 603.8 seconds). The folder was not growing during or after this scan.
- The table covers only the complete CSV files that existed at snapshot time. No files arrived after the snapshot, so none were held back.

## Dataset date span

- dataset start (global min first_bar_date): 1996-01-02
- dataset end (global max last_bar_date): 2026-10-14
- Confirmed against the expected start 1996-01-02: yes, matches
- total data rows across snapshot files: 29,616,667

## listed_from rules

- If a name's first bar equals the dataset start (1996-01-02), `listed_from` is that first bar date and `listed_from_rule=dataset_start`. Do not research a pre-1996 IPO.
- If the first bar is later than the dataset start, `listed_from` is the first bar date and `listed_from_rule=first_bar`. This is the source's listing/start date, not necessarily the legal IPO.
- names with first bar at dataset start: 1,446
- names with first bar later than dataset start: 8,638
- names with no usable bars: 0

## last_bar_date vs dataset end

- names whose last_bar_date equals the dataset end (2026-10-14): 6,383
- names whose last_bar_date ends earlier (possible delists, renames, or coverage gaps; not official delist dates): 3,701
- most common last_bar_date values: 2026-10-14 (6383), 2026-10-12 (50), 2026-02-10 (36), 2026-10-13 (27), 2023-05-23 (24), 2025-04-24 (20), 2022-02-09 (19), 2025-07-14 (18)
- The 3,701 early endings include names that merely missed the last session or two (27 end on 2026-10-13; 50 end on 2026-10-12). Those are not automatically delists.
- Early-ending or special examples already in this snapshot: SIVB (last 2023-03-09), AAWW (last 2023-03-17), ABC (last 2023-09-25), ZVO (last 2022-11-09), SQ (last 2025-01-24), FI (last 2025-11-11), TWTR (last 2022-10-27), BBBY (last 2026-08-17). Official delist/rename dates are not inferred here.

## Header and quality flags

- header_ok: 10,084; header mismatch: 0
- Observed header (typical, 10,084 files): `date,open,high,low,close,adjClose,volume,marketCap,change,changePercent,vwap`
- Documented field list was `date, open, high, low, close, adjclose, volume, change, changePercent, vwap, marketcap`. The files use camelCase `adjClose` / `marketCap` and place `marketCap` before the change fields. `header_ok` is true when the field *set* matches case-insensitively.
- empty files: 0
- names with marketCap None/empty in at least one row: 831
- names flagged for marketCap all-zero or mostly zero: 124 (all-zero 100; mostly-zero 24)
- names with an obvious calendar gap (>14 days between consecutive bars): 640
- names flagged as unusual symbols (hyphen suffix, possible unit/warrant suffix of length >= 5, test symbol, dot in symbol): 394, of which test symbols: 1 (ZXZZT); hyphen suffix: 54; possible unit suffix: 186; possible warrant suffix: 153; dot in symbol: 0
- unusual examples: AAC-UN [hyphen_suffix:UN(unit)], AACOU [possible_unit_suffix:U], AACOW [possible_warrant_suffix:W], AACPU [possible_unit_suffix:U], ACAAU [possible_unit_suffix:U], ACGCU [possible_unit_suffix:U], ACGCW [possible_warrant_suffix:W], ADACU [possible_unit_suffix:U], ADACW [possible_warrant_suffix:W], AEAQU [possible_unit_suffix:U], AEAQW [possible_warrant_suffix:W], AESPU [possible_unit_suffix:U]
- 4-letter tickers that merely end in U or W were not auto-flagged, because many are ordinary common stocks.

## Watched names

Presence of names called out for the refresh. Missing means no complete CSV with that exact ticker was in the snapshot. Exact filenames were checked for the names still absent: `FB.csv`, `SPY.csv`, `QQQ.csv`, `IWM.csv`. Those four were also still absent on disk in the 19:14:44 follow-up. Absence is reported as a file-level fact; this note does not infer a reason, such as ETFs being excluded from the tape.

A later web supplement covers the four names that were absent from this snapshot (SPY, QQQ, IWM, and FB), plus official listing dates and ticker windows. See `members_web_supplement.csv`, `instruments.csv`, `ticker_changes_web.csv`, and `members_web_supplement_notes.md`. Those files were not derived from this offline tape, and this snapshot's file-level facts are unchanged: exact filenames `FB.csv`, `SPY.csv`, `QQQ.csv`, and `IWM.csv` were absent at 19:12:00 and still absent at 19:14:44. META remains in this table from 2012-05-18.

- TWTR: present, listed_from=2013-11-07 (first_bar), first_bar_date=2013-11-07, last_bar_date=2022-10-27, row_count=2259, header_ok=true, notes=(none). Last bar is before the dataset end; no official delist date is inferred here.
- BBBY: present, listed_from=1996-01-02 (dataset_start), first_bar_date=1996-01-02, last_bar_date=2026-08-17, row_count=7703, header_ok=true, notes=(none). Last bar is before the dataset end; no official delist or ticker-reuse date is inferred here.
- META: present, listed_from=2012-05-18 (first_bar), first_bar_date=2012-05-18, last_bar_date=2026-10-14, row_count=3622, header_ok=true, notes=(none). First bar is Facebook's IPO date; the META file appears to carry the pre-rename history, and no separate FB.csv was found.
- FB: **not present** as a complete CSV in this snapshot. Exact filename checked: `FB.csv`. See META above.
- FI: present, listed_from=1996-01-02 (dataset_start), first_bar_date=1996-01-02, last_bar_date=2025-11-11, row_count=7516, header_ok=true, notes=(none). Last bar is before the dataset end; no official rename/delist date is inferred here.
- FISV: present, listed_from=1996-01-02 (dataset_start), first_bar_date=1996-01-02, last_bar_date=2026-10-14, row_count=7747, header_ok=true, notes=(none). This file was not in the prior 18:39:42 snapshot.
- SQ: present, listed_from=2015-11-19 (first_bar), first_bar_date=2015-11-19, last_bar_date=2025-01-24, row_count=2308, header_ok=true, notes=(none). Last bar is before the dataset end; no official rename date is inferred here.
- XYZ: present, listed_from=2015-11-19 (first_bar), first_bar_date=2015-11-19, last_bar_date=2026-10-14, row_count=2740, header_ok=true, notes=(none). First bar matches SQ's first bar; no official rename date is inferred here. This file was not in the prior 18:39:42 snapshot.
- SPY: **not present** as a complete CSV in this snapshot. Exact filename checked: `SPY.csv`. Still absent in the 19:14:44 follow-up.
- MSFT: present, listed_from=1996-01-02 (dataset_start), first_bar_date=1996-01-02, last_bar_date=2026-10-14, row_count=7747, header_ok=true, notes=(none)
- NVDA: present, listed_from=1999-01-22 (first_bar), first_bar_date=1999-01-22, last_bar_date=2026-10-14, row_count=6975, header_ok=true, notes=(none)
- TSLA: present, listed_from=2010-06-29 (first_bar), first_bar_date=2010-06-29, last_bar_date=2026-10-14, row_count=4099, header_ok=true, notes=(none)
- AAPL: present, listed_from=1996-01-02 (dataset_start), first_bar_date=1996-01-02, last_bar_date=2026-10-14, row_count=7747, header_ok=true, notes=(none)
- SIVB: present, listed_from=2003-09-10 (first_bar), first_bar_date=2003-09-10, last_bar_date=2023-03-09, row_count=4807, header_ok=true, notes=obvious_gap:2005-08-17>2006-01-12:148d
- QQQ: **not present** as a complete CSV in this snapshot. Exact filename checked: `QQQ.csv`. Still absent in the 19:14:44 follow-up.
- IWM: **not present** as a complete CSV in this snapshot. Exact filename checked: `IWM.csv`. Still absent in the 19:14:44 follow-up.
- AMZN: present, listed_from=1997-05-15 (first_bar), first_bar_date=1997-05-15, last_bar_date=2026-10-14, row_count=7400, header_ok=true, notes=(none)
- ZXZZT: present, listed_from=2003-09-10 (first_bar), first_bar_date=2003-09-10, last_bar_date=2026-10-14, row_count=4424, header_ok=true, notes=marketCap_all_zero;obvious_gap:2025-02-06>2025-06-17:131d;test_symbol

## Comparison to the previous 18:39:42 snapshot

- The previous snapshot at 2026-11-14T18:39:42+08:00 (Asia/Shanghai) had 5,646 complete CSV files (plus one incomplete download marker), 1,200,592,589 bytes, 16,195,547 data rows, dataset span 1996-01-02 to 2026-10-14, 785 `dataset_start` / 4,861 `first_bar`, 3,527 names ending on 2026-10-14 and 2,119 ending earlier. It was explicitly flagged as not settled. Watched names then present: META, FI, SQ, NVDA, AAPL, SIVB, ZXZZT. Watched names then absent: TWTR, BBBY, FB, FISV, XYZ, SPY, MSFT, TSLA, QQQ, IWM, AMZN.
- This snapshot has 10,084 complete CSV files (+4,438 vs 5,646), 2,194,401,644 bytes, 29,616,667 data rows, 1,446 `dataset_start` / 8,638 `first_bar`, 6,383 ending on the dataset end and 3,701 ending earlier.
- All 5,646 names from the prior table are still present; no deletions were observed relative to that snapshot.
- Newly arrived watched names versus the 18:39:42 table: TWTR, BBBY, FISV, XYZ, MSFT, TSLA, AMZN. FISV and XYZ being present is new versus that snapshot, which already had FI and SQ but not FISV.csv or XYZ.csv. META is still present from 2012-05-18, with no FB.csv in either snapshot.
- Still missing after this settled snapshot: FB, SPY, QQQ, IWM (exact filenames `FB.csv`, `SPY.csv`, `QQQ.csv`, `IWM.csv` were checked and were absent).

## Output

- `/workspace/pulsar-architecture/us-equity-membership/members_from_source.csv`
- `/workspace/pulsar-architecture/us-equity-membership/members_from_source_notes.md`
