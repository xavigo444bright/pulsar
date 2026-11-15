"""Reproducible US equity seed: listing windows, ticker changes, delistings.

This is an archive of tradable names, not today's SCREEN strip and not a
locked integer count. Dates are calendar days. Newer listings have their
own listed_from so they cannot be copied back into an earlier as_of.
"""

from __future__ import annotations

from typing import Any

# Older names in this archive are treated as tradable from this day unless
# a row sets a more specific listed_from. Not an IPO research product.
ARCHIVE_KNOWN_FROM = "1990-01-02"

# Listings (or relistings) after 2010 that must not leak into earlier as_of.
LISTED_FROM = {
    "AAL": "2013-12-09",
    "ABBV": "2013-01-02",
    "ABNB": "2020-12-10",
    "AFRM": "2021-01-13",
    "APP": "2021-04-15",
    "ARM": "2023-09-14",
    "AXON": "2001-06-07",
    "CARR": "2020-04-03",
    "CEG": "2022-01-19",
    "CFG": "2014-09-24",
    "COIN": "2021-04-14",
    "CRWD": "2019-06-12",
    "CTVA": "2019-06-03",
    "DASH": "2020-12-09",
    "DDOG": "2019-09-19",
    "DELL": "2018-12-28",
    "DOW": "2019-03-20",
    "ENPH": "2012-03-30",
    "FANG": "2013-10-17",
    "FOX": "2019-03-19",
    "FOXA": "2019-03-19",
    "GEHC": "2023-01-04",
    "GEV": "2024-04-02",
    "GM": "2010-11-18",
    "HLT": "2013-12-12",
    "HOOD": "2021-07-29",
    "HPE": "2015-11-02",
    "IR": "2017-05-12",
    "KHC": "2015-07-06",
    "KVUE": "2023-05-04",
    "LCID": "2021-07-23",
    "LIN": "2018-10-29",
    "META": "2012-05-18",
    "MRNA": "2018-12-07",
    "NET": "2019-09-13",
    "NOW": "2012-06-29",
    "OKTA": "2017-04-07",
    "OTIS": "2020-04-03",
    "PANW": "2012-07-20",
    "PARA": "2006-01-03",
    "PAYC": "2014-04-15",
    "PLTR": "2020-09-30",
    "PSX": "2012-05-01",
    "PYPL": "2015-07-20",
    "RIVN": "2021-11-10",
    "SHOP": "2015-05-21",
    "SNOW": "2020-09-16",
    "SQ": "2015-11-19",
    "XYZ": "2015-11-19",
    "SYF": "2014-07-31",
    "TSLA": "2010-06-29",
    "TTD": "2016-09-21",
    "UBER": "2019-05-10",
    "V": "2008-03-19",
    "VLTO": "2023-10-17",
    "WBD": "2008-09-18",
    "ZS": "2018-03-16",
    "ZTS": "2013-02-01",
    "SPY": "1996-01-02",
    "QQQ": "1999-03-10",
    "IWM": "2000-05-22",
    "DIA": "1998-01-20",
    "AAPL": "1980-12-12",
    "MSFT": "1986-03-13",
    "NVDA": "1999-01-22",
    "AMZN": "1997-05-15",
    "GOOGL": "2004-08-19",
    "GOOG": "2014-04-03",
    "NFLX": "2002-05-23",
    "AMD": "1972-09-27",
    "INTC": "1971-10-13",
    "AVGO": "2009-08-06",
    "ORCL": "1986-03-12",
    "CSCO": "1990-02-16",
    "ADBE": "1986-08-20",
    "CRM": "2004-06-23",
    "QCOM": "1991-12-13",
    "AMAT": "1972-10-05",
    "COST": "1985-10-01",
    "HD": "1981-09-22",
    "SBUX": "1992-06-26",
    "MA": "2006-05-25",
    "NKE": "1980-12-02",
    "IBM": "1915-11-11",
    "JPM": "1969-04-01",
    "JNJ": "1944-09-25",
    "KO": "1919-09-12",
    "PEP": "1962-01-02",
    "PG": "1890-01-02",
    "WMT": "1972-08-25",
    "XOM": "1920-01-02",
    "CVX": "1926-01-02",
    "UNH": "1984-10-17",
    "LLY": "1952-01-02",
    "MRK": "1941-01-02",
    "T": "1984-01-02",
    "VZ": "1984-01-02",
    "DIS": "1957-11-12",
    "BA": "1962-01-02",
    "CAT": "1929-01-02",
    "GE": "1892-01-02",
    "F": "1956-01-02",
    "C": "1977-01-02",
    "BAC": "1978-01-02",
    "WFC": "1977-01-02",
    "GS": "1999-05-04",
    "MS": "1986-03-21",
    "BLK": "1999-10-01",
}

NASDAQ = frozenset(
    """
    AAPL MSFT NVDA AMZN GOOGL GOOG META TSLA NFLX AMD AVGO COST CSCO ADBE AMGN
    AMAT INTU QCOM TXN ISRG BKNG ADP GILD VRTX SBUX MDLZ CEG HON KLAC LRCX SNPS
    CDNS MAR CTAS PCAR CSX ODFL FAST ROST DXCM IDXX BIIB REGN MRNA CRWD DDOG
    FTNT PANW NXPI MCHP ADI AVGO ASML TEAM ZS OKTA DASH ABNB UBER LCID RIVN
    HOOD COIN PLTR APP ARM SMCI MNST KDP KHC PYPL EA TTWO WBD CHTR CMCSA
    TXN MU LULU ORLY CPRT PAYX VRSK CTSH SPLK NET SNOW MDB CRWD ZS
    AAL BKR EXPE FANG DLTR EBAY INTC SIRI WBA XEL
    """.split()
)

# Current and long-listed names. Count is whatever this list is, not a locked N.
LIVE_SYMBOLS = """
A AAL AAPL ABBV ABNB ABT ACGL ACN ADBE ADI ADM ADP ADSK AEE AEP AES AFL AFRM
AIG AIZ AJG AKAM ALB ALGN ALL ALLE AMAT AMCR AMD AME AMGN AMP AMT AMZN ANET
AON AOS APA APD APH APO APP APTV ARE ARM ATO AVB AVGO AVY AWK AXON AXP AZO
BA BAC BALL BAX BBWI BBY BDX BEN BG BIIB BK BKNG BKR BLDR BLK BMY BR BRO
BSX BX BXP C CAG CAH CARR CAT CB CBOE CBRE CCI CCL CDNS CDW CEG CF CFG CHD
CHRW CHTR CI CINF CL CLX CMCSA CME CMG CMI CMS CNC CNP COF COIN COO COP COR
COST CPAY CPB CPRT CPT CRL CRM CRWD CSCO CSGP CSX CTAS CTRA CTSH CTVA CVS
CVX D DAL DASH DD DDOG DE DELL DFS DG DGX DHI DHR DIS DLR DLTR DOC DOV DOW
DPZ DRI DTE DUK DVA DVN DXCM EA EBAY ECL ED EFX EG EIX EL ELV EMR ENPH EOG
EPAM EQIX EQR EQT ES ESS ETN ETR EVRG EW EXC EXPD EXPE EXR F FANG FAST FCX
FDS FDX FE FFIV FI FICO FIS FITB FOX FOXA FRT FSLR FTNT FTV GD GDDY GE GEHC
GEN GEV GILD GIS GL GLW GM GNRC GOOG GOOGL GPC GPN GRMN GS GWW HAL HAS HBAN
HCA HD HIG HII HLT HOLX HON HOOD HPE HPQ HRL HSIC HST HSY HUBB HUM HWM IBM
ICE IDXX IEX IFF INTC INTU INVH IP IPG IQV IR IRM ISRG IT ITW IVZ J JBHT
JBL JCI JKHY JNJ JPM K KDP KEY KEYS KHC KIM KLAC KMB KMI KMX KO KR KVUE L
LDOS LEN LH LHX LII LIN LKQ LLY LMT LNT LOW LRCX LULU LUV LVS LW LYB LYV
MA MAA MAR MAS MCD MCHP MCK MCO MDLZ MDT MET META MGM MKC MKTX MLM MMC MMM
MNST MO MOH MOS MPC MPWR MRK MRNA MS MSFT MSI MTB MTCH MTD MU NCLH NDAQ
NDSN NEE NEM NFLX NI NKE NOC NOW NRG NSC NTAP NTRS NUE NVDA NVR NWS NWSA
NXPI O ODFL OKE OMC ON ORCL ORLY OTIS OXY PANW PARA PAYC PAYX PCAR PCG PEG
PEP PFE PFG PG PGR PH PHM PKG PLD PLTR PM PNC PNR PNW PODD POOL PPG PPL
PRU PSA PSX PTC PWR PYPL QCOM RCL REG REGN RF RJF RL RMD ROK ROL ROP ROST
RSG RTX RVTY SBAC SBUX SCHW SHOP SHW SJM SLB SMCI SNA SNPS SO SPG SPGI XYZ
SRE STE STLD STT STX STZ SWK SWKS SYF SYK SYY T TAP TDG TDY TECH TEL TER
TFC TGT TJX TMO TMUS TPL TPR TRGP TRMB TROW TRV TSCO TSLA TSN TT TTD TTWO
TXN TXT TYL UAL UBER UDR UHS ULTA UNH UNP UPS URI USB V VICI VLO VLTO VMC
VRSK VRSN VRTX VST VTR VTRS VZ WAB WAT WBA WBD WDC WEC WELL WFC WM WMB WMT
WRB WST WTW WY WYNN XEL XOM XYL YUM ZBH ZBRA ZTS
SPY QQQ IWM DIA
""".split()

# Later-delisted or acquired names. They stay in the archive after delisting.
# TWS often cannot complete their bars; that is a gap, not a reason to drop them.
DELISTED: tuple[dict[str, Any], ...] = (
    {
        "instrument_id": "us.bbby",
        "listed_from": "1996-01-02",
        "delisted_at": "2023-05-03",
        "exchange": "NASDAQ",
        "tickers": (
            {"symbol": "BBBY", "start": "1996-01-02", "end": "2023-05-03", "exchange": "NASDAQ"},
        ),
        "note": "原来的 Bed Bath & Beyond。核对后退市日是 2023-05-03。种子不得覆盖核对表。",
        "tws_history": "gap",
    },
    {
        "instrument_id": "us.sivb",
        "listed_from": "1987-01-02",
        "delisted_at": "2023-03-10",
        "exchange": "NASDAQ",
        "tickers": (
            {"symbol": "SIVB", "start": "1987-01-02", "end": "2023-03-09", "exchange": "NASDAQ"},
        ),
        "note": "SVB Financial。核对后最后常规交易日 2023-03-09，停牌 2023-03-10。种子上市日 1987-01-02 不得覆盖核对表。",
        "tws_history": "gap",
    },
    {
        "instrument_id": "us.frc",
        "listed_from": "2010-12-09",
        "delisted_at": "2023-05-02",
        "exchange": "NYSE",
        "tickers": (
            {"symbol": "FRC", "start": "2010-12-09", "end": "2023-05-01", "exchange": "NYSE"},
        ),
        "note": "First Republic。核对后 NYSE 2023-05-02 停牌。种子退市日 2023-05-01 是银行关闭日，不得覆盖核对表。",
        "tws_history": "gap",
    },
    {
        "instrument_id": "us.sbny",
        "listed_from": "2004-03-23",
        "delisted_at": "2023-03-13",
        "exchange": "NASDAQ",
        "tickers": (
            {"symbol": "SBNY", "start": "2004-03-23", "end": "2023-03-13", "exchange": "NASDAQ"},
        ),
        "note": "Signature Bank。核对后上市 2004-03-23，退市 2023-03-13。种子不得覆盖核对表。",
        "tws_history": "tws_history_unavailable",
    },
    {
        "instrument_id": "us.twtr",
        "listed_from": "2013-11-07",
        "delisted_at": "2022-10-28",
        "exchange": "NYSE",
        "tickers": (
            {"symbol": "TWTR", "start": "2013-11-07", "end": "2022-10-27", "exchange": "NYSE"},
        ),
        "note": "Twitter。核对后最后常规交易日 2022-10-27，2022-10-28 开盘起停牌。种子不得覆盖核对表。",
        "tws_history": "gap",
    },
    {
        "instrument_id": "us.atvi",
        "listed_from": "1993-10-25",
        "delisted_at": "2023-10-13",
        "exchange": "NASDAQ",
        "tickers": (
            {"symbol": "ATVI", "start": "1993-10-25", "end": "2023-10-12", "exchange": "NASDAQ"},
        ),
        "note": "Activision Blizzard。核对后最后交易日 2023-10-12，2023-10-13 开盘前并购完成。种子上市日不得覆盖核对表。",
        "tws_history": "gap",
    },
    {
        "instrument_id": "us.xlnx",
        "listed_from": "1989-10-12",
        "delisted_at": "2022-02-14",
        "exchange": "NASDAQ",
        "tickers": (
            {"symbol": "XLNX", "start": "1989-10-12", "end": "2022-02-11", "exchange": "NASDAQ"},
        ),
        "note": "Xilinx。核对后最后交易日 2022-02-11，2022-02-14 开盘前并购完成。种子上市日 1989-10-12 不得覆盖核对表。",
        "tws_history": "gap",
    },
    {
        "instrument_id": "us.rad",
        "listed_from": "1991-01-02",
        "delisted_at": "2023-10-17",
        "exchange": "NYSE",
        "tickers": (
            {"symbol": "RAD", "start": "1991-01-02", "end": "2023-10-16", "exchange": "NYSE"},
        ),
        "note": "Rite Aid。核对后 NYSE 最后一天 2023-10-16，2023-10-17 起只在场外。种子退市日 2023-10-18 不得覆盖核对表。",
        "tws_history": "gap",
    },
    {
        "instrument_id": "us.shld",
        "listed_from": "2005-03-28",
        "delisted_at": "2018-10-24",
        "exchange": "NASDAQ",
        "tickers": (
            {"symbol": "SHLD", "start": "2005-03-28", "end": "2018-10-24", "exchange": "NASDAQ"},
        ),
        "note": "Sears Holdings。核对后上市 2005-03-28，退市 2018-10-24。种子不得覆盖核对表。",
        "tws_history": "tws_wrong_contract",
    },
    {
        "instrument_id": "us.jcp",
        "listed_from": "1996-01-02",
        "delisted_at": "2020-05-18",
        "exchange": "NYSE",
        "tickers": (
            {"symbol": "JCP", "start": "1996-01-02", "end": "2020-05-18", "exchange": "NYSE"},
        ),
        "note": "J.C. Penney。核对后退市日是 2020-05-18。种子不得覆盖核对表。",
        "tws_history": "tws_qualify_abandoned",
    },
)

IBKR_SYMBOL = {
    "BRKB": "BRK B",
    "BRK.B": "BRK B",
}


def _windows(*rows: tuple[str, str, str | None, str]) -> tuple[dict[str, Any], ...]:
    out: list[dict[str, Any]] = []
    for symbol, start, end, exchange in rows:
        name = str(symbol).upper()
        out.append(
            {
                "symbol": name,
                "start": start,
                "end": end,
                "exchange": exchange,
                "ibkr_symbol": IBKR_SYMBOL.get(name, name),
            }
        )
    return tuple(out)


# Same instrument across tickers. Dates are published first/last calendar
# days of that ticker, not approximate search. Uncertain names are omitted.
RENAMED: tuple[dict[str, Any], ...] = (
    {
        "instrument_id": "us.meta",
        "listed_from": "2012-05-18",
        "listed_from_kind": "ipo",
        "delisted_at": None,
        "exchange": "NASDAQ",
        "tickers": _windows(
            ("FB", "2012-05-18", "2022-06-08", "NASDAQ"),
            ("META", "2022-06-09", None, "NASDAQ"),
        ),
        "note": "Facebook 更名为 Meta。同一标的，2018 年用 FB，2022-06-09 起用 META。",
        "tws_history": "available",
    },
    {
        "instrument_id": "us.fi",
        "listed_from": "1992-02-01",
        "listed_from_kind": "archive_known",
        "delisted_at": None,
        "exchange": "NYSE",
        "tickers": _windows(
            ("FISV", "1992-02-01", "2023-06-06", "NASDAQ"),
            ("FI", "2023-06-07", None, "NYSE"),
        ),
        "note": "Fiserv 代码从 FISV 改为 FI。同一标的，2023-06-07 起用 FI。",
        "tws_history": "available",
    },
    {
        "instrument_id": "us.sq",
        "listed_from": "2015-11-19",
        "listed_from_kind": "ipo",
        "delisted_at": None,
        "exchange": "NYSE",
        "tickers": _windows(
            ("SQ", "2015-11-19", "2025-01-20", "NYSE"),
            ("XYZ", "2025-01-21", None, "NYSE"),
        ),
        "note": "Block 代码从 SQ 改为 XYZ。同一标的，2025-01-21 起用 XYZ。",
        "tws_history": "available",
    },
    {
        "instrument_id": "us.ctra",
        "listed_from": ARCHIVE_KNOWN_FROM,
        "listed_from_kind": "archive_known",
        "delisted_at": None,
        "exchange": "NYSE",
        "tickers": _windows(
            ("COG", ARCHIVE_KNOWN_FROM, "2021-10-03", "NYSE"),
            ("CTRA", "2021-10-04", None, "NYSE"),
        ),
        "note": "Cabot Oil & Gas 存续主体代码从 COG 改为 CTRA。2021-10-04 起用 CTRA。",
        "tws_history": "available",
    },
    {
        "instrument_id": "us.wbd",
        "listed_from": "2008-09-18",
        "listed_from_kind": "ipo",
        "delisted_at": None,
        "exchange": "NASDAQ",
        "tickers": _windows(
            ("DISCA", "2008-09-18", "2022-04-10", "NASDAQ"),
            ("WBD", "2022-04-11", None, "NASDAQ"),
        ),
        "note": "Discovery 存续主体代码从 DISCA 改为 WBD。2022-04-11 起用 WBD。",
        "tws_history": "available",
    },
    {
        "instrument_id": "us.elv",
        "listed_from": ARCHIVE_KNOWN_FROM,
        "listed_from_kind": "archive_known",
        "delisted_at": None,
        "exchange": "NYSE",
        "tickers": _windows(
            ("ANTM", ARCHIVE_KNOWN_FROM, "2022-06-27", "NYSE"),
            ("ELV", "2022-06-28", None, "NYSE"),
        ),
        "note": "Anthem 更名为 Elevance Health。代码从 ANTM 改为 ELV。2022-06-28 起用 ELV。",
        "tws_history": "available",
    },
    {
        "instrument_id": "us.cor",
        "listed_from": ARCHIVE_KNOWN_FROM,
        "listed_from_kind": "archive_known",
        "delisted_at": None,
        "exchange": "NYSE",
        "tickers": _windows(
            ("ABC", ARCHIVE_KNOWN_FROM, "2023-08-29", "NYSE"),
            ("COR", "2023-08-30", None, "NYSE"),
        ),
        "note": "AmerisourceBergen 更名为 Cencora。代码从 ABC 改为 COR。2023-08-30 起用 COR。",
        "tws_history": "available",
    },
    {
        "instrument_id": "us.rvty",
        "listed_from": ARCHIVE_KNOWN_FROM,
        "listed_from_kind": "archive_known",
        "delisted_at": None,
        "exchange": "NYSE",
        "tickers": _windows(
            ("PKI", ARCHIVE_KNOWN_FROM, "2023-05-15", "NYSE"),
            ("RVTY", "2023-05-16", None, "NYSE"),
        ),
        "note": "PerkinElmer 更名为 Revvity。代码从 PKI 改为 RVTY。2023-05-16 起用 RVTY。",
        "tws_history": "available",
    },
    {
        "instrument_id": "us.qqq",
        "listed_from": "1999-03-10",
        "listed_from_kind": "ipo",
        "delisted_at": None,
        "exchange": "NASDAQ",
        "tickers": _windows(
            ("QQQ", "1999-03-10", "2004-11-30", "NASDAQ"),
            ("QQQQ", "2004-12-01", "2011-03-22", "NASDAQ"),
            ("QQQ", "2011-03-23", None, "NASDAQ"),
        ),
        "note": "同一只 QQQ。1999-03-10 到 2004-11-30 用 QQQ，2004-12-01 到 2011-03-22 用 QQQQ，2011-03-23 起再用 QQQ。计划中的 MVRS 与此无关。",
        "tws_history": "available",
    },
)


def _exchange(symbol: str) -> str:
    return "NASDAQ" if symbol in NASDAQ else "NYSE"


def _live_member(symbol: str) -> dict[str, Any]:
    name = str(symbol or "").strip().upper()
    listed = LISTED_FROM.get(name, ARCHIVE_KNOWN_FROM)
    exchange = _exchange(name)
    return {
        "instrument_id": f"us.{name.lower()}",
        "listed_from": listed,
        "delisted_at": None,
        "exchange": exchange,
        "listed_from_kind": "ipo" if name in LISTED_FROM else "archive_known",
        "tickers": (
            {
                "symbol": name,
                "start": listed,
                "end": None,
                "exchange": exchange,
                "ibkr_symbol": IBKR_SYMBOL.get(name, name),
            },
        ),
        "note": "",
        "tws_history": "available",
    }


def seed_members() -> list[dict[str, Any]]:
    """All known seed instruments. Delisted rows are never omitted."""

    out: dict[str, dict[str, Any]] = {}
    skip_live = {
        str(item.get("symbol") or "").upper()
        for row in RENAMED
        for item in (row.get("tickers") or ())
    }
    for symbol in LIVE_SYMBOLS:
        name = str(symbol or "").strip().upper()
        if not name or name in skip_live:
            continue
        row = _live_member(name)
        out[row["instrument_id"]] = row
    for row in (*RENAMED, *DELISTED):
        out[str(row["instrument_id"])] = dict(row)
        out[str(row["instrument_id"])]["tickers"] = tuple(dict(item) for item in row["tickers"])
    return [out[key] for key in sorted(out)]
