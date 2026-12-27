import yfinance as yf
import datetime
import urllib.request
import io
from dateutil.relativedelta import relativedelta

# ── CBOE direct history (Yahoo only serves a live quote for these) ──
# Maps Yahoo-style symbol → CBOE history-CSV symbol.
_CBOE_MAP = {"^VIXEQ": "VIXEQ", "^COR1M": "COR1M", "^COR3M": "COR3M", "^COR6M": "COR6M"}
_CBOE_CACHE = {}

def _cboe_history(cboe_sym):
    """Daily close Series for a CBOE index from cboe.com (tz-naive index)."""
    if cboe_sym in _CBOE_CACHE:
        return _CBOE_CACHE[cboe_sym]
    import pandas as pd
    url = f"https://cdn.cboe.com/api/global/us_indices/daily_prices/{cboe_sym}_History.csv"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=20) as r:
        txt = r.read().decode("utf-8", "replace")
    df = pd.read_csv(io.StringIO(txt))
    date_col  = df.columns[0]
    close_col = "CLOSE" if "CLOSE" in df.columns else df.columns[-1]
    s = pd.Series(df[close_col].values, index=pd.to_datetime(df[date_col]))
    s = s.dropna()
    s = s.sort_index()
    _CBOE_CACHE[cboe_sym] = s
    return s

def price_history(symbol, start=None, period="max", adjusted=True):
    """Return a tz-naive daily Close Series for any symbol.
    Routes CBOE-only indices (VIXEQ, COR1M/3M/6M) to cboe.com; everything
    else uses yfinance. Optional `start` (date/str) trims the series.
    adjusted=True → dividend+split adjusted close (TOTAL RETURN basis, default).
    adjusted=False → actual unadjusted market price."""
    import pandas as pd, time as _time
    if symbol in _CBOE_MAP:
        s = _cboe_history(_CBOE_MAP[symbol])   # index levels — no adjustment concept
    else:
        # Retry with backoff: Yahoo intermittently rate-limits (esp. from shared cloud
        # IPs) and returns an empty frame — a couple of retries recover most of these.
        h = None
        for _attempt in range(3):
            try:
                if start is not None:
                    h = yf.Ticker(symbol).history(start=str(start), auto_adjust=adjusted)
                else:
                    h = yf.Ticker(symbol).history(period=period, interval="1d", auto_adjust=adjusted)
            except Exception:
                h = None
            if h is not None and not h.empty:
                break
            _time.sleep(1.0 * (_attempt + 1))
        if h is None or h.empty:
            return pd.Series(dtype=float)
        if h.index.tz is not None:
            h.index = h.index.tz_localize(None)
        s = h["Close"]
    if start is not None:
        s = s[s.index >= pd.Timestamp(start)]
    return s.dropna()


# ── Last-good price cache (disk-backed) ────────────────────────────
# Yahoo intermittently drops a random subset of tickers on shared cloud IPs. We keep the
# last successfully-fetched series for every ticker on disk and reuse it when a later fetch
# comes back empty, so a table cell never blanks out once it has been populated.
import os as _os, tempfile as _tempfile, pickle as _pickle, threading as _threading
_PXCACHE_PATH = _os.path.join(_tempfile.gettempdir(), "jaws_px_cache.pkl")
_PXCACHE = None
_PXLOCK = _threading.Lock()


def _pxcache():
    """Return the on-disk last-good price cache as a dict. Always a dict — a missing, corrupt,
    or non-dict pickle (e.g. one that deserialized to None after a Python upgrade) is discarded
    rather than returned, so callers can safely do cache.get(...)."""
    global _PXCACHE
    if not isinstance(_PXCACHE, dict):
        loaded = None
        try:
            with open(_PXCACHE_PATH, "rb") as f:
                loaded = _pickle.load(f)
        except Exception:
            loaded = None
        _PXCACHE = loaded if isinstance(loaded, dict) else {}
    return _PXCACHE


def _pxcache_save():
    try:
        with open(_PXCACHE_PATH, "wb") as f:
            _pickle.dump(_PXCACHE, f)
    except Exception:
        pass


def _yf_download(tickers, start, adjusted):
    kw = dict(interval="1d", auto_adjust=adjusted, group_by="ticker", threads=False, progress=False)
    if start is not None:
        return yf.download(list(tickers), start=str(start), **kw)
    return yf.download(list(tickers), period="max", **kw)


def _extract_close(df, sym, single):
    import pandas as pd
    try:
        if df is None or df.empty:
            return pd.Series(dtype=float)
        if single:
            col = df["Close"] if "Close" in df.columns else None
        else:
            col = df[sym]["Close"] if sym in df.columns.get_level_values(0) else None
        if col is None:
            return pd.Series(dtype=float)
        ser = col.dropna()
        if getattr(ser.index, "tz", None) is not None:
            ser.index = ser.index.tz_localize(None)
        return ser
    except Exception:
        return pd.Series(dtype=float)


def price_histories(symbols, start=None, adjusted=True):
    """Batch-fetch tz-naive daily Close Series for many symbols. Uses yf.download, then a
    second retry pass for any tickers Yahoo dropped, then a disk-backed last-good cache so
    cells never blank once populated. CBOE-only symbols are fetched individually.
    Returns {symbol: Series}."""
    import pandas as pd, time as _time
    out = {}
    uniq = list(dict.fromkeys(symbols))               # de-dupe, preserve order
    cboe = [s for s in uniq if s in _CBOE_MAP]
    yh   = [s for s in uniq if s not in _CBOE_MAP]
    for sym in cboe:
        try:
            out[sym] = _cboe_history(_CBOE_MAP[sym])
        except Exception:
            out[sym] = pd.Series(dtype=float)
    if yh:
        # Pass 1: batch download the whole set.
        try:    df = _yf_download(yh, start, adjusted)
        except Exception: df = None
        single = (len(yh) == 1)
        for sym in yh:
            out[sym] = _extract_close(df, sym, single)
        # Pass 2: re-batch only the tickers that came back empty (after a short pause).
        missing = [s for s in yh if out[s].empty]
        if missing:
            _time.sleep(2.0)
            try:    df2 = _yf_download(missing, start, adjusted)
            except Exception: df2 = None
            single2 = (len(missing) == 1)
            for sym in missing:
                ser = _extract_close(df2, sym, single2)
                if ser.empty:                          # Pass 3: individual (has its own retry)
                    ser = price_history(sym, start=start, adjusted=adjusted)
                out[sym] = ser
    # Trim to start window.
    if start is not None:
        for sym in list(out):
            if not out[sym].empty:
                out[sym] = out[sym][out[sym].index >= pd.Timestamp(start)]
    # Merge with the last-good cache: save fresh successes, fall back for any still-empty.
    with _PXLOCK:
        cache = _pxcache()
        if not isinstance(cache, dict):
            cache = {}
        changed = False
        for sym in uniq:
            ser = out.get(sym)
            if ser is not None and not ser.empty:
                prev = cache.get(sym)
                if prev is not None and not prev.empty:
                    ser = ser.combine_first(prev).sort_index()   # fresh wins; keep old history
                cache[sym] = ser
                changed = True
            else:                                      # reuse last good (trim to window)
                cached = cache.get(sym)
                if cached is not None and not cached.empty:
                    out[sym] = cached if start is None else cached[cached.index >= pd.Timestamp(start)]
        if changed:
            _pxcache_save()
    return out


INDICES = {
    "S&P 500":    "^GSPC",
    "S&P 500 Equal Wt (RSP)": "RSP",   # Invesco S&P 500 Equal Weight ETF (total return)
    "Magnificent 7 (MAGS)": "MAGS",    # Roundhill Magnificent Seven ETF (total return)
    "NASDAQ":     "^IXIC",
    "DOW":        "^DJI",
    "FTSE 100":   "^FTSE",
    "DAX":        "^GDAXI",
    "TOPIX (ETF)": "1475.T",   # iShares Core TOPIX ETF (JPY) — broad Japan; index symbols delisted on Yahoo
    "Hang Seng":  "^HSI",
    "KOSPI":      "^KS11",
    "CAC 40":     "^FCHI",
    "ASX 200":    "^AXJO",
    "MSCI EM":    "EEM",
}

# Leveraged ETFs vs their unlevered underlying.
# (levered ticker, display label, unlevered ticker, stated daily multiple)
LEVERED_PAIRS = [
    ("UPRO", "UPRO — S&P 500 3x",        "SPY",  3),
    ("SPXL", "SPXL — S&P 500 3x",        "SPY",  3),
    ("SSO",  "SSO — S&P 500 2x",         "SPY",  2),
    ("TQQQ", "TQQQ — Nasdaq 100 3x",     "QQQ",  3),
    ("QLD",  "QLD — Nasdaq 100 2x",      "QQQ",  2),
    ("UDOW", "UDOW — Dow 30 3x",         "DIA",  3),
    ("TNA",  "TNA — Russell 2000 3x",    "IWM",  3),
    ("SOXL", "SOXL — Semiconductors 3x", "SOXX", 3),
    ("FAS",  "FAS — Financials 3x",      "XLF",  3),
    ("TECL", "TECL — Technology 3x",     "XLK",  3),
    ("CURE", "CURE — Healthcare 3x",     "XLV",  3),
    ("ERX",  "ERX — Energy 2x",          "XLE",  2),
    ("LABU", "LABU — Biotech 3x",        "XBI",  3),
    ("NUGT", "NUGT — Gold Miners 2x",    "GDX",  2),
    ("TMF",  "TMF — 20Y+ Treasury 3x",   "TLT",  3),
    ("DRN",  "DRN — Real Estate 3x",     "IYR",  3),
    ("YINN", "YINN — China 3x",          "FXI",  3),
]
# {display label: ticker} for the Levered ETF returns table.
LEVERED = {lbl: tk for tk, lbl, _u, _m in LEVERED_PAIRS}

# Treasury benchmark yields only
RATES = {
    "Fed Funds (proxy)": "^IRX",   # 3M T-bill ≈ effective fed funds
    "US 3M":    "^IRX",
    "US 2Y":    "^FVX",            # closest yfinance proxy
    "US 5Y":    "^FVX",
    "US 10Y":   "^TNX",
    "US 30Y":   "^TYX",
    "UK 10Y":   "GBGB10YR=X",
    "DE 10Y":   "^TNX",            # placeholder — DE Bund not on yfinance
    "JP 10Y":   "JPGB10Y=X",
}

# Volatility instruments — separated from rates
VOLATILITY = {
    # Equity vol
    "VIX (S&P500 30d)":      "^VIX",
    "VIX9D (9-Day)":         "^VIX9D",
    "VVIX (VIX of VIX)":     "^VVIX",
    "SKEW (Tail Risk)":      "^SKEW",
    "VXEEM (EM Vol)":        "^VXEEM",
    "RVX (Russell 2000)":    "^RVX",
    # Dispersion / correlation / single-stock vol
    "VIXEQ (Avg Stock Vol)":  "^VIXEQ",  # CBOE S&P500 Constituent Vol Index
    "DSPX (Dispersion)":      "^DSPX",   # CBOE S&P500 Dispersion Index
    "Implied Corr 1M":        "^COR1M",  # CBOE 1-Month Implied Correlation
    "Implied Corr 3M":        "^COR3M",  # CBOE 3-Month Implied Correlation
    # Fixed income vol
    "MOVE (Treasury Vol)":   "^MOVE",   # ICE BofAML MOVE Index
    "FI Vol (IVOL ETF)":     "IVOL",
    # FX vol
    "EUR/USD Vol (EVZ)":     "^EVZ",    # CBOE EuroCurrency Vol Index
    # Commodity vol
    "Oil Vol (OVX)":         "^OVX",
    "Gold Vol (GVZ)":        "^GVZ",
}

FX = {
    "EUR/USD":  "EURUSD=X",
    "GBP/USD":  "GBPUSD=X",
    "USD/JPY":  "JPY=X",
    "USD/CHF":  "CHF=X",
    "AUD/USD":  "AUDUSD=X",
    "USD/CNY":  "CNY=X",
    "USD/CAD":  "CAD=X",
    "USD/MXN":  "MXN=X",
}

FIXED_INCOME = {
    "US Agg Bond":       "AGG",
    "Global Agg Bond":   "BNDW",
    "US High Yield":     "HYG",
    "US Inv Grade Corp": "LQD",
    "EM USD Debt":       "EMB",
    "EM Local Debt":     "EMLC",
    "US Treasury 1-3Y":  "SHY",
    "US Treasury 7-10Y": "IEF",
    "US Treasury 20Y+":  "TLT",
    "US TIPS":           "TIP",
    "Mortgage-Backed":   "MBB",
    "Senior Loans":      "BKLN",
    "Convertibles":      "CWB",
}

# Municipal bonds — organised by duration / type
MUNIS = {
    # Broad
    "National Muni (Blend)":  "MUB",
    "Vanguard Tax-Exempt":    "VTEB",
    # Short duration (1-5yr)
    "Short Muni (SHM)":       "SHM",
    "Short IG Muni (SUB)":    "SUB",
    # Intermediate (5-10yr)
    "Intermediate Muni (ITM)":"ITM",
    # Long duration (10yr+)
    "Long Muni (TFI)":        "TFI",
    "WisdomTree Muni Yld":    "MLN",
    # High yield / credit
    "HY Muni (HYD)":          "HYD",
    "HY Muni (HYMB)":         "HYMB",
    # AMT-free
    "AMT-Free Muni (AFTX)":   "AFTX",
    # State-specific
    "CA Munis (CMF)":         "CMF",
    "NY Munis (NYF)":         "NYF",
}

FACTORS = {
    "US Value":          "VTV",
    "US Growth":         "VUG",
    "US Small Cap":      "IWM",
    "US Large Cap":      "IVV",
    "US Momentum":       "MTUM",
    "US Min Volatility": "USMV",
    "US Quality":        "QUAL",
    "US High Dividend":  "HDV",
    "US Equal Weight":   "RSP",
    "Intl Value":        "EFV",
    "Intl Momentum":     "IMTM",
    "Intl Min Vol":      "EFAV",
    "Global Value":      "VLUE",
    "Small Cap Value":   "VBR",
}

# Funding markets — actual money-market rates from FRED (name → FRED series id)
# Rates are in percent; the UI shows current level + absolute (bps) changes.
FUNDING = {
    "SOFR":                "SOFR",
    "SOFR 30D Avg":        "SOFR30DAYAVG",
    "SOFR 90D Avg":        "SOFR90DAYAVG",
    "Fed Funds (EFFR)":    "EFFR",
    "Overnight Bank (OBFR)":"OBFR",
    "Interest on Reserves":"IORB",
    "Fed Funds Tgt Upper": "DFEDTARU",
    "Prime Rate":          "DPRIME",
    "1M T-Bill":           "DTB4WK",
    "3M T-Bill":           "DTB3",
    "6M T-Bill":           "DTB6",
    "3M AA Fin CP":        "DCPF3M",
    "3M Nonfin CP":        "DCPN3M",
    "ESTR (Euro O/N)":     "ECBESTRVOLWGTTRMDMNRT",
    "SONIA (UK O/N)":      "IUDSOIA",
    "30Y Mortgage":        "MORTGAGE30US",
}

COMMODITIES = {
    "Gold":            "GC=F",
    "Silver":          "SI=F",
    "Crude Oil (WTI)": "CL=F",
    "Brent Crude":     "BZ=F",
    "Natural Gas":     "NG=F",
    "Copper":          "HG=F",
    "Corn":            "ZC=F",
    "Wheat":           "ZW=F",
    "Soybeans":        "ZS=F",
    "Coffee":          "KC=F",
    "Sugar":           "SB=F",
    "Platinum":        "PL=F",
    "Palladium":       "PA=F",
}

# US equity sectors — SPDR Select Sector ETFs (GICS) + benchmark
SECTORS = {
    "Technology (XLK)":     "XLK",
    "Financials (XLF)":     "XLF",
    "Health Care (XLV)":    "XLV",
    "Cons. Discr. (XLY)":   "XLY",
    "Cons. Staples (XLP)":  "XLP",
    "Energy (XLE)":         "XLE",
    "Industrials (XLI)":    "XLI",
    "Materials (XLB)":      "XLB",
    "Utilities (XLU)":      "XLU",
    "Real Estate (XLRE)":   "XLRE",
    "Comm. Services (XLC)": "XLC",
    "S&P 500 (SPY)":        "SPY",
}

# Global (world) equity sectors — iShares Global GICS sector ETFs + MSCI ACWI benchmark.
# USD-denominated, daily. Global = US + developed + EM, so these differ from the US SPDRs.
INTL_SECTORS = {
    "Technology (IXN)":      "IXN",
    "Financials (IXG)":      "IXG",
    "Health Care (IXJ)":     "IXJ",
    "Cons. Discr. (RXI)":    "RXI",
    "Cons. Staples (KXI)":   "KXI",
    "Energy (IXC)":          "IXC",
    "Industrials (EXI)":     "EXI",
    "Materials (MXI)":       "MXI",
    "Utilities (JXI)":       "JXI",
    "Comm. Services (IXP)":  "IXP",
    "MSCI ACWI (ACWI)":      "ACWI",
}

# International / global equity style factors — MSCI international & global factor ETFs (USD, daily).
# Deliberately ex-US / global (not the US factor set in FACTORS), with EAFE & ACWI benchmarks.
INTL_FACTORS = {
    "Intl Value (IVLU)":      "IVLU",   # MSCI Intl (EAFE) Value
    "Intl Momentum (IMTM)":   "IMTM",   # MSCI Intl Momentum
    "Intl Quality (IQLT)":    "IQLT",   # MSCI Intl Quality
    "Intl Small-Cap (ISCF)":  "ISCF",   # MSCI Intl Small-Cap (size)
    "Intl Min Vol (EFAV)":    "EFAV",   # MSCI EAFE Min Volatility
    "EAFE Value (EFV)":       "EFV",    # MSCI EAFE Value
    "Global Min Vol (ACWV)":  "ACWV",   # MSCI ACWI Min Volatility
    "MSCI EAFE (EFA)":        "EFA",    # developed ex-US benchmark
    "MSCI ACWI (ACWI)":       "ACWI",   # all-country benchmark
}

# Hedge-fund-strategy proxies — investable liquid-alt / HF-replication ETFs & funds.
# (HFRI / Pivotal Path proprietary indices are subscription-only, not free; these
#  tradeable vehicles are the closest freely-available read on HF strategy returns.)
HEDGE_FUNDS = {
    # ── Crowding complex (pinned to very top) ──
    "JAWS Crowded Short Index (JCSI)":    "JCSI",   # app-built point-in-time index (not a vendor ticker)
    "Crowded Longs — GS Hedge VIP (GVIP)":"GVIP",   # GS Hedge Fund VIP basket
    "Crowding Spread: GVIP − JCSI (JCLS)":"JCLS",   # app-built long/short index
    # ── Tracked ──
    "iShares Systematic Alts (IALT)":     "IALT",
    "iShares Managed Futures (ISMF)":     "ISMF",
    "AHL Trend ETF (AHLT)":               "AHLT",
    "American Beacon AHL Mgd Fut (AHLYX)":"AHLYX",
    "Man EM Alternative (MEMA)":          "MEMA",
    "iShares Macro AlphaBeta (GMIX)":     "GMIX",   # launched Nov 2026 — history builds as it trades
    "Blackstone Alt Multi-Strat (BXMIX)": "BXMIX",
    "Catastrophe Bond / ILS (ILS)":       "ILS",
    "Cambria Tail Risk (TAIL)":           "TAIL",
    "Amplify BlackSwan (SWAN)":           "SWAN",
    "Alpha Architect Tail Risk (CAOS)":   "CAOS",
    "Unlimited Multi-Strategy (HFND)":    "HFND",
    "Pershing Square USA (PSUS)":         "PSUS",
    "PIMCO StocksPLUS (SPLS)":            "SPLS",
    "PIMCO Commodity+Bond (CMDT)":        "CMDT",
    "AB Select US Long/Short (ASYLX)":    "ASYLX",
    # ── Benchmarks & replication ──
    "HFRI-style Composite (HDG)": "HDG",   # tracks a model designed to mirror HFRI Fund Wtd Composite
    "HF Multi-Strategy Bmk (QAI)":"QAI",   # IQ Hedge Multi-Strategy replication
    "Merger Arb (MNA)":          "MNA",
    "Merger Arb (MERFX)":        "MERFX",
    "Mkt-Neutral Anti-Beta (BTAL)":"BTAL",
    "Hedged Equity (JHQAX)":     "JHQAX",
    "Managed Futures (DBMF)":    "DBMF",
    "Managed Futures (KMLM)":    "KMLM",
    "Managed Futures (CTA)":     "CTA",
    "Managed Futures (WTMF)":    "WTMF",
    "Managed Futures (FMF)":     "FMF",
    "Global Macro/Multi (BLNDX)":"BLNDX",
    "Global Momentum (GMOM)":    "GMOM",
    "Liquid Alts (LALT)":        "LALT",
    "Tactical (CPITX)":          "CPITX",
    # ── Positioning / crowding ──
    "Most-Shorted / Meme (MEME)":          "MEME",  # high short-interest + retail-crowded names
    "Short Innovation (SARK)":             "SARK",  # inverse ARKK (short crowded growth)
    "Active Short / Bear (HDGE)":          "HDGE",  # actively shorts deteriorating crowded names
    "Long Online / Short Stores (CLIX)":   "CLIX",  # long/short thematic
}

# Alternative / multi-asset risk premia — liquid ETFs & funds.
RISK_PREMIA = {
    "Risk Parity (RPAR)":        "RPAR",
    "Ultra Risk Parity (UPAR)":  "UPAR",
    "Alt Risk Premia (QSPIX)":   "QSPIX",   # AQR Style Premia — canonical ARP
    "Trend / Mgd Futures (DBMF)":"DBMF",
    "Vol Carry (SVOL)":          "SVOL",
    "Rate Convexity/Tail (PFIX)":"PFIX",
    "Global Momentum (GMOM)":    "GMOM",
    "Real Return (RLY)":         "RLY",
    "Low-Risk / Anti-Beta (BTAL)":"BTAL",
    # Equity style premia
    "Momentum (MTUM)":           "MTUM",
    "Value (VLUE)":              "VLUE",
    "Quality (QUAL)":            "QUAL",
    "Min Volatility (USMV)":     "USMV",
    "Size (SIZE)":               "SIZE",
}

# AQR's most common strategies available in liquid (mutual-fund) format.
AQR_FUNDS = {
    "Style Premia Alt (QSPIX)":      "QSPIX",
    "Equity Mkt-Neutral (QMNIX)":    "QMNIX",
    "Long-Short Equity (QLEIX)":     "QLEIX",
    "Managed Futures (AQMIX)":       "AQMIX",
    "Multi-Strategy Alt (QMHIX)":    "QMHIX",
    "Diversified Arbitrage (ADAIX)": "ADAIX",
    "Intl Defensive Equity (QICNX)": "QICNX",
    "Risk Parity (QRPRX)":           "QRPRX",
}

# Crypto
CRYPTO = {
    "Bitcoin (BTC)":    "BTC-USD",
    "Ethereum (ETH)":   "ETH-USD",
    "Solana (SOL)":     "SOL-USD",
    "XRP (XRP)":        "XRP-USD",
    "BNB (BNB)":        "BNB-USD",
    "Cardano (ADA)":    "ADA-USD",
    "Dogecoin (DOGE)":  "DOGE-USD",
    "Avalanche (AVAX)": "AVAX-USD",
    "Chainlink (LINK)": "LINK-USD",
    "Polkadot (DOT)":   "DOT-USD",
    "Litecoin (LTC)":   "LTC-USD",
}

# ── AI build-out theme — individual components grouped by subsector (name → ticker) ──
# The capex chain behind AI: chips, the hyperscalers spending, the data centres/neoclouds that
# house compute, and the power/grid/nuclear complex feeding it. "Thematic ETFs" are benchmarks
# (excluded from the equal-weight composite index to avoid double-counting single names).
AI_BUILDOUT = {
    "Chips & Equipment": {
        "Nvidia (NVDA)": "NVDA", "Broadcom (AVGO)": "AVGO", "AMD (AMD)": "AMD",
        "TSMC (TSM)": "TSM", "ASML (ASML)": "ASML", "Micron (MU)": "MU",
        "Marvell (MRVL)": "MRVL", "Arm (ARM)": "ARM", "Applied Materials (AMAT)": "AMAT",
        "Lam Research (LRCX)": "LRCX", "KLA (KLAC)": "KLAC", "Monolithic Power (MPWR)": "MPWR",
    },
    "Networking & Optical": {
        "Arista (ANET)": "ANET", "Credo (CRDO)": "CRDO", "Astera Labs (ALAB)": "ALAB",
        "Coherent (COHR)": "COHR", "Ciena (CIEN)": "CIEN", "Lumentum (LITE)": "LITE",
    },
    "Servers & Storage": {
        "Dell (DELL)": "DELL", "HP Enterprise (HPE)": "HPE", "Super Micro (SMCI)": "SMCI",
        "Western Digital (WDC)": "WDC", "Seagate (STX)": "STX",
    },
    "Hyperscalers / Cloud": {
        "Microsoft (MSFT)": "MSFT", "Alphabet (GOOGL)": "GOOGL", "Amazon (AMZN)": "AMZN",
        "Meta (META)": "META", "Oracle (ORCL)": "ORCL",
    },
    "Models & Labs": {
        "Anthropic (ANT)": "ANT", "Baidu / Ernie (BIDU)": "BIDU",
        "Alibaba / Qwen (BABA)": "BABA", "IBM / Granite (IBM)": "IBM",
    },
    "Data-Center REITs": {
        "Equinix (EQIX)": "EQIX", "Digital Realty (DLR)": "DLR",
        "Iron Mountain (IRM)": "IRM", "American Tower (AMT)": "AMT",
    },
    "Neoclouds / AI Infra": {
        "CoreWeave (CRWV)": "CRWV", "Nebius (NBIS)": "NBIS", "Applied Digital (APLD)": "APLD",
        "IREN (IREN)": "IREN", "Cipher Mining (CIFR)": "CIFR", "Core Scientific (CORZ)": "CORZ",
        "TeraWulf (WULF)": "WULF", "Hut 8 (HUT)": "HUT", "Bitdeer (BTDR)": "BTDR",
    },
    "Power, Grid & Electrical": {
        "Vistra (VST)": "VST", "Constellation (CEG)": "CEG", "Talen (TLN)": "TLN",
        "NRG Energy (NRG)": "NRG", "GE Vernova (GEV)": "GEV", "Eaton (ETN)": "ETN",
        "Quanta (PWR)": "PWR", "Bloom Energy (BE)": "BE", "Powell (POWL)": "POWL",
        "nVent (NVT)": "NVT", "Cummins (CMI)": "CMI",
    },
    "Cooling & Thermal": {
        "Vertiv (VRT)": "VRT", "Modine (MOD)": "MOD", "Trane (TT)": "TT",
        "Johnson Controls (JCI)": "JCI", "Comfort Systems (FIX)": "FIX",
    },
    "Nuclear & Uranium": {
        "Cameco (CCJ)": "CCJ", "Centrus (LEU)": "LEU", "NuScale (SMR)": "SMR",
        "Oklo (OKLO)": "OKLO", "Nano Nuclear (NNE)": "NNE",
    },
    "Thematic ETFs": {
        "Semis (SMH)": "SMH", "AI Theme (AIQ)": "AIQ", "Data-Ctr REIT (SRVR)": "SRVR",
        "Grid Infra (GRID)": "GRID", "Nuclear (NLR)": "NLR", "Uranium (URA)": "URA",
    },
}
# Flat name→ticker for all AI components (for batched returns fetch).
AI_BUILDOUT_ALL = {n: t for g in AI_BUILDOUT.values() for n, t in g.items()}
# Subsectors whose single names make up the equal-weight composite (ETFs excluded).
AI_BUILDOUT_INDEX_GROUPS = [g for g in AI_BUILDOUT if g != "Thematic ETFs"]

# Fixed-income companions (free proxies). Single-name CDS / bond yields / primary issuance need
# paid data (Markit/Bloomberg/SIFMA) and are intentionally omitted rather than approximated.
AI_BUILDOUT_FI = {
    "IG Corp (LQD)": "LQD", "IG Interm (VCIT)": "VCIT", "High Yield (HYG)": "HYG",
    "Convertibles (CWB)": "CWB", "Convertibles (ICVT)": "ICVT",
}
# Macro credit backdrop — FRED ICE BofA option-adjusted spreads (%), daily. (label → FRED id)
AI_BUILDOUT_CREDIT = {
    "IG Corp OAS": "BAMLC0A0CM", "BBB OAS": "BAMLC0A4CBBB", "High-Yield OAS": "BAMLH0A0HYM2",
}


# Price indices exclude dividends. For these, compute RETURNS from the matching total-return
# index (so YTD etc. include dividends) while still DISPLAYING the familiar price-index level.
# (Dow & FTSE have no reliable TR ticker on Yahoo; DAX/EM are already total-return.)
TOTAL_RETURN_OVERRIDE = {
    "^GSPC": "^SP500TR",     # S&P 500
    "^IXIC": "^XCMP",        # Nasdaq Composite TR
    "^RUT":  "^RUTTR",       # Russell 2000 TR
}
# Price indices that are ALREADY total-return by construction (performance indices).
_ALREADY_TR = {"^GDAXI"}    # DAX is a total-return/performance index


def _return_basis(ticker, absolute):
    """'TR' (total return), 'PR' (price only), or None (absolute/level series)."""
    if absolute:
        return None
    if ticker in TOTAL_RETURN_OVERRIDE or ticker in _ALREADY_TR:
        return "TR"
    if ticker.startswith("^"):
        return "PR"            # a bare price index with no TR counterpart
    return "TR"                # ETFs/stocks: dividend-adjusted closes = total return


def _start_dates():
    today = datetime.date.today()
    return {
        "WTD": today - datetime.timedelta(days=today.weekday()),   # Monday of the current week
        "MTD": datetime.date(today.year, today.month, 1),
        "QTD": datetime.date(today.year, 3 * ((today.month - 1) // 3) + 1, 1),
        "YTD": datetime.date(today.year, 1, 1),
        "1Y":  today - relativedelta(years=1),
        "3Y":  today - relativedelta(years=3),
        "5Y":  today - relativedelta(years=5),
        "10Y": today - relativedelta(years=10),
    }

def _pct(start_price, end_price):
    if start_price and end_price and start_price != 0:
        return round((end_price - start_price) / start_price * 100, 2)
    return None

def _annualized(start_price, end_price, years):
    """CAGR: (end/start)^(1/years) - 1, expressed as %."""
    if start_price and end_price and start_price != 0 and years > 0:
        return round(((end_price / start_price) ** (1 / years) - 1) * 100, 2)
    return None

# Periods that get annualized (>1Y)
_ANNUALIZE = {"3Y": 3, "5Y": 5, "10Y": 10}
# Calendar "to-date" periods: capture the FULL period move by anchoring to the prior
# period's last close (not the first bar inside the period).
_TO_DATE = {"WTD", "MTD", "QTD", "YTD"}

_MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun",
           "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def fetch_calendar_returns(ticker_dict, n_years=6, absolute=False):
    """Calendar-period performance for each ticker:
      price, 1D, MTD, QTD, YTD, current-year Q1..Q4, current-year months (Jan..now),
      and full prior-CALENDAR-year returns keyed by the actual year (descending).
    Full-period convention: each calendar bucket measures the whole period move — from the prior
    period's last close to this period's last close (e.g. November = Oct-31 close → Nov-30 close,
    a full year = prior Dec-31 → Dec-31). absolute=True gives level differences instead of %."""
    import pandas as pd
    today = datetime.date.today()
    cur_year = today.year
    start = datetime.date(cur_year - n_years - 1, 1, 1).isoformat()

    def _chg(a, b):
        if a is None or b is None:
            return None
        return round(b - a, 4) if absolute else _pct(a, b)

    _trs = [TOTAL_RETURN_OVERRIDE[t] for t in ticker_dict.values()
            if (not absolute) and t in TOTAL_RETURN_OVERRIDE]
    _hist = price_histories(list(ticker_dict.values()) + _trs, start=start)
    out = {}
    for name, ticker in ticker_dict.items():
        try:
            close = _hist.get(ticker)
            if close is None:
                close = price_history(ticker, start=start)
            if close is None or close.empty:
                out[name] = {"price": None}
                continue
            price_disp = float(close.iloc[-1])          # display price-index level
            _rtk = None if absolute else TOTAL_RETURN_OVERRIDE.get(ticker)
            if _rtk:
                _rc = _hist.get(_rtk)
                if _rc is None or getattr(_rc, "empty", True):
                    _rc = price_history(_rtk, start=start)
                if _rc is not None and not _rc.empty:
                    close = _rc
            current = float(close.iloc[-1])
            prev = float(close.iloc[-2]) if len(close) > 1 else current
            me = close.resample("ME").last().dropna()    # month-end closes
            qe = close.resample("QE").last().dropna()     # quarter-end closes
            ye = close.resample("YE").last().dropna()     # year-end closes

            def _period_ret(ser, mask_year=None, mask_q=None, mask_month=None):
                """Full-period return: the matching period-end bar vs the prior period-end bar."""
                for i in range(len(ser) - 1, -1, -1):
                    idx = ser.index[i]
                    if mask_year is not None and idx.year != mask_year:
                        continue
                    if mask_q is not None and idx.quarter != mask_q:
                        continue
                    if mask_month is not None and idx.month != mask_month:
                        continue
                    base = float(ser.iloc[i - 1]) if i >= 1 else None
                    return _chg(base, float(ser.iloc[i]))
                return None

            rec = {"price": price_disp, "1D": _chg(prev, current),
                   "basis": _return_basis(ticker, absolute)}
            # To-date: prior period-end close → latest close (full period move).
            rec["MTD"] = _chg(float(me.iloc[-2]), current) if len(me) >= 2 else None
            rec["QTD"] = _chg(float(qe.iloc[-2]), current) if len(qe) >= 2 else None
            rec["YTD"] = _chg(float(ye.iloc[-2]), current) if len(ye) >= 2 else None
            # Current-year quarters
            rec["quarters"] = {f"Q{q}": _period_ret(qe, mask_year=cur_year, mask_q=q)
                               for q in (1, 2, 3, 4)}
            # Current-year months (only those with data)
            months = {}
            for m in range(1, 13):
                v = _period_ret(me, mask_year=cur_year, mask_month=m)
                if v is not None:
                    months[_MONTHS[m - 1]] = v
            rec["months"] = months
            # Prior full calendar years (descending): prior year-end → this year-end.
            years = {}
            for i in range(len(ye) - 1, 0, -1):
                yr = ye.index[i].year
                if yr >= cur_year:
                    continue
                years[yr] = _chg(float(ye.iloc[i - 1]), float(ye.iloc[i]))
                if len(years) >= n_years:
                    break
            rec["years"] = years
            out[name] = rec
        except Exception:
            out[name] = {"price": None}
    return out


def fetch_returns(ticker_dict, custom_start=None, custom_end=None, absolute=False):
    """
    Fetch returns for each ticker.
    absolute=True: report absolute level differences (e.g. yield bps) instead
                   of percentage changes. Used for the Rates tab.
    custom_start / custom_end: optional datetime.date — computes a 'Custom'
    return between them (end defaults to latest).
    """
    starts = _start_dates()
    results = {}
    # If a custom start older than the default 10y window is requested, fetch
    # from that date so the custom return reaches back — but never shorten the
    # window below 10y (so 5Y/10Y columns stay correct).
    _cs_str = None
    if custom_start:
        _ten_y = datetime.date.today() - relativedelta(years=10)
        _cs_str = min(custom_start, _ten_y).isoformat()
    # Returns tables only need 10y; pin the window so the (now max-default) history
    # doesn't pull full history for every instrument.
    _tbl_start = _cs_str or (datetime.date.today() - relativedelta(years=10)).isoformat()
    # Batch-fetch ALL tickers in one request (avoids per-symbol Yahoo rate-limiting),
    # plus any total-return counterparts used for return math on price indices.
    _trs = [TOTAL_RETURN_OVERRIDE[t] for t in ticker_dict.values()
            if (not absolute) and t in TOTAL_RETURN_OVERRIDE]
    _hist = price_histories(list(ticker_dict.values()) + _trs, start=_tbl_start)
    for name, ticker in ticker_dict.items():
        try:
            close = _hist.get(ticker)
            if close is None:
                close = price_history(ticker, start=_tbl_start)
            if close.empty:
                results[name] = {"price": None, "change_1d": None, "returns": {}}
                continue
            price_disp = float(close.iloc[-1])          # familiar price-index level for display
            # Use the total-return index for RETURN math where available (adds back dividends).
            _rtk = None if absolute else TOTAL_RETURN_OVERRIDE.get(ticker)
            if _rtk:
                _rc = _hist.get(_rtk)
                if _rc is None or getattr(_rc, "empty", True):
                    _rc = price_history(_rtk, start=_tbl_start)
                if _rc is not None and not _rc.empty:
                    close = _rc                          # all period math below runs on TR series
            current = float(close.iloc[-1])
            prev    = float(close.iloc[-2]) if len(close) > 1 else current

            if absolute:
                change_1d = round(current - prev, 4)
            else:
                change_1d = _pct(prev, current)

            returns = {}
            for period, start in starts.items():
                start_dt = datetime.datetime.combine(start, datetime.time())
                # Calendar to-date periods (WTD/MTD/QTD/YTD) capture the FULL period move: anchor
                # to the prior period's last close (e.g. the last trading day before the 1st of the
                # month), not the first bar inside the period.
                if period in _TO_DATE:
                    prior = close[close.index < start_dt]
                    if not prior.empty:
                        base = float(prior.iloc[-1])
                    else:
                        sub = close[close.index >= start_dt]
                        base = float(sub.iloc[0]) if not sub.empty else None
                    if base is None:
                        returns[period] = None
                    elif absolute:
                        returns[period] = round(current - base, 4)
                    else:
                        returns[period] = _pct(base, current)
                    continue
                # Trailing windows (1Y/3Y/5Y/10Y): anchor to the close AS OF the window start
                # ~N years ago — the last bar on/before that date — so the FULL period is
                # captured (1Y = close ~12 months ago → latest close), not a bar a day or two
                # inside the window. Fall back to the first bar on/after when no earlier bar
                # exists (e.g. 10Y at the edge of the fetched history).
                at = close[close.index <= start_dt]
                if not at.empty:
                    base = float(at.iloc[-1])
                else:
                    sub = close[close.index >= start_dt]
                    base = float(sub.iloc[0]) if not sub.empty else None
                if base is None:
                    returns[period] = None
                elif absolute:
                    returns[period] = round(current - base, 4)
                elif period in _ANNUALIZE:
                    returns[period] = _annualized(base, current, _ANNUALIZE[period])
                else:
                    returns[period] = _pct(base, current)

            # Custom date range (start → end; end defaults to latest)
            if custom_start is not None:
                cdt = datetime.datetime.combine(custom_start, datetime.time())
                csub = close[close.index >= cdt]
                if custom_end is not None:
                    edt = datetime.datetime.combine(custom_end, datetime.time())
                    esub = close[close.index <= edt]
                    ep = float(esub.iloc[-1]) if not esub.empty else current
                    end_date = custom_end
                else:
                    ep = current; end_date = datetime.date.today()
                if not csub.empty:
                    # Literal date-picker range: close of the first selected date (first bar on/after
                    # custom_start) → close of the second. Intentionally NOT prior-close anchored, so
                    # a custom 11/1-11/30 excludes the Oct-31→Nov-1 move (differs from calendar Nov).
                    sp = float(csub.iloc[0])
                    if absolute:
                        returns["Custom"] = round(ep - sp, 4)
                    else:
                        years = (end_date - custom_start).days / 365.25
                        returns["Custom"] = (_annualized(sp, ep, years) if years > 1
                                             else _pct(sp, ep))
                else:
                    returns["Custom"] = None

            results[name] = {"price": price_disp, "change_1d": change_1d, "returns": returns,
                             "basis": _return_basis(ticker, absolute)}
        except Exception:
            results[name] = {"price": None, "change_1d": None, "returns": {}}
    return results


def fetch_funding():
    """
    Funding-market rates from FRED. Rates are levels in %; change columns are
    ABSOLUTE differences (current − past level), matching the Rates tab style.
    """
    from fi_spreads import _fred_fetch_all, _value_at
    starts  = _start_dates()
    results = {}
    for name, sid in FUNDING.items():
        try:
            dates, values = _fred_fetch_all(sid)
            if not dates:
                results[name] = {"price": None, "change_1d": None, "returns": {}}
                continue
            current = values[-1]
            prev    = values[-2] if len(values) > 1 else current
            returns = {}
            for period, start in starts.items():
                v = _value_at(dates, values, start)
                returns[period] = round(current - v, 3) if v is not None else None
            results[name] = {
                "price":     current,
                "change_1d": round(current - prev, 3),
                "returns":   returns,
            }
        except Exception:
            results[name] = {"price": None, "change_1d": None, "returns": {}}
    return results


def fetch_all():
    print("  Fetching equity indices...")
    indices    = fetch_returns(INDICES)
    print("  Fetching rates...")
    rates      = fetch_returns(RATES, absolute=True)
    print("  Fetching volatility...")
    volatility = fetch_returns(VOLATILITY)
    print("  Fetching FX...")
    fx         = fetch_returns(FX)
    print("  Fetching fixed income...")
    fixed_income = fetch_returns(FIXED_INCOME)
    print("  Fetching munis...")
    munis      = fetch_returns(MUNIS)
    print("  Fetching factors...")
    factors    = fetch_returns(FACTORS)
    print("  Fetching funding markets...")
    funding    = fetch_funding()
    print("  Fetching commodities...")
    commodities = fetch_returns(COMMODITIES)
    print("  Fetching sectors...")
    sectors    = fetch_returns(SECTORS)
    return (indices, rates, volatility, fx, fixed_income, munis, factors,
            funding, commodities, sectors)
