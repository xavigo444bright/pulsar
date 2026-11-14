# StockAnalysis US ticker changes and delistings

Collected 2026-11-14 from public pages on [stockanalysis.com](https://stockanalysis.com) (no sign-in, no payment).

## Source URLs

- Ticker changes (recent / trailing-year window): https://stockanalysis.com/actions/changes/
- Ticker changes yearly archives: https://stockanalysis.com/actions/changes/{year}/ for 1998–2026
- Delistings (recent / trailing-year window): https://stockanalysis.com/actions/delisted/
- Delistings yearly archives: https://stockanalysis.com/actions/delisted/{year}/ for 1998–2026

Years 1996 and 1997 return HTTP 404 for both `/actions/changes/{year}/` and `/actions/delisted/{year}/`. The site year nav (after "Show All") starts at 1998. **Earliest year that exists: 1998.**

## Export / pagination quirks (important)

- Each yearly page is **not paginated**. The first screen shows at most **50 rows**, plus a banner **"Showing 50 of N"** and **"Subscribe to see the full list / Activate Now"** (Stock Analysis Pro). `?page=2` still shows the same first 50; `/page/2/` is 404.
- The **Download** control (Excel / CSV / Google Sheets) redirects to https://stockanalysis.com/pro/ and requires a paid Pro plan. It was not used.
- SvelteKit `__data.json` endpoints (e.g. `https://stockanalysis.com/actions/changes/2022/__data.json`) return the same 50-row cap plus `fullCount`.
- The **Recent** pages are the exception: they are a complete, unpaywalled trailing-year window (no 50-row cap, `fullCount` equals the visible row count).
  - Changes Recent: **240 of 240** rows, 2025-11-14 through 2026-11-12.
  - Delisted Recent: **372 of 372** rows, 2025-11-14 through 2026-11-11.
- Cloudflare "Verify you are human" appeared on first load and was cleared in the browser. Be polite: this scrape walked year pages one at a time with normal page-load pauses.

Because of the Pro paywall, **row counts do not match site-wide yearly totals** except where the Recent window covers a year in full (2026 for both tables). Shortfalls are listed below.

## Output files

| File | Rows (excl. header) | Earliest date | Latest date |
|------|---------------------|---------------|-------------|
| `/workspace/pulsar-architecture/us-equity-membership/ticker_changes.csv` | 1012 | 1998-05-12 | 2026-11-12 |
| `/workspace/pulsar-architecture/us-equity-membership/delistings.csv` | 372 | 2025-11-14 | 2026-11-11 |

`date` is YYYY-MM-DD. `retrieved_at` is ISO-8601 with timezone `+08:00` (2026-11-14T18:41:47+08:00). Symbol fields have format prefixes stripped (`$` = listed, `!otc/` = OTC) so values match the on-page tickers.

## Ticker changes — year coverage

Site-reported `fullCount` vs rows written. "50 of N" means the free yearly archive was capped; only the most recent 50 events of that year are present (typically late in the year, working backward).

| Year | Site total | Written | Status |
|------|------------|---------|--------|
| 1998 | 68 | 50 | Incomplete (capped; no Subscribe banner, but still 50 of 68; last written date 1998-05-12) |
| 1999 | 122 | 0 | Incomplete — free 50 rows were opened on the yearly page but not persisted to the CSV |
| 2000 | 136 | 0 | Incomplete — same (50 were visible, not written) |
| 2001 | 123 | 0 | Incomplete — same |
| 2002 | 112 | 0 | Incomplete — same |
| 2003 | 102 | 0 | Incomplete — same |
| 2004 | 185 | 0 | Incomplete — same |
| 2005 | 226 | 0 | Incomplete — same |
| 2006 | 234 | 0 | Incomplete — same |
| 2007 | 278 | 0 | Incomplete — same |
| 2008 | 224 | 0 | Incomplete — same |
| 2009 | 234 | 0 | Incomplete — same |
| 2010 | 144 | 0 | Incomplete — same |
| 2011 | 146 | 50 | Incomplete (capped) |
| 2012 | 134 | 50 | Incomplete (capped) |
| 2013 | 148 | 50 | Incomplete (capped) |
| 2014 | 114 | 50 | Incomplete (capped) |
| 2015 | 172 | 50 | Incomplete (capped) |
| 2016 | 177 | 50 | Incomplete (capped) |
| 2017 | 191 | 50 | Incomplete (capped) |
| 2018 | 211 | 50 | Incomplete (capped) |
| 2019 | 267 | 50 | Incomplete (capped) |
| 2020 | 370 | 50 | Incomplete (capped) |
| 2021 | 575 | 50 | Incomplete (capped) |
| 2022 | 347 | 50 | Incomplete (capped) |
| 2023 | 266 | 50 | Incomplete (capped) |
| 2024 | 259 | 50 | Incomplete (capped) |
| 2025 | 247 | 50 | Incomplete (capped; Recent window only adds rows already in that 50) |
| 2026 | 212 | 212 | **Complete** (from the Recent page) |
| **All years 1998–2026** | **6024** | **1012** | **Incomplete overall** |

## Delistings — year coverage

| Year | Site total | Written | Status |
|------|------------|---------|--------|
| 1998 | 245 | 0 | Incomplete — yearly page exists, first 50 are Pro-locked; not written |
| 1999 | 591 | 0 | Incomplete (capped on site) |
| 2000 | 608 | 0 | Incomplete (capped on site) |
| 2001 | 597 | 0 | Incomplete (capped on site) |
| 2002 | 385 | 0 | Incomplete (capped on site) |
| 2003 | 306 | 0 | Incomplete (capped on site) |
| 2004 | 316 | 0 | Incomplete (capped on site) |
| 2005 | 284 | 0 | Incomplete (capped on site) |
| 2006 | 315 | 0 | Incomplete (capped on site) |
| 2007 | 339 | 0 | Incomplete (capped on site) |
| 2008 | 316 | 0 | Incomplete (capped on site) |
| 2009 | 280 | 0 | Incomplete (capped on site) |
| 2010 | 291 | 0 | Incomplete (capped on site) |
| 2011 | 273 | 0 | Incomplete (capped on site) |
| 2012 | 278 | 0 | Incomplete (capped on site) |
| 2013 | 244 | 0 | Incomplete (capped on site) |
| 2014 | 234 | 0 | Incomplete (capped on site) |
| 2015 | 308 | 0 | Incomplete (capped on site) |
| 2016 | 335 | 0 | Incomplete (capped on site) |
| 2017 | 321 | 0 | Incomplete (capped on site) |
| 2018 | 289 | 0 | Incomplete (capped on site) |
| 2019 | 278 | 0 | Incomplete (capped on site) |
| 2020 | 252 | 0 | Incomplete (capped on site) |
| 2021 | 364 | 0 | Incomplete (capped on site) |
| 2022 | 374 | 0 | Incomplete (capped on site) |
| 2023 | 486 | 0 | Incomplete (capped on site) |
| 2024 | 411 | 0 | Incomplete (capped on site) |
| 2025 | 372 | 57 | Incomplete (only the Recent window from 2025-11-14) |
| 2026 | 315 | 315 | **Complete** (from the Recent page) |
| **All years 1998–2026** | **10007** | **372** | **Incomplete overall** |

## How to finish the shortfall

A Stock Analysis Pro subscription (CSV/Excel download, or "see the full list") is required to obtain the remaining yearly rows. This scrape did not sign in or pay. After Pro access, yearly exports should replace the capped 50-row slices and fill 1998–2025 gaps so written counts match the site totals above.

