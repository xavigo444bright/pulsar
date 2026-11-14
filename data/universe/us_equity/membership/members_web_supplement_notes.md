# members_web_supplement notes

Written 2026-11-14, retrieved_at 2026-11-14T19:33:00+08:00 (Asia/Shanghai, UTC+8). Live issuer, SEC, exchange, and company IR pages were fetched in this session (approximately 19:25 through 19:33). This supplement is an architecture table only. It is not part of the offline membership tape, does not invent OHLC bars, and does not change `members_from_source.csv`.

## Why this file exists

The settled offline snapshot at 2026-11-14T19:12:00+08:00, and the 19:14:44 follow-up, had no complete files named `SPY.csv`, `QQQ.csv`, `IWM.csv`, or `FB.csv`. Those four names were not backfilled into `members_from_source.csv`. Official identity, listing, and ticker-window facts were collected from public web sources and written here, in `instruments.csv`, and in `ticker_changes_web.csv`.

`QQQQ` is included as a fifth supplement row because it is a well-sourced historical ticker of the same ETF now listed as QQQ, and `QQQQ.csv` was also absent from the offline table. It was not one of the four requested names.

## Method

- Official names, instrument types, issuers/sponsors, exchanges, and listing or inception dates were taken from issuer product pages and factsheets, SEC filings, company IR or 8-K / 10-K text, and exchange or broker notices. Wikipedia was not used as a source.
- At least two independent sources were sought for each official listing or inception date. Where sources distinguish related dates (trust deposit vs first trade; inception vs first trading day), both are kept and labeled. A date is not chosen silently.
- Ticker changes are recorded only when a primary notice supports an effective date. A planned change that did not occur (FB to MVRS) is described in notes and is not written as a completed event.
- Public daily histories were requested from Stooq (`https://stooq.com/q/d/l/?s=...`) and the Yahoo Finance chart API (`https://query1.finance.yahoo.com/v8/finance/chart/...`). Both failed on 2026-11-14 (Stooq TLS errors or JavaScript bot-check pages; Yahoo HTTP 403). No price CSVs were written into this folder or onto the Mac tape. `first_bar_date`, `last_bar_date`, `row_count`, and `bar_source` are left empty.
- Official dates are not inferred from last_bar, from the offline tape, or from a failed bar fetch.
- Pulsar `listed_from` follows the locked rule: if the official listing/inception date is before the offline dataset start 1996-01-02, `pulsar_listed_from` is 1996-01-02; otherwise it is the official date. US-equity backtests still do not go earlier than 2021.

## The four requested names

### SPY — State Street SPDR S&P 500 ETF Trust (ETF)

- Type: exchange-traded fund, organized as a unit investment trust. Sponsor: PDR Services, LLC. Trustee: State Street Global Advisors Trust Company. Current primary listing: NYSE Arca, ticker SPY, CUSIP 78462F103, ISIN US78462F1030.
- Official listing / inception date recorded as **1993-01-22**. Corroboration: SSGA product page (Inception Date and Listing Date Jan 22, 1993, page dated Nov 14, 2026); SSGA factsheet; State Street 30-year anniversary release ("Launched on January 22, 1993"); Jan 26, 2026 SEC Rule 497 prospectus ("The Trust commenced operations on January 22, 1993 upon the initial issuance of 150,000 Units").
- **Disagreement / related date:** the same Jan 26, 2026 prospectus also says "from 1/29/93 (the first day of trading) through 12/31/25." SSGA's "Listing Date" column is 1993-01-22; the prospectus calls 1993-01-29 the first trading day. Both are kept. `official_listed_from` uses 1993-01-22 (issuer inception/listing date and prospectus commencement / initial issuance). This disagreement does not change Pulsar `listed_from`.
- Pulsar `listed_from`: **1996-01-02**, because 1993-01-22 is before the offline dataset start.
- Ticker: no well-sourced historical ticker change was found. The fund legal/brand name changed from SPDR S&P 500 ETF Trust to State Street SPDR S&P 500 ETF Trust effective 2026-01-26; the ticker stayed SPY (PDR Services LLC / NYSE announcement dated Jan 13, 2026).
- Status: still listed as of retrieval (SSGA product page as of Nov 14, 2026). Not in the offline tape.
- Why missing: the exact file was absent. The instrument is an ETF. No source was found that proves the per-ticker US *stock* daily dump excluded ETFs, so that reason is not asserted.

### QQQ — Invesco QQQ Trust, Series 1 (ETF)

- Type: exchange-traded fund, organized as a unit investment trust. Sponsor: Invesco Capital Management LLC. Trustee in the 2022 prospectus: The Bank of New York Mellon. Current primary listing: Nasdaq, ticker QQQ, CUSIP 46090E103 / ISIN US46090E1038 (2022 Form 485BPOS and Invesco Hong Kong factsheet as of 30 Sep 2026).
- Official listing / inception date recorded as **1999-03-10**. Corroboration: Invesco QQQ homepage ("inception date of March 10, 1999"); Invesco Hong Kong factsheet ("Fund inception: 10 March, 1999"); Invesco Ltd. 20-year press release dated March 11, 2019 ("Launched on March 10, 1999").
- **Related but distinct date:** the Jan 27, 2022 SEC 485BPOS identifies **March 4, 1999** as the Initial Date of Deposit and the date the Trust Agreement became effective. That filing was searched for "March 10, 1999" and did not contain it. March 4 is recorded as trust formation / initial deposit, not as the listing or inception date used for `official_listed_from`.
- Pulsar `listed_from`: **1999-03-10**.
- Ticker history, same instrument, recorded only from primary notices:
  - 1999-03-10 through 2004-11-30: QQQ on the American Stock Exchange.
  - Effective 2004-12-01: listing moved to Nasdaq and the symbol changed from QQQ to QQQQ (ISE Market Operations Information Circular 2004-26, dated December 1, 2004; Fidelity client notice that QQQ traded in the regular AMEX session on November 30, 2004 and that QQQQ trading on Nasdaq began December 1, 2004). The option symbol remained QQQ per the ISE circular.
  - Effective 2011-03-23: symbol changed from QQQQ back to QQQ (Invesco PowerShares release dated March 22, 2011; Nasdaq Equity Trader Alert #2011-21, current symbol QQQQ through March 22, 2011, new symbol QQQ as of March 23, 2011). The fund remained on Nasdaq.
- **CUSIP note:** the 2011 Nasdaq alert listed CUSIP 73935A104; current official documents use 46090E103. The difference is noted; no CUSIP-change date is recorded.
- Former registrant / product names in SEC and sponsor materials include NASDAQ-100 Trust Series 1, NASDAQ-100 Index Tracking Stock, and PowerShares QQQ Trust, Series 1.
- Status: still listed as of retrieval. Not in the offline tape (neither `QQQ.csv` nor `QQQQ.csv`).
- Why missing: same conservative statement as SPY — file absent; instrument is an ETF; exclusion is not proved.

### IWM — iShares Russell 2000 ETF (ETF)

- Type: exchange-traded fund. Current name: iShares Russell 2000 ETF. Earlier name in the May 12, 2000 (revised September 15, 2000) iShares Trust prospectus: iShares Russell 2000 Index Fund. Current context: iShares Trust, advisor BlackRock Fund Advisors, distributor BlackRock Investments, LLC. At the 2000 prospectus the advisor was Barclays Global Fund Advisors. Current listing: NYSE Arca. CUSIP 464287655, already printed in the 2000 prospectus and still used on the BlackRock product page.
- Official listing / inception date recorded as **2000-05-22**. Corroboration: BlackRock product page Fund Launch Date May 22, 2000; iShares factsheet as of September 30, 2026 (Fund Launch Date 05/22/2000); August 1, 2025 SEC summary prospectus, Form 497K, performance table heading "(Inception Date: 05/22/2000)".
- The 2000 iShares Trust prospectus is dated May 12, 2000, before launch. It already lists AMEX Trading Symbol IWM and CUSIP 464287655, and says the funds "are listed for trading on the American Stock Exchange LLC," but it does not contain a sentence that the fund commenced operations on May 22, 2000.
- Pulsar `listed_from`: **2000-05-22**.
- Ticker: no well-sourced later ticker change was found.
- Status: still listed as of retrieval (BlackRock page with NAV as of Nov 12–13, 2026 and a closing price as of Nov 13, 2026). Not in the offline tape.
- Why missing: same conservative statement as SPY and QQQ.

### FB — former ticker of Meta Platforms, Inc. (common stock)

- Type: Class A common stock. This is a ticker-identity issue, not a missing company. `maps_to_symbol` is META.
- Official first listing / first-trade date recorded as **2012-05-18**. Corroboration: Facebook, Inc. Form 10-K for the year ended December 31, 2012 ("Our Class A common stock has been listed on the NASDAQ Global Select Market under the symbol 'FB' since May 18, 2012. Prior to that time, there was no public market for our stock," and the stock-performance graph is measured "from May 18, 2012 (the date our Class A common stock commenced trading on the NASDAQ Global Select Market)"). The company IPO pricing release dated May 17, 2012 said the shares were "expected to begin trading on the NASDAQ Global Select Market on May 18, 2012, under the symbol 'FB.'" The May 17, 2012 Form 424B4 said the Class A shares had been approved for listing under FB; it also said the underwriters expected to deliver the shares on May 22, 2012, which is the settlement date, not the first trade date.
- Pulsar `listed_from`: **2012-05-18**.
- Corporate name change, distinct from the later ticker change: on 2021-10-28, Facebook, Inc. changed its corporate name to Meta Platforms, Inc. (Form 8-K). The ticker was still FB on that filing's cover.
- Planned ticker change that did **not** occur: the same October 28, 2021 8-K and the company blog said the company intended / expected Class A shares to cease trading as FB and begin trading as **MVRS** on December 1, 2021. That change is not recorded as completed. Evidence it did not take effect: the May 31, 2022 Form 8-K still registered the trading symbol as FB and announced that shares would begin trading under META prior to market open on June 9, 2022, replacing FB, "which has been used since its initial public offering in 2012." CUSIP unchanged; no shareholder action required.
- Completed ticker change: **FB → META effective 2022-06-09**, prior to the open. Last FB trading day: **2022-06-08** (MIAX options alert: GTC orders in FB canceled at the close on June 8, 2022; symbol change effective June 9, 2022). Research for 2012-05-18 through 2022-06-08 should use FB, not META. Research on or after 2022-06-09 should use META.
- Status: FB is a former ticker. The company remains listed under META. Form 10-K for the year ended December 31, 2025, filed 2026-01-28, registers Class A common stock, trading symbol META, on The Nasdaq Stock Market LLC. A Form 10-Q was also filed 2026-10-21.
- Offline-tape fact, already in `members_from_source.csv` and not used as an official-date source: META is present with `listed_from` / `first_bar_date` 2012-05-18, `last_bar_date` 2026-10-14, `row_count` 3622. That file appears to carry the pre-rename history. Official rename dates come from the SEC and IR sources above, not from `last_bar`.

## What was not found or not fetched

- Yahoo Finance and Stooq daily histories were requested and failed, so no public first_bar / last_bar / row_count is tabulated.
- No source was found that states, as a fact about this specific offline dump, that ETFs were excluded. SPY, QQQ, and IWM are ETFs and their exact files were absent; that is all that is claimed.
- No well-sourced ticker change was found for SPY or IWM.
- The Nasdaq IR page for the QQQ 10-year anniversary returned HTTP 403 to the fetcher; inception/first-trade for QQQ was instead taken from Invesco's own pages and Invesco's 20-year press release.
- A CUSIP-change date for QQQ (73935A104 vs 46090E103) was not found.
- Bloomberg and Reuters pages on the delayed MVRS ticker were not used (paywall / unauthorized). The non-occurrence of MVRS is supported by Meta's own later 8-K.

## Files written (box only)

- `/workspace/pulsar-architecture/us-equity-membership/members_web_supplement.csv`
- `/workspace/pulsar-architecture/us-equity-membership/instruments.csv`
- `/workspace/pulsar-architecture/us-equity-membership/ticker_changes_web.csv` (kept separate from the incomplete StockAnalysis scrape in `ticker_changes.csv`)
- `/workspace/pulsar-architecture/us-equity-membership/sources.csv`
- This notes file.

`members_from_source.csv` was not modified (mtime remains 2026-11-14T19:15:47+08:00). A short pointer was added under Watched names in `members_from_source_notes.md` without changing snapshot facts. The Pulsar repo, the Mac tape at `/Users/xavigo4bright/Downloads/us_stock_daily`, and TWS price archives were not touched.

## IBKR coverage (locked 2026-11-14)

Ruiyi locked that SPY, QQQ, and IWM should be completed via IBKR, and that FB should only be recorded as META's former ticker, with no separate FB backfill.

Existing local TWS daily tapes were inspected on 2026-11-14 (Asia/Shanghai), read-only, at `data/tapes/ibkr_equity/{SPY,QQQ,IWM}_1d.json`. All three are `kind=short_cache`, 2,000 bars, US session dates 2018-11-29 through 2026-11-13 (`as_of=2026-11-13T00:00:00-05:00`). File mtimes: SPY 2026-11-14T17:03:27+08:00, QQQ 2026-11-14T17:03:41+08:00, IWM 2026-11-14T17:04:00+08:00. Those first/last dates and the 2,000-bar counts were written into `members_web_supplement.csv` as `first_bar_date` / `last_bar_date` / `row_count` / `bar_source`.

This cache already spans about eight calendar years, which is long enough for the locked 5-year daily gate. It is not a complete history from official inception (SPY 1993-01-22, QQQ 1999-03-10, IWM 2000-05-22). The TWS first bar must not replace `pulsar_listed_from` or official listing dates, and these names must not be routed into the short-sample channel because the local cache starts in 2018.

No new TWS pull was started in this pass. The offline membership snapshot was not changed. No prices were written into the offline `us_stock_daily` folder, and TWS tapes were not overwritten. There is no local `FB_1d.json`; META already has an offline-tape history from 2012-05-18 and a local TWS daily tape, and FB remains an alias only.

A longer history-only TWS backfill, beyond the 2,000-bar short cache, would need TWS open and is not started until Ruiyi confirms.
