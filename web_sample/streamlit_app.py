"""
JW Market & News Monitor — full web app (Streamlit), 4-quadrant dashboard.
Reuses desktop data modules unchanged. Dark Bloomberg theme + Plotly.
"""
import os, sys, io
from datetime import datetime, date, timedelta
from dateutil.relativedelta import relativedelta

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

import streamlit as st
for _k in ("FRED_API_KEY", "NEWS_API_KEY"):
    try:
        if _k in st.secrets: os.environ[_k] = str(st.secrets[_k])
    except Exception: pass

# Force-reload data modules so deployed code changes always take effect, even when
# Streamlit reruns the script without restarting the process (avoids stale modules).
import importlib
for _m in ("market_data", "fi_spreads", "factors_data", "yield_curve", "futures_data", "prediction_markets"):
    try:
        importlib.reload(importlib.import_module(_m))
    except Exception:
        pass

# Auto-clear the data cache when the instrument universe changes (e.g. new tabs/
# tickers added) so stale empty/old cached results don't persist after a deploy.
@st.cache_resource
def _ver_holder(): return {"v": None}
try:
    import market_data as _mdv
    _dv = sum(len(getattr(_mdv, _n, {})) for _n in
              ("INDICES","RATES","VOLATILITY","FX","FIXED_INCOME","MUNIS","FACTORS",
               "COMMODITIES","SECTORS","HEDGE_FUNDS","FUNDING","RISK_PREMIA","AQR_FUNDS","CRYPTO"))
    _h=_ver_holder()
    if _h["v"] != _dv:
        st.cache_data.clear(); _h["v"]=_dv
except Exception:
    pass

import pandas as pd
import plotly.graph_objects as go
try:
    from streamlit_searchbox import st_searchbox
    _HAS_SEARCHBOX=True
except Exception:
    _HAS_SEARCHBOX=False

# ── Theme ───────────────────────────────────────────────────────
BG="#0d1117"; SIDEBAR="#161b22"; CARD="#1c2128"; CARD2="#21262d"; BORDER="#30363d"
ACCENT="#f78166"; BLUE="#58a6ff"; GREEN="#3fb950"; RED="#f85149"
YELLOW="#e3b341"; PURPLE="#bc8cff"; CYAN="#79c0ff"
TEXT1="#e6edf3"; TEXT2="#8b949e"; TEXT3="#6e7681"
PALETTE=[ACCENT,BLUE,GREEN,YELLOW,PURPLE,CYAN,"#ff6b6b","#ffa94d"]

st.set_page_config(page_title="JW Market & News Monitor", page_icon="📈",
                   layout="wide", initial_sidebar_state="collapsed")

st.markdown(f"""
<style>
  .stApp {{ background:{BG}; color:{TEXT1}; }}
  header[data-testid="stHeader"] {{ background:{BG}; height:0; }}
  #MainMenu, footer {{ visibility:hidden; }}
  .block-container {{ padding:0.6rem 1rem 1rem 1rem; max-width:100%; }}
  h1,h2,h3,h4,h5 {{ color:{TEXT1}; font-family:'Segoe UI',sans-serif; }}
  .topbar {{ display:flex; align-items:center; gap:14px; padding:6px 4px 10px 4px; }}
  .jaws-logo {{ background:{ACCENT}; color:#0d1117; font-weight:800; font-size:22px;
               padding:5px 16px; border-radius:6px; font-family:Consolas,monospace;
               letter-spacing:2px; }}
  .jaws-title {{ color:{TEXT1}; font-family:'Segoe UI',sans-serif; font-size:18px; font-weight:600; }}
  .jaws-sub {{ color:{TEXT2}; font-family:Consolas,monospace; font-size:12px; }}
  table.jaws {{ width:100%; border-collapse:collapse; font-family:Consolas,monospace; font-size:12px; }}
  table.jaws th {{ background:{CARD2}; color:{TEXT2}; text-align:right; padding:6px 8px;
                  border-bottom:1px solid {BORDER}; position:sticky; top:0; z-index:2; }}
  table.jaws th:first-child {{ text-align:left; }}
  table.jaws td {{ padding:5px 8px; border-bottom:1px solid {BORDER}; text-align:right;
                  color:{TEXT1}; white-space:nowrap; }}
  table.jaws td:first-child {{ text-align:left; }}
  table.jaws tr:nth-child(even) td {{ background:{CARD2}; }}
  table.jaws tr:nth-child(odd)  td {{ background:{CARD}; }}
  .jaws-cat {{ background:#161b22; color:{ACCENT}; font-family:Consolas; font-weight:700;
              padding:4px 8px; font-size:11px; }}
  .tbl-wrap {{ max-height:330px; overflow:auto; border:1px solid {BORDER}; border-radius:6px; }}
  /* ── Bigger, easier-to-find scrollbars ── */
  ::-webkit-scrollbar {{ width:16px; height:16px; }}
  ::-webkit-scrollbar-track {{ background:{SIDEBAR}; }}
  ::-webkit-scrollbar-thumb {{ background:#ffffff; border-radius:8px; border:3px solid {SIDEBAR}; }}
  ::-webkit-scrollbar-thumb:hover {{ background:{ACCENT}; }}
  ::-webkit-scrollbar-corner {{ background:{SIDEBAR}; }}
  * {{ scrollbar-width:auto; scrollbar-color:#ffffff {SIDEBAR}; }}
  div[data-testid="stVerticalBlockBorderWrapper"] {{ background:{CARD};
       border:1px solid {BORDER} !important; border-radius:8px; }}
  .stRadio label, .stCheckbox label {{ color:{TEXT1}; }}

  /* ── High-contrast form controls (inputs, selects, dates, searchbox) ── */
  input, textarea {{ color:{TEXT1} !important; }}
  input::placeholder, textarea::placeholder {{ color:{TEXT2} !important; opacity:1; }}
  /* field backgrounds: dark with visible border */
  [data-baseweb="input"], [data-baseweb="base-input"],
  [data-baseweb="select"] > div, [data-baseweb="input"] > div {{
       background:#0b0e13 !important; border:1px solid {BORDER} !important; }}
  /* selected text shown inside selects / searchbox */
  [data-baseweb="select"] div, [data-baseweb="select"] span,
  [data-baseweb="select"] input {{ color:{TEXT1} !important; }}
  /* dropdown / autocomplete option lists */
  [data-baseweb="popover"] li, [data-baseweb="menu"] li,
  [role="option"] {{ color:{TEXT1} !important; background:{CARD2} !important; }}
  [data-baseweb="popover"] li:hover, [role="option"]:hover {{ background:{ACCENT} !important;
       color:#0d1117 !important; }}
  /* field labels */
  label, .stSelectbox label, .stTextInput label, .stDateInput label {{ color:{TEXT1} !important; }}
  /* metrics (regression output) */
  [data-testid="stMetricLabel"] p {{ color:{TEXT2} !important; }}
  [data-testid="stMetricValue"] {{ color:{TEXT1} !important; }}

  /* ── Buttons: red/black theme, high contrast ── */
  .stButton > button, .stDownloadButton > button, [data-testid="stBaseButton-secondary"],
  [data-testid="baseButton-secondary"], button[kind="secondary"] {{
       background:#0d1117 !important; color:{ACCENT} !important;
       border:1.5px solid {ACCENT} !important; font-weight:700 !important; }}
  .stButton > button:hover, .stDownloadButton > button:hover,
  button[kind="secondary"]:hover {{
       background:{ACCENT} !important; color:#0d1117 !important; border-color:{ACCENT} !important; }}
  .stButton > button:active, .stDownloadButton > button:active {{
       background:{RED} !important; color:#0d1117 !important; border-color:{RED} !important; }}
  /* file-uploader browse button */
  [data-testid="stFileUploader"] button {{
       background:#0d1117 !important; color:{ACCENT} !important; border:1.5px solid {ACCENT} !important; }}
  /* dropdown / date fields: subtle accent border for definition */
  [data-baseweb="select"] > div:focus-within, [data-baseweb="input"]:focus-within {{
       border:1.5px solid {ACCENT} !important; }}
</style>
""", unsafe_allow_html=True)

# ── Auth ────────────────────────────────────────────────────────
def _bg_data_uri():
    """Build a 'cool finance' SVG background (skyline + grid + rising charts)."""
    import urllib.parse
    W,H=1440,760; n=12
    p=[f"<svg xmlns='http://www.w3.org/2000/svg' width='{W}' height='{H}' viewBox='0 0 {W} {H}'>"]
    p.append("<rect width='100%' height='100%' fill='#0a0e15'/>")
    g="<g stroke='#13202d' stroke-width='1'>"
    for x in range(0,W+1,60): g+=f"<line x1='{x}' y1='0' x2='{x}' y2='{H}'/>"
    for y in range(0,H+1,48): g+=f"<line x1='0' y1='{y}' x2='{W}' y2='{y}'/>"
    p.append(g+"</g>")
    # skyline
    heights=[150,250,190,300,210,340,170,260,320,200,280,230,360,180,250,310,160,270,330,210,300,190]
    bw=W//len(heights); b="<g fill='#0f1923'>"
    for i,h in enumerate(heights):
        bx=i*bw; b+=f"<rect x='{bx}' y='{H-h}' width='{bw-7}' height='{h}'/>"
        for wy in range(H-h+14, H-12, 26):
            for wx in range(bx+8, bx+bw-14, 18):
                if (wx*7+wy)%5==0:
                    b+=f"<rect x='{wx}' y='{wy}' width='6' height='9' fill='#1f6feb' opacity='0.45'/>"
    p.append(b+"</g>")
    ys =[0.66,0.74,0.6,0.7,0.54,0.64,0.48,0.58,0.42,0.52,0.36,0.30]
    ys2=[0.74,0.7,0.76,0.64,0.68,0.58,0.63,0.52,0.57,0.47,0.52,0.44]
    poly =" ".join(f"{int(i*W/(n-1))},{int(v*H)}" for i,v in enumerate(ys))
    poly2=" ".join(f"{int(i*W/(n-1))},{int(v*H)}" for i,v in enumerate(ys2))
    p.append(f"<polyline points='0,{H} {poly} {W},{H}' fill='#3fb950' opacity='0.07'/>")
    p.append(f"<polyline points='{poly}' fill='none' stroke='#3fb950' stroke-width='3' opacity='0.85'/>")
    p.append(f"<polyline points='{poly2}' fill='none' stroke='#58a6ff' stroke-width='2' opacity='0.6'/>")
    p.append("</svg>")
    return "data:image/svg+xml,"+urllib.parse.quote("".join(p))

def _auth():
    try:    pw = st.secrets.get("app_password", "jaws2026")
    except Exception: pw = "jaws2026"
    if st.session_state.get("auth_ok"): return True
    uri=_bg_data_uri()
    st.markdown(f"""<style>
      .stApp {{ background:
          linear-gradient(rgba(7,10,16,0.62), rgba(7,10,16,0.88)),
          url("{uri}") center/cover no-repeat fixed !important; }}
      [data-testid="stTextInput"] {{ max-width:520px; margin:0 auto; }}
    </style>""", unsafe_allow_html=True)
    st.markdown("<div style='height:11vh'></div>", unsafe_allow_html=True)
    c=st.columns([1,2,1])
    with c[1]:
        st.markdown(
            "<div style='text-align:center;'>"
            f"<span class='jaws-logo' style='font-size:46px; padding:12px 34px;'>JAWS</span>"
            f"<div style='color:{TEXT1}; font-size:26px; font-weight:600; margin-top:18px;'>"
            "JW Market &amp; News Monitor</div>"
            f"<div style='color:{TEXT2}; font-family:Consolas; font-size:13px; margin-top:4px;'>"
            "market &amp; macro intelligence</div></div>", unsafe_allow_html=True)
        st.markdown("<div style='height:22px'></div>", unsafe_allow_html=True)
        e = st.text_input("Enter access password", type="password")
        if e:
            if e == pw: st.session_state["auth_ok"]=True; st.rerun()
            else: st.error("Incorrect password")
    return False
if not _auth(): st.stop()

try:
    from streamlit_autorefresh import st_autorefresh
    _HAS_AUTOREFRESH=True
except Exception:
    _HAS_AUTOREFRESH=False

# ── Formatting ──────────────────────────────────────────────────
def f_pct(v):
    if v is None: return f'<span style="color:{TEXT3}">—</span>'
    c=GREEN if v>=0 else RED
    return f'<span style="color:{c}">{"+" if v>=0 else ""}{v:.2f}%</span>'
def f_abs(v):
    if v is None: return f'<span style="color:{TEXT3}">—</span>'
    c=GREEN if v>=0 else RED
    return f'<span style="color:{c}">{"+" if v>=0 else ""}{v:.2f}</span>'
def f_price(v,name=""):
    if v is None: return "—"
    if any(x in name for x in ["EUR/","GBP/","AUD/","JPY","CNY","MXN","CAD","CHF"]): return f"{v:,.4f}"
    if v<10: return f"{v:.4f}"
    if v<1000: return f"{v:,.2f}"
    return f"{v:,.0f}"
def z_color(z):
    if z is None: return TEXT2
    if z>2: return RED
    if z>1: return YELLOW
    if z<-1: return GREEN
    return TEXT2

# ── Cached loaders ──────────────────────────────────────────────
@st.cache_data(ttl=900, show_spinner=False)
def md_returns(key, custom_start=None, custom_end=None, absolute=False):
    import market_data as md
    dmap={"indices":md.INDICES,"volatility":md.VOLATILITY,"fx":md.FX,
          "fixed_income":md.FIXED_INCOME,"munis":md.MUNIS,"factors":md.FACTORS,
          "commodities":md.COMMODITIES,"sectors":md.SECTORS,
          "hedge_funds":getattr(md,"HEDGE_FUNDS",{}),
          "risk_premia":getattr(md,"RISK_PREMIA",{}),
          "aqr":getattr(md,"AQR_FUNDS",{}),
          "crypto":getattr(md,"CRYPTO",{}),
          "levered":getattr(md,"LEVERED",{}),
          "intl_sectors":getattr(md,"INTL_SECTORS",{}),
          "intl_factors":getattr(md,"INTL_FACTORS",{}),
          "ai_buildout":getattr(md,"AI_BUILDOUT_ALL",{}),
          "ai_buildout_fi":getattr(md,"AI_BUILDOUT_FI",{})}
    cs=pd.Timestamp(custom_start).date() if custom_start else None
    ce=pd.Timestamp(custom_end).date() if custom_end else None
    try:
        data=md.fetch_returns(dmap[key], custom_start=cs, custom_end=ce, absolute=absolute)
    except TypeError:   # resilience if an older market_data is still in memory
        data=md.fetch_returns(dmap[key], custom_start=cs, absolute=absolute)
    return data, dmap[key]

@st.cache_data(ttl=900, show_spinner=False)
def md_calendar(key, n_years=6, absolute=False):
    import market_data as md
    dmap={"indices":md.INDICES,"volatility":md.VOLATILITY,"fx":md.FX,
          "fixed_income":md.FIXED_INCOME,"munis":md.MUNIS,"factors":md.FACTORS,
          "commodities":md.COMMODITIES,"sectors":md.SECTORS,
          "hedge_funds":getattr(md,"HEDGE_FUNDS",{}),
          "risk_premia":getattr(md,"RISK_PREMIA",{}),
          "aqr":getattr(md,"AQR_FUNDS",{}),
          "crypto":getattr(md,"CRYPTO",{}),
          "levered":getattr(md,"LEVERED",{}),
          "intl_sectors":getattr(md,"INTL_SECTORS",{}),
          "intl_factors":getattr(md,"INTL_FACTORS",{}),
          "ai_buildout":getattr(md,"AI_BUILDOUT_ALL",{}),
          "ai_buildout_fi":getattr(md,"AI_BUILDOUT_FI",{})}
    return md.fetch_calendar_returns(dmap[key], n_years=n_years, absolute=absolute), dmap[key]

@st.cache_data(ttl=900, show_spinner=False)
def _md_history_remote(sym, start=None, adjusted=True):
    import market_data as md
    try:
        return md.price_history(sym, start=start, adjusted=adjusted)
    except TypeError:   # resilience if an older market_data is still in memory
        return md.price_history(sym, start=start)

# ── Persistent watchlist (survives refresh / re-login) ─────────────
import json as _json
_WL_FILE=os.path.join(os.path.dirname(os.path.abspath(__file__)), "_watchlist.json")
def watchlist_store():
    """{SYMBOL: name} — persisted to disk so it stays until explicitly removed."""
    if "wl_store" not in st.session_state:
        d={}
        try:
            with open(_WL_FILE,"r",encoding="utf-8") as f:
                d={x["sym"]:x["name"] for x in _json.load(f)}
        except Exception:
            d={}
        st.session_state["wl_store"]=d
    return st.session_state["wl_store"]
def watchlist_save():
    try:
        with open(_WL_FILE,"w",encoding="utf-8") as f:
            _json.dump([{"sym":s,"name":n} for s,n in watchlist_store().items()], f)
    except Exception:
        pass

# ── User-uploaded custom time series (session-scoped) ──────────────
def custom_store():
    """{SYMBOL: {'name':str,'prices':pd.Series}} — user-uploaded series as price levels."""
    return st.session_state.setdefault("cust", {})
def custom_labels():
    """{display_label: SYMBOL} for pickers/search."""
    return {f"{v['name']} [{s}]": s for s,v in custom_store().items()}

# ── Academic L/S factors as searchable pseudo-instruments ──────────
@st.cache_data(ttl=3600, show_spinner=False)
def factor_price_store():
    """{PSEUDO_SYM: {'name':label,'prices':price Series}} — every L/S academic
    factor (Ken French + AQR, incl. Betting-Against-Beta) as a growth-of-100 index
    so it can be charted/correlated/regressed like any other instrument."""
    out={}
    try:
        data=factor_data()
    except Exception:
        return out
    for sect in ("daily","monthly"):
        for r in data.get(sect,[]):
            if r.get("error") or not r.get("raw_dates"): continue
            prod=1.0; idx=[]
            for x in r["raw_rets"]:
                prod*=(1.0+x); idx.append(prod*100.0)
            s=pd.Series(idx, index=pd.to_datetime(r["raw_dates"])).sort_index()
            s=s[~s.index.duplicated(keep="last")]
            tag="D" if r["is_daily"] else "M"
            out[f"FAC:{r['name']}:{tag}"]={"name":f"{r['name']} ({tag})","prices":s}
    return out
def factor_labels():
    """{display_label: PSEUDO_SYM} for pickers/search."""
    return {f"{v['name']} [factor]": s for s,v in factor_price_store().items()}

# ── FRED macro series (yields/spreads/funding/inflation) as instruments ──
@st.cache_data(ttl=1800, show_spinner=False)
def macro_price_store():
    """{PSEUDO_SYM: {'name':label,'prices':level Series}} — every FRED level series
    shown on the Spreads/Rates/Funding/Inflation tabs, exposed as a plottable
    instrument so it can be charted/scanned anywhere. Pseudo-symbols start 'FRED:'."""
    out={}
    try:
        cat=tool_series_catalog()
    except Exception:
        return out
    for label,(kind,payload) in cat.items():
        if kind!="level": continue          # factors handled by factor_price_store
        ds,vs=payload
        s=pd.Series(vs, index=pd.to_datetime(ds)).sort_index()
        s=s[~s.index.duplicated(keep="last")]
        out[f"FRED:{label}"]={"name":label,"prices":s}
    return out
def macro_labels():
    """{display_label: PSEUDO_SYM} for pickers/search."""
    return {f"{v['name']} [macro]": s for s,v in macro_price_store().items()}

@st.cache_data(ttl=3600, show_spinner=False)
def jaws_index_store():
    """App-built synthetic indices (not on any data vendor) as pseudo-instruments so they work
    everywhere md_history is used. Currently the JAWS Crowded Short Index (JCSI) — a point-in-time
    equal-weight basket of the most-crowded shorts (by days-to-cover) at each FINRA report,
    rebalanced each report (data/crowding_shorts_index.json, built by the daily job)."""
    import os, json
    here=os.path.dirname(os.path.abspath(__file__))
    out={}
    for p in ("data/crowding_shorts_index.json",
              os.path.join(here,"..","data","crowding_shorts_index.json"),
              os.path.join(here,"data","crowding_shorts_index.json")):
        try:
            if os.path.exists(p):
                with open(p,encoding="utf-8") as f: d=json.load(f)
                s=pd.Series(d.get("level",[]), index=pd.to_datetime(d.get("dates",[]))).dropna()
                if not s.empty:
                    out["JCSI"]={"name":"JAWS Crowded Short Index","prices":s.sort_index()}
                break
        except Exception: pass
    # Crowding long/short index (JCLS): long GVIP (crowded longs), short JCSI (crowded shorts),
    # rebalanced daily, rebased to 100 — the crowded longs-vs-shorts spread as a price index.
    if "JCSI" in out:
        try:
            import market_data as _md
            gvip=_md.price_history("GVIP")      # direct (avoids the md_history jaws hook → no recursion)
            if gvip is not None and not gvip.empty:
                g=gvip.copy(); g.index=pd.to_datetime(g.index)
                df=pd.concat([g.rename("g"), out["JCSI"]["prices"].rename("s")],
                             axis=1, join="inner").dropna()
                if len(df)>2:
                    dr=(df["g"].pct_change()-df["s"].pct_change()).fillna(0.0)
                    ls=(1.0+dr).cumprod()*100.0
                    out["JCLS"]={"name":"JAWS Crowding L/S (GVIP − shorts)","prices":ls}
        except Exception: pass
    return out

def md_history(sym, start=None, adjusted=True):
    """Price history. User-uploaded customs, academic factors and app-built indices take
    precedence over remote (yfinance) sources."""
    cs=custom_store()
    if sym in cs:
        s=cs[sym]["prices"]
        if start is not None:
            s=s[s.index>=pd.Timestamp(start)]
        return s.copy()
    jx=jaws_index_store()
    if sym in jx:
        s=jx[sym]["prices"]
        if start is not None:
            s=s[s.index>=pd.Timestamp(start)]
        return s.copy()
    fp=factor_price_store()
    if sym in fp:
        s=fp[sym]["prices"]
        if start is not None:
            s=s[s.index>=pd.Timestamp(start)]
        return s.copy()
    if isinstance(sym,str) and sym.startswith("FRED:"):
        mp=macro_price_store()
        if sym in mp:
            s=mp[sym]["prices"]
            if start is not None:
                s=s[s.index>=pd.Timestamp(start)]
            return s.copy()
    return _md_history_remote(sym, start=start, adjusted=adjusted)

def md_return_history(sym, start=None):
    """Price history for RETURN math. Substitutes the total-return counterpart for the price
    indices that have one (^GSPC→^SP500TR, ^IXIC→^XCMP, ^RUT→^RUTTR) so returns include
    dividends and match the top return tables. ETFs/stocks are already dividend-adjusted;
    price-only indices without a TR counterpart (KOSPI, Hang Seng, …) are unchanged."""
    try:
        import market_data as _md
        trk=getattr(_md,"TOTAL_RETURN_OVERRIDE",{}).get(sym)
    except Exception:
        trk=None
    if trk:
        s=md_history(trk, start=start)
        if s is not None and not s.empty:
            return s
    return md_history(sym, start=start)

def _sym_basis(sym):
    """'TR' (total return) or 'PR' (price only) for a tradable symbol, mirroring the top tables."""
    try:
        import market_data as _md
        return _md._return_basis(sym, False) or "TR"
    except Exception:
        return "TR"

def pr_tag(label, sym):
    """Append a small 'PR' superscript to a label when the symbol is price-return only."""
    return label+(f' <sup style="color:{YELLOW};font-size:9px;">PR</sup>' if _sym_basis(sym)=="PR" else "")

def pr_caption(pairs):
    """Render a PR/TR legend caption for the given (label, sym) pairs, listing the PR names —
    the same denotation the top return tables use."""
    try:
        prs=[lbl for lbl,sym in pairs if isinstance(sym,str) and _sym_basis(sym)=="PR"]
    except Exception:
        prs=[]
    if prs:
        st.caption(f'<span style="color:{YELLOW}">PR</span> = <b>price return</b> (excludes dividends): '
                   + ", ".join(prs) + ". All others are <b>total return</b> (dividends/coupons reinvested) — "
                   "matching the top return tables.", unsafe_allow_html=True)
    else:
        st.caption("All series are <b>total return</b> (dividends/coupons reinvested) — matching the top "
                   "return tables.", unsafe_allow_html=True)

def _series_from_wide(raw, kind):
    """Wide DataFrame (col1=dates, rest=series) → {SYMBOL:(name, price Series)}."""
    if raw.shape[1]<2:
        raise ValueError("Need a date column plus at least one data column.")
    raw=raw.rename(columns={raw.columns[0]:"Date"})
    raw["Date"]=pd.to_datetime(raw["Date"], errors="coerce")
    raw=raw.dropna(subset=["Date"]).set_index("Date").sort_index()
    out={}
    for col in raw.columns:
        ser=pd.to_numeric(raw[col], errors="coerce").dropna()
        if ser.empty: continue
        sym=str(col).strip().upper()
        if kind=="Prices":
            px=ser
        else:
            r=ser/100.0 if kind=="Returns %" else ser
            px=(1.0+r).cumprod()*100.0
        out[sym]=(str(col).strip(), px)
    if not out:
        raise ValueError("No numeric data columns found.")
    return out

def parse_uploaded_series(file, kind):
    """Parse an uploaded CSV/XLSX of time series into {SYMBOL:(name, price Series)}.
    Wide format: first column = dates, each remaining column = one identifier."""
    name=file.name.lower()
    raw=pd.read_excel(file) if name.endswith((".xlsx",".xls")) else pd.read_csv(file)
    return _series_from_wide(raw, kind)

def build_upload_template():
    """Return (bytes) an .xlsx template showing the expected upload layout:
    column 1 = dates, each subsequent column = one identifier."""
    import io as _io
    ex_dates=pd.date_range(end=date.today(), periods=6, freq="ME")
    df=pd.DataFrame({
        "Date":[d.strftime("%Y-%m-%d") for d in ex_dates],
        "MY_FUND":[100.0,101.2,99.8,103.5,104.1,106.0],
        "BENCHMARK":[100.0,100.6,100.1,101.9,102.4,103.0],
    })
    buf=_io.BytesIO()
    with pd.ExcelWriter(buf, engine="xlsxwriter") as xw:
        df.to_excel(xw, index=False, sheet_name="Data", startrow=0)
        wb=xw.book; ws=xw.sheets["Data"]
        hdr=wb.add_format({"bold":True,"bg_color":"#1f2730","font_color":"#ffffff","border":1})
        for ci,col in enumerate(df.columns):
            ws.write(0, ci, col, hdr); ws.set_column(ci, ci, 16)
        notes=wb.add_worksheet("How to use")
        for i,line in enumerate([
            "JAWS — custom data upload template",
            "",
            "1. Put DATES in the first column (any clear date format, e.g. 2024-01-31).",
            "2. Each additional column = one instrument. The COLUMN HEADER becomes its",
            "   ticker/identifier (e.g. MY_FUND, BENCHMARK). Add as many columns as you like.",
            "3. Fill values down each column. They can be PRICES/levels or RETURNS —",
            "   pick the matching option ('Values are…') when you upload.",
            "4. Returns are auto-compounded to a base-100 index so every tool works.",
            "5. Save as .xlsx or .csv, then use 'Add to dashboard'.",
            "",
            "Replace the example columns on the 'Data' sheet with your own.",
        ]):
            notes.write(i, 0, line)
    return buf.getvalue()

@st.cache_data(ttl=900, show_spinner=False)
def all_tickers():
    import market_data as md
    d={}
    for dd in (md.INDICES,md.RATES,md.VOLATILITY,md.FX,md.FIXED_INCOME,md.MUNIS,
               md.FACTORS,md.FUNDING,md.COMMODITIES,md.SECTORS,
               getattr(md,"HEDGE_FUNDS",{}),getattr(md,"RISK_PREMIA",{}),
               getattr(md,"AQR_FUNDS",{}),getattr(md,"CRYPTO",{})): d.update(dd)
    return d

def search_instruments(term):
    """Type-ahead search: local tool instruments first, then live Yahoo results.
    Returns [(label, symbol), ...] for streamlit-searchbox."""
    if not term or not term.strip(): return []
    _n=lambda x:(x or "").lower().replace("-"," ")   # hyphen/space-insensitive match
    t=_n(term.strip()); seen=set(); out=[]
    for lbl,sym in custom_labels().items():        # user uploads first
        if t in _n(lbl) or t in _n(sym):
            if sym not in seen: out.append((lbl, sym)); seen.add(sym)
    for lbl,sym in factor_labels().items():        # academic L/S factors
        if t in _n(lbl) or t in _n(sym):
            if sym not in seen: out.append((lbl, sym)); seen.add(sym)
    for lbl,sym in macro_labels().items():         # FRED yields/spreads/funding/inflation
        if t in _n(lbl) or t in _n(sym):
            if sym not in seen: out.append((lbl, sym)); seen.add(sym)
    for name,sym in all_tickers().items():
        if t in _n(name) or t in _n(sym):
            if sym not in seen: out.append((f"{name}  [{sym}]", sym)); seen.add(sym)
    if len(t)>=2:                      # remote search once 2+ chars typed
        for sym,name in yf_search(term.strip()):
            if sym and sym not in seen: out.append((f"{name} ({sym})", sym)); seen.add(sym)
    return out[:12]

@st.cache_data(ttl=3600, show_spinner=False)
def resolve_ticker(sym):
    """Return (name, last_price) for a ticker, or (None,None) if not recognized."""
    import yfinance as yf
    name=None; price=None
    try: price=float(yf.Ticker(sym).fast_info.last_price)
    except Exception: price=None
    try:
        for qq in yf.Search(sym, max_results=4).quotes:
            if qq.get("symbol","").upper()==sym.upper():
                name=_yq_name(qq); break
    except Exception: pass
    return name, price

@st.cache_data(ttl=3600, show_spinner=False)
def fred_title(sid):
    """Return the FRED series title, or None if not found."""
    import urllib.request, json
    key=os.environ.get("FRED_API_KEY","")
    if not key: return None
    try:
        url=f"https://api.stlouisfed.org/fred/series?series_id={sid}&file_type=json&api_key={key}"
        with urllib.request.urlopen(urllib.request.Request(url,headers={"User-Agent":"JAWS"}),timeout=8) as r:
            import json as _j; d=_j.loads(r.read())
        return d["seriess"][0]["title"]
    except Exception: return None

@st.cache_data(ttl=3600, show_spinner=False)
def _yq_name(h):
    """Best display name from a Yahoo search quote. For funds, shortName is often just the
    issuer (e.g. '1475.T' → 'BLACKROCK JAPAN CO LTD ISHARES'), while longName holds the real
    fund name ('iShares Core TOPIX ETF'), so prefer longName for ETFs/mutual funds."""
    sn=(h.get("shortname") or "").strip(); ln=(h.get("longname") or "").strip()
    if (h.get("quoteType") or "").upper() in ("ETF","MUTUALFUND") and ln:
        return ln
    return sn or ln or h.get("symbol")

def yf_search(q):
    import yfinance as yf
    try:
        return [(h.get("symbol"), _yq_name(h))
                for h in yf.Search(q, max_results=8).quotes if h.get("symbol")]
    except Exception: return []

@st.cache_data(ttl=1800, show_spinner=False)
def spreads_analytics(): import fi_spreads; return fi_spreads.fetch_spread_analytics()
@st.cache_data(ttl=1800, show_spinner=False)
def rates_analytics():   import fi_spreads; return fi_spreads.fetch_rates_analytics()
@st.cache_data(ttl=1800, show_spinner=False)
def funding_analytics(): import fi_spreads; return fi_spreads.fetch_funding_analytics()
@st.cache_data(ttl=1800, show_spinner=False)
def inflation_analytics(): import fi_spreads; return fi_spreads.fetch_inflation_analytics()
@st.cache_data(ttl=1800, show_spinner=False)
def vix_term(): import futures_data as fx; return fx.fetch_vix_term_structure()
@st.cache_data(ttl=1800, show_spinner=False)
def vix_hist(sym): import futures_data as fx; return fx.fetch_vix_history(sym)
@st.cache_data(ttl=3600, show_spinner=False)
def commodity_curves(products, n): import futures_data as fx; return fx.fetch_commodity_curves(products, n)
@st.cache_data(ttl=1800, show_spinner=False)
def rate_path(): import futures_data as fx; return fx.fetch_rate_expectation_path()
@st.cache_data(ttl=3600, show_spinner=False)
def zq_strip_auto(): import futures_data as fx; return fx.fetch_zq_strip()
@st.cache_data(ttl=900, show_spinner=False)
def cb_rate_markets(): import prediction_markets as pm; return pm.fetch_cb_rate_markets()
@st.cache_data(ttl=3600, show_spinner=False)
def cb_rate_series(area):
    """Daily policy-rate history for a BIS area code (US/XM/GB/JP/CA/AU/CH), as a Series (or None)."""
    import cb_rates
    try:
        hist=cb_rates.fetch_policy_rate_history(area)
        if not hist: return None
        s=pd.Series([v for _,v in hist], index=pd.to_datetime([d for d,_ in hist])).sort_index()
        return s[~s.index.duplicated(keep="last")]
    except Exception:
        return None
def cb_rate_moves(s):
    """(current, as_of, {period: Δbps}) trailing policy-rate changes from a rate Series."""
    if s is not None: s=s.dropna()
    if s is None or s.empty: return None, None, {}
    cur=float(s.iloc[-1]); asof=s.index[-1]
    def chg(ref):
        base=s[s.index<=pd.Timestamp(ref)]
        return None if base.empty else round((cur-float(base.iloc[-1]))*100)   # bps
    q0=pd.Timestamp(asof.year, 3*((asof.month-1)//3)+1, 1)
    refs={"MTD":asof.replace(day=1),"QTD":q0,"YTD":pd.Timestamp(asof.year,1,1),
          "1Y":asof-relativedelta(years=1),"2Y":asof-relativedelta(years=2),
          "3Y":asof-relativedelta(years=3)}
    return cur, asof, {k:chg(v) for k,v in refs.items()}
@st.cache_data(ttl=900, show_spinner=False)
def prediction_markets_data(sources, topics):
    import prediction_markets as pmkt
    return pmkt.fetch_prediction_markets(list(sources), list(topics))

@st.cache_data(ttl=3600, show_spinner=False)
def trailing_div_yield(etf):
    """Trailing-12m dividend yield (fraction) of an index ETF, or None."""
    import yfinance as yf
    try:
        h=yf.Ticker(etf).history(period="1y", auto_adjust=False)
        if h.empty or "Dividends" not in h.columns: return None
        px=float(h["Close"].iloc[-1]); d12=float(h["Dividends"].sum())
        return d12/px if px>0 else None
    except Exception:
        return None

@st.cache_data(ttl=3600, show_spinner=False)
def etf_top_holdings(sym):
    """Top holdings [(ticker,name,weight_frac)] for an ETF via issuer daily file, or None."""
    import yfinance as yf
    try:
        th=yf.Ticker(sym).get_funds_data().top_holdings
        if th is None or th.empty: return None
        return [(str(i), str(r["Name"]), float(r["Holding Percent"])) for i,r in th.iterrows()]
    except Exception:
        return None

@st.cache_data(ttl=1800, show_spinner=False)
def option_skew(sym, dte_target):
    """Implied-vol skew for an optionable ticker from the yfinance chain nearest dte_target.
    Returns the OTM smile (moneyness → IV%) plus risk-reversal metrics, or None."""
    import yfinance as yf, datetime as _dt
    try:
        tk=yf.Ticker(sym); exps=list(tk.options or [])
        if not exps: return None
        tgt=_dt.date.today()+_dt.timedelta(days=int(dte_target))
        exp=min(exps, key=lambda e: abs((_dt.date.fromisoformat(e)-tgt).days))
        oc=tk.option_chain(exp)
        h=tk.history(period="1d")
        if h.empty: return None
        spot=float(h["Close"].iloc[-1])
    except Exception:
        return None
    def clean(df):
        df=df.dropna(subset=["impliedVolatility"]).copy()
        df=df[(df["impliedVolatility"]>0.01)&(df["impliedVolatility"]<3.0)]
        return df[(df["strike"]>spot*0.6)&(df["strike"]<spot*1.5)]
    calls=clean(oc.calls); puts=clean(oc.puts)
    if calls.empty or puts.empty: return None
    def iv_at(df, mny):
        if df.empty: return None
        k=spot*mny; i=int((df["strike"]-k).abs().values.argmin())
        return float(df["impliedVolatility"].iloc[i])*100
    both=pd.concat([calls,puts])
    atm=iv_at(both,1.0)
    ivp90=iv_at(puts,0.90); ivc110=iv_at(calls,1.10)
    ivp95=iv_at(puts,0.95); ivc105=iv_at(calls,1.05)
    rr =(ivp90-ivc110) if (ivp90 is not None and ivc110 is not None) else None
    rr5=(ivp95-ivc105) if (ivp95 is not None and ivc105 is not None) else None
    otm_p=puts[puts["strike"]<=spot]; otm_c=calls[calls["strike"]>=spot]
    curve=pd.concat([otm_p[["strike","impliedVolatility"]], otm_c[["strike","impliedVolatility"]]]).sort_values("strike")
    return {"expiry":exp, "dte":(_dt.date.fromisoformat(exp)-_dt.date.today()).days, "spot":spot,
            "atm":atm, "ivp90":ivp90,"ivc110":ivc110,"rr":rr,"ivp95":ivp95,"ivc105":ivc105,"rr5":rr5,
            "m":[float(s)/spot*100 for s in curve["strike"]],
            "iv":[float(v)*100 for v in curve["impliedVolatility"]]}
@st.cache_data(ttl=3600, show_spinner=False)
def factor_data(cs=None, ce=None):
    import factors_data as fd; return fd.fetch_factors(custom_start=cs, custom_end=ce)
@st.cache_data(ttl=3600, show_spinner=False)
def news_data():
    from categorized_news import fetch_all_news_categorized
    return fetch_all_news_categorized()

# Top finance/markets RSS sources (Reuters RSS is dead → omitted)
_MKT_FEEDS={
    "Bloomberg":      "https://feeds.bloomberg.com/markets/news.rss",
    "WSJ Markets":    "https://feeds.a.dj.com/rss/RSSMarketsMain.xml",
    "Financial Times":"https://www.ft.com/rss/home",
    "New York Times": "https://rss.nytimes.com/services/xml/rss/nyt/Business.xml",
    "CNBC":           "https://www.cnbc.com/id/100003114/device/rss/rss.html",
    "MarketWatch":    "http://feeds.marketwatch.com/marketwatch/topstories/",
    "Yahoo Finance":  "https://finance.yahoo.com/news/rssindex",
    "The Economist":  "https://www.economist.com/finance-and-economics/rss.xml",
    "Guardian":       "https://www.theguardian.com/uk/business/rss",
}
def _entry_ts(e):
    """UTC epoch seconds from a feedparser entry's normalized time, or None."""
    import calendar
    pp=e.get("published_parsed") or e.get("updated_parsed")
    if pp:
        try: return calendar.timegm(pp)
        except Exception: return None
    return None

@st.cache_data(ttl=900, show_spinner=False)
def markets_news():
    """Top markets/finance stories from major outlets (RSS) + NewsAPI business.
    Each item carries a UTC 'ts' (epoch) so dates can be filtered/normalized."""
    import feedparser, time as _t
    out=[]; seen=set(); now=_t.time()
    for src,url in _MKT_FEEDS.items():
        try:
            f=feedparser.parse(url)
            for e in f.entries[:10]:
                title=(e.get("title") or "").strip()
                if not title or title.lower() in seen: continue
                ts=_entry_ts(e)
                if ts and ts>now+6*3600: ts=now   # clamp obviously-future timestamps
                seen.add(title.lower())
                out.append({"source":src,"title":title,"url":e.get("link",""),"ts":ts})
        except Exception: pass
    key=os.environ.get("NEWS_API_KEY","")
    if key:
        try:
            import urllib.request, json
            from datetime import datetime
            url=("https://newsapi.org/v2/top-headlines?category=business&language=en"
                 f"&pageSize=40&apiKey={key}")
            req=urllib.request.Request(url, headers={"User-Agent":"JAWS/1.0"})
            with urllib.request.urlopen(req, timeout=6) as r:
                arts=json.loads(r.read()).get("articles",[])
            for a in arts:
                title=(a.get("title") or "").strip()
                if not title or title.lower() in seen: continue
                seen.add(title.lower())
                ts=None
                try: ts=datetime.fromisoformat((a.get("publishedAt") or "").replace("Z","+00:00")).timestamp()
                except Exception: pass
                out.append({"source":(a.get("source") or {}).get("name","NewsAPI"),
                            "title":title,"url":a.get("url",""),"ts":ts})
        except Exception: pass
    return out

def _fmt_age(ts, now):
    """Human, timezone-safe relative date label."""
    if not ts: return ""
    import datetime as _dt
    d=now-ts
    if d<0: d=0
    if d<3600:   return "just now" if d<300 else f"{int(d//60)}m ago"
    if d<86400:  return f"{int(d//3600)}h ago"
    if d<2*86400:return "Yesterday"
    return _dt.datetime.utcfromtimestamp(ts).strftime("%b %d")

@st.cache_data(ttl=600, show_spinner=False)
def _ticker_news():
    return markets_news()

def render_news_ticker():
    """Bloomberg-style scrolling headline ticker across the very top of the page."""
    import html as _html, time as _t
    try:
        items=_ticker_news()
    except Exception:
        items=[]
    if not items:
        return
    now=_t.time()
    # Source focus (from the selector in the top bar). Falls back to all if a filter is empty.
    _mode=st.session_state.get("tick_src","All markets")
    def _keep(it, keys):
        return any(k in (it.get("source") or "").lower() for k in keys)
    if _mode=="Bloomberg":
        _f=[it for it in items if _keep(it,("bloomberg",))]
        if _f: items=_f
    elif _mode=="Top wires":
        _f=[it for it in items if _keep(it,("bloomberg","wall street journal","wsj",
                                           "financial times","ft","economist","reuters"))]
        if _f: items=_f
    _caplbl={"Bloomberg":"BLOOMBERG","Top wires":"TOP WIRES"}.get(_mode,"MARKETS")
    items=sorted(items, key=lambda it: (it.get("ts") or 0), reverse=True)[:30]
    cells=[]
    for it in items:
        src=(it.get("source") or "").strip()
        title=_html.escape((it.get("title") or "").strip())
        if not title: continue
        url=_html.escape(it.get("url") or "#", quote=True)
        age=_fmt_age(it.get("ts"), now)
        agehtml=f'<span class="tkage">· {age}</span>' if age else ""
        cells.append(
            f'<a class="tki" href="{url}" target="_blank" rel="noopener">'
            f'<span class="tkd"></span>'
            f'<b class="tksrc">{_html.escape(src)}</b> <span class="tktitle">{title}</span> {agehtml}</a>'
            f'<span class="tksep">◆</span>')
    if not cells: return
    stream="".join(cells)
    dur=min(300, max(70, len(cells)*7))          # slower for more headlines
    st.markdown(f"""
    <style>
    .jtick {{ position:relative; overflow:hidden; white-space:nowrap; background:{CARD};
              border:1px solid {BORDER}; border-radius:8px; padding:7px 0; margin:6px 0 8px;
              padding-left:104px; }}
    .jtick .cap {{ position:absolute; left:0; top:0; bottom:0; width:104px; z-index:3;
                   display:flex; align-items:center; justify-content:center; gap:6px;
                   background:linear-gradient(90deg,#ff5a3c,#ff9d5c); color:#1a0800;
                   font:800 12px Consolas; letter-spacing:.5px;
                   box-shadow:0 0 14px rgba(247,120,80,.6); text-shadow:0 0 6px rgba(255,255,255,.3); }}
    .jtick .cap .blip {{ width:8px; height:8px; border-radius:50%; background:#0d1117;
                         animation: jblink 1.4s ease-in-out infinite; }}
    @keyframes jblink {{ 0%,100%{{opacity:1}} 50%{{opacity:.25}} }}
    .jtrack {{ display:inline-block; white-space:nowrap; animation: jscroll {dur}s linear infinite; }}
    .jtick:hover .jtrack {{ animation-play-state:paused; }}
    .tki {{ text-decoration:none; font:13px/1 Consolas; margin:0 6px; }}
    .tki:hover .tktitle {{ text-decoration:underline; }}
    .tkd {{ display:inline-block; width:7px; height:7px; border-radius:50%; margin-right:6px;
            background:{GREEN}; vertical-align:middle; }}
    .tksrc {{ color:{GREEN}; }}
    .tktitle {{ color:#ffffff; }}
    .tkage {{ color:{TEXT3}; }}
    .tksep {{ color:{RED}; margin:0 12px; font-size:9px; vertical-align:middle; }}
    @keyframes jscroll {{ 0%{{transform:translateX(0)}} 100%{{transform:translateX(-50%)}} }}
    </style>
    <div class="jtick"><div class="cap"><span class="blip"></span>{_caplbl}</div>
      <div class="jtrack">{stream}{stream}</div></div>
    """, unsafe_allow_html=True)

@st.cache_data(ttl=300, show_spinner=False)
def _price_ticker_data():
    import market_data as md
    # Percent-change instruments (indices, mega-caps, commodities, FX, crypto)
    pct={"S&P 500":"^GSPC","Nasdaq":"^IXIC","Dow":"^DJI","Russell 2000":"^RUT","VIX":"^VIX",
         "AAPL":"AAPL","MSFT":"MSFT","NVDA":"NVDA","AMZN":"AMZN","GOOGL":"GOOGL","META":"META",
         "TSLA":"TSLA","Gold":"GC=F","WTI":"CL=F","EUR/USD":"EURUSD=X","BTC":"BTC-USD"}
    # Treasury yields (level + daily change in bps)
    rates={"US 3M":"^IRX","US 5Y":"^FVX","US 10Y":"^TNX","US 30Y":"^TYX"}
    out=[]
    try:
        d=md.fetch_returns(pct)
        for nm in pct:
            r=d.get(nm) or {}
            if r.get("price") is not None:
                out.append({"name":nm,"price":r.get("price"),"chg":r.get("change_1d"),"unit":"pct"})
    except Exception: pass
    try:
        dr=md.fetch_returns(rates, absolute=True)
        for nm in rates:
            r=dr.get(nm) or {}
            if r.get("price") is not None:
                out.append({"name":nm,"price":r.get("price"),"chg":r.get("change_1d"),"unit":"bps"})
    except Exception: pass
    return out

@st.cache_data(ttl=120, show_spinner=False)
def _futures_quotes():
    """Index & commodity futures move since the last US equity close (4pm ET) — the overnight /
    implied-open signal, NOT the full day's move vs prior settle. Batched extended-hours 5-min
    bars (one call). Only overnight-trading futures are shown (VIX/UST excluded)."""
    import yfinance as yf, datetime as _dt
    syms=[("S&P fut","ES=F"),("Nasdaq fut","NQ=F"),("Dow fut","YM=F"),("Russell fut","RTY=F"),
          ("WTI","CL=F"),("Gold","GC=F")]
    codes=[s for _,s in syms]
    try:
        mins=yf.download(codes, period="2d", interval="5m", prepost=True, group_by="ticker",
                         threads=False, progress=False)
    except Exception:
        return []
    out=[]
    for nm,s in syms:
        try:
            c=mins[s]["Close"].dropna()
            if c.empty: continue
            et=c.index.tz_convert("America/New_York")
            last_t=et[-1]; last_px=float(c.iloc[-1])
            ref_date=last_t.date() if last_t.time()>=_dt.time(16,0) else next(
                (d for d in sorted({x.date() for x in et}, reverse=True) if d<last_t.date()), last_t.date())
            mask=[(x.date()==ref_date and x.time()<=_dt.time(16,0)) for x in et]
            ser=c[pd.Series(mask, index=c.index).values]
            if ser.empty: continue
            ref=float(ser.iloc[-1])
            out.append({"name":nm,"sym":s,"last":last_px,"chg":(last_px/ref-1)*100,"unit":"pct"})
        except Exception:
            continue
    return out

def _market_session():
    """(label, color) for the current US equity session, from ET time."""
    try: et=_now_et()
    except Exception: return ("Markets", TEXT2)
    if et.weekday()>=5: return ("Weekend · futures", TEXT3)
    hm=et.hour*60+et.minute
    if   4*60   <= hm < 9*60+30: return ("Pre-market", YELLOW)
    elif 9*60+30<= hm < 16*60:   return ("Regular hours", GREEN)
    elif 16*60  <= hm < 20*60:   return ("After-hours", BLUE)
    return ("Closed · futures", TEXT3)

# Meaningful large/active names to scan for pre/post-market moves.
_MOVER_UNIVERSE=["AAPL","MSFT","NVDA","AMZN","GOOGL","META","TSLA","AVGO","AMD","NFLX",
                 "JPM","LLY","UNH","XOM","WMT","COST","ORCL","CRM","PLTR","COIN","MU","DIS"]

@st.cache_data(ttl=120, show_spinner=False)
def _session_movers():
    """Biggest *extended-hours* movers across a basket of meaningful stocks — the move since the
    official regular close (post-market), or since the prior close (pre-market). Uses batched
    extended-hours 5-min bars + daily closes (2 calls), so it captures what's happening AFTER the
    close, not the regular-session move. Returns top names by absolute move."""
    import yfinance as yf, datetime as _dt
    uni=_MOVER_UNIVERSE
    try:
        mins=yf.download(uni, period="2d", interval="5m", prepost=True, group_by="ticker",
                         threads=False, progress=False)
        days=yf.download(uni, period="7d", interval="1d", group_by="ticker", threads=False, progress=False)
    except Exception:
        return []
    out=[]
    for s in uni:
        try:
            c=mins[s]["Close"].dropna(); dc=days[s]["Close"].dropna()
            if c.empty or dc.empty: continue
            et=c.index.tz_convert("America/New_York")
            last_t=et[-1]; last_px=float(c.iloc[-1])
            dcd={d.date():float(v) for d,v in dc.items()}
            if last_t.time()>=_dt.time(16,0):            # after-hours → vs today's regular close
                ref=dcd.get(last_t.date())
            elif last_t.time()<_dt.time(9,30):           # pre-market → vs prior trading day's close
                prior=[d for d in sorted(dcd) if d<last_t.date()]
                ref=dcd.get(prior[-1]) if prior else None
            else:
                continue                                  # regular hours (strip is hidden then)
            if not ref: continue
            out.append((s, last_px, (last_px/ref-1)*100))
        except Exception:
            continue
    out.sort(key=lambda x:-abs(x[2]))
    return out[:10]

def render_futures_strip():
    """Scrolling pre/post-market ticker (futures implied open + movers), styled like the QUOTES
    tape. Hidden during regular hours — it's only for the pre-market / after-hours sessions."""
    import html as _html
    sess,scol=_market_session()
    if sess=="Regular hours":                      # blank while the cash market is live
        return
    try: rows=_futures_quotes()
    except Exception: rows=[]
    try: mv=_session_movers()
    except Exception: mv=[]
    if not rows and not mv: return
    def _fp(v):
        try: v=float(v)
        except Exception: return "—"
        if abs(v)>=1000: return f"{v:,.0f}"
        if abs(v)>=100:  return f"{v:,.1f}"
        return f"{v:,.2f}"
    cells=[]
    def _item(nm, price, cs, col):
        return (f'<span class="qi"><b>{nm}</b> <span class="qp">{price}</span> '
                f'<span style="color:{col}">{cs}</span></span><span class="qsep">·</span>')
    for r in rows:
        nm=_html.escape(r["name"]); chg=r.get("chg"); up=(chg or 0)>=0
        col=GREEN if up else RED; arr="▲" if up else "▼"
        if r["unit"]=="bps":
            price=f'{_fp(r["last"])}%'; cs=(f"{arr}{chg:+.0f}bp" if isinstance(chg,(int,float)) else "")
        else:
            price=_fp(r["last"]); cs=(f"{arr}{chg:+.2f}%" if isinstance(chg,(int,float)) else "")
        cells.append(_item(nm, price, cs, col))
    if mv:
        cells.append('<span class="qi" style="color:'+BLUE+';font-weight:700">MOVERS</span>'
                     '<span class="qsep">·</span>')
        for t,last,chg in mv:
            up=chg>=0; col=GREEN if up else RED; arr="▲" if up else "▼"
            cells.append(_item(_html.escape(t), _fp(last), f"{arr}{chg:+.2f}%", col))
    stream="".join(cells)
    cap={"Pre-market":"PRE-MARKET","After-hours":"AFTER-HOURS",
         "Weekend · futures":"WEEKEND","Closed · futures":"CLOSED"}.get(sess,"PRE-MARKET")
    dur=min(240, max(55, len(cells)*6))
    st.markdown(f"""
    <style>
    .jpm {{ position:relative; overflow:hidden; white-space:nowrap; background:#0b0f16;
            border:1px solid {BORDER}; border-radius:8px; padding:6px 0; margin:4px 0 8px; padding-left:104px; }}
    .jpm .pmcap {{ position:absolute; left:0; top:0; bottom:0; width:104px; z-index:3;
                   display:flex; align-items:center; justify-content:center; gap:6px;
                   background:linear-gradient(90deg,#e0a21a,#f2c94c); color:#141414;
                   font:800 11px Consolas; letter-spacing:.5px;
                   box-shadow:0 0 14px rgba(230,170,30,.55); }}
    .pmtrack {{ display:inline-block; white-space:nowrap; animation: pmscroll {dur}s linear infinite; }}
    .jpm:hover .pmtrack {{ animation-play-state:paused; }}
    .jpm .qi {{ font:13px/1 Consolas; color:{TEXT2}; margin:0 4px; }}
    .jpm .qi b {{ color:{TEXT1}; }} .jpm .qp {{ color:{TEXT1}; }}
    .jpm .qsep {{ color:{BORDER}; margin:0 12px; }}
    @keyframes pmscroll {{ 0%{{transform:translateX(0)}} 100%{{transform:translateX(-50%)}} }}
    </style>
    <div class="jpm"><div class="pmcap">{cap}</div>
      <div class="pmtrack">{stream}{stream}</div></div>
    """, unsafe_allow_html=True)

def render_price_ticker():
    """Live quote ticker (indices, mega-caps, rates, commodities) below the news tape."""
    import html as _html
    try:
        rows=_price_ticker_data()
    except Exception:
        rows=[]
    if not rows: return
    def _fp(v):
        try: v=float(v)
        except Exception: return "—"
        if abs(v)>=1000: return f"{v:,.0f}"
        if abs(v)>=100:  return f"{v:,.1f}"
        return f"{v:,.2f}"
    cells=[]
    for r in rows:
        nm=_html.escape(r["name"]); chg=r.get("chg")
        if r["unit"]=="bps":
            price=f'{_fp(r["price"])}%'
            cs=(f"{chg*100:+.0f}bp" if isinstance(chg,(int,float)) else "")
            up=(chg or 0)>=0
        else:
            price=_fp(r["price"])
            cs=(f"{chg:+.2f}%" if isinstance(chg,(int,float)) else "")
            up=(chg or 0)>=0
        col=GREEN if up else RED
        arr="▲" if up else "▼"
        cells.append(
            f'<span class="qi"><b>{nm}</b> <span class="qp">{price}</span> '
            f'<span style="color:{col}">{arr}{_html.escape(cs)}</span></span>'
            f'<span class="qsep">·</span>')
    stream="".join(cells)
    dur=min(240, max(55, len(cells)*6))
    st.markdown(f"""
    <style>
    .jq {{ position:relative; overflow:hidden; white-space:nowrap; background:#0b0f16;
           border:1px solid {BORDER}; border-radius:8px; padding:6px 0; margin:0 0 12px; padding-left:104px; }}
    .jq .qcap {{ position:absolute; left:0; top:0; bottom:0; width:104px; z-index:3;
                 display:flex; align-items:center; justify-content:center; gap:6px;
                 background:linear-gradient(90deg,#0a84ff,#4dc4ff); color:#02121f;
                 font:800 12px Consolas; letter-spacing:.5px;
                 box-shadow:0 0 14px rgba(45,150,255,.65); text-shadow:0 0 6px rgba(255,255,255,.35); }}
    .jqtrack {{ display:inline-block; white-space:nowrap; animation: jscroll2 {dur}s linear infinite; }}
    .jq:hover .jqtrack {{ animation-play-state:paused; }}
    .qi {{ font:13px/1 Consolas; color:{TEXT2}; margin:0 4px; }}
    .qi b {{ color:{TEXT1}; }}
    .qp {{ color:{TEXT1}; }}
    .qsep {{ color:{BORDER}; margin:0 12px; }}
    @keyframes jscroll2 {{ 0%{{transform:translateX(0)}} 100%{{transform:translateX(-50%)}} }}
    </style>
    <div class="jq"><div class="qcap">QUOTES</div>
      <div class="jqtrack">{stream}{stream}</div></div>
    """, unsafe_allow_html=True)

# Credit curve by rating (latest effective yield from FRED)
@st.cache_data(ttl=1800, show_spinner=False)
def credit_curve():
    import fi_spreads as fs
    series=[("AAA","BAMLC0A1CAAAEY"),("AA","BAMLC0A2CAAEY"),("A","BAMLC0A3CAEY"),
            ("BBB","BAMLC0A4CBBBEY"),("BB","BAMLH0A1HYBBEY"),("B","BAMLH0A2HYBEY"),
            ("CCC","BAMLH0A3HYCEY")]
    out=[]
    for lbl,sid in series:
        try:
            d,v=fs._fred_fetch_all(sid)
            if d: out.append((lbl,float(v[-1])))
        except Exception: pass
    return out

NEWS_WEIGHT={"bloomberg":10,"wsj":9,"wall street journal":9,"financial times":9,"ft":9,
             "new york times":8,"nyt":8,"reuters":8,"economist":8,"cnbc":7,
             "marketwatch":6,"yahoo finance":6,"guardian":5,"seeking alpha":5,"zero hedge":4}
_SRC_COLORS={"bloomberg":"#f78166","wsj":"#58a6ff","wall street journal":"#58a6ff",
             "financial times":"#bc8cff","ft":"#bc8cff","new york times":"#79c0ff","nyt":"#79c0ff",
             "cnbc":"#3fb950","economist":"#ff6b6b","marketwatch":"#e3b341",
             "yahoo":"#ffa94d","guardian":"#51cf66"}
def _src_color(src):
    s=(src or "").lower()
    for k,v in _SRC_COLORS.items():
        if k in s: return v
    return CYAN
CAT_LABELS={"hedge_fund":"HF","ipo":"IPO","ma":"M&A","issuance":"ISS"}
CAT_COLORS={"hedge_fund":CYAN,"ipo":GREEN,"ma":YELLOW,"issuance":PURPLE}

def xlsx_bytes(df, sheet="Data"):
    buf=io.BytesIO()
    with pd.ExcelWriter(buf, engine="xlsxwriter",
                        datetime_format="mm/dd/yyyy", date_format="mm/dd/yyyy") as w:
        df.to_excel(w, index=False, sheet_name=sheet[:31])
    return buf.getvalue()

def xlsx_bytes_multi(sheets):
    """Write several DataFrames to one workbook. `sheets` = {sheet_name: DataFrame}."""
    buf=io.BytesIO()
    with pd.ExcelWriter(buf, engine="xlsxwriter",
                        datetime_format="mm/dd/yyyy", date_format="mm/dd/yyyy") as w:
        for name,df in sheets.items():
            (df if df is not None else pd.DataFrame()).to_excel(w, index=False, sheet_name=str(name)[:31])
    return buf.getvalue()

def export_series_xlsx(df, returns_mode):
    """Bulk-export writer: MM/DD/YYYY dates; return columns as true Excel % cells."""
    import xlsxwriter
    buf=io.BytesIO()
    wb=xlsxwriter.Workbook(buf, {"nan_inf_to_errors": True})
    ws=wb.add_worksheet("Data")
    datef=wb.add_format({"num_format":"mm/dd/yyyy"})
    pctf =wb.add_format({"num_format":"0.00%"})
    numf =wb.add_format({"num_format":"#,##0.0000"})
    cols=list(df.columns)
    for c,nm in enumerate(cols): ws.write(0,c,nm)
    ws.set_column(0,0,12); ws.set_column(1,len(cols)-1,14)
    for r,(_,row) in enumerate(df.iterrows()):
        for c,nm in enumerate(cols):
            val=row[nm]
            if nm=="Date":
                ws.write_datetime(r+1,c, pd.Timestamp(val).to_pydatetime(), datef)
            elif pd.isna(val):
                ws.write_blank(r+1,c,None)
            elif returns_mode:
                ws.write_number(r+1,c, float(val)/100.0, pctf)   # 2.34 → 0.0234 → shows 2.34%
            else:
                ws.write_number(r+1,c, float(val), numf)
    wb.close(); return buf.getvalue()
def dl(df, label, fname, key):
    st.download_button("⬇ "+label, data=xlsx_bytes(df), file_name=fname, key=key,
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")

def rolling_beta_xlsx(dts, bser, pser, factors, win, unit):
    """Workbook with rolling β & p-values per factor + native Excel line charts styled by
    significance: a dotted base line (full β) plus a solid overlay drawn only where p<0.05.
    p-value cells are green-highlighted when significant."""
    import io, xlsxwriter, math
    buf=io.BytesIO(); wb=xlsxwriter.Workbook(buf, {"in_memory":True})
    ws=wb.add_worksheet("Rolling betas"); chw=wb.add_worksheet("Charts")
    datef=wb.add_format({"num_format":"mm/dd/yyyy"})
    hfmt=wb.add_format({"bold":True,"bg_color":"#1c2128","font_color":"#f0f0f0","border":1})
    green=wb.add_format({"bg_color":"#C6EFCE","font_color":"#006100"})
    n=len(dts)
    ws.write(0,0,"Date",hfmt); ws.set_column(0,0,12)
    colmap={}; col=1
    for c in factors:
        ws.write(0,col,f"{c} beta",hfmt); ws.write(0,col+1,f"{c} p-value",hfmt)
        ws.write(0,col+2,f"{c} beta (sig)",hfmt)
        ws.set_column(col,col+2,13); colmap[c]=col; col+=3
    def _fin(x): return isinstance(x,(int,float)) and not (isinstance(x,float) and math.isnan(x))
    for i,d in enumerate(dts):
        _d=pd.Timestamp(d)
        if _d.tzinfo is not None: _d=_d.tz_localize(None)      # xlsxwriter needs naive datetimes
        ws.write_datetime(i+1,0, _d.to_pydatetime(), datef)
        for c in factors:
            cc=colmap[c]; b=bser[c][i]; p=pser[c][i]
            # NB: use plain if/else statements — a bare `A if x else B` expression statement
            # returns xlsxwriter's 0 and Streamlit "magic" would render it as stray "0"s.
            if _fin(b): ws.write_number(i+1,cc,float(b))
            else: ws.write_blank(i+1,cc,None)
            if _fin(p): ws.write_number(i+1,cc+1,float(p))
            else: ws.write_blank(i+1,cc+1,None)
            if _fin(b) and _fin(p) and p<0.05: ws.write_number(i+1,cc+2,float(b))
            else: ws.write_blank(i+1,cc+2,None)
        # (nothing else)
    for c in factors:                                   # green-flag significant p-values
        pc=colmap[c]+1
        ws.conditional_format(1,pc,n,pc,{"type":"cell","criteria":"<","value":0.05,"format":green})
    _COLS=["#2E75B6","#C00000","#2E9E4F","#B07AA1","#E8A33D","#00A0A0","#8064A2","#D45500"]
    for idx,c in enumerate(factors):
        cc=colmap[c]; color=_COLS[idx%len(_COLS)]
        ch=wb.add_chart({"type":"line"})
        ch.add_series({"name":f"{c} β","categories":["Rolling betas",1,0,n,0],
            "values":["Rolling betas",1,cc,n,cc],
            "line":{"color":"#9AA0A6","width":1.0,"dash_type":"round_dot"}})
        ch.add_series({"name":f"{c} β (p<0.05)","categories":["Rolling betas",1,0,n,0],
            "values":["Rolling betas",1,cc+2,n,cc+2],
            "line":{"color":color,"width":2.5}})
        ch.set_title({"name":f"{c} — rolling {win}-{unit} β  (solid = significant p<0.05)"})
        ch.set_x_axis({"name":"Date","date_axis":True,"num_format":"mm/yyyy"})
        ch.set_y_axis({"name":"Beta","major_gridlines":{"visible":True}})
        ch.set_size({"width":760,"height":300}); ch.show_blanks_as("gap")
        chw.insert_chart(idx*16,1,ch)
    wb.close(); return buf.getvalue()
def dl_multi(sheets, label, fname, key):
    st.download_button("⬇ "+label, data=xlsx_bytes_multi(sheets), file_name=fname, key=key,
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")

def _nice_dtick(span, target=8):
    """A 'nice' y-axis tick step (~target intervals across span), from 0.1/0.25/0.5/1/2.5/5…"""
    if not span or span <= 0: return None
    raw = span/max(target,1)
    import math
    mag = 10**math.floor(math.log10(raw))
    for m in (1,2,2.5,5,10):
        if m*mag >= raw: return round(m*mag, 4)
    return round(10*mag, 4)

def base_layout(fig, title, ysuffix="", h=330):
    # Title sits in its own band at the very top (left-aligned, bright white);
    # legend drops below the plot so the two never overlap (esp. on mobile).
    fig.update_layout(template="plotly_dark", paper_bgcolor=BG, plot_bgcolor=CARD,
        height=h, margin=dict(l=48,r=16,t=64,b=70),
        title=dict(text=title, x=0.0, xanchor="left", xref="paper",
                   y=0.97, yanchor="top", yref="container",
                   font=dict(size=15, color="#ffffff"), pad=dict(l=6,t=4)),
        # Toolbar (zoom/reset/autoscale) stacked vertically at the far right on a solid
        # backdrop, so it stays available without covering the left-aligned title.
        modebar=dict(orientation="v", bgcolor="rgba(13,17,23,0.85)",
                     color=TEXT2, activecolor=ACCENT),
        font=dict(family="Consolas",color=TEXT1,size=11), showlegend=True,
        legend=dict(orientation="h", yanchor="top", y=-0.18, x=0.0, xanchor="left",
                    bgcolor="rgba(28,33,40,0.92)", bordercolor=ACCENT, borderwidth=1,
                    font=dict(size=11, color=TEXT1)))
    # Denser default ticks so gridlines are granular (finer 'nice' steps) — scales the
    # value(Y) axis with chart height; charts that set an explicit dtick/range override this.
    _yn=max(10, round(h/24))
    fig.update_xaxes(gridcolor=BORDER, color=TEXT1, nticks=11)
    fig.update_yaxes(gridcolor=BORDER, ticksuffix=ysuffix, color=TEXT1, nticks=_yn)
    return fig

def add_stat_bands(fig, y, color, label, show_avg, show_sd,
                   avg_tag="avg", up_tag="+2σ", dn_tag="-2σ"):
    """Overlay independently-toggled mean and ±2σ horizontal bands for a series.
    show_avg / show_sd are separate booleans so each can be turned on alone."""
    if not (show_avg or show_sd): return
    try:
        v=pd.Series(y).dropna()
        if len(v)<2: return
        mu=float(v.mean()); sd=float(v.std())
    except Exception:
        return
    if show_avg:
        fig.add_hline(y=mu, line=dict(color=color,dash="dot",width=1),
                      annotation_text=f"{label} {avg_tag}", annotation_font_size=9)
    if show_sd:
        for yv,tag in [(mu+2*sd,up_tag),(mu-2*sd,dn_tag)]:
            fig.add_hline(y=yv, line=dict(color=color,dash="dash",width=1),
                          annotation_text=f"{label} {tag}", annotation_font_size=9)

def _cum_return(s):
    """Cumulative % return from the first point of the (already-windowed) series."""
    base=float(s.iloc[0])
    return (s/base-1.0)*100.0 if base else s*0.0

_ROLL_MONTHS={"1M":1,"3M":3,"6M":6,"1Y":12,"2Y":24,"3Y":36,"5Y":60}

def _rolling_return(s, months):
    """Trailing-`months` % return at each date. Annualized (CAGR) only for windows ≥ 1Y;
    shorter windows show the plain period return. NaN where there isn't enough lookback."""
    base=pd.to_numeric(pd.Series([s.asof(d - pd.DateOffset(months=months)) for d in s.index],
                                 index=s.index), errors="coerce")
    ok=base>0
    if months>=12:
        yrs=months/12.0
        r=((s/base)**(1.0/yrs)-1.0)*100.0
    else:
        r=(s/base-1.0)*100.0
    return r.where(ok)

def history_explorer(k, provider, labels, default_sel=None, unit="", title="History",
                     height=360, basis="raw", rebase_default=False, ranges=None, range_index=3,
                     right_default=None, right_unit=None):
    """Reusable multi-series history chart for a tab's own universe.
    `provider(label)` returns a pandas Series (date-indexed). basis='price' enables a
    Price/Index ↔ Return (cumulative / rolling) toggle and a price+return dual-axis mode."""
    if not labels:
        return
    st.markdown(f'<div style="margin-top:8px;color:{TEXT2};font-family:Consolas;font-size:12px;">'
                'History explorer — plot one or more; optional right axis, average &amp; ±2σ bands</div>',
                unsafe_allow_html=True)
    sel=st.multiselect("Plot series", labels, default=(default_sel if default_sel is not None else labels[:1]),
                       key=k+"_hx", label_visibility="collapsed")
    if not sel:
        return
    smode="Price / Index"; rebase=False
    if basis=="price":
        smode=st.radio("Series", ["Price / Index","Cumulative return %","Rolling return %",
                                  "Price + Return (dual axis)"], horizontal=True, key=k+"_hxmode")
        if smode=="Price / Index":
            rebase=st.checkbox("Rebase to 100 (index growth from the window start)",
                               value=rebase_default, key=k+"_hxreb")
    cc=st.columns([1.3,1.1,1.3,1.2,1.2])
    _ranges=ranges if ranges is not None else ["1W","1M","3M","6M","MTD","QTD","YTD",
                                               "1Y","2Y","3Y","5Y","10Y","20Y","All","Custom"]
    if "Custom" not in _ranges: _ranges=_ranges+["Custom"]
    rsel=cc[0].selectbox("Range",_ranges,index=min(range_index,len(_ranges)-1),key=k+"_hxr")
    roll_m=None
    if smode=="Rolling return %":
        roll_m=_ROLL_MONTHS[cc[1].selectbox("Rolling",list(_ROLL_MONTHS),index=3,key=k+"_hxroll")]
    _dual=(smode=="Price + Return (dual axis)")
    _rdef=[x for x in (right_default or []) if x in sel]
    right=cc[2].multiselect("Right axis", sel, default=_rdef, key=k+"_hxright", disabled=_dual,
                            help="Plot these on a separate right-hand axis (for very different scales, "
                                 "e.g. counts vs percentages).")
    avg_for=cc[3].multiselect("Average line", sel, default=[], key=k+"_hxavg")
    sd_for=cc[4].multiselect("±2σ bands", sel, default=[], key=k+"_hxsd")
    # Date window — presets or discrete custom start/end.
    lo=hi=None
    if rsel=="Custom":
        d1,d2=st.columns(2)
        _cs=d1.date_input("Start", value=date.today()-relativedelta(years=5), key=k+"_hxcs", min_value=date(1900,1,1))
        _ce=d2.date_input("End", value=date.today(), key=k+"_hxce", min_value=date(1900,1,1))
        lo,hi=pd.Timestamp(_cs),pd.Timestamp(_ce)
    elif rsel=="MTD":
        _t=date.today(); lo=pd.Timestamp(date(_t.year,_t.month,1)); hi=pd.Timestamp(_t)
    elif rsel=="QTD":
        _t=date.today(); _q=3*((_t.month-1)//3)+1
        lo=pd.Timestamp(date(_t.year,_q,1)); hi=pd.Timestamp(_t)
    elif rsel=="YTD":
        lo=pd.Timestamp(date(date.today().year,1,1)); hi=pd.Timestamp(date.today())
    elif rsel!="All":
        _n=int(rsel[:-1]); _u=rsel[-1]
        _delta=(relativedelta(weeks=_n) if _u=="W" else
                relativedelta(months=_n) if _u=="M" else relativedelta(years=_n))
        lo=pd.Timestamp(date.today()-_delta); hi=pd.Timestamp(date.today())
    def _window(s):
        if lo is not None: s=s[s.index>=lo]
        if hi is not None: s=s[s.index<=hi]
        return s
    fig=go.Figure(); plotted=0; _exp={}
    def _band(x0,x1,yv,col,dash,yax):
        fig.add_trace(go.Scatter(x=[x0,x1],y=[yv,yv],mode="lines",line=dict(color=col,width=1,dash=dash),
                                 yaxis=yax,showlegend=False,hoverinfo="skip"))
    for i,lab in enumerate(sel):
        try: s=provider(lab)
        except Exception: s=None
        if s is None: continue
        try:
            s=pd.Series(s).dropna(); s.index=pd.to_datetime(s.index); s=s.sort_index()
        except Exception:
            continue
        if s.empty: continue
        col=PALETTE[i%len(PALETTE)]
        if _dual:
            sp=_window(s)
            if sp.empty: continue
            cr=_cum_return(sp)
            fig.add_trace(go.Scatter(x=sp.index,y=sp.values,mode="lines",name=f"{lab} · price",
                                     line=dict(color=col,width=1.6),yaxis="y"))
            fig.add_trace(go.Scatter(x=cr.index,y=cr.values,mode="lines",name=f"{lab} · cum %",
                                     line=dict(color=col,width=1.2,dash="dot"),yaxis="y2"))
            _exp[f"{lab} price"]=sp; _exp[f"{lab} cum%"]=cr
            plotted+=1; continue
        if smode=="Cumulative return %":
            s=_cum_return(_window(s))
        elif smode=="Rolling return %":
            s=_window(_rolling_return(s, roll_m))      # rolling on full series, then window
        else:
            s=_window(s)
            if rebase and not s.empty:
                _b=float(s.iloc[0])
                if _b: s=s/_b*100.0
        s=s.dropna()
        if s.empty: continue
        yax=("y2" if lab in right else "y")
        fig.add_trace(go.Scatter(x=s.index,y=s.values,mode="lines",name=lab,
                                 line=dict(color=col,width=1.6),yaxis=yax))
        _exp[lab]=s
        if lab in avg_for or lab in sd_for:
            if len(s)>1:
                mu=float(s.mean()); sd=float(s.std()); x0,x1=s.index[0],s.index[-1]
                if lab in avg_for: _band(x0,x1,mu,col,"dot",yax)
                if lab in sd_for:  _band(x0,x1,mu+2*sd,col,"dash",yax); _band(x0,x1,mu-2*sd,col,"dash",yax)
        plotted+=1
    if not plotted:
        st.info("No history for the selected series / range."); return
    _sub=smode
    if smode=="Rolling return %": _sub=f"Rolling {[k2 for k2,v in _ROLL_MONTHS.items() if v==roll_m][0]} return %"
    _lu="%" if smode in ("Cumulative return %","Rolling return %") else unit
    base_layout(fig,title+("" if smode in ("Price / Index","raw") else f" · {_sub}"),_lu,h=height)
    if _dual:
        fig.update_layout(yaxis2=dict(overlaying="y",side="right",showgrid=False,
                                      title="cumulative return %",rangemode="normal"))
    elif right:
        fig.update_layout(yaxis2=dict(overlaying="y",side="right",showgrid=False,
                                      title=(right_unit or "right axis"),rangemode="normal"))
    st.plotly_chart(fig,use_container_width=True,key=k+"_hxchart")
    if _exp:
        try:
            _edf=pd.concat(_exp, axis=1).sort_index(); _edf.insert(0,"Date",_edf.index)
            dl(_edf, "Export chart data", f"JAWS_{k}_history.xlsx", k+"_hxdl")
        except Exception: pass

def add_today_marker(fig, series, color=None):
    """Highlight the latest point with a large white dot (colored ring) so 'today' pops."""
    try:
        s=pd.Series(series).dropna()
        if s.empty: return
        fig.add_trace(go.Scatter(x=[s.index[-1]], y=[float(s.iloc[-1])], mode="markers",
            marker=dict(size=11, color="#ffffff", line=dict(color=color or ACCENT, width=2)),
            showlegend=False, hoverinfo="skip"))
    except Exception:
        pass

def yaxis_range_controls(k, host=None):
    """Optional custom axes: Y min/max, Y tick step, and an X-axis tick increment
    (any number + Days/Months/Years). Returns (ymin, ymax, ystep, xdtick) or None."""
    host = host if host is not None else st
    if not host.checkbox("Custom axes", value=False, key=k+"_yon",
                          help="Override the auto Y-axis (min/max + tick step) and/or set the "
                               "x-axis tick increment. Leave blank for auto."):
        return None
    cc = host.columns(3)
    ymin = cc[0].number_input("Y min", value=None, step=1.0, key=k+"_ymn", placeholder="auto")
    ymax = cc[1].number_input("Y max", value=None, step=1.0, key=k+"_ymx", placeholder="auto")
    step = cc[2].number_input("Y tick step", value=None, step=1.0, key=k+"_ystp", placeholder="auto")
    xc = host.columns([1,1])
    xn = xc[0].number_input("X tick every", value=None, min_value=1, step=1, key=k+"_xn", placeholder="auto")
    xu = xc[1].selectbox("unit", ["Months","Years","Days"], key=k+"_xu")
    step = step if (step is not None and step > 0) else None
    xdt = None
    if xn is not None and xn > 0:
        xn = int(xn)
        xdt = f"M{xn}" if xu=="Months" else (f"M{xn*12}" if xu=="Years" else xn*86400000)
    has_range = ymin is not None and ymax is not None and ymax > ymin
    if not has_range and step is None and xdt is None:
        return None
    return (ymin if has_range else None, ymax if has_range else None, step, xdt)

def apply_yrange(fig, spec):
    """Apply a (ymin,ymax,ystep,xdtick) axis spec to a figure, or leave auto if None."""
    if not spec:
        return
    ymin, ymax, step, xdt = spec
    if ymin is not None and ymax is not None:
        fig.update_yaxes(range=[ymin, ymax], autorange=False)
    if step:
        fig.update_yaxes(dtick=step)
    if xdt:
        fig.update_xaxes(dtick=xdt)

def date_window(k, cutoff, years_default=5, host=None):
    """Explicit start/stop for a time-series chart. A 'Custom date range' checkbox reveals
    From/To pickers that OVERRIDE the panel's preset lookback (`cutoff`). Returns (lo, hi)
    timestamps to filter on. Additive — leaves existing preset controls untouched."""
    host = host if host is not None else st
    hi = pd.Timestamp(date.today())
    if host.checkbox("Custom date range", value=False, key=k+"_dro"):
        c1,c2 = host.columns(2)
        lo = c1.date_input("From", value=(cutoff.date() if cutoff is not None
                           else date.today()-relativedelta(years=years_default)),
                           min_value=date(1900,1,1), key=k+"_from")
        hi_d = c2.date_input("To", value=date.today(), key=k+"_to")
        return pd.Timestamp(lo), pd.Timestamp(hi_d)
    return (cutoff if cutoff is not None else pd.Timestamp(date.today()-relativedelta(years=years_default))), hi

# ── Valuation data ──────────────────────────────────────────────
VAL_INDEX_ETFS={"S&P 500 (SPY)":"SPY","Nasdaq 100 (QQQ)":"QQQ","Russell 2000 (IWM)":"IWM",
    "Dow (DIA)":"DIA","S&P MidCap (MDY)":"MDY","EAFE (EFA)":"EFA","EM (EEM)":"EEM",
    "Tech (XLK)":"XLK","Financials (XLF)":"XLF","Energy (XLE)":"XLE","Health (XLV)":"XLV",
    "Cons Disc (XLY)":"XLY","Cons Stpl (XLP)":"XLP"}
MULTPL={"Trailing P/E":"https://www.multpl.com/s-p-500-pe-ratio/table/by-month",
    "Shiller CAPE":"https://www.multpl.com/shiller-pe/table/by-month",
    "Price / Book":"https://www.multpl.com/s-p-500-price-to-book/table/by-quarter",
    "Price / Sales":"https://www.multpl.com/s-p-500-price-to-sales/table/by-quarter",
    "Earnings Yield":"https://www.multpl.com/s-p-500-earnings-yield/table/by-month",
    "Dividend Yield":"https://www.multpl.com/s-p-500-dividend-yield/table/by-month"}
# Metrics where a HIGH reading means CHEAP (yields), so the expensive/cheap label + colour flip.
_VAL_INVERTED={"Earnings Yield","Dividend Yield"}

def _valcache():
    import tempfile, pickle
    p=os.path.join(tempfile.gettempdir(),"jaws_val_cache.pkl")
    try:
        with open(p,"rb") as f: return p, pickle.load(f)
    except Exception:
        return p, {}

def _valcache_save(p, d):
    import pickle
    try:
        with open(p,"wb") as f: pickle.dump(d,f)
    except Exception: pass

@st.cache_data(ttl=3600, show_spinner=False)
def yf_multiples(sym):
    import yfinance as yf, time
    # Yahoo's .info is heavily rate-limited on shared cloud IPs and returns an empty dict
    # when throttled — which blanks the whole multiples table. Retry, then fall back to the
    # last good values so cells stay populated.
    i={}
    for _attempt in range(3):
        try: i=yf.Ticker(sym).info or {}
        except Exception: i={}
        if any(i.get(x) is not None for x in ("trailingPE","priceToBook","marketCap","priceToSalesTrailing12Months")):
            break
        time.sleep(1.0*(_attempt+1))
    mc=i.get("marketCap")
    fwd_ps=None; eps_gr=None
    # Forward metrics we build ourselves from consensus estimates (stocks only)
    if mc:
        try:
            re=tk.revenue_estimate
            if re is not None and "+1y" in re.index:
                rev=re.loc["+1y","avg"]
                if rev and rev>0: fwd_ps=mc/rev
        except Exception: pass
    fe=i.get("forwardEps"); te=i.get("trailingEps")
    if fe and te and te>0: eps_gr=(fe/te-1)*100
    _pe=i.get("trailingPE"); _fpe=i.get("forwardPE")
    # Earnings yield (%) = inverse of P/E — trailing and forward.
    _ey=(100.0/_pe) if isinstance(_pe,(int,float)) and _pe>0 else None
    _fey=(100.0/_fpe) if isinstance(_fpe,(int,float)) and _fpe>0 else None
    res={"FwdPE":_fpe,"PE":_pe,"PB":i.get("priceToBook"),
         "PS":i.get("priceToSalesTrailing12Months"),"FwdPS":fwd_ps,
         "EVEBITDA":i.get("enterpriseToEbitda"),"PEG":i.get("pegRatio"),
         "EPSgr":eps_gr,"EarnYld":_ey,"FwdEarnYld":_fey,"DivYld":i.get("dividendYield")}
    # Last-good cache: reuse prior values when Yahoo throttles this symbol to empty.
    _p,_c=_valcache()
    if any(res.get(x) is not None for x in ("PE","PB","PS","FwdPE","EVEBITDA","DivYld")):
        _c[sym]=res; _valcache_save(_p,_c)
    elif sym in _c:
        return _c[sym]
    return res

@st.cache_data(ttl=86400, show_spinner=False)
def multpl_series(url):
    import urllib.request, re, time
    html=""
    for _attempt in range(3):
        try:
            req=urllib.request.Request(url, headers={"User-Agent":"Mozilla/5.0"})
            html=urllib.request.urlopen(req,timeout=20).read().decode("utf-8","replace")
        except Exception:
            html=""
        if html:
            break
        time.sleep(1.0*(_attempt+1))
    rows=re.findall(r'<td>\s*([A-Z][a-z]{2} \d{1,2}, \d{4})\s*</td>\s*<td>.*?([\d]+\.[\d]+|[\d]+)\s*</td>',
                    html, re.DOTALL)
    out=[]
    for d,v in rows:
        try: out.append((datetime.strptime(d,"%b %d, %Y").date(), float(v)))
        except Exception: pass
    out.sort(); return out

# ════════════════════════════════════════════════════════════════
# PANEL RENDERERS  (each takes a unique key prefix `k`)
# ════════════════════════════════════════════════════════════════
RET_HDR=["Name","Tkr","Price","1D%","WTD%","MTD%","QTD%","YTD%","1Y%","3Y%","5Y%","10Y%","Custom%"]
# Column label -> value extractor, for sorting the standard returns table.
_RET_SORT={
    "Name":   lambda n,i: n.lower(),
    "Price":  lambda n,i: i.get("price"),
    "1D%":    lambda n,i: i.get("change_1d"),
    **{f"{p}%": (lambda p: (lambda n,i:(i.get("returns") or {}).get(p)))(p)
       for p in ["WTD","MTD","QTD","YTD","1Y","3Y","5Y","10Y","Custom"]},
}
def _sorted_return_items(data, sortcol, descending):
    """Sort (name,info) items by a display column; None values always sink to the bottom."""
    items=list(data.items())
    if sortcol not in _RET_SORT: return items
    get=_RET_SORT[sortcol]
    present=[p for p in items if get(*p) is not None]
    missing=[p for p in items if get(*p) is None]
    present.sort(key=lambda p:get(*p), reverse=descending)
    return present+missing

def _panel_returns_calendar(catkey, label, k, absolute):
    """Alternative view: 1D/MTD/QTD/YTD, current-year quarters & months, and prior full
    calendar-year returns (labelled by year)."""
    ny=st.select_slider("Prior calendar years", [3,4,5,6,8,10], value=6, key=k+"_cny")
    with st.spinner(f"Loading {label} (calendar)…"):
        data,tmap=md_calendar(catkey, n_years=ny, absolute=absolute)
    fc=f_abs if absolute else f_pct
    # union of month labels + year labels actually present, ordered
    _MO=["Jan","Feb","Mar","Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec"]
    months=[m for m in _MO if any(m in (d.get("months") or {}) for d in data.values())]
    years=sorted({y for d in data.values() for y in (d.get("years") or {})}, reverse=True)
    hdr=(["Name","Tkr","Price","1D","MTD","QTD","YTD","Q1","Q2","Q3","Q4"]+months
         +[str(y) for y in years])
    h='<div class="tbl-wrap"><table class="jaws"><tr>'+"".join(f"<th>{c}</th>" for c in hdr)+"</tr>"
    _has_pr=False
    for name,info in data.items():
        if not info or info.get("price") is None:
            h+=f"<tr><td>{name}</td><td colspan='{len(hdr)-1}' style='color:{TEXT3}'>no data</td></tr>"; continue
        _pr=(info.get("basis")=="PR"); _has_pr=_has_pr or _pr
        _nm=name+(f' <sup style="color:{YELLOW};font-size:9px;">PR</sup>' if _pr else "")
        q=info.get("quarters",{}); mo=info.get("months",{}); yr=info.get("years",{})
        cells=[f"<td>{_nm}</td>",f"<td style='color:{TEXT3}'>{tmap.get(name,'')}</td>",
               f"<td>{f_price(info.get('price'),name)}</td>",
               f"<td>{fc(info.get('1D'))}</td>",f"<td>{fc(info.get('MTD'))}</td>",
               f"<td>{fc(info.get('QTD'))}</td>",f"<td>{fc(info.get('YTD'))}</td>"]
        cells+=[f"<td>{fc(q.get(qq))}</td>" for qq in ("Q1","Q2","Q3","Q4")]
        cells+=[f"<td>{fc(mo.get(m))}</td>" for m in months]
        cells+=[f"<td>{fc(yr.get(y))}</td>" for y in years]
        h+="<tr>"+"".join(cells)+"</tr>"
    st.markdown(h+"</table></div>", unsafe_allow_html=True)
    st.caption("**Calendar view.** 1D/MTD/QTD/YTD to date; **Q1–Q4** and **Jan–…** are current-year "
               "calendar quarters/months; year columns are **full calendar-year** returns (Dec→Dec), "
               "labelled by year. Each period measures from the prior period's close.")
    if _has_pr:
        st.caption(f'<span style="color:{YELLOW}">PR</span> = **price return** (excludes dividends). '
                   "All other rows are **total return**.", unsafe_allow_html=True)
    # Export (flat)
    rows=[]
    for name,info in data.items():
        base={"Name":name,"Ticker":tmap.get(name,""),"Price":info.get("price"),
              "1D":info.get("1D"),"MTD":info.get("MTD"),"QTD":info.get("QTD"),"YTD":info.get("YTD")}
        base.update({qq:(info.get("quarters",{}) or {}).get(qq) for qq in ("Q1","Q2","Q3","Q4")})
        base.update({m:(info.get("months",{}) or {}).get(m) for m in months})
        base.update({str(y):(info.get("years",{}) or {}).get(y) for y in years})
        rows.append(base)
    dl(pd.DataFrame(rows), "Export", f"JAWS_{catkey}_calendar.xlsx", k+"_caldl")

def _synthetic_returns(s, absolute=False):
    """Compute the standard returns-table dict (price, 1D, WTD…10Y) from a local price series,
    matching fetch_returns' anchoring — for app-built instruments not on any vendor (e.g. JCSI)."""
    import datetime as _dt
    s=pd.Series(s).dropna().sort_index()
    if s.empty: return {"price":None,"change_1d":None,"returns":{},"basis":"TR"}
    cur=float(s.iloc[-1]); prev=float(s.iloc[-2]) if len(s)>1 else cur
    pct=lambda a,b: (round((b/a-1)*100,2) if (a and a!=0) else None)
    ann=lambda a,b,y: (round(((b/a)**(1/y)-1)*100,2) if (a and a!=0 and y>0) else None)
    t=_dt.date.today()
    todate={"WTD":t-_dt.timedelta(days=t.weekday()),"MTD":t.replace(day=1),
            "QTD":_dt.date(t.year,3*((t.month-1)//3)+1,1),"YTD":_dt.date(t.year,1,1)}
    rets={}
    for p,sd in todate.items():
        sdt=pd.Timestamp(sd); prior=s[s.index<sdt]
        base=(float(prior.iloc[-1]) if not prior.empty
              else (float(s[s.index>=sdt].iloc[0]) if not s[s.index>=sdt].empty else None))
        rets[p]=pct(base,cur) if base else None
    for p,yy in [("1Y",1),("3Y",3),("5Y",5),("10Y",10)]:
        sub=s[s.index>=pd.Timestamp(t-relativedelta(years=yy))]
        rets[p]=((ann(float(sub.iloc[0]),cur,yy) if yy>1 else pct(float(sub.iloc[0]),cur))
                 if not sub.empty else None)
    return {"price":cur,"change_1d":pct(prev,cur),"returns":rets,"basis":"TR"}

import re as _re_fresh
def _fresh_badge(sym):
    """(label, color) for how often a row refreshes, from the symbol — no network.
    '' = intraday (ETFs/stocks/indices/FX/futures, ~15-min delayed)."""
    if not isinstance(sym, str) or not sym:
        return ("", None)
    if sym in ("JCSI","JCLS") or sym.startswith("FRED:"):
        return ("EOD", BLUE)                         # once daily, end of day (our nightly job / FRED)
    if _re_fresh.fullmatch(r"[A-Z]{4}X", sym):         # US open-end mutual fund ticker (5 letters, ends X)
        return ("NAV", YELLOW)                        # priced once daily at NAV after the close
    return ("", None)

def panel_returns(catkey, label, k):
    absolute = catkey in ("rates","funding")
    if st.radio("View",["Standard","Calendar"],horizontal=True,key=k+"_view",
                label_visibility="collapsed")=="Calendar":
        return _panel_returns_calendar(catkey, label, k, absolute)
    cs = st.session_state.get(k+"_cs")
    ce = st.session_state.get(k+"_ce")
    with st.spinner(f"Loading {label}…"):
        data,tmap = md_returns(catkey, custom_start=cs.isoformat() if cs else None,
                               custom_end=ce.isoformat() if ce else None, absolute=absolute)
    if not isinstance(data, dict) or not data:
        st.warning(f"{label} data is temporarily unavailable (the market-data source may be rate-limiting). "
                   "Try again in a moment or reboot the app."); return
    data={n:i for n,i in data.items() if isinstance(i, dict)}   # drop any failed/None entries
    # Fill app-built synthetic instruments (e.g. JAWS Crowded Short Index) that aren't on a vendor.
    _jx=jaws_index_store()
    for _nm,_sym in tmap.items():
        if _sym in _jx and (data.get(_nm) is None or data[_nm].get("price") is None):
            data[_nm]=_synthetic_returns(_jx[_sym]["prices"], absolute=absolute)
    if not data:
        st.warning(f"No {label} rows available right now — data source hiccup. Try again shortly."); return
    fc=f_abs if absolute else f_pct
    # ── Sort controls (any column, asc/desc) ──
    sc1,sc2=st.columns([2,1])
    _opts=["Default (as listed)","Name","Price","1D%","WTD%","MTD%","QTD%","YTD%","1Y%","3Y%","5Y%","10Y%","Custom%"]
    sortcol=sc1.selectbox("Sort by", _opts, key=k+"_sortcol", label_visibility="collapsed")
    desc=sc2.radio("Order",["High→Low","Low→High"],horizontal=True,key=k+"_sortdir",
                   label_visibility="collapsed")=="High→Low"
    _items=(_sorted_return_items(data, sortcol, desc)
            if sortcol in _RET_SORT else list(data.items()))
    h='<div class="tbl-wrap"><table class="jaws"><tr>'+"".join(f"<th>{c}</th>" for c in RET_HDR)+"</tr>"
    _has_pr=False; _fresh_seen=set()
    for name,info in _items:
        r=info.get("returns",{})
        _pr=(info.get("basis")=="PR")
        _has_pr=_has_pr or _pr
        _fl,_fcol=_fresh_badge(tmap.get(name,""))
        if _fl: _fresh_seen.add(_fl)
        _nm=name+(f' <sup style="color:{YELLOW};font-size:9px;">PR</sup>' if _pr else "")
        if _fl: _nm+=f' <sup style="color:{_fcol};font-size:8.5px;">{_fl}</sup>'
        h+=("<tr>"f"<td>{_nm}</td><td style='color:{TEXT3}'>{tmap.get(name,'')}</td>"
            f"<td>{f_price(info.get('price'),name)}</td><td>{fc(info.get('change_1d'))}</td>"
            f"<td>{fc(r.get('WTD'))}</td><td>{fc(r.get('MTD'))}</td><td>{fc(r.get('QTD'))}</td>"
            f"<td>{fc(r.get('YTD'))}</td><td>{fc(r.get('1Y'))}</td>"
            f"<td>{fc(r.get('3Y'))}</td><td>{fc(r.get('5Y'))}</td><td>{fc(r.get('10Y'))}</td>"
            f"<td>{fc(r.get('Custom'))}</td></tr>")
    st.markdown(h+"</table></div>", unsafe_allow_html=True)
    if _has_pr:
        st.caption(f'<span style="color:{YELLOW}">PR</span> = **price return** (excludes dividends — '
                   "no free total-return index on Yahoo). All other rows are **total return** "
                   "(dividends reinvested).", unsafe_allow_html=True)
    elif catkey in ("hedge_funds","risk_premia","aqr"):
        st.caption("All rows are **total return** — dividend/distribution-adjusted (ETF adjusted close or "
                   "mutual-fund NAV) — so ETFs and mutual funds are directly comparable. Newly launched funds "
                   "show blank longer-period columns until they build history.", unsafe_allow_html=True)
    # Refresh-cadence legend (only the non-intraday tags that actually appear in this table).
    if _fresh_seen:
        bits=[]
        if "NAV" in _fresh_seen:
            bits.append(f'<span style="color:{YELLOW}">NAV</span> = **mutual fund**, priced once a day at '
                        "NAV after the close (lags during the session)")
        if "EOD" in _fresh_seen:
            bits.append(f'<span style="color:{BLUE}">EOD</span> = **end-of-day** series (updated once daily '
                        'by the nightly job / FRED)')
        st.caption(" · ".join(bits) + ". All untagged rows are **ETFs / stocks / indices** quoted **intraday** "
                   "(~15-min delayed); FX & crypto update continuously.", unsafe_allow_html=True)
    c1,c2,c3=st.columns([1,1,1])
    c1.date_input("Custom start", value=cs, key=k+"_cs", min_value=date(1900,1,1))
    c2.date_input("Custom end", value=ce, key=k+"_ce", min_value=date(1900,1,1))
    df=pd.DataFrame([{"Name":n,"Ticker":tmap.get(n,""),"Price":i.get("price"),
        **{p:i.get("returns",{}).get(p) for p in ["WTD","MTD","QTD","YTD","1Y","3Y","5Y","10Y","Custom"]}}
        for n,i in data.items()])
    with c3: dl(df, "Export", f"JAWS_{catkey}.xlsx", k+"_dl")
    # Multi-series history explorer for this tab's instruments (price history).
    _names=list(data.keys())
    history_explorer(k+"_hx", lambda lab: md_history(tmap.get(lab, lab)), _names,
                     default_sel=[_names[0]] if _names else [], unit="", title=f"{label} — history",
                     basis="price", range_index=10)   # default view = 5Y within the extended range list

# ── Treasury curve + steepness (FRED constant-maturity yields) ──
_RATE_TENORS=[("3M","DGS3MO"),("6M","DGS6MO"),("1Y","DGS1"),("2Y","DGS2"),("3Y","DGS3"),
              ("5Y","DGS5"),("7Y","DGS7"),("10Y","DGS10"),("20Y","DGS20"),("30Y","DGS30")]
# Curve steepness spreads market practitioners watch: (label, long id, short id)
_RATE_SPREADS=[("2s10s","DGS10","DGS2"),("3m10s","DGS10","DGS3MO"),("2s30s","DGS30","DGS2"),
               ("5s30s","DGS30","DGS5"),("2s5s","DGS5","DGS2"),("3m2y","DGS2","DGS3MO"),
               ("10s30s","DGS30","DGS10")]

def _rate_changes(s):
    """Absolute period changes (in bps) for a yield/spread series, using the same to-date
    anchoring as the return tables. Returns {1D,WTD,MTD,QTD,YTD,1Y,3Y,5Y,10Y}."""
    out={p:None for p in ["1D","WTD","MTD","QTD","YTD","1Y","3Y","5Y","10Y"]}
    s=s.dropna().sort_index()
    if len(s)<1: return out
    cur=float(s.iloc[-1]); d=s.index[-1]
    bps=lambda base: None if base is None else round((cur-base)*100,1)
    if len(s)>1: out["1D"]=bps(float(s.iloc[-2]))
    before=lambda dt:(float(s[s.index<dt].iloc[-1]) if len(s[s.index<dt]) else None)
    onafter=lambda dt:(float(s[s.index>=dt].iloc[0]) if len(s[s.index>=dt]) else None)
    wtd=d-pd.Timedelta(days=int(d.weekday())); mtd=d.replace(day=1)
    qtd=d.replace(month=((d.month-1)//3)*3+1, day=1); ytd=d.replace(month=1,day=1)
    out["WTD"]=bps(before(wtd)); out["MTD"]=bps(before(mtd))
    out["QTD"]=bps(before(qtd)); out["YTD"]=bps(before(ytd))
    for lbl,yy in [("1Y",1),("3Y",3),("5Y",5),("10Y",10)]:
        out[lbl]=bps(onafter(d-pd.DateOffset(years=yy)))
    return out

@st.cache_data(ttl=900, show_spinner=False)
def _rates_curve_data():
    import fi_spreads as fs
    series={}
    for _,sid in _RATE_TENORS:
        try:
            dd,vv=fs._fred_fetch_all(sid)
            if dd: series[sid]=pd.Series(vv,index=pd.to_datetime(dd)).dropna().sort_index()
        except Exception: pass
    trows=[]
    for lbl,sid in _RATE_TENORS:
        s=series.get(sid)
        if s is None or s.empty: continue
        r=_rate_changes(s); r["name"]=lbl; r["level"]=float(s.iloc[-1]); trows.append(r)
    srows=[]
    for lbl,lng,sht in _RATE_SPREADS:
        a=series.get(lng); b=series.get(sht)
        if a is None or b is None: continue
        df=pd.concat({"a":a,"b":b},axis=1).dropna()
        if df.empty: continue
        sp=df["a"]-df["b"]
        r=_rate_changes(sp); r["name"]=lbl; r["level"]=float(sp.iloc[-1]); srows.append(r)
    asof=max([s.index[-1] for s in series.values()]) if series else None
    return trows, srows, (asof.date().isoformat() if asof is not None else "")

@st.cache_data(ttl=900, show_spinner=False)
def _rates_hist_series():
    """{label: yield/spread Series in %} for the history explorer on the Rates tab."""
    import fi_spreads as fs
    raw={}
    for _,sid in _RATE_TENORS:
        try:
            dd,vv=fs._fred_fetch_all(sid)
            if dd: raw[sid]=pd.Series(vv,index=pd.to_datetime(dd)).dropna().sort_index()
        except Exception: pass
    out={}
    for lbl,sid in _RATE_TENORS:
        if raw.get(sid) is not None: out[lbl]=raw[sid]
    for lbl,lng,sht in _RATE_SPREADS:
        a=raw.get(lng); b=raw.get(sht)
        if a is None or b is None: continue
        df=pd.concat({"a":a,"b":b},axis=1).dropna()
        if not df.empty: out[lbl]=(df["a"]-df["b"])
    return out

# Yahoo yield INDICES that quote intraday during US market hours. Only these 4 tenors have a
# free live source; the rest of the curve (2Y/3Y/7Y/20Y, bills) is FRED end-of-day only.
# Note: ^IRX is the 13-week T-bill (a close proxy for the 3M CMT, small basis); ^FVX/^TNX/^TYX
# are the 5/10/30Y CMT yield indices and track DGS5/10/30 tightly.
_LIVE_YIELD={"3M":"^IRX","5Y":"^FVX","10Y":"^TNX","30Y":"^TYX"}

@st.cache_data(ttl=120, show_spinner=False)
def _live_us_yields():
    """{tenor: (last, prior_close, ts_iso)} intraday yields from Yahoo. Short TTL so the panel
    refreshes roughly live. last = freshest 5-min bar; prior_close = previous daily close of the
    same index (so the intraday Δ is basis-free, not a cross-source FRED comparison)."""
    import yfinance as yf
    syms=list(_LIVE_YIELD.values()); out={}
    try:
        intr=yf.download(syms, period="1d", interval="5m", progress=False, threads=False, group_by="ticker")
        daily=yf.download(syms, period="5d", interval="1d", progress=False, threads=False, group_by="ticker")
    except Exception:
        return out
    def _col(df,sym):
        try:
            if isinstance(df.columns, pd.MultiIndex):
                return df[sym]["Close"].dropna()
            return df["Close"].dropna()
        except Exception:
            return None
    for ten,sym in _LIVE_YIELD.items():
        ci=_col(intr,sym); cd=_col(daily,sym)
        if ci is None or ci.empty: continue
        last=float(ci.iloc[-1]); ts=ci.index[-1]
        prior=float(cd.iloc[-2]) if (cd is not None and len(cd)>=2) else None
        out[ten]=(last, prior, ts.isoformat())
    return out

def panel_rates(k):
    with st.spinner("Loading Treasury curve (FRED)…"):
        try: trows,srows,asof=_rates_curve_data()
        except Exception as e:
            st.error(f"Rates load failed: {type(e).__name__}: {e}"); return
    if not trows:
        st.warning("No Treasury yield data returned."); return
    _cols=["1D","WTD","MTD","QTD","YTD","1Y","3Y","5Y","10Y"]
    def _fb(v):                                  # v is in bps; display as percentage points
        if v is None: return f'<span style="color:{TEXT3}">—</span>'
        c=GREEN if v>=0 else RED
        return f'<span style="color:{c}">{v/100:+.2f}%</span>'
    try: live=_live_us_yields()
    except Exception: live={}
    _LIVE_BADGE=(f'<span style="color:{GREEN};font-weight:700;font-size:9px">&#9679;LIVE</span>')
    _EOD_BADGE=(f'<span style="color:{TEXT3};font-weight:700;font-size:9px">EOD</span>')
    hdr=["Tenor","","Live","Δ Live","Yield (EOD)"]+_cols
    h='<div class="tbl-wrap"><table class="jaws"><tr>'+"".join(f"<th>{c}</th>" for c in hdr)+"</tr>"
    for r in trows:
        ten=r['name']; lw=live.get(ten)
        badge=_LIVE_BADGE if lw else _EOD_BADGE
        if lw:
            llast,lprior,_=lw
            live_c=f"<span style='color:{BLUE};font-weight:700'>{llast:.2f}%</span>"
            if lprior is not None:
                dv=(llast-lprior)*100
                dlive_c=f"<span style='color:{GREEN if dv>=0 else RED}'>{dv/100:+.2f}%</span>"
            else:
                dlive_c=f'<span style="color:{TEXT3}">—</span>'
        else:
            live_c=f'<span style="color:{TEXT3}">—</span>'; dlive_c=live_c
        h+=("<tr>"f"<td style='text-align:left'>{ten}</td><td>{badge}</td>"
            f"<td>{live_c}</td><td>{dlive_c}</td><td>{r['level']:.2f}%</td>"
            +"".join(f"<td>{_fb(r.get(p))}</td>" for p in _cols)+"</tr>")
    st.markdown(h+"</table></div>", unsafe_allow_html=True)
    _lts=""
    if live:
        try:
            _lts=max(v[2] for v in live.values()); _lts=pd.Timestamp(_lts).strftime("%Y-%m-%d %H:%M %Z") or _lts
        except Exception: _lts=""
    st.caption(
        f"{_LIVE_BADGE} **Live / Δ Live** — intraday yields from Yahoo for the only 4 tenors with a free live "
        f"feed: **3M** (^IRX 13-wk bill), **5Y** (^FVX), **10Y** (^TNX), **30Y** (^TYX)"
        + (f", last {_lts}" if _lts else "") + ". Δ Live = move vs the index's prior close. "
        f"{_EOD_BADGE} all other tenors are **end-of-day only**.  •  "
        f"**Yield (EOD)** and every period-change column are US Treasury constant-maturity yields "
        f"(**FRED, as of {asof}** — ~1 business-day lag). All in **% (percentage points)**; green = yield rose, red = fell.")
    st.markdown(f'<div style="margin-top:10px;color:{TEXT2};font-family:Consolas;font-size:12px;">'
                'Curve steepness — long yield minus short yield</div>', unsafe_allow_html=True)
    hdr2=["Spread","Level"]+_cols
    h2='<div class="tbl-wrap"><table class="jaws"><tr>'+"".join(f"<th>{c}</th>" for c in hdr2)+"</tr>"
    for r in srows:
        lv=r['level']; lc=GREEN if lv>=0 else RED
        h2+=("<tr>"f"<td style='text-align:left'>{r['name']}</td>"
             f"<td style='color:{lc}'>{lv:+.2f}%</td>"
             +"".join(f"<td>{_fb(r.get(p))}</td>" for p in _cols)+"</tr>")
    st.markdown(h2+"</table></div>", unsafe_allow_html=True)
    st.caption("Steepness = long − short yield. **Positive = steep, negative = inverted.** "
               "**2s10s** and **3m10s** (the Fed's preferred recession gauge) are the headline measures; "
               "**5s30s** / **10s30s** track the long end, **2s5s** / **3m2y** the front end. "
               "Level and changes in **% (percentage points)**.")
    exp=[]
    for r in trows:
        exp.append({"Type":"Yield","Name":r["name"],"Level%":round(r["level"],3),
                    **{p:(None if r.get(p) is None else round(r[p]/100,4)) for p in _cols}})
    for r in srows:
        exp.append({"Type":"Spread","Name":r["name"],"Level%":round(r["level"],4),
                    **{p:(None if r.get(p) is None else round(r[p]/100,4)) for p in _cols}})
    dl(pd.DataFrame(exp),"Export rates & curve","JAWS_rates_curve.xlsx",k+"_dl")
    # History explorer: plot any tenor yields and/or curve spreads together (all in %).
    _rs=_rates_hist_series()
    _rlabels=[lbl for lbl,_ in _RATE_TENORS if lbl in _rs]+[lbl for lbl,_,_ in _RATE_SPREADS if lbl in _rs]
    history_explorer(k+"_hx", lambda lab: _rs.get(lab), _rlabels,
                     default_sel=["10Y","2s10s"] if ("10Y" in _rs and "2s10s" in _rs) else _rlabels[:1],
                     unit="%", title="Treasury yields & curve spreads — history")

ANA_HDR=["Name","Unit","Cur","Δ1M","Δ3M","Δ1Y","Δ3Y","Δ5Y","Δ10Y","Min","Max","Avg","Δ Avg","Z","Since"]
def panel_analytics(loader, label, fname, k):
    with st.spinner("Loading from FRED…"):
        rows=loader()
    h='<div class="tbl-wrap"><table class="jaws"><tr>'+"".join(f"<th>{c}</th>" for c in ANA_HDR)+"</tr>"
    cats={}
    for r in rows: cats.setdefault(r.get("category",""),[]).append(r)
    for cat,crows in cats.items():
        h+=f'<tr><td class="jaws-cat" colspan="{len(ANA_HDR)}">{cat}</td></tr>'
        for r in crows:
            if r.get("error"): continue
            dec=r.get("decimals",0); cur=r.get("current")
            def fn(v): return f'<span style="color:{TEXT3}">—</span>' if v is None else f"{v:.{dec}f}"
            def chg(v):                        # change from that period to now (current − then)
                if v is None or cur is None: return f'<span style="color:{TEXT3}">—</span>'
                d=cur-v; cc=RED if d>0 else (GREEN if d<0 else TEXT2)
                return f'<span style="color:{cc}">{d:+.{dec}f}</span>'
            z=r.get("z_score"); hh=r.get("hist",{}); zc=z_color(z); avg=r.get("avg")
            zt=f'{z:+.2f}σ' if z is not None else "—"
            def davg():                        # current − long-run average
                if avg is None or cur is None: return f'<span style="color:{TEXT3}">—</span>'
                d=cur-avg; cc=RED if d>0 else (GREEN if d<0 else TEXT2)
                return f'<span style="color:{cc}">{d:+.{dec}f}</span>'
            rd=r.get("raw_dates") or []; since=(str(rd[0])[:4] if rd else "—")
            h+=("<tr>"f"<td>{r['name']}</td><td style='color:{TEXT3}'>{r.get('unit','')}</td>"
                f"<td style='color:{zc}'>{fn(cur)}</td><td>{chg(hh.get('1M'))}</td>"
                f"<td>{chg(hh.get('3M'))}</td><td>{chg(hh.get('1Y'))}</td><td>{chg(hh.get('3Y'))}</td>"
                f"<td>{chg(hh.get('5Y'))}</td><td>{chg(hh.get('10Y'))}</td>"
                f"<td style='color:{GREEN}'>{fn(r.get('all_min'))}</td>"
                f"<td style='color:{RED}'>{fn(r.get('all_max'))}</td>"
                f"<td>{fn(avg)}</td><td>{davg()}</td><td style='color:{zc}'>{zt}</td>"
                f"<td style='color:{TEXT3}'>{since}</td></tr>")
    st.markdown(h+"</table></div>", unsafe_allow_html=True)
    st.caption("**Cur** = latest level. **Δ** columns = change from that period ago to now "
               "(current − level then; red = higher now, green = lower). **Avg** = long-run average and "
               "**Δ Avg** = current − long-run average (red = above average, green = below). **Min / Max / "
               "Avg / Z-score** span each series' full history — back to its **Since** year.")
    valid=[r for r in rows if not r.get("error") and r.get("raw_dates")]
    df=pd.DataFrame([{"Name":r["name"],"Category":r.get("category"),"Current":r.get("current"),
        **{p:r.get("hist",{}).get(p) for p in ["1M","3M","1Y","3Y","5Y","10Y"]},
        "Min":r.get("all_min"),"Max":r.get("all_max"),"Avg":r.get("avg"),
        "Delta_vs_Avg":(None if (r.get("avg") is None or r.get("current") is None) else round(r["current"]-r["avg"],4)),
        "Z":r.get("z_score")} for r in valid])
    dl(df, "Export", fname, k+"_dl")
    # Multi-series history explorer for this tab's universe.
    _by={r["name"]: r for r in valid}
    _unit=(valid[0].get("unit","") if valid else "")
    def _prov(lab):
        r=_by.get(lab)
        if not r: return None
        return pd.Series(r["raw_values"], index=pd.to_datetime(pd.Series(r["raw_dates"])))
    history_explorer(k+"_hx", _prov, [r["name"] for r in valid],
                     default_sel=[valid[0]["name"]] if valid else [], unit=_unit, title=f"{label} — history")

def panel_factors(k):
    c1,c2=st.columns(2)
    cstart=c1.date_input("Custom start", value=None, key=k+"_cs", min_value=date(1926,1,1))
    cend=c2.date_input("Custom end", value=None, key=k+"_ce")
    with st.spinner("Downloading factor data…"):
        fdata=factor_data(cstart, cend)
    # No 1D/1W: academic factors (Ken French/AQR) publish on a ~1-month lag, so a
    # "1-day" move here is the last available factor day, NOT yesterday — misleading
    # as a live snapshot. Shortest meaningful window starts at MTD.
    keys=["MTD","1M","QTD","3M","YTD","1Y","3Y","5Y","7Y","10Y","Custom"]
    FCOLS=["Factor"]+keys
    # As-of date per section (latest underlying observation)
    asof={}
    for sect in ("daily","monthly"):
        ds=[r["raw_dates"][-1] for r in fdata.get(sect,[]) if r.get("raw_dates")]
        if ds: asof[sect]=max(ds)
    h='<div class="tbl-wrap"><table class="jaws"><tr>'+"".join(f"<th>{c}</th>" for c in FCOLS)+"</tr>"
    for sect,lbl in [("daily","DAILY (Ken French US)"),("monthly","MONTHLY (US/Dev/EM + AQR)")]:
        tag=f"  ·  as of {asof[sect]}" if asof.get(sect) else ""
        h+=f'<tr><td class="jaws-cat" colspan="{len(FCOLS)}">{lbl}{tag}</td></tr>'
        for r in fdata.get(sect,[]):
            if r.get("error"): continue
            w=r["windows"]
            h+="<tr><td>"+r["name"]+"</td>"+"".join(f"<td>{f_pct(w.get(x))}</td>" for x in keys)+"</tr>"
    st.markdown(h+"</table></div>", unsafe_allow_html=True)
    st.caption("Academic factors update on a lag (Ken French ~monthly); 1-day/1-week columns are "
               "omitted because they would not reflect yesterday's market. See the 'as of' dates above.")
    import factors_data as fd
    allf=[r for s in ("daily","monthly") for r in fdata.get(s,[]) if not r.get("error")]
    names=[r["name"]+(" (D)" if r["is_daily"] else " (M)") for r in allf]
    erows=[]
    for s in ("daily","monthly"):
        for r in fdata.get(s,[]):
            if r.get("error"): continue
            erows.append({"Factor":r["name"],"Section":s,**{x:r["windows"].get(x) for x in keys}})
    dl(pd.DataFrame(erows), "Export", "JAWS_LS_Factors.xlsx", k+"_dl")
    # Multi-factor cumulative history explorer.
    _n2r={names[i2]: rr for i2,rr in enumerate(allf)}
    def _prov(lab):
        rr=_n2r.get(lab)
        if not rr: return None
        ds2,vs2=fd.cumulative_series(rr["raw_dates"], rr["raw_rets"], None)
        idx=[100.0*(1.0+v/100.0) for v in vs2]        # growth-of-100 index (compounded)
        return pd.Series(idx, index=pd.to_datetime(pd.Series(ds2)))
    history_explorer(k+"_hx", _prov, names, default_sel=[names[0]] if names else [],
                     unit="index", title="L/S factors", basis="price", rebase_default=True)

def ticker_picker(k, default_labels):
    """Searchable multi-ticker picker. Returns {label: symbol} for the chosen set.
    Lets the user add ANY ticker (typed) or company name (resolved via Yahoo search)."""
    tmap={**all_tickers(), **factor_labels(), **macro_labels(), **custom_labels()}
    ek=k+"_extra"
    if ek not in st.session_state: st.session_state[ek]={}
    if _HAS_SEARCHBOX:
        sel=st_searchbox(search_instruments, placeholder="Type to search & add any ticker…",
                         key=k+"_sb")
        if sel: st.session_state[ek][sel]=sel
    else:
        sc1,sc2=st.columns([3,1])
        q=sc1.text_input("Search/add", key=k+"_q", label_visibility="collapsed",
                         placeholder="Search any ticker or name, then Add →")
        if sc2.button("Add", key=k+"_add") and q.strip():
            raw=q.strip()
            if len(raw)<=6 and raw.replace("^","").replace("=","").replace(".","").isalnum():
                st.session_state[ek][raw.upper()]=raw.upper()
            else:
                res=yf_search(raw)
                if res: sym,nm=res[0]; st.session_state[ek][f"{nm[:22]} ({sym})"]=sym
    opts=list(tmap.keys())+list(st.session_state[ek].keys())
    full={**tmap, **st.session_state[ek]}
    defs=[d for d in default_labels if d in opts] or opts[:1]
    picks=st.multiselect("Instruments (add multiple to overlay)", opts, default=defs, key=k+"_ms")
    return {p:full.get(p,p) for p in picks}

def panel_chart(k):
    chosen=ticker_picker(k, ["S&P 500"])
    picks=list(chosen.keys()); full=chosen
    c1,c2,c3=st.columns([2,1,1])
    per=c1.select_slider("Period",["MTD","3M","6M","YTD","1Y","3Y","5Y","10Y","20Y","Max","Custom"],
                         value="1Y",key=k+"_per")
    if per=="Custom":
        d1,d2=st.columns(2)
        cstart=d1.date_input("Start", value=date.today()-relativedelta(years=1),
                             min_value=date(1960,1,1), key=k+"_cstart")
        cend=d2.date_input("End", value=date.today(), key=k+"_cend")
    else:
        cstart={"MTD":date.today().replace(day=1),"3M":date.today()-relativedelta(months=3),
                "6M":date.today()-relativedelta(months=6),"YTD":date.today().replace(month=1,day=1),
                "1Y":date.today()-relativedelta(years=1),"3Y":date.today()-relativedelta(years=3),
                "5Y":date.today()-relativedelta(years=5),"10Y":date.today()-relativedelta(years=10),
                "20Y":date.today()-relativedelta(years=20),"Max":date(1900,1,1)}[per]
        cend=date.today()
    single = len(picks)==1
    mode=c2.radio("Type",["Bar","Line"],horizontal=True,key=k+"_mode",disabled=not single)
    dt=c3.radio("Data",["Returns","Price"],horizontal=True,key=k+"_dt",disabled=not single)
    b1,b2=st.columns(2)
    avg_for=b1.multiselect("Show average for", picks, default=[], key=k+"_avg",
                           help="Pick which series get a mean line.")
    sd_for=b2.multiselect("Show ±2σ bands for", picks, default=[], key=k+"_sd",
                          help="Pick which series get ±2σ bands.")
    fig=go.Figure(); exp={}; ends={}
    for i,nm in enumerate(picks):
        sym=full.get(nm,nm)
        c=md_history(sym, start=cstart.strftime("%Y-%m-%d"))
        if c.empty: continue
        c=c[c.index<=pd.Timestamp(cend)]
        if c.empty: continue
        ends[nm]=c.index[-1].date()
        col=PALETTE[i%len(PALETTE)]
        if single and mode=="Bar":
            m=c.resample("ME").last().pct_change().dropna()*100
            fig.add_trace(go.Bar(x=m.index,y=m.values,name=f"{nm} monthly %",
                marker_color=[GREEN if v>=0 else RED for v in m.values],
                text=[f"{v:+.1f}" for v in m.values], textposition="outside",
                textfont=dict(size=9,color=TEXT1), cliponaxis=False))
            exp[nm+" m%"]=m
            add_stat_bands(fig, m.values, ACCENT, nm, nm in avg_for, nm in sd_for)
        elif single and dt=="Price":
            fig.add_trace(go.Scatter(x=c.index,y=c.values,mode="lines",
                line=dict(color=ACCENT,width=2))); exp[nm]=c
            add_stat_bands(fig, c.values, ACCENT, nm, nm in avg_for, nm in sd_for); add_today_marker(fig, c, ACCENT)
        else:
            base=float(c.iloc[0]); r=(c-base)/base*100
            fig.add_trace(go.Scatter(x=c.index,y=r.values,mode="lines",name=f"{nm} ({r.iloc[-1]:+.1f}%)",
                line=dict(color=col,width=1.8))); exp[nm+" %"]=r
            add_stat_bands(fig, r.values, col, nm, nm in avg_for, nm in sd_for); add_today_marker(fig, r, col)
    suffix="%" if not (single and dt=="Price") else ""
    ttl="Comparison · normalized %" if len(picks)>1 else (picks[0] if picks else "Chart")
    yr=yaxis_range_controls(k)
    fig=base_layout(fig,f"{ttl} · {per}",suffix,h=440); apply_yrange(fig,yr)
    st.plotly_chart(fig,use_container_width=True,key=k+"_chart")
    # Flag series whose data ends materially earlier than the most-recent one
    # (e.g. Ken French daily factors publish on a ~monthly lag).
    if len(ends)>1:
        newest=max(ends.values())
        lagging=[f"{nm} (through {d:%b %d})" for nm,d in ends.items() if (newest-d).days>5]
        if lagging:
            st.caption("⏳ Some series update on a lag, so their lines stop earlier: "
                       + "; ".join(lagging) + ". Academic factors (Ken French) refresh ~monthly.")
    if exp:
        df=pd.DataFrame(exp); df.insert(0,"Date",df.index)
        dl(df, "Export chart data", "JAWS_chart.xlsx", k+"_dl")

# Muni bucket → comparable Treasury maturity for the Muni/UST ratio
_MUNI_UST_MAP=[("0-2 Yr","2 Yr"),("2-5 Yr","5 Yr"),("5-10 Yr","10 Yr"),
               ("15-20 Yr","20 Yr"),("20+ Yr","30 Yr")]

@st.cache_data(ttl=1800, show_spinner=False)
def _ust_curve(days=0):
    import yield_curve as yc
    return yc.fetch_curve_for_date(datetime.today()-relativedelta(days=days))
@st.cache_data(ttl=1800, show_spinner=False)
def _muni_curve():
    import yield_curve as yc
    return yc.fetch_muni_curve(datetime.today())

def panel_yield(k):
    import yield_curve as yc
    mc1,mc2=st.columns([2,1])
    mode=mc1.radio("Curve",["Treasury","Municipal","Muni/UST Ratio"],horizontal=True,key=k+"_mode")
    ytick=mc2.select_slider("Y-axis grid (%)",[0.10,0.25,0.50],value=0.25,key=k+"_ytick",
                            format_func=lambda v:f"{v:.2f}%",
                            help="Spacing between horizontal gridlines/ticks on the yield axis "
                                 "(applies to the Treasury & Municipal yield charts).")
    fig=go.Figure()
    if mode=="Treasury":
        opts={"Today":0,"-1M":30,"-3M":91,"-6M":182,"-1Y":365,"-2Y":730,"-3Y":1095}
        picks=st.multiselect("Curves", list(opts.keys()), default=["Today","-1Y"], key=k+"_ms")
        tips=st.checkbox("TIPS real", key=k+"_tips")
        rowsout={}
        for i,p in enumerate(picks):
            try:
                row=_ust_curve(opts[p])
                if not row: continue
                xs=[m for m in yc.MATURITIES if row["yields"].get(m) is not None]
                ys=[row["yields"][m] for m in xs]
                fig.add_trace(go.Scatter(x=xs,y=ys,mode="lines+markers",name=p,
                    line=dict(color=PALETTE[i%len(PALETTE)],width=2)))
                rowsout[p]=dict(zip(xs,ys))
            except Exception: pass
        if tips:
            try:
                t=yc.fetch_tips_curve_for_date(datetime.today())
                if t:
                    xs=[m for m in yc.TIPS_MATURITIES if t["yields"].get(m) is not None]
                    fig.add_trace(go.Scatter(x=xs,y=[t["yields"][m] for m in xs],
                        mode="lines+markers",name="TIPS",line=dict(color=GREEN,dash="dash")))
            except Exception: pass
        base_layout(fig,"US Treasury Yield Curve","%",h=320); fig.update_yaxes(tickmode="linear", tick0=0, dtick=ytick)
        st.plotly_chart(fig,use_container_width=True,key=k+"_chart")
        if rowsout: dl(pd.DataFrame(rowsout),"Export","JAWS_yieldcurve.xlsx",k+"_dl")
    elif mode=="Municipal":
        m=_muni_curve()
        if m and any(v is not None for v in m["yields"].values()):
            xs=[b for b in yc.MUNI_MATURITIES if m["yields"].get(b) is not None]
            ys=[m["yields"][b] for b in xs]
            fig.add_trace(go.Scatter(x=xs,y=ys,mode="lines+markers",name="Muni",
                line=dict(color=PURPLE,width=2),marker=dict(size=8)))
            base_layout(fig,"Municipal Yield Curve (ETF proxy)","%",h=320); fig.update_yaxes(tickmode="linear", tick0=0, dtick=ytick)
            st.plotly_chart(fig,use_container_width=True,key=k+"_chart")
            dl(pd.DataFrame({"Bucket":xs,"Yield%":ys}),"Export","JAWS_muni.xlsx",k+"_dl")
        else:
            st.info("Muni data unavailable right now (ETF yields).")
    else:  # Muni/UST Ratio
        m=_muni_curve(); ust=_ust_curve(0)
        if m and ust:
            labels,ratios,mu,tr=[],[],[],[]
            for bucket,mat in _MUNI_UST_MAP:
                mv=m["yields"].get(bucket); tv=ust["yields"].get(mat)
                if mv and tv:
                    labels.append(f"{bucket}→{mat}"); ratios.append(round(mv/tv*100,1))
                    mu.append(mv); tr.append(tv)
            if labels:
                cols=[GREEN if r<85 else (RED if r>100 else YELLOW) for r in ratios]
                fig.add_trace(go.Bar(x=labels,y=ratios,marker_color=cols,cliponaxis=False,
                    text=[f"{r:.0f}%" for r in ratios],textposition="outside"))
                fig.add_hline(y=100,line=dict(color=TEXT3,dash="dash"),annotation_text="100% (parity)")
                st.plotly_chart(base_layout(fig,"Muni / Treasury Yield Ratio  (low = munis rich/expensive)","%",h=320),
                                use_container_width=True,key=k+"_chart")
                st.caption("Ratio = tax-exempt muni yield ÷ Treasury yield. Lower = munis richer "
                           "(expensive); higher (→100%+) = munis cheaper vs Treasuries.")
                dl(pd.DataFrame({"Tenor":labels,"Muni%":mu,"UST%":tr,"Ratio%":ratios}),
                   "Export","JAWS_muni_ust_ratio.xlsx",k+"_dl")
            else:
                st.info("Could not align muni/UST tenors right now.")
        else:
            st.info("Muni or Treasury data unavailable right now.")

# Maturity → numeric x (years) for overlaying curves on one axis.
# Short-end points (<1y) thinned to 3M/6M only to reduce bunching/noise near 0.
_MATX={"3 Mo":0.25,"6 Mo":0.5,"1 Yr":1,"2 Yr":2,"3 Yr":3,"5 Yr":5,"7 Yr":7,
       "10 Yr":10,"20 Yr":20,"30 Yr":30}
_MUNI_X={"0-2 Yr":1,"2-5 Yr":3.5,"5-10 Yr":7.5,"10-15 Yr":12.5,"15-20 Yr":17.5,"20+ Yr":25}

def panel_curves(k):
    import yield_curve as yc
    opts=st.multiselect("Curves to show",
        ["Treasury (nominal)","TIPS (real)","Municipal (proxy)","Credit by rating"],
        default=["Treasury (nominal)"], key=k+"_sel")
    hist=st.multiselect("Treasury history overlays", ["-1M","-3M","-6M","-1Y","-2Y","-3Y"],
                        default=["-1M","-3M","-6M","-1Y"], key=k+"_hist")
    ytick=st.select_slider("Y-axis grid (%)",[0.10,0.25,0.50],value=0.25,key=k+"_ytick",
                           format_func=lambda v:f"{v:.2f}%",
                           help="Spacing between horizontal gridlines/ticks on the yield axis.")
    fig=go.Figure(); exp={}
    if "Treasury (nominal)" in opts:
        row=_ust_curve(0)
        if row:
            mats=[m for m in yc.MATURITIES if m in _MATX and row["yields"].get(m) is not None]
            xs=[_MATX[m] for m in mats]; ys=[row["yields"][m] for m in mats]
            fig.add_trace(go.Scatter(x=xs,y=ys,mode="lines+markers",name="Today",
                line=dict(color=ACCENT,width=2.6))); exp["Today"]=dict(zip(mats,ys))
        dmap={"-1M":30,"-3M":91,"-6M":182,"-1Y":365,"-2Y":730,"-3Y":1095}
        hcols=[BLUE,GREEN,YELLOW,PURPLE,CYAN,"#ff6b6b"]
        for hi,hlbl in enumerate(hist):
            rh=_ust_curve(dmap[hlbl])
            if rh:
                mats=[m for m in yc.MATURITIES if m in _MATX and rh["yields"].get(m) is not None]
                fig.add_trace(go.Scatter(x=[_MATX[m] for m in mats],
                    y=[rh["yields"][m] for m in mats],mode="lines",name=hlbl,
                    line=dict(color=hcols[hi%len(hcols)],width=1.4,dash="dot")))
    if "TIPS (real)" in opts:
        try:
            t=yc.fetch_tips_curve_for_date(datetime.today())
            if t:
                mats=[m for m in yc.TIPS_MATURITIES if m in _MATX and t["yields"].get(m) is not None]
                xs=[_MATX[m] for m in mats]; ys=[t["yields"][m] for m in mats]
                fig.add_trace(go.Scatter(x=xs,y=ys,mode="lines+markers",name="TIPS (real)",
                    line=dict(color=GREEN,width=2,dash="dash"))); exp["TIPS"]=dict(zip(mats,ys))
        except Exception: pass
    if "Municipal (proxy)" in opts:
        m=_muni_curve()
        if m:
            bks=[b for b in yc.MUNI_MATURITIES if m["yields"].get(b) is not None]
            xs=[_MUNI_X[b] for b in bks]; ys=[m["yields"][b] for b in bks]
            fig.add_trace(go.Scatter(x=xs,y=ys,mode="lines+markers",name="Municipal",
                line=dict(color=PURPLE,width=2))); exp["Muni"]=dict(zip(bks,ys))
    fig.update_xaxes(title="Maturity (yrs)")
    base_layout(fig,"Yield Curves (nominal · real · muni)","%",h=380)
    fig.update_yaxes(tickmode="linear", tick0=0, dtick=ytick)
    st.plotly_chart(fig, use_container_width=True, key=k+"_curve")
    if "Credit by rating" in opts:
        cc=credit_curve()
        if cc:
            labels,ys=zip(*cc)
            cf=go.Figure(go.Scatter(x=list(labels),y=list(ys),mode="lines+markers",
                line=dict(color=BLUE,width=2),marker=dict(size=8)))
            st.plotly_chart(base_layout(cf,"Corporate Yield by Rating (ICE BofA)","%",h=240),
                            use_container_width=True, key=k+"_credit")
            exp["Credit (by rating)"]=dict(zip(labels,ys))
        else:
            st.caption("Credit-by-rating needs the FRED key.")
    if exp:
        rows=[]
        for cname,d in exp.items():
            for mat,v in d.items(): rows.append({"Curve":cname,"Point":mat,"Yield%":v})
        dl(pd.DataFrame(rows), "Export curves", "JAWS_curves.xlsx", k+"_dl")
    st.caption("Foreign sovereign full curves aren't freely available; Treasury/TIPS = US Treasury, "
               "Muni = ETF-proxy, Credit = ICE BofA effective yields.")

# Muni/Treasury ratio: muni ETF (trailing yield) vs Treasury (FRED) by tenor
_MUNI_RATIO={"Short (SHM ~2-3y)":("SHM","DGS2"),
             "Core (MUB ~7y)":("MUB","DGS10"),
             "Long (TFI ~8y)":("TFI","DGS20")}
@st.cache_data(ttl=1800, show_spinner=False)
def muni_ust_ratio_series(muni_etf, tsy_fred):
    import yfinance as yf, fi_spreads as fs
    try:
        tk=yf.Ticker(muni_etf)
        h=tk.history(period="10y", auto_adjust=False)
        if h.empty: return None
        if h.index.tz is not None: h.index=h.index.tz_localize(None)
        px=h["Close"]
        dd=h["Dividends"] if "Dividends" in h.columns else pd.Series(0.0,index=px.index)
        muni=(dd.rolling(252,min_periods=60).sum()/px)*100          # trailing-12m yield %
        d,v=fs._fred_fetch_all(tsy_fred)
        if not d: return None
        tsy=pd.Series(v,index=pd.to_datetime(d)).reindex(px.index, method="ffill")
        return (muni/tsy*100).dropna()
    except Exception:
        return None

def panel_muni_ratio(k):
    tenors=st.multiselect("Tenor (muni ETF ÷ Treasury)", list(_MUNI_RATIO.keys()),
                          default=["Core (MUB ~7y)"], key=k+"_t")
    yrs=st.select_slider("Lookback (years)",[3,5,10,15,20,25],value=5,key=k+"_yr",
                         help="Defaults to 5y (post-COVID). Widen for the 2020 spike and longer history.")
    b1,b2=st.columns(2)
    avg_for=b1.multiselect("Show average for", tenors, default=tenors, key=k+"_avg")
    sd_for=b2.multiselect("Show ±2σ bands for", tenors, default=tenors, key=k+"_sd")
    cutoff=pd.Timestamp(datetime.today()-relativedelta(years=yrs)); lo,hi=date_window(k,cutoff); fig=go.Figure(); exp={}
    for i,t in enumerate(tenors):
        etf,fred=_MUNI_RATIO[t]
        r=muni_ust_ratio_series(etf,fred)
        if r is None or r.empty: continue
        r=r[(r.index>=lo)&(r.index<=hi)]
        if r.empty: continue
        col=PALETTE[i%len(PALETTE)]
        fig.add_trace(go.Scatter(x=r.index,y=r.values,mode="lines",name=t,
            line=dict(color=col,width=1.6))); exp[t]=r
        add_stat_bands(fig, r.values, col, t, t in avg_for, t in sd_for,
                       up_tag="+2σ (cheap)", dn_tag="-2σ (rich)"); add_today_marker(fig, r, col)
    yr=yaxis_range_controls(k); fig=base_layout(fig,"Muni / Treasury yield ratio (%) — ETF proxy","%",h=440); apply_yrange(fig,yr)
    st.plotly_chart(fig, use_container_width=True, key=k+"_chart")
    st.caption("Muni yield = ETF trailing-12m distribution ÷ price; ratio = muni ÷ Treasury yield. "
               "LOW ratio = munis rich/expensive; HIGH (→100%+) = munis cheap vs Treasuries.")
    if exp:
        df=pd.DataFrame(exp); df.insert(0,"Date",df.index)
        dl(df,"Export","JAWS_muni_ust_ratio.xlsx",k+"_dl")

def _is_monthly(s):
    """True if a price series is (at most) ~monthly frequency."""
    if s is None or len(s)<3: return False
    try:
        gap=s.index.to_series().diff().dt.days.median()
    except Exception:
        return False
    return gap is not None and gap>=20

def _resolve_freq(fmode, series_list):
    """Decide whether to compute on a monthly grid. Returns (use_monthly, note)."""
    any_m=any(_is_monthly(s) for s in series_list)
    if fmode=="Monthly":
        return True, ""
    if fmode=="Daily":
        return False, ("⚠ A selected series is monthly-only — daily view will look sparse. "
                       "Switch to Monthly/Auto for an apples-to-apples comparison." if any_m else "")
    if any_m:   # Auto
        return True, "Auto → Monthly: a selected series is monthly-only, so all series are resampled to month-end."
    return False, ""

def panel_rvol(k):
    chosen=ticker_picker(k, ["S&P 500"])
    series={lbl:md_history(sym) for lbl,sym in chosen.items()}
    series={lbl:s for lbl,s in series.items() if s is not None and not s.empty}
    c1,c2,c3=st.columns([1.2,1,1])
    fmode=c1.radio("Frequency",["Auto","Daily","Monthly"],horizontal=True,key=k+"_fm",
                   help="Monthly resamples every series to month-end so daily and "
                        "monthly-only series (e.g. factors) line up apples-to-apples.")
    use_monthly,note=_resolve_freq(fmode, list(series.values()))
    if use_monthly:
        win=int(c2.number_input("Window (months)", min_value=2, max_value=60, value=6, step=1, key=k+"_wm"))
        ann=12**0.5; unit="month"
    else:
        win=int(c2.number_input("Window (days)", min_value=10, max_value=756, value=63, step=1, key=k+"_wd"))
        ann=252**0.5; unit="day"
    yrs=c3.select_slider("Lookback (years)",[1,2,3,5,10,15,20,25],value=5,key=k+"_yr")
    labels=list(series.keys())
    b1,b2=st.columns(2)
    avg_for=b1.multiselect("Show average for", labels, default=labels, key=k+"_avg")
    sd_for=b2.multiselect("Show ±2σ bands for", labels, default=labels, key=k+"_sd")
    cutoff=pd.Timestamp(datetime.today()-relativedelta(years=yrs)); lo,hi=date_window(k,cutoff); fig=go.Figure(); exp={}
    for i,(label,c) in enumerate(series.items()):
        if use_monthly: c=c.resample("ME").last().dropna()
        rv=(c.pct_change().dropna().rolling(win).std()*ann*100).dropna()
        rv=rv[(rv.index>=lo)&(rv.index<=hi)]
        if rv.empty: continue
        col=PALETTE[i%len(PALETTE)]
        fig.add_trace(go.Scatter(x=rv.index,y=rv.values,mode="lines",name=label,
            line=dict(color=col,width=1.6))); exp[label]=rv
        add_stat_bands(fig, rv.values, col, label, label in avg_for, label in sd_for); add_today_marker(fig, rv, col)
    yr=yaxis_range_controls(k); fig=base_layout(fig,f"Realized Volatility (annualized) · {win}-{unit} rolling","%",h=440); apply_yrange(fig,yr)
    st.plotly_chart(fig, use_container_width=True, key=k+"_chart")
    if note: st.caption(note)
    if exp:
        df=pd.DataFrame(exp); df.insert(0,"Date",df.index)
        dl(df,"Export","JAWS_realizedvol.xlsx",k+"_dl")

_ZPER={"1D":1,"1W":5,"1M":21,"3M":63,"6M":126,"1Y":252}

def _scan_winlabel(S, E):
    """Friendly label for a calendar window — single day, full week/month/quarter/year, else range."""
    S=pd.Timestamp(S); E=pd.Timestamp(E)
    if S.normalize()==E.normalize():
        return S.strftime("%b %d, %Y")                                   # single day
    if S.month==1 and S.day==1 and E.month==12 and E.day==31 and S.year==E.year:
        return S.strftime("%Y")                                          # full calendar year
    mo_end=S.replace(day=1)+relativedelta(months=1)-relativedelta(days=1)
    if S.day==1 and E.normalize()==mo_end.normalize():
        return S.strftime("%b %Y")                                       # full month
    if S.day==1 and S.month in (1,4,7,10):                               # full quarter
        q_end=S+relativedelta(months=3)-relativedelta(days=1)
        if E.normalize()==q_end.normalize():
            return f"Q{(S.month-1)//3+1} {S.year}"
    return f"{S:%b %d, %Y}–{E:%b %d, %Y}"

def _scan_one(c, lb, mode, w, wstart, wend, asof_date):
    """Return (measured_change%, mean%, std, z, asof_label, horizon_days) for one price series.

    `lb` is a relativedelta look-back (years or months). mode 'Calendar window': realized change
      over [wstart→wend] (close before the window to the last close in it), z-scored against the
      distribution of SAME-LENGTH rolling changes over the prior `lb`. mode 'As of a date'/'Latest':
      the w-day change ending at the as-of date (or the last observation), z-scored against its
      `lb` history up to that point."""
    try: c=c.dropna().sort_index()
    except Exception: return None
    if len(c)<10: return None
    if mode=="Calendar window":
        S=pd.Timestamp(wstart); E=pd.Timestamp(wend)
        end_pos=int(c.index.searchsorted(E, side="right"))-1          # last close on/before window end
        base_pos=int(c.index.searchsorted(S, side="left"))-1          # last close strictly before window start
        if base_pos<0 or end_pos<=base_pos: return None
        w_win=end_pos-base_pos
        cur=(float(c.iloc[end_pos])/float(c.iloc[base_pos])-1)*100
        cutoff=E-lb
        hist=c.iloc[:end_pos+1]; hist=hist[hist.index>=cutoff]
        r=(hist.pct_change(w_win).dropna())*100
        if len(r)<5: return None
        mu=float(r.mean()); sd=float(r.std(ddof=1)); z=(cur-mu)/sd if sd>1e-9 else None
        return cur,mu,sd,z,str(c.index[end_pos].date()),w_win
    # Latest / As-of-date: w-period change ending at the chosen point.
    E=pd.Timestamp(asof_date) if asof_date is not None else c.index[-1]
    end_pos=int(c.index.searchsorted(E, side="right"))-1
    if end_pos<w+5: return None
    cutoff=pd.Timestamp(c.index[end_pos])-lb
    hist=c.iloc[:end_pos+1]; hist=hist[hist.index>=cutoff]
    r=(hist.pct_change(w).dropna())*100
    if len(r)<5: return None
    cur=float(r.iloc[-1]); mu=float(r.mean()); sd=float(r.std(ddof=1))
    z=(cur-mu)/sd if sd>1e-9 else None
    return cur,mu,sd,z,str(c.index[end_pos].date()),w

def panel_scanner(k):
    # ── Universe: flip segments + search/add individual instruments ──
    segs=seg_catalog()
    _allsegs=list(segs.keys())
    seg_pick=st.multiselect("Add segments", _allsegs, default=_allsegs, key=k+"_segs",
                            help="Defaults to every data category for a broad, robust scan. "
                                 "Deselect segments to narrow it (and speed it up).")
    if k+"_syms" not in st.session_state: st.session_state[k+"_syms"]=[]
    if _HAS_SEARCHBOX:
        sel=st_searchbox(search_instruments, placeholder="Search & add an instrument…", key=k+"_sb")
        if sel and sel not in st.session_state[k+"_syms"]:
            st.session_state[k+"_syms"].append(sel)
    import re as _re
    paste=st.text_input("…or paste tickers (comma separated)", "", key=k+"_paste")
    pasted=[t.strip() for t in _re.split(r"[,\s]+", paste) if t.strip()]
    if st.button("Clear added", key=k+"_clear"):
        st.session_state[k+"_syms"]=[]; st.rerun()
    items={}
    for sg in seg_pick: items.update(segs[sg])
    for sym in list(dict.fromkeys(st.session_state[k+"_syms"]+pasted)): items[sym]=sym

    r1=st.columns([0.9,1,1.5])
    lb_n=int(r1[0].number_input("Look-back", min_value=1, max_value=600, value=10, step=1, key=k+"_yr",
                                help="How much history the z-score distribution spans (paired with the unit)."))
    lb_unit=r1[1].selectbox("Look-back unit", ["Years","Months"], index=0, key=k+"_lbu")
    lb=relativedelta(years=lb_n) if lb_unit=="Years" else relativedelta(months=lb_n)
    lblab=f"{lb_n}y" if lb_unit=="Years" else f"{lb_n}mo"
    mode=r1[2].selectbox("Assess", ["Latest value","As of a date","Calendar window"], index=0, key=k+"_mode",
                         help="Latest = the most recent change. As-of = the change ending on a chosen date "
                              "(point-in-time). Calendar window = the realized change over a specific month "
                              "or date range, scored vs same-length moves over the look-back.")
    _UMD={"Days":1,"Weeks":5,"Months":21}; _UAB={"Days":"D","Weeks":"W","Months":"M"}
    _MONTHS=["Jan","Feb","Mar","Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec"]
    w=None; hlabel=None; asof_date=None; wstart=wend=None; wlabel=None
    if mode=="Calendar window":
        wmode=st.radio("Window", ["Specific period","Custom date range"], horizontal=True, key=k+"_wmode")
        _end0=date.today().replace(day=1)-relativedelta(days=1)          # last day of the prior full month
        if wmode=="Specific period":
            ptype=st.selectbox("Period type", ["Day","Week","Month","Quarter","Year"], index=2, key=k+"_ptype")
            if ptype=="Day":
                _d=st.date_input("Day", value=date.today()-relativedelta(days=1), key=k+"_pday", min_value=date(1950,1,1))
                wstart=wend=_d
            elif ptype=="Week":
                _wk=st.date_input("Week containing", value=date.today()-relativedelta(days=7), key=k+"_pwk", min_value=date(1950,1,1))
                wstart=_wk-relativedelta(days=_wk.weekday())             # Monday of that week
                wend=wstart+relativedelta(days=6)                        # Sunday
            elif ptype=="Month":
                mc=st.columns(2)
                yr_pick=int(mc[0].number_input("Year", min_value=1950, max_value=date.today().year,
                                               value=_end0.year, step=1, key=k+"_wy"))
                mo_pick=mc[1].selectbox("Month", _MONTHS, index=_end0.month-1, key=k+"_wmo")
                wstart=date(yr_pick, _MONTHS.index(mo_pick)+1, 1)
                wend=wstart+relativedelta(months=1)-relativedelta(days=1)
            elif ptype=="Quarter":
                qc=st.columns(2)
                yr_pick=int(qc[0].number_input("Year", min_value=1950, max_value=date.today().year,
                                               value=_end0.year, step=1, key=k+"_wqy"))
                q_pick=qc[1].selectbox("Quarter", ["Q1","Q2","Q3","Q4"], index=(_end0.month-1)//3, key=k+"_wq")
                _qm=(int(q_pick[1])-1)*3+1
                wstart=date(yr_pick, _qm, 1)
                wend=wstart+relativedelta(months=3)-relativedelta(days=1)
            else:  # Year
                yr_pick=int(st.number_input("Year", min_value=1950, max_value=date.today().year,
                                            value=_end0.year, step=1, key=k+"_wyr"))
                wstart=date(yr_pick,1,1); wend=date(yr_pick,12,31)
            if pd.Timestamp(wstart)>pd.Timestamp(date.today()):
                st.warning("That period is in the future."); return
        else:
            r2=st.columns(2)
            wstart=r2[0].date_input("Window start", value=_end0.replace(day=1), key=k+"_ws", min_value=date(1950,1,1))
            wend=r2[1].date_input("Window end", value=_end0, key=k+"_we", min_value=date(1950,1,1))
            if pd.Timestamp(wend)<pd.Timestamp(wstart):
                st.warning("Window end is before window start."); return
        asof_date=pd.Timestamp(wend); wlabel=_scan_winlabel(wstart,wend)
    else:
        r2=st.columns(3 if mode=="As of a date" else 2)
        znum=int(r2[0].number_input("Z-score period", min_value=1, max_value=520, value=21, step=1, key=k+"_zn",
                                    help="Return horizon: e.g. 21 Days ≈ 1 month, 12 Months ≈ 1 year."))
        zunit=r2[1].selectbox("Unit", list(_UMD), index=0, key=k+"_zu")
        w=znum*_UMD[zunit]; hlabel=f"{znum}{_UAB[zunit]}"
        if mode=="As of a date":
            asof_date=pd.Timestamp(r2[2].date_input("As-of date", value=date.today(), key=k+"_asof",
                                                    min_value=date(1950,1,1)))
    if not items:
        st.info("Add segments or instruments above to scan."); return
    # The scan can fetch several hundred instruments, so it runs ONLY on demand (not on page
    # load) — otherwise an all-category default would block the whole app from rendering.
    rc=st.columns([1,3])
    go=rc[0].button(f"▶ Run scan  ({len(items)})", key=k+"_run", type="primary")
    rc[1].caption("Scans the selected universe for dislocations. A full all-category run pulls several "
                  "hundred instruments (~30–60s the first time); results stay until you re-run.")
    if go:
        _rows=[]
        with st.spinner(f"Scanning {len(items)} instruments…"):
            for name,sym in items.items():
                c=md_history(sym)
                if c is None or c.empty: continue
                disp=float(c.dropna().iloc[-1])          # familiar price-index level for display
                cr=md_return_history(sym)                 # total-return basis for the return math
                res=_scan_one(cr, lb, mode, w, wstart, wend, asof_date)
                if res is None: continue
                cur,mu,sd,z,asof_lbl,wd=res
                _rows.append({"Instrument":name,"Ticker":sym,"Last":disp,
                              "Ret%":cur,"Avg%":mu,"Z":z,"As of":asof_lbl,"Horizon_days":int(wd)})
        st.session_state[k+"_rows"]=_rows
        st.session_state[k+"_ctx"]=(mode,hlabel,wlabel,lblab,asof_date)
    rows=st.session_state.get(k+"_rows")
    if rows is None:
        st.info("Set your universe and parameters above, then **Run scan**."); return
    if not rows:
        st.info("No instruments had enough history for the chosen look-back / window."); return
    # Render with the context the stored results were computed under (so controls changed after a
    # scan don't mislabel the table until the next Run).
    mode,hlabel,wlabel,lblab,asof_date=st.session_state.get(k+"_ctx",(mode,hlabel,wlabel,lblab,asof_date))
    rows.sort(key=lambda r:-(abs(r["Z"]) if r["Z"] is not None else 0))
    H=wlabel if mode=="Calendar window" else hlabel
    hdr=["Instrument","Tkr","Last",f"{H} Chg%",f"{lblab} Avg%","Z","σ","As of"]
    h='<div class="tbl-wrap"><table class="jaws"><tr>'+"".join(f"<th>{c}</th>" for c in hdr)+"</tr>"
    for r in rows:
        z=r["Z"]; az=abs(z) if z is not None else 0
        zc=RED if az>=2 else (YELLOW if az>=1 else TEXT2); flag=f"{az:+.1f}σ" if az>=1 else ""
        rcl=GREEN if r["Ret%"]>=0 else RED
        h+=(f"<tr><td>{r['Instrument']}</td><td style='color:{TEXT3}'>{r['Ticker']}</td>"
            f"<td>{f_price(r['Last'],r['Instrument'])}</td>"
            f"<td style='color:{rcl}'>{r['Ret%']:+.2f}%</td>"
            f"<td style='color:{TEXT2}'>{r['Avg%']:+.2f}%</td>"
            f"<td style='color:{zc}'>{(f'{z:+.2f}' if z is not None else '—')}</td>"
            f"<td style='color:{zc}'>{flag}</td>"
            f"<td style='color:{TEXT3}'>{r['As of']}</td></tr>")
    st.markdown(h+"</table></div>", unsafe_allow_html=True)
    if mode=="Calendar window":
        st.caption(f"**Realized change over {wlabel}** (close before the window → last close in it), z-scored "
                   f"against the distribution of **same-length rolling changes** over the prior **{lblab}**. "
                   "Z = (window change − mean) ÷ std. Red ≥ |2σ| = extreme vs history (potential dislocation).")
    elif mode=="As of a date":
        st.caption(f"**{hlabel} change ending {asof_date.date()}** (point-in-time), z-scored against its **{lblab}** "
                   "history up to that date. Red ≥ |2σ| = extreme vs history (potential dislocation).")
    else:
        st.caption(f"Latest **{hlabel} change** vs its **{lblab}** history. "
                   "Z = (latest change − mean) ÷ std. Red ≥ |2σ| = extreme move vs history (potential dislocation).")
    st.caption("Returns are **total-return** where a TR index exists (S&P 500, Nasdaq Comp, Russell 2000 use "
               "^SP500TR/^XCMP/^RUTTR) and dividend-adjusted for ETFs — matching the top return tables. Price-only "
               "indexes without a TR counterpart (e.g. KOSPI, Hang Seng) are price-return on both.")
    dl(pd.DataFrame(rows),"Export","JAWS_dislocation_scanner.xlsx",k+"_dl")

def _wl_ret(c, anchor):
    """Total return (%) from price at/just-before anchor date to latest. None if insufficient."""
    if c is None or c.empty: return None
    base=c[c.index<=pd.Timestamp(anchor)]
    if base.empty: return None
    b=float(base.iloc[-1])
    return (float(c.iloc[-1])/b-1)*100 if b else None

def panel_watchlist(k):
    """User-built watchlist — add any instrument via search; renders the standard returns table.
    The list is stored on disk and persists until you remove each item."""
    wl=watchlist_store()
    if _HAS_SEARCHBOX:
        sel=st_searchbox(search_instruments, placeholder="Search & add to watchlist…", key=k+"_sb")
        if sel and sel not in wl:
            wl[sel]=next((n for n,s in {**all_tickers(),**custom_labels()}.items() if s==sel), sel)
            watchlist_save(); st.rerun()
    else:
        sc1,sc2=st.columns([3,1])
        q=sc1.text_input("Add", key=k+"_q", label_visibility="collapsed",
                         placeholder="Type a ticker, then Add →")
        if sc2.button("Add", key=k+"_add") and q.strip():
            s=q.strip().upper(); wl[s]=s; watchlist_save(); st.rerun()
    if not wl:
        st.info("Search above to add instruments to your watchlist. Items stay until you remove them."); return
    today=date.today()
    anchors=[("1D",None),("WTD",today-relativedelta(days=today.weekday()+1)),
             ("MTD",today.replace(day=1)-relativedelta(days=1)),
             ("QTD",date(today.year,3*((today.month-1)//3)+1,1)-relativedelta(days=1)),
             ("YTD",date(today.year-1,12,31)),("1Y",today-relativedelta(years=1)),
             ("3Y",today-relativedelta(years=3)),("5Y",today-relativedelta(years=5)),
             ("10Y",today-relativedelta(years=10))]
    h='<div class="tbl-wrap"><table class="jaws"><tr>'+"".join(f"<th>{c}</th>" for c in RET_HDR[:-1])+"</tr>"
    rows=[]
    with st.spinner("Loading watchlist…"):
        for sym,lbl in wl.items():
            c=md_history(sym)
            if c is None or c.empty:
                h+=(f"<tr><td>{lbl}</td><td style='color:{TEXT3}'>{sym}</td>"
                    f"<td colspan='{len(RET_HDR)-3}' style='color:{TEXT3}'>no data</td></tr>"); continue
            cr=md_return_history(sym)                     # total-return basis for the return math
            if cr is None or cr.empty: cr=c
            vals={}
            for nm,anc in anchors:
                vals[nm]=(_wl_ret(cr, cr.index[-2]) if (nm=="1D" and len(cr)>=2)
                          else (_wl_ret(cr, anc) if anc else None))
            cells="".join(f"<td>{f_pct(vals[nm])}</td>" for nm,_ in anchors)
            h+=(f"<tr><td>{lbl}</td><td style='color:{TEXT3}'>{sym}</td>"
                f"<td>{f_price(float(c.iloc[-1]),lbl)}</td>{cells}</tr>")
            rows.append({"Name":lbl,"Ticker":sym,"Price":float(c.iloc[-1]),
                         **{nm:vals[nm] for nm,_ in anchors}})
    st.markdown(h+"</table></div>", unsafe_allow_html=True)
    cc1,cc2=st.columns([3,1])
    rm=cc1.multiselect("Remove from watchlist", list(wl.keys()),
                       format_func=lambda s: f"{wl[s]} [{s}]", key=k+"_rm")
    if cc2.button("Remove selected", key=k+"_rmbtn") and rm:
        for s in rm: wl.pop(s,None)
        watchlist_save(); st.rerun()
    pr_caption(list(wl.items()))
    st.caption("Your watchlist is saved and persists across sessions until you remove an item.")
    if rows: dl(pd.DataFrame(rows),"Export","JAWS_watchlist.xlsx",k+"_dl2")

def panel_custom(k):
    """Custom tab — manage and preview user-uploaded time series."""
    cs=custom_store()
    if not cs:
        st.info("No custom data yet. Use **⬆ Upload data** next to the logo to add a "
                "spreadsheet of returns or prices. Uploaded series then work in every section "
                "(Chart, Correlation, Regression, Dislocation Scanner, Watchlist, Bulk Export).")
        return
    cc1,cc2=st.columns([3,1])
    rm=cc1.multiselect("Remove series", list(cs.keys()),
                       format_func=lambda s: f"{cs[s]['name']} [{s}]", key=k+"_rm")
    if cc2.button("Remove selected", key=k+"_rmbtn") and rm:
        for s in rm: cs.pop(s,None)
        st.cache_data.clear(); st.rerun()
    # summary table
    hdr=["Identifier","Ticker","Start","End","Points","Last (index)","Total ret%"]
    h='<div class="tbl-wrap"><table class="jaws"><tr>'+"".join(f"<th>{c}</th>" for c in hdr)+"</tr>"
    for sym,v in cs.items():
        px=v["prices"]
        tot=(px.iloc[-1]/px.iloc[0]-1)*100 if len(px)>1 else 0.0
        h+=(f"<tr><td>{v['name']}</td><td style='color:{TEXT3}'>{sym}</td>"
            f"<td>{px.index[0].date()}</td><td>{px.index[-1].date()}</td>"
            f"<td>{len(px)}</td><td>{px.iloc[-1]:,.2f}</td>"
            f"<td style='color:{GREEN if tot>=0 else RED}'>{tot:+.2f}%</td></tr>")
    st.markdown(h+"</table></div>", unsafe_allow_html=True)
    # quick preview chart (rebased to 100)
    fig=go.Figure()
    for i,(sym,v) in enumerate(cs.items()):
        px=v["prices"]; base=float(px.iloc[0]); r=px/base*100
        fig.add_trace(go.Scatter(x=r.index,y=r.values,mode="lines",name=f"{v['name']} [{sym}]",
            line=dict(color=PALETTE[i%len(PALETTE)],width=1.8)))
    st.plotly_chart(base_layout(fig,"Uploaded series (rebased to 100)","",h=340),
                    use_container_width=True, key=k+"_chart")
    st.caption("Prices are stored as levels; uploaded returns are compounded to a base-100 index. "
               "Search any identifier above by name or ticker in other sections to use it.")

def panel_rolling_returns(k):
    chosen=ticker_picker(k, ["S&P 500"])
    series={lbl:md_return_history(sym) for lbl,sym in chosen.items()}
    series={lbl:s for lbl,s in series.items() if s is not None and not s.empty}
    c1,c2,c3=st.columns([1.2,1,1])
    fmode=c1.radio("Frequency",["Auto","Daily","Monthly"],horizontal=True,key=k+"_fm",
                   help="Monthly resamples every series to month-end so daily and "
                        "monthly-only series (e.g. factors) line up apples-to-apples.")
    use_monthly,note=_resolve_freq(fmode, list(series.values()))
    if use_monthly:
        win=int(c2.number_input("Window (months)", min_value=1, max_value=60, value=6, step=1, key=k+"_wm")); unit="month"
    else:
        win=int(c2.number_input("Window (days)", min_value=1, max_value=756, value=63, step=1, key=k+"_wd")); unit="day"
    yrs=c3.select_slider("Lookback (years)",[1,2,3,5,10,15,20,25],value=5,key=k+"_yr")
    labels=list(series.keys())
    b1,b2,b3=st.columns([1.2,1.2,1])
    avg_for=b1.multiselect("Show average for", labels, default=labels, key=k+"_avg")
    sd_for=b2.multiselect("Show ±2σ bands for", labels, default=labels, key=k+"_sd")
    cstyle=b3.radio("Chart",["Auto","Line","Bars"],horizontal=True,key=k+"_style",
                    help="Auto = bars for 1-period (daily/single) returns, line for rolling windows.")
    cutoff=pd.Timestamp(datetime.today()-relativedelta(years=yrs)); lo,hi=date_window(k,cutoff); fig=go.Figure(); exp={}
    _bars=(cstyle=="Bars") or (cstyle=="Auto" and win==1)
    for i,(label,c) in enumerate(series.items()):
        if use_monthly: c=c.resample("ME").last().dropna()
        rr=(c.pct_change(win).dropna())*100; rr=rr[(rr.index>=lo)&(rr.index<=hi)]
        if rr.empty: continue
        col=PALETTE[i%len(PALETTE)]
        if _bars:
            # one series → color each bar by sign; multiple → keep the series color
            mc=([GREEN if v>=0 else RED for v in rr.values] if len(series)==1 else col)
            fig.add_trace(go.Bar(x=rr.index,y=rr.values,name=label,marker_color=mc,
                                 marker_line_width=0,opacity=0.9 if len(series)==1 else 0.6))
        else:
            fig.add_trace(go.Scatter(x=rr.index,y=rr.values,mode="lines",name=label,
                line=dict(color=col,width=1.6)))
        exp[label]=rr
        add_stat_bands(fig, rr.values, col, label, label in avg_for, label in sd_for)
        if not _bars: add_today_marker(fig, rr, col)
    fig.add_hline(y=0,line=dict(color=TEXT3,dash="dash"))
    if _bars: fig.update_layout(barmode="overlay", bargap=0.1)
    _ttl=("Daily return (%)" if (not use_monthly and win==1) else
          ("Monthly return (%)" if (use_monthly and win==1) else f"Rolling {win}-{unit} total return (%)"))
    yr=yaxis_range_controls(k); fig=base_layout(fig,_ttl,"%",h=440); apply_yrange(fig,yr)
    st.plotly_chart(fig, use_container_width=True, key=k+"_chart")
    if note: st.caption(note)
    pr_caption(list(chosen.items()))
    if exp:
        df=pd.DataFrame(exp); df.insert(0,"Date",df.index)
        dl(df,"Export","JAWS_rolling_returns.xlsx",k+"_dl")

def panel_rolling_sharpe(k):
    import numpy as np
    chosen=ticker_picker(k, ["S&P 500"])
    series={lbl:md_return_history(sym) for lbl,sym in chosen.items()}
    series={lbl:s for lbl,s in series.items() if s is not None and not s.empty}
    rf=md_history("BIL")     # SPDR 1-3 month T-bill ETF (total return) = risk-free
    c1,c2,c3=st.columns([1.2,1,1])
    fmode=c1.radio("Frequency",["Auto","Daily","Monthly"],horizontal=True,key=k+"_fm",
                   help="Monthly resamples every series to month-end so daily and "
                        "monthly-only series (e.g. factors) line up apples-to-apples.")
    use_monthly,note=_resolve_freq(fmode, list(series.values()))
    if use_monthly:
        win=int(c2.number_input("Window (months)", min_value=3, max_value=60, value=12, step=1, key=k+"_wm")); unit="month"; ppy=12
    else:
        win=int(c2.number_input("Window (days)", min_value=20, max_value=756, value=126, step=1, key=k+"_wd")); unit="day"; ppy=252
    yrs=c3.select_slider("Lookback (years)",[1,2,3,5,10,15,20,25],value=5,key=k+"_yr")
    labels=list(series.keys())
    b1,b2=st.columns(2)
    avg_for=b1.multiselect("Show average for", labels, default=labels, key=k+"_avg")
    sd_for=b2.multiselect("Show ±2σ bands for", labels, default=labels, key=k+"_sd")
    cutoff=pd.Timestamp(datetime.today()-relativedelta(years=yrs)); lo,hi=date_window(k,cutoff); fig=go.Figure(); exp={}
    rf_ret=None
    if rf is not None and not rf.empty:
        rf2=rf.resample("ME").last() if use_monthly else rf
        rf_ret=rf2.pct_change()
    for i,(label,c) in enumerate(series.items()):
        if use_monthly: c=c.resample("ME").last().dropna()
        ra=c.pct_change()
        if rf_ret is not None:
            d=pd.concat([ra.rename("a"),rf_ret.rename("rf")],axis=1,join="inner").dropna()
            excess=d["a"]-d["rf"]
        else:
            excess=ra.dropna()
        sh=(excess.rolling(win).mean()/excess.rolling(win).std())*np.sqrt(ppy)
        sh=sh.dropna(); sh=sh[(sh.index>=lo)&(sh.index<=hi)]
        if sh.empty: continue
        col=PALETTE[i%len(PALETTE)]
        fig.add_trace(go.Scatter(x=sh.index,y=sh.values,mode="lines",name=label,
            line=dict(color=col,width=1.6))); exp[label]=sh
        add_stat_bands(fig, sh.values, col, label, label in avg_for, label in sd_for); add_today_marker(fig, sh, col)
    fig.add_hline(y=0,line=dict(color=TEXT3,dash="dash"))
    yr=yaxis_range_controls(k); fig=base_layout(fig,f"Rolling {win}-{unit} Sharpe ratio (annualized)","",h=440); apply_yrange(fig,yr)
    st.plotly_chart(fig, use_container_width=True, key=k+"_chart")
    rfnote=("Risk-free = **BIL** (1–3m T-bill) return." if rf_ret is not None
            else "⚠ T-bill (BIL) unavailable — risk-free treated as 0.")
    st.caption(f"Sharpe = mean(excess) ÷ std(excess) × √{ppy}, over a rolling {win}-{unit} window "
               f"(excess = asset return − T-bill return). {rfnote} " + (note or ""))
    pr_caption(list(chosen.items()))
    if exp:
        df=pd.DataFrame(exp); df.insert(0,"Date",df.index)
        dl(df,"Export","JAWS_rolling_sharpe.xlsx",k+"_dl")

_PER_START={"MTD":lambda:date.today().replace(day=1),
            "3M":lambda:date.today()-relativedelta(months=3),
            "6M":lambda:date.today()-relativedelta(months=6),
            "YTD":lambda:date.today().replace(month=1,day=1),
            "1Y":lambda:date.today()-relativedelta(years=1),
            "3Y":lambda:date.today()-relativedelta(years=3),
            "5Y":lambda:date.today()-relativedelta(years=5),
            "10Y":lambda:date.today()-relativedelta(years=10),
            "20Y":lambda:date.today()-relativedelta(years=20),
            "Max":lambda:date(1900,1,1)}

def panel_return_dist(k):
    """Return-distribution histogram for 1–2 assets over a chosen return frequency, with a
    marker showing where the latest return falls. First pick = bars, second pick = density line."""
    import numpy as np
    chosen=ticker_picker(k, ["S&P 500"])
    labels=list(chosen.keys())
    c1,c2=st.columns([1,1])
    tf=c1.select_slider("Return frequency", ["Daily","Weekly","Monthly","Quarterly","Annual"],
                        value="Monthly", key=k+"_tf")
    per=c2.select_slider("History", ["1Y","3Y","5Y","10Y","20Y","Max"], value="10Y", key=k+"_per")
    if not labels:
        st.info("Pick one asset (or two — the **first** shows as bars, the **second** as a line)."); return
    rule={"Daily":None,"Weekly":"W","Monthly":"ME","Quarterly":"QE","Annual":"YE"}[tf]
    yrs={"1Y":1,"3Y":3,"5Y":5,"10Y":10,"20Y":20,"Max":None}[per]
    start=(date.today()-relativedelta(years=yrs)) if yrs else None
    rets={}
    with st.spinner("Loading return distribution…"):
        for lbl in labels[:2]:
            s=md_return_history(chosen[lbl], start=start)
            if s is None or s.empty: continue
            s=s.sort_index()
            if rule: s=s.resample(rule).last()
            r=(s.pct_change().dropna()*100.0)
            if len(r)>=3: rets[lbl]=r
    if not rets:
        st.warning("Not enough data for that asset/frequency/period — widen the history or pick a longer frequency."); return
    fig=go.Figure(); cols=[ACCENT,BLUE]; allv=np.concatenate([v.values for v in rets.values()])
    xlo,xhi=float(np.min(allv)),float(np.max(allv)); pad=0.05*(xhi-xlo or 1.0)
    grid=np.linspace(xlo-pad,xhi+pad,240)
    _TODAY="#ffffff"                              # contrasting 'today' line (dark theme)
    exp_rows=[]
    for i,(lbl,r) in enumerate(rets.items()):
        col=cols[i%len(cols)]; v=r.values; latest=float(v[-1])
        pct=float((v<latest).mean()*100)          # percentile rank of the latest return
        if i==0:
            # manual histogram so each bar is colored by sign: green ≥ 0, red < 0
            counts,edges=np.histogram(v, bins=41, density=True)
            centers=(edges[:-1]+edges[1:])/2.0
            barcol=[GREEN if c>=0 else RED for c in centers]
            fig.add_trace(go.Bar(x=centers, y=counts, width=(edges[1]-edges[0])*0.9,
                marker_color=barcol, opacity=0.85, name=f"{lbl}",
                hovertemplate="return %{x:.2f}%%<extra></extra>"))
            tline=_TODAY
        else:
            try:
                from scipy.stats import gaussian_kde
                ys=gaussian_kde(v)(grid)
                fig.add_trace(go.Scatter(x=grid,y=ys,mode="lines",line=dict(color=col,width=2.6),
                    name=f"{lbl} (line)"))
            except Exception:
                fig.add_trace(go.Histogram(x=v, histnorm="probability density", nbinsx=41,
                    marker_color=col, opacity=0.4, name=f"{lbl}"))
            tline=col
        # latest-return indicator (contrasting for the bars asset)
        fig.add_vline(x=latest, line=dict(color=tline,dash="dash",width=2.5),
            annotation_text=f"{lbl} latest {latest:+.2f}% ({pct:.0f}%ile)",
            annotation_position=("top left" if i else "top right"),
            annotation_font=dict(size=10,color=tline))
        exp_rows.append({"Asset":lbl,"Freq":tf,"N":len(v),"Mean%":round(float(v.mean()),3),
            "Median%":round(float(np.median(v)),3),"Std%":round(float(v.std(ddof=1)),3),
            "Min%":round(float(v.min()),3),"Max%":round(float(v.max()),3),
            "Latest%":round(latest,3),"Latest_pctile":round(pct,1)})
    base_layout(fig,f"Return distribution — {tf.lower()} returns","",h=440)
    # Extra-granular return axis so you can read where the mass sits (e.g. 1,2,3 not just 0,±5).
    _dt=_nice_dtick(xhi-xlo+2*pad, target=16)
    fig.update_xaxes(title=f"{tf} return (%)", tickmode="linear", tick0=0, dtick=_dt)
    fig.update_yaxes(title="Probability density")
    fig.update_layout(barmode="overlay", bargap=0.22)   # skinnier bars w/ gaps between bins
    st.plotly_chart(fig, use_container_width=True, key=k+"_dist")
    # Stats table
    hh=["Asset","N","Mean %","Median %","Std %","Min %","Max %","Latest %","Latest %ile"]
    ht='<div class="tbl-wrap"><table class="jaws"><tr>'+"".join(f"<th>{c}</th>" for c in hh)+"</tr>"
    for row in exp_rows:
        lc=GREEN if row["Latest%"]>=0 else RED
        ht+=(f"<tr><td style='text-align:left'>{row['Asset']}</td><td>{row['N']}</td>"
             f"<td>{row['Mean%']:+.2f}</td><td>{row['Median%']:+.2f}</td><td>{row['Std%']:.2f}</td>"
             f"<td style='color:{GREEN}'>{row['Min%']:+.1f}</td><td style='color:{RED}'>{row['Max%']:+.1f}</td>"
             f"<td style='color:{lc}'>{row['Latest%']:+.2f}</td><td>{row['Latest_pctile']:.0f}%</td></tr>")
    st.markdown(ht+"</table></div>", unsafe_allow_html=True)
    st.caption("Histogram of periodic returns (**first pick = bars**, **second = density line**), normalized to "
               "probability density so bars and line are comparable. The dashed vertical line marks the **latest "
               "return** and its **percentile** within its own history (e.g. 90%ile = only 10% of periods were "
               "higher). Returns = simple % change of the (adjusted) price at the chosen frequency.")
    pr_caption([(lbl,chosen[lbl]) for lbl in rets.keys()])
    # Full export: stats + the raw periodic return series for every chosen asset.
    _retdf=pd.concat({lbl:r for lbl,r in rets.items()}, axis=1)
    _retdf.index.name="Date"; _retdf=_retdf.reset_index()
    dl_multi({"Stats":pd.DataFrame(exp_rows), f"{tf} returns":_retdf},
             "Export distribution + returns","JAWS_return_distribution.xlsx",k+"_dl")

    # ── Probability by move level (empirical, per level on the x-axis) ──
    st.markdown(f'<span style="color:{TEXT2};font-family:Consolas;font-size:12px;">'
                'Probability by move level — for each return level, the empirical odds of a move '
                'of that size or beyond</span>', unsafe_allow_html=True)
    pc1,pc2=st.columns([1.4,1])
    pwho=pc1.selectbox("Asset", list(rets.keys()), key=k+"_plvasset")
    pdir=pc2.radio("Direction",
                   ["This size or more (tail: ≥ on +, ≤ on −)","This size or less (≤ on +, ≥ on −)"],
                   key=k+"_pldir",
                   help="'This size or less' = P(return ≤ level) on the + side and P(return ≥ level) on the "
                        "− side — the odds the move is no bigger than that level (rises toward 100% at the "
                        "extremes). 'This size or more' = the tail/exceedance odds of a move at least that big.")
    pv=rets[pwho].values
    _plo,_phi=float(np.floor(pv.min())),float(np.ceil(pv.max()))
    _pstep=_nice_dtick(_phi-_plo, target=18) or 1.0
    levels=np.round(np.arange(_plo,_phi+_pstep,_pstep),4)
    atleast=pdir.startswith("This size or more")
    probs=[]; pcols=[]
    for x in levels:
        if atleast:
            p=(pv>=x).mean() if x>=0 else (pv<=x).mean()
        else:
            p=(pv<=x).mean() if x>=0 else (pv>=x).mean()
        probs.append(p*100.0); pcols.append(GREEN if x>=0 else RED)
    pfig=go.Figure(go.Bar(x=levels, y=probs, marker_color=pcols, opacity=0.85,
        width=_pstep*0.9, hovertemplate="level %{x:.2f}%% → %{y:.1f}%%<extra></extra>"))
    pfig.add_vline(x=float(pv[-1]), line=dict(color=_TODAY,dash="dash",width=2.5),
        annotation_text=f"latest {float(pv[-1]):+.2f}%", annotation_font=dict(size=10,color=_TODAY))
    base_layout(pfig,f"{pwho} — P(move) by {tf.lower()} return level","%",h=360)
    pfig.update_xaxes(title=f"{tf} return level (%)", tickmode="linear", tick0=0, dtick=_pstep)
    pfig.update_yaxes(title="Probability (%)", range=[0,100])
    st.plotly_chart(pfig, use_container_width=True, key=k+"_plv")
    _lbl=("odds of a move **that size or bigger** — right tail on the + side (P ≥ level), left tail on the "
          "− side (P ≤ level)"
          if atleast else
          "odds of a move **that size or smaller**: on the + side P(return ≤ level), on the − side "
          "P(return ≥ level) — i.e. how likely the move stays no bigger than that level")
    st.caption(f"For each **return level** on the x-axis, the bar height (**Y**) is the empirical probability — "
               f"{_lbl}. Green = positive levels, red = negative; the white dashed line marks the latest return.")
    dl(pd.DataFrame({"Level_%":levels,"Probability_%":[round(p,2) for p in probs]}),
       "Export probability-by-level", f"JAWS_prob_by_level_{tf.lower()}.xlsx", k+"_plvdl")

    # ── Move & probability calculator (empirical history + normal model) ──
    st.divider()
    st.markdown(f'<span style="color:{TEXT2};font-family:Consolas;font-size:12px;">'
                'Move &amp; probability calculator — from this asset\'s distribution</span>',
                unsafe_allow_html=True)
    from scipy.stats import norm as _norm
    ppy={"Daily":252,"Weekly":52,"Monthly":12,"Quarterly":4,"Annual":1}[tf]
    q1,q2=st.columns([1,1])
    who=q1.selectbox("Asset", list(rets.keys()), key=k+"_calcasset")
    mode=q2.radio("Calculate", ["Probability of a move","Move size for a probability"],
                  key=k+"_calcmode")
    v=rets[who].values; mu=float(v.mean()); sd=float(v.std(ddof=1)); n=len(v)
    def _freq_txt(p):
        if p<=0: return "essentially never"
        one_in=1.0/p
        yrs=one_in/ppy
        unit=tf.lower().rstrip("ly")+"s" if tf!="Daily" else "days"
        per=f"~1 in {one_in:,.0f} {('periods' if tf not in ('Daily',) else 'days')}"
        return f"{per}  (≈ once per {yrs:.1f} yr)" if yrs>=0.15 else f"{per}"
    if mode.startswith("Prob"):
        cc1,cc2=st.columns([1,1.2])
        thr=cc1.number_input(f"{tf} move threshold (%)", value=round(abs(2*sd),2),
                             step=0.25, key=k+"_thr")
        side=cc2.radio("Direction", [f"Up ≥ +{thr:g}%", f"Down ≤ −{thr:g}%", f"Either way ≥ {thr:g}%"],
                       key=k+"_side", horizontal=False)
        if side.startswith("Up"):
            emp=float((v>=thr).mean()); nrm=float(_norm.sf(thr,mu,sd))
        elif side.startswith("Down"):
            emp=float((v<=-thr).mean()); nrm=float(_norm.cdf(-thr,mu,sd))
        else:
            emp=float((np.abs(v)>=thr).mean()); nrm=float(_norm.sf(thr,mu,sd)+_norm.cdf(-thr,mu,sd))
        m=st.columns(3)
        m[0].metric("Empirical probability", f"{emp*100:.1f}%", help=f"Share of the {n} historical {tf.lower()} returns meeting the condition.")
        m[1].metric("Normal-model probability", f"{nrm*100:.1f}%", help=f"Using μ={mu:.2f}%, σ={sd:.2f}% (assumes a normal distribution).")
        m[2].metric("Expected frequency (empirical)", _freq_txt(emp))
    else:
        cc1,cc2=st.columns([1,1.4])
        rtype=cc2.radio("Interpretation",
                        ["Central range (between X and Y)","Downside tail (worst X%)","Upside tail (best X%)"],
                        key=k+"_rtype")
        _dv=80.0 if rtype.startswith("Central") else 5.0
        prob=cc1.number_input("Probability (%)", min_value=0.1, max_value=99.9, value=_dv,
                              step=1.0, key=k+"_prob")
        pp=prob/100.0
        if rtype.startswith("Central"):
            a=(100.0-prob)/2.0                       # each tail outside the central band
            elo,ehi=float(np.percentile(v,a)),float(np.percentile(v,100-a))
            nlo,nhi=float(_norm.ppf(a/100,mu,sd)),float(_norm.ppf(1-a/100,mu,sd))
            m=st.columns(2)
            m[0].metric(f"Empirical — middle {prob:g}% of {tf.lower()} returns", f"{elo:+.2f}%  to  {ehi:+.2f}%",
                        help=f"From the {a:g}th to the {100-a:g}th percentile of {n} observations.")
            m[1].metric("Normal-model range", f"{nlo:+.2f}%  to  {nhi:+.2f}%", help=f"μ={mu:.2f}%, σ={sd:.2f}%.")
            st.caption(f"So **{prob:g}%** of {tf.lower()} returns land between **{elo:+.2f}%** and **{ehi:+.2f}%**; "
                       f"the remaining {100-prob:g}% split as ~{a:g}% below {elo:+.2f}% and ~{a:g}% above {ehi:+.2f}% "
                       "(empirical). Normal-model = symmetric μ ± z·σ.")
        elif rtype.startswith("Downside"):
            emp_q=float(np.percentile(v, prob)); nrm_q=float(_norm.ppf(pp,mu,sd))
            m=st.columns(3)
            m[0].metric(f"Empirical — {prob:g}% chance at or below", f"{emp_q:+.2f}%",
                        help=f"The {tf.lower()} return at the {prob:g}th percentile of {n} observations (a VaR-style worst case).")
            m[1].metric("Normal-model", f"{nrm_q:+.2f}%", help=f"μ={mu:.2f}%, σ={sd:.2f}%.")
            m[2].metric("≈ once per", _freq_txt(pp))
        else:
            emp_q=float(np.percentile(v, 100-prob)); nrm_q=float(_norm.ppf(1-pp,mu,sd))
            m=st.columns(3)
            m[0].metric(f"Empirical — {prob:g}% chance at or above", f"{emp_q:+.2f}%",
                        help=f"The {tf.lower()} return at the {100-prob:g}th percentile of {n} observations.")
            m[1].metric("Normal-model", f"{nrm_q:+.2f}%", help=f"μ={mu:.2f}%, σ={sd:.2f}%.")
            m[2].metric("≈ once per", _freq_txt(pp))
    st.caption("**Empirical** = counted straight from this asset's historical returns (no distribution "
               "assumption). **Normal-model** = uses the mean (μ) and standard deviation (σ) only, so it can "
               "understate fat tails. **Central range** = the middle X% (a two-sided interval); **tails** = the "
               "one-sided VaR-style worst/best X%. Frequency converts a tail probability into 'about once per N "
               "periods' at the chosen return frequency.")

@st.cache_data(ttl=21600, show_spinner=False)
def fund_composition(sym):
    """Current GICS sector weights, credit-quality/bond-position, and top holdings via yfinance."""
    import yfinance as yf
    out={"sectors":{}, "ratings":{}, "bondpos":0.0, "holdings":[]}
    try:
        fd=yf.Ticker(sym).funds_data
        out["sectors"]={k:float(v) for k,v in (getattr(fd,"sector_weightings",None) or {}).items() if v}
        out["ratings"]={k:float(v) for k,v in (getattr(fd,"bond_ratings",None) or {}).items() if v}
        ac=getattr(fd,"asset_classes",None) or {}
        try: out["bondpos"]=float(ac.get("bondPosition") or 0.0)
        except Exception: pass
        th=getattr(fd,"top_holdings",None)
        if th is not None and hasattr(th,"iterrows"):
            wc=next((c for c in th.columns if "percent" in str(c).lower()), None)
            if wc is not None:
                for s,row in th.iterrows():
                    try: out["holdings"].append((str(s), float(row[wc])))
                    except Exception: pass
    except Exception: pass
    return out

# Yahoo exchange-suffix → region (for best-effort geographic breakdown from top holdings)
_SUF_REGION={".TO":"Canada",".V":"Canada",".NE":"Canada",".CN":"Canada",
 ".L":"Europe",".PA":"Europe",".DE":"Europe",".F":"Europe",".MI":"Europe",".MC":"Europe",".AS":"Europe",
 ".SW":"Europe",".VX":"Europe",".ST":"Europe",".OL":"Europe",".CO":"Europe",".HE":"Europe",".BR":"Europe",
 ".LS":"Europe",".VI":"Europe",".IR":"Europe",".WA":"Europe",".DU":"Europe",".MU":"Europe",".HM":"Europe",
 ".T":"Japan",
 ".HK":"Asia ex-Japan",".SS":"Asia ex-Japan",".SZ":"Asia ex-Japan",".TW":"Asia ex-Japan",".TWO":"Asia ex-Japan",
 ".KS":"Asia ex-Japan",".KQ":"Asia ex-Japan",".SI":"Asia ex-Japan",".AX":"Asia ex-Japan",".NZ":"Asia ex-Japan",
 ".NS":"Asia ex-Japan",".BO":"Asia ex-Japan",".JK":"Asia ex-Japan",".BK":"Asia ex-Japan",".KL":"Asia ex-Japan",
 ".SA":"Latin America",".MX":"Latin America",".BA":"Latin America",".SN":"Latin America",
 ".JO":"Other",".TA":"Other",".SR":"Other",".QA":"Other",".KW":"Other"}
def _region_of(sym):
    if "." not in sym: return "United States"
    return _SUF_REGION.get("."+sym.rsplit(".",1)[1], "Other/Unknown")

_COMPOSITION_IDX={"S&P 500 (SPY)":"SPY","Nasdaq-100 (QQQ)":"QQQ","Dow 30 (DIA)":"DIA",
    "Russell 2000 (IWM)":"IWM","US Total Market (VTI)":"VTI","Developed ex-US (VEA)":"VEA",
    "Emerging Mkts (VWO)":"VWO","Europe (VGK)":"VGK","Japan (EWJ)":"EWJ",
    "US Agg Bonds (AGG)":"AGG","US Corp IG (LQD)":"LQD","US High-Yield (HYG)":"HYG"}

def panel_composition(k):
    """Sector (equity) or credit-quality (bond) allocation of an index, as a donut/pie snapshot."""
    c1,c2,c3=st.columns([1.5,1.5,1])
    pick=c1.selectbox("Preset index", ["—"]+list(_COMPOSITION_IDX), key=k+"_idx")
    typed=c2.text_input("or type any ticker", "", key=k+"_sym",
                        placeholder="e.g. VT, EFA, EMB, EWZ").strip().upper()
    sym=typed or (_COMPOSITION_IDX[pick] if pick in _COMPOSITION_IDX else "SPY")
    style=c3.radio("Style",["Donut","Pie"],horizontal=True,key=k+"_style")
    comp=fund_composition(sym)
    sectors=comp.get("sectors",{}); ratings=comp.get("ratings",{})
    bondpos=comp.get("bondpos",0.0); holdings=comp.get("holdings",[])
    is_bond=(bondpos>0.5) or (ratings and not sectors)
    # For S&P 500 trackers, use the SAME GICS weights as the heatmap so the two charts agree
    # (yfinance's funds_data uses Yahoo's own sector taxonomy, which differs from GICS).
    _gics_applied=False
    if sym in ("SPY","IVV","VOO","SPLG") and not is_bond:
        _gw=_gics_sector_weights("sp500")
        if _gw:
            sectors=_gw; _gics_applied=True
    def _nice(s): return s.replace("_"," ").title().replace("Reit","REIT").replace("Us ","US ")
    _PIE=[ACCENT,BLUE,GREEN,YELLOW,PURPLE,CYAN,"#ff6b6b","#ffa94d","#4dd4c0","#b088f9","#f78fb3","#8fd14f"]
    def _draw(pairs, title, key, center=""):
        pairs=[(l,v) for l,v in pairs if v and v>0.001]
        pairs.sort(key=lambda x:-x[1])
        labels=[l for l,_ in pairs]; vals=[v for _,v in pairs]
        fig=go.Figure(go.Pie(labels=labels, values=vals, sort=False, direction="clockwise",
            hole=0.55 if style=="Donut" else 0.0, textinfo="percent", textposition="inside",
            insidetextorientation="radial",
            marker=dict(colors=[_PIE[i%len(_PIE)] for i in range(len(labels))], line=dict(color=BG,width=1))))
        base_layout(fig,title,h=440)
        if style=="Donut" and center:
            fig.add_annotation(text=f"<b>{center}</b>",x=0.5,y=0.5,xref="paper",yref="paper",
                               showarrow=False,font=dict(size=16,color=TEXT1))
        st.plotly_chart(fig, use_container_width=True, key=key)
        return pd.DataFrame({"Category":labels,"Weight %":[round(v,2) for v in vals]})
    # ── Bond funds → credit/type view (route by bond position so HYG etc. don't show equity sectors) ──
    if is_bond and ratings:
        gov=ratings.get("us_government",0.0)
        hy=ratings.get("bb",0)+ratings.get("b",0)+ratings.get("below_b",0)
        ig=max(0.0, 1.0-gov-hy)
        type_pairs=[("Government (Treasury/Agency/MBS)",gov*100),
                    ("Investment-Grade Credit",ig*100),("High-Yield",hy*100)]
        _lad=[("aaa","AAA"),("aa","AA"),("a","A"),("bbb","BBB"),
              ("bb","BB"),("b","B"),("below_b","CCC & below"),("other","Other")]
        cc1,cc2=st.columns(2)
        with cc1:
            dft=_draw(type_pairs, f"{sym} — by type (Govt / IG / HY)", k+"_ctype", sym)
        with cc2:
            dfq=_draw([(nm, ratings.get(kk,0)*100) for kk,nm in _lad],
                      f"{sym} — credit-quality ladder", k+"_cqual")
        st.caption(f"**Current snapshot** ({date.today().isoformat()}). **By type**: the fund's US-government "
                   "share (Treasury / agency / gov-MBS) vs investment-grade credit vs high-yield "
                   "(HY = BB/B/CCC & below). **Quality ladder**: the rating distribution across all holdings. "
                   "Free data can't separate MBS / Treasury / Agency *within* the government bucket. "
                   "(HY = BB and below; Govt bonds sit in the AA/AAA rungs of the ladder.)")
        dl_multi({"By type":dft,"Quality ladder":dfq},
                 "Export composition", f"JAWS_composition_{sym}.xlsx", k+"_dl"); return
    # ── Equity funds → Sector or Geography ──
    if sectors or holdings:
        view=st.radio("Breakdown",["Sector","Geography"],horizontal=True,key=k+"_view")
        if view=="Sector" and sectors:
            df=_draw([(_nice(l),v*100) for l,v in sectors.items()],
                     f"{sym} — GICS sector allocation", k+"_chart", sym)
            if _gics_applied:
                st.caption(f"**Current snapshot** ({date.today().isoformat()}) — **GICS** sector weights built from "
                           "the S&P 500 constituents (same source as the Market Heatmap, so the two agree). "
                           "Full-cap weighted via Yahoo prices. Free data; point-in-time history isn't available.")
            else:
                st.caption(f"**Current snapshot** ({date.today().isoformat()}) — sector weights via the tracking "
                           "ETF (yfinance's **own** sector taxonomy, which differs slightly from GICS). "
                           "Point-in-time history isn't available for free; this is the latest published composition.")
            dl(df, "Export composition", f"JAWS_composition_{sym}.xlsx", k+"_dl"); return
        if view=="Geography":
            if not holdings:
                st.warning("No holdings available to infer geography for this fund."); return
            agg={}; cover=0.0
            for s,w in holdings:
                reg=_region_of(s); agg[reg]=agg.get(reg,0.0)+w*100; cover+=w*100
            if cover<99.0:
                agg["Unclassified (beyond top holdings)"]=max(0.0,100.0-cover)
            df=_draw(list(agg.items()), f"{sym} — geography (from top holdings)", k+"_chart", sym)
            st.caption(f"**Approximate geography** ({date.today().isoformat()}), inferred from the fund's **top "
                       f"{len(holdings)} holdings** (~{cover:.0f}% of the fund) by exchange listing. A full "
                       "country breakdown isn't available free, so the remainder is shown as **Unclassified**. "
                       "US-listed = United States; foreign listings mapped to their region.")
            dl(df, "Export geography", f"JAWS_geography_{sym}.xlsx", k+"_dl"); return
        st.info("No sector weights for this fund — try the Geography view."); return
    st.warning(f"No composition available for **{sym}** via yfinance (try an index ETF like SPY/QQQ/AGG).")

@st.cache_data(ttl=3600, show_spinner=False)
def _asset_monthly_returns(sym):
    """Monthly total return (%) of a ticker in its native currency (no FX conversion)."""
    s=md_return_history(sym)
    if s is None or s.empty: return None
    s=s.sort_index()
    if getattr(s.index,"tz",None) is not None: s.index=s.index.tz_localize(None)
    return (s.resample("ME").last().pct_change()*100).dropna()

def panel_return_matrix(k):
    """Grid of monthly returns (rows = months MM/YYYY, columns = assets) to compare a set of
    assets over a chosen window. Native-currency returns (no FX conversion)."""
    _LBL={"1475.T":"TOPIX"}
    c1,c2=st.columns([3,1])
    txt=c1.text_input("Assets (comma-separated tickers)",
                      "SPY, URTH, AGG, JNK, MUB, XBI, 1475.T", key=k+"_syms")
    nmo=int(c2.number_input("Months", min_value=3, max_value=240, value=24, step=1, key=k+"_n"))
    syms=[t.strip() for t in txt.split(",") if t.strip()]
    if not syms:
        st.info("Enter at least one ticker."); return
    series={}; missing=[]
    with st.spinner("Loading monthly returns…"):
        for s in syms:
            r=_asset_monthly_returns(s)
            if r is None or r.empty: missing.append(s); continue
            series[_LBL.get(s.upper(), s.upper())]=r
    if missing:
        st.caption(f"No data for: {', '.join(missing)}")
    if not series:
        st.warning("No data for any of those tickers."); return
    chrono=pd.concat(series, axis=1).sort_index().tail(nmo)
    disp=chrono.iloc[::-1]                       # most-recent month first
    cols=list(chrono.columns)
    hdr=["Month"]+cols
    h='<div class="tbl-wrap"><table class="jaws"><tr>'+"".join(f"<th>{c}</th>" for c in hdr)+"</tr>"
    for dt,row in disp.iterrows():
        h+=f"<tr><td>{dt.strftime('%m/%Y')}</td>"
        for c in cols:
            v=row[c]; h+=f"<td>{f_pct(None if pd.isna(v) else float(v))}</td>"
        h+="</tr>"
    # summary rows: mean monthly + compounded over the shown window
    mean=chrono.mean(); cum=((1+chrono/100.0).prod()-1)*100
    h+=f"<tr><td style='color:{TEXT2};font-weight:700'>Mean</td>"
    for c in cols: h+=f"<td style='font-weight:700'>{f_pct(float(mean[c]))}</td>"
    h+=f"</tr><tr><td style='color:{TEXT2};font-weight:700'>Cumulative</td>"
    for c in cols: h+=f"<td style='font-weight:700'>{f_pct(float(cum[c]))}</td>"
    h+="</tr>"
    st.markdown(h+"</table></div>", unsafe_allow_html=True)
    st.caption(f"Monthly **total returns** over the last {len(chrono)} months (most recent first), each in the "
               "asset's **native currency** (no FX conversion — e.g. **1475.T = TOPIX** is the yen return). "
               "**Mean** = average monthly return; **Cumulative** = compounded return over the window. "
               "Dates are month-end (MM/YYYY).")
    pr_caption([(_LBL.get(s.upper(),s.upper()), s) for s in syms if s not in missing])
    exp=chrono.copy(); exp.insert(0,"Month",[d.strftime("%m/%Y") for d in exp.index])
    dl(exp.reset_index(drop=True), "Export return matrix", "JAWS_return_matrix.xlsx", k+"_dl")

def panel_periodic_returns(k):
    """Compare periodic (monthly/quarterly/annual) returns of 1+ assets as grouped bars or a
    scatter (per-asset colors; enlarged latest + mean markers)."""
    import numpy as np
    chosen=ticker_picker(k, ["S&P 500","NASDAQ"])
    labels=list(chosen.keys())
    c1,c2,c3=st.columns(3)
    freq=c1.radio("Frequency",["Monthly","Quarterly","Annual"],horizontal=True,key=k+"_freq")
    ctype=c2.radio("Chart",["Bars","Scatter"],horizontal=True,key=k+"_ct")
    tfmode=c3.radio("Range",["Lookback","Custom"],horizontal=True,key=k+"_tfm")
    rule={"Monthly":"ME","Quarterly":"QE","Annual":"YE"}[freq]
    unit={"Monthly":"months","Quarterly":"quarters","Annual":"years"}[freq]
    if tfmode=="Lookback":
        n=int(st.number_input(f"How many {unit}", min_value=2, max_value=600,
              value={"Monthly":24,"Quarterly":16,"Annual":12}[freq], step=1, key=k+"_n"))
        cstart=cend=None
    else:
        d1,d2=st.columns(2)
        cstart=d1.date_input("Start", value=date.today()-relativedelta(years=5),
                             min_value=date(1900,1,1), key=k+"_cs")
        cend=d2.date_input("End", value=date.today(), key=k+"_ce"); n=None
    if not labels:
        st.info("Pick one or more assets above to compare periodic returns."); return
    def _plab(idx):
        if freq=="Annual": return [str(t.year) for t in idx]
        if freq=="Quarterly": return [f"{t.year}Q{t.quarter}" for t in idx]
        return [t.strftime("%Y-%m") for t in idx]
    series={}
    for lbl in labels:
        s=md_return_history(chosen[lbl])
        if s is None or s.empty: continue
        r=(s.sort_index().resample(rule).last().pct_change()*100).dropna()
        if tfmode=="Custom":
            r=r[(r.index>=pd.Timestamp(cstart))&(r.index<=pd.Timestamp(cend))]
        else:
            r=r.tail(n)
        if not r.empty: series[lbl]=r
    if not series:
        st.warning("No data for that selection — widen the range or frequency."); return
    exp=pd.concat({lbl:r for lbl,r in series.items()}, axis=1)
    exp.index=_plab(exp.index); exp.index.name="Period"
    if ctype=="Bars":
        fig=go.Figure()
        for i,(lbl,r) in enumerate(series.items()):
            fig.add_trace(go.Bar(x=_plab(r.index), y=r.values, name=lbl,
                                 marker_color=PALETTE[i%len(PALETTE)]))
        fig.update_layout(barmode="group"); fig.add_hline(y=0,line=dict(color=TEXT3,dash="dash"))
        base_layout(fig,f"{freq} returns — comparison","%",h=440)
        fig.update_xaxes(title=("Month" if freq=="Monthly" else freq[:-2]))
        st.plotly_chart(fig, use_container_width=True, key=k+"_chart")
        st.caption("Grouped periodic returns per asset (% change of the period-end price).")
        pr_caption([(lbl,chosen[lbl]) for lbl in series])
        mrow=st.columns(min(len(series),4) or 1)
        for i,(lbl,r) in enumerate(series.items()):
            mrow[i%len(mrow)].metric(lbl, f"{float(r.iloc[-1]):+.2f}%",
                help=f"latest {freq.lower()} return · mean {float(r.mean()):+.2f}% over {len(r)} periods")
        dl(exp.reset_index(), "Export periodic returns", f"JAWS_periodic_{freq.lower()}.xlsx", k+"_dl")
        return
    # ── Scatter: returns of Y asset(s) vs an X asset (traditional X–Y) ──
    if len(series)<2:
        st.info("Pick **two or more** assets for an X–Y scatter (one on each axis)."); return
    from scipy import stats as _stats
    sc1,sc2,sc3,sc4=st.columns([1.3,1.9,0.9,0.9])
    xasset=sc1.selectbox("X axis asset", list(series), key=k+"_xa")
    _yopts=[l for l in series if l!=xasset]
    ys=sc2.multiselect("Y axis asset(s)", _yopts, default=_yopts[:1] or _yopts, key=k+"_ya")
    fitline=sc3.checkbox("Fit line + p-value", value=True, key=k+"_fit")
    show_eq=sc4.checkbox("Equation on chart", value=True, key=k+"_eq", disabled=not fitline)
    if not ys:
        st.info("Choose at least one Y asset."); return
    xr=series[xasset]; fig=go.Figure(); statrows=[]; eqs=[]
    for i,yl in enumerate(ys):
        col=PALETTE[i%len(PALETTE)]
        pair=pd.concat([xr.rename("x"),series[yl].rename("y")],axis=1,join="inner").dropna()
        if len(pair)<3: continue
        xv=pair["x"].values; yv=pair["y"].values
        fig.add_trace(go.Scatter(x=xv,y=yv,mode="markers",name=yl,
            marker=dict(size=7,color=col,opacity=0.8)))
        fig.add_trace(go.Scatter(x=[float(xv.mean())],y=[float(yv.mean())],mode="markers",
            showlegend=False,hovertext=f"{yl} mean ({float(xv.mean()):+.2f}, {float(yv.mean()):+.2f})",
            hoverinfo="text",marker=dict(size=15,color=col,symbol="diamond",line=dict(color="#fff",width=1.5))))
        fig.add_trace(go.Scatter(x=[float(xv[-1])],y=[float(yv[-1])],mode="markers",
            showlegend=False,hovertext=f"{yl} latest ({float(xv[-1]):+.2f}, {float(yv[-1]):+.2f})",
            hoverinfo="text",marker=dict(size=17,color="#ffffff",line=dict(color=col,width=3))))
        if fitline:
            lr=_stats.linregress(xv,yv)
            xln=np.array([xv.min(),xv.max()])
            fig.add_trace(go.Scatter(x=xln,y=lr.intercept+lr.slope*xln,mode="lines",
                line=dict(color=col,width=2),showlegend=False,
                hovertext=f"{yl}: β={lr.slope:.2f}, r²={lr.rvalue**2:.2f}, p={lr.pvalue:.3g}",hoverinfo="text"))
            statrows.append({"Y vs X":f"{yl} vs {xasset}","n":len(pair),"Slope β":round(float(lr.slope),3),
                "Corr r":round(float(lr.rvalue),3),"R²":round(float(lr.rvalue**2),3),
                "p-value":float(lr.pvalue),"Intercept":round(float(lr.intercept),3)})
            eqs.append((yl,col,float(lr.slope),float(lr.intercept),float(lr.rvalue**2),float(lr.pvalue)))
    fig.add_hline(y=0,line=dict(color=TEXT3,dash="dot")); fig.add_vline(x=0,line=dict(color=TEXT3,dash="dot"))
    base_layout(fig,f"{freq} returns — {', '.join(ys)} vs {xasset}","%",h=460)
    fig.update_xaxes(title=f"{xasset} — {freq.lower()} return (%)")
    _ylab=(ys[0] if len(ys)==1 else " · ".join(ys))
    fig.update_yaxes(title=f"{_ylab} — {freq.lower()} return (%)")
    # Optional in-chart regression equation(s), one line per Y series.
    if show_eq and fitline and eqs:
        for j,(yl,col,b,a,r2,pv) in enumerate(eqs):
            txt=(f"{yl}: y = {b:.2f}x {'+' if a>=0 else '−'} {abs(a):.2f}"
                 f"   R²={r2:.2f}, p={pv:.2g}")
            fig.add_annotation(xref="paper",yref="paper",x=0.015,y=0.985-j*0.062,xanchor="left",
                yanchor="top",text=txt,showarrow=False,align="left",
                font=dict(size=11,color=col),bgcolor="rgba(13,17,23,0.72)",
                bordercolor=col,borderwidth=1,borderpad=3)
    st.plotly_chart(fig, use_container_width=True, key=k+"_chart")
    st.caption("Traditional X–Y scatter of **paired periodic returns** (each dot = one common period). "
               "Per-asset color; the big **◇ diamond** = the (mean X, mean Y) point and the big **◯ ringed dot** "
               "= the latest common period. With **Fit line** on, each Y gets an OLS line and a **p-value** "
               "(H₀: no relationship — p < 0.05 ≈ statistically significant).")
    if statrows:
        hh=["Y vs X","n","Slope β","Corr r","R²","p-value","Intercept"]
        h='<div class="tbl-wrap"><table class="jaws"><tr>'+"".join(f"<th>{c}</th>" for c in hh)+"</tr>"
        for r in statrows:
            pc=GREEN if r["p-value"]<0.05 else (YELLOW if r["p-value"]<0.10 else TEXT2)
            h+=(f"<tr><td style='text-align:left'>{r['Y vs X']}</td><td>{r['n']}</td>"
                f"<td>{r['Slope β']:+.3f}</td><td>{r['Corr r']:+.3f}</td><td>{r['R²']:.3f}</td>"
                f"<td style='color:{pc}'>{r['p-value']:.4f}</td><td>{r['Intercept']:+.3f}</td></tr>")
        st.markdown(h+"</table></div>", unsafe_allow_html=True)
    dl(exp.reset_index(), "Export periodic returns", f"JAWS_periodic_{freq.lower()}.xlsx", k+"_dl")

def panel_outperf(k):
    """Outperformance of series A vs series B — rolling excess return or cumulative
    relative performance, with average/±2σ bands, rolling window, and full-period control."""
    chosen=ticker_picker(k, ["S&P 500","NASDAQ"])
    labels=list(chosen.keys())
    if len(labels)<2:
        st.info("Pick **two** series above. The **first** is A (target), the **second** is B "
                "(benchmark). Outperformance = A − B."); return
    if len(labels)>2:
        st.caption(f"Using the first two: **A = {labels[0]}**, **B = {labels[1]}** (others ignored).")
    A,B=labels[0],labels[1]; symA,symB=chosen[A],chosen[B]
    c1,c2,c3=st.columns([2,1,1])
    per=c1.select_slider("Period",list(_PER_START)+["Custom"],value="5Y",key=k+"_per")
    if per=="Custom":
        d1,d2=st.columns(2)
        cstart=d1.date_input("Start", value=date.today()-relativedelta(years=5),
                             min_value=date(1900,1,1), key=k+"_cs")
        cend=d2.date_input("End", value=date.today(), key=k+"_ce")
    else:
        cstart=_PER_START[per](); cend=date.today()
    basis=c2.radio("Basis",["Rolling","Cumulative"],horizontal=True,key=k+"_basis",
                   help="Rolling = A's window return minus B's. Cumulative = growth of A "
                        "relative to B since the start of the period.")
    fmode=c3.radio("Frequency",["Auto","Daily","Monthly"],horizontal=True,key=k+"_fm")
    sA=md_return_history(symA, start=cstart.strftime("%Y-%m-%d"))
    sB=md_return_history(symB, start=cstart.strftime("%Y-%m-%d"))
    if sA is None or sA.empty or sB is None or sB.empty:
        st.warning("One of the series returned no data for this range."); return
    sA=sA[sA.index<=pd.Timestamp(cend)]; sB=sB[sB.index<=pd.Timestamp(cend)]
    use_monthly,note=_resolve_freq(fmode,[sA,sB])
    if use_monthly:
        sA=sA.resample("ME").last().dropna(); sB=sB.resample("ME").last().dropna()
    df=pd.concat([sA.rename("a"),sB.rename("b")],axis=1,join="inner").dropna()
    if len(df)<3:
        st.warning("Not enough overlapping data between the two series for this range."); return
    b1,b2=st.columns(2)
    show_avg=b1.checkbox("Show average", value=True, key=k+"_avg")
    show_sd=b2.checkbox("Show ±2σ bands", value=True, key=k+"_sd")
    fig=go.Figure()
    if basis=="Rolling":
        wc=st.columns([1,3])[0]
        if use_monthly:
            win=int(wc.number_input("Rolling window (months)",min_value=1,max_value=60,value=6,step=1,key=k+"_wm")); unit="month"
        else:
            win=int(wc.number_input("Rolling window (days)",min_value=5,max_value=756,value=63,step=1,key=k+"_wd")); unit="day"
        out=((df["a"].pct_change(win)-df["b"].pct_change(win)).dropna())*100
        if out.empty: st.warning("Window too long for the selected period."); return
        ttl=f"Rolling {win}-{unit} outperformance · {A} − {B} (now {out.iloc[-1]:+.1f}%)"
    else:
        rel=((df["a"]/float(df["a"].iloc[0]))/(df["b"]/float(df["b"].iloc[0]))-1.0)*100
        out=rel.dropna()
        ttl=f"Cumulative outperformance · {A} vs {B} (now {out.iloc[-1]:+.1f}%)"
    col=GREEN if out.iloc[-1]>=0 else RED
    fig.add_trace(go.Scatter(x=out.index,y=out.values,mode="lines",name=f"{A} − {B}",
        line=dict(color=col,width=1.8),fill="tozeroy",
        fillcolor="rgba(63,185,80,0.10)" if out.iloc[-1]>=0 else "rgba(248,81,73,0.10)"))
    fig.add_hline(y=0,line=dict(color=TEXT3,dash="dash"))
    add_stat_bands(fig, out.values, ACCENT, f"{A}−{B}", show_avg, show_sd)
    add_today_marker(fig, out)
    yr=yaxis_range_controls(k); fig=base_layout(fig,ttl,"%",h=440); apply_yrange(fig,yr)
    st.plotly_chart(fig,use_container_width=True,key=k+"_chart")
    st.caption(("Positive = A outperforming B. " )+(note or
               "Rolling = difference in trailing-window returns; Cumulative = relative growth since period start."))
    pr_caption([(A,symA),(B,symB)])
    ex=pd.DataFrame({"Date":out.index,f"{A} - {B} (%)":out.values})
    dl(ex,"Export","JAWS_outperformance.xlsx",k+"_dl")

def panel_vix_term(k):
    v=vix_term()
    if v.get("error") or not v["points"]:
        st.warning(f"VIX term structure unavailable: {v.get('error')}"); return
    pts=v["points"]
    fig=go.Figure()
    _vy=[x for *_,x in pts]
    fig.add_trace(go.Scatter(x=[d for _,d,_ in pts], y=_vy,
        mode="lines+markers+text", text=[f"{x:.1f}" for *_,x in pts], textposition="top center",
        textfont=dict(size=10,color=TEXT1), cliponaxis=False, line=dict(color=ACCENT,width=2.4),
        marker=dict(size=8), name="Vol (annualized %)"))
    fig.update_xaxes(tickvals=[d for _,d,_ in pts], ticktext=[l.split()[0] for l,_,_ in pts])
    slope=pts[-1][2]-pts[0][2]
    shape="contango — calm now, more vol priced further out" if slope>0 else "backwardation — near-term stress"
    _sp=(max(_vy)-min(_vy)) or 1.0
    fig=base_layout(fig,f"VIX term structure · {v['as_of']}","",h=310)
    _lo, _hi = min(_vy)-0.10*_sp, max(_vy)+0.22*_sp
    fig.update_yaxes(range=[_lo, _hi],
                     tickmode="linear", tick0=0, dtick=(_nice_dtick(_hi-_lo, target=8) or 1))
    st.plotly_chart(fig, use_container_width=True, key=k+"_chart")
    st.caption(f"Shape: **{shape}**. Constant-maturity CBOE vol indices (free, no futures license). "
               "Upward = contango (roll cost for long vol); inverted = near-term stress. "
               "Slope history is in the *Term-Structure Steepness* section below.")
    dl(pd.DataFrame([{"Label":l,"Maturity_days":d,"Vol":x} for l,d,x in pts]),
       "Export","JAWS_vix_term.xlsx",k+"_dl")

# Term-structure steepness measures with clean free history (vol via CBOE, rates via FRED)
_STEEP={
    "VIX − VIX3M (30d vs 3m vol)":   ("vix","VIX","VIX3M","vol pts","below 0 = contango/calm · above = inverted/stress"),
    "VIX3M − VIX6M (3m vs 6m vol)":  ("vix","VIX3M","VIX6M","vol pts","term-structure slope further out"),
    "VIX9D − VIX (9d vs 30d vol)":   ("vix","VIX9D","VIX","vol pts","very front-end vol kink"),
    "Treasury 10Y − 2Y (2s10s)":     ("fred","T10Y2Y","","%","below 0 = inverted curve (recession signal)"),
    "Treasury 10Y − 3M":             ("fred","T10Y3M","","%","below 0 = inverted vs bills"),
    "Treasury 30Y − 5Y":             ("fdiff","DGS30","DGS5","%","long-end steepness"),
}
@st.cache_data(ttl=1800, show_spinner=False)
def _fred_series(sid):
    import fi_spreads as fs
    d,v=fs._fred_fetch_all(sid)
    return None if not d else pd.Series(v, index=pd.to_datetime(d)).sort_index()

def panel_steepness(k):
    name=st.selectbox("Measure", list(_STEEP), key=k+"_sel")
    kind,a,b,unit,note=_STEEP[name]
    c1,c2,c3=st.columns([1.6,1,1])
    yrs=c1.select_slider("Lookback (years)",[1,2,3,5,10,20],value=5,key=k+"_yr")
    show_avg=c2.checkbox("Avg", value=True, key=k+"_avg")
    show_sd=c3.checkbox("±2σ", value=True, key=k+"_sd")
    try:
        if kind=="vix":
            sa=pd.Series(dict(vix_hist(a))); sb=pd.Series(dict(vix_hist(b)))
            sa.index=pd.to_datetime(sa.index); sb.index=pd.to_datetime(sb.index)
            d=pd.concat([sa.rename("a"),sb.rename("b")],axis=1,join="inner").dropna()
            spr=(d["a"]-d["b"])
        elif kind=="fred":
            spr=_fred_series(a)
        else:  # fdiff
            sa=_fred_series(a); sb=_fred_series(b)
            d=pd.concat([sa.rename("a"),sb.rename("b")],axis=1,join="inner").dropna()
            spr=(d["a"]-d["b"])
    except Exception as e:
        st.warning(f"Data unavailable: {e}"); return
    if spr is None or spr.dropna().empty:
        st.warning("No data for this measure right now."); return
    spr=spr.dropna(); cutoff=pd.Timestamp(datetime.today()-relativedelta(years=yrs))
    lo,hi=date_window(k,cutoff); spr=spr[(spr.index>=lo)&(spr.index<=hi)]
    if spr.empty: st.warning("No data in that lookback."); return
    cur=float(spr.iloc[-1]); mu=float(spr.mean()); sd=float(spr.std())
    z=(cur-mu)/sd if sd>1e-9 else None
    fig=go.Figure()
    fig.add_trace(go.Scatter(x=spr.index,y=spr.values,mode="lines",line=dict(color=ACCENT,width=1.7),name=name))
    fig.add_hline(y=0,line=dict(color=TEXT3,dash="dash"))
    add_stat_bands(fig, spr.values, BLUE, name, show_avg, show_sd)
    add_today_marker(fig, spr)
    yr=yaxis_range_controls(k); fig=base_layout(fig,f"{name} · now {cur:+.2f} {unit}","",h=440); apply_yrange(fig,yr)
    st.plotly_chart(fig, use_container_width=True, key=k+"_chart")
    m=st.columns(4)
    m[0].metric("Current", f"{cur:+.2f}")
    m[1].metric("Average", f"{mu:+.2f}")
    m[2].metric("Std dev", f"{sd:.2f}")
    m[3].metric("Z-score", f"{z:+.2f}" if z is not None else "—",
                help="Rich/cheap vs own history: >0 = steeper/wider than average.")
    st.caption(f"{note}. Vol slopes use CBOE constant-maturity indices; rate slopes use FRED. "
               "Positive z = curve steeper (or spread wider) than its own history.")
    dl(pd.DataFrame({"Date":spr.index, name:spr.values}),"Export","JAWS_steepness.xlsx",k+"_dl")

def panel_energy_curve(k):
    import futures_data as fx
    opts=list(fx.CURVE_PRODUCTS.keys())
    sel=st.multiselect("Futures", opts, default=["WTI Crude ($/bbl)"], key=k+"_sel")
    c2,c3=st.columns([2,1])
    n=int(c2.select_slider("Months out",[6,9,12,18,24],value=12,key=k+"_n"))
    dual=c3.checkbox("Right axis (2nd)", value=False, key=k+"_dual",
                     help="Plot the second selected contract on a separate right-hand axis "
                          "(useful when two markets have very different price scales).")
    if not sel:
        st.info("Pick one or more futures to plot the curve."); return
    curves=commodity_curves(tuple(sel), n)
    fig=go.Figure(); valid=[]
    for i,p in enumerate(sel):
        pts=(curves.get(p) or {}).get("points") or []
        if len(pts)<2: continue
        onR = dual and len(valid)==1          # second plotted series → right axis
        valid.append(p)
        fig.add_trace(go.Scatter(x=[l for l,_ in pts], y=[v for _,v in pts], mode="lines+markers",
            name=p+(" (R)" if onR else ""), line=dict(color=PALETTE[i%len(PALETTE)],width=2),
            marker=dict(size=6), yaxis="y2" if onR else "y"))
    if not valid:
        st.warning("No contract data returned right now — hit ↻ Refresh."); return
    base_layout(fig,"Futures curves","",h=340)
    if dual and len(valid)>=2:
        fig.update_layout(yaxis2=dict(overlaying="y", side="right", gridcolor=BORDER,
                                      color=TEXT1, tickfont=dict(color=TEXT1)))
    st.plotly_chart(fig, use_container_width=True, key=k+"_chart")
    cols=st.columns(len(valid))
    for i,p in enumerate(valid):
        ry=curves[p]["roll_yield_pct"]
        cols[i].metric(f"{p.split('(')[0].strip()} roll yld",
                       f"{ry:+.1f}%" if ry is not None else "—",
                       help="Annualized front-to-next. Positive = backwardation (roll gain for a long); "
                            "negative = contango (roll drag).")
    st.caption("Curve = successive listed expiries (front → deferred; equity-index & Treasury futures are "
               "quarterly). Downward = backwardation (positive roll yield); upward = contango (negative). "
               "For financial futures the roll yield is the annualized calendar carry (financing − dividends "
               "for equities; rate differential for FX). Prices via Yahoo (delayed).")
    rows=[]
    for p in valid:
        for l,v in curves[p]["points"]: rows.append({"Product":p,"Contract":l,"Price":v})
    dl(pd.DataFrame(rows),"Export","JAWS_futures_curves.xlsx",k+"_dl")
    # Equity index futures-vs-spot basis (annualized implied carry = financing − dividends)
    eq={"S&P 500 E-mini (ES)":"^GSPC","Nasdaq-100 E-mini (NQ)":"^IXIC",
        "Dow E-mini (YM)":"^DJI","Russell 2000 E-mini (RTY)":"^RUT"}
    eqsel=[p for p in valid if p in eq]
    if eqsel:
        st.markdown("**Equity futures basis vs cash index** (annualized implied carry)")
        bc=st.columns(len(eqsel))
        for i,p in enumerate(eqsel):
            pts=curves[p]["points"]; F=pts[0][1]; lbl=pts[0][0]
            spot=md_history(eq[p]);
            if spot is None or spot.empty: continue
            s0=float(spot.iloc[-1]); dte=_days_to_expiry(lbl)
            basis=(F/s0-1.0)*(365.0/max(dte,1))*100 if s0 else None
            bc[i].metric(f"{p.split('(')[0].strip()} basis",
                         f"{basis:+.2f}%" if basis is not None else "—",
                         help=f"Front {lbl} future {F:,.0f} vs spot {s0:,.0f}, annualized over ~{dte}d. "
                              "Positive = futures rich (financing > dividends).")

def _days_to_expiry(mon_label):
    """Approx calendar days to a quarterly contract's 3rd-Friday expiry from its 'Mon YY' label."""
    try:
        mon=["Jan","Feb","Mar","Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec"].index(mon_label[:3])+1
        yr=2000+int(mon_label[-2:])
        d=date(yr,mon,1)
        # first Friday, then +14 for the 3rd Friday
        first_fri=1+((4-d.weekday())%7)
        exp=date(yr,mon,first_fri+14)
        return max((exp-date.today()).days,1)
    except Exception:
        return 30

def panel_commodity_spreads(k):
    legs_defs={
        "Brent − WTI ($/bbl)":            (["BZ=F","CL=F"], lambda r: r["BZ=F"]-r["CL=F"], "$/bbl"),
        "3-2-1 Crack ($/bbl)":            (["RB=F","HO=F","CL=F"],
                                           lambda r:(2*r["RB=F"]*42+r["HO=F"]*42-3*r["CL=F"])/3, "$/bbl"),
        "Gasoline Crack (RBOB−WTI)":      (["RB=F","CL=F"], lambda r: r["RB=F"]*42-r["CL=F"], "$/bbl"),
        "Distillate Crack (HO−WTI)":      (["HO=F","CL=F"], lambda r: r["HO=F"]*42-r["CL=F"], "$/bbl"),
        "Soybean Crush ($/bu)":           (["ZM=F","ZL=F","ZS=F"],
                                           lambda r: r["ZM=F"]*0.022+11*r["ZL=F"]/100-r["ZS=F"]/100, "$/bu"),
        "Gold / Silver ratio":            (["GC=F","SI=F"], lambda r: r["GC=F"]/r["SI=F"], "ratio"),
        "Corn / Wheat ratio":             (["ZC=F","ZW=F"], lambda r: r["ZC=F"]/r["ZW=F"], "ratio"),
        "Soybean / Corn ratio":           (["ZS=F","ZC=F"], lambda r: r["ZS=F"]/r["ZC=F"], "ratio"),
    }
    name=st.selectbox("Spread / ratio", list(legs_defs), key=k+"_sel")
    legs,fn,unit=legs_defs[name]
    c1,c2,c3=st.columns([1.4,1,1])
    yrs=c1.select_slider("Lookback (years)",[1,2,3,5,10],value=3,key=k+"_yr")
    show_avg=c2.checkbox("Avg", value=True, key=k+"_avg")
    show_sd=c3.checkbox("±2σ", value=True, key=k+"_sd")
    ser={}
    for s in legs:
        h=md_history(s)
        if h is None or h.empty:
            st.warning(f"Leg {s} unavailable right now — hit ↻ Refresh."); return
        ser[s]=h
    df=pd.concat([ser[s].rename(s) for s in legs],axis=1,join="inner").sort_index().dropna()
    spr=fn(df).dropna()
    cutoff=pd.Timestamp(datetime.today()-relativedelta(years=yrs)); lo,hi=date_window(k,cutoff)
    spr=spr[(spr.index>=lo)&(spr.index<=hi)]
    if spr.empty:
        st.warning("No overlapping history for that lookback."); return
    cur=float(spr.iloc[-1]); mu=float(spr.mean()); sd=float(spr.std())
    z=(cur-mu)/sd if sd>1e-9 else None
    fig=go.Figure()
    fig.add_trace(go.Scatter(x=spr.index,y=spr.values,mode="lines",line=dict(color=ACCENT,width=1.7),name=name))
    add_stat_bands(fig, spr.values, BLUE, name, show_avg, show_sd)
    add_today_marker(fig, spr)
    yr=yaxis_range_controls(k); fig=base_layout(fig,f"{name} · now {cur:,.2f} {unit}","",h=440); apply_yrange(fig,yr)
    st.plotly_chart(fig, use_container_width=True, key=k+"_chart")
    m=st.columns(4)
    m[0].metric("Current", f"{cur:,.2f}")
    m[1].metric("Average", f"{mu:,.2f}")
    m[2].metric("Std dev", f"{sd:,.2f}")
    m[3].metric("Z-score", f"{z:+.2f}" if z is not None else "—",
                help="Rich/cheap vs own history: >0 = wide/expensive, <0 = narrow/cheap.")
    st.caption("Crack = product value − crude (product $/gal × 42 → $/bbl); 3-2-1 = (2·gasoline + 1·distillate "
               "− 3·crude)/3. Crush ($/bu) = meal×0.022 + oil×11¢ − soybeans. Built from continuous front "
               "contracts (Yahoo, delayed) — absolute levels carry some roll-timing basis, so the **z-score** "
               "(rich vs cheap vs history) is the primary read.")
    dl(pd.DataFrame({"Date":spr.index, name:spr.values}),"Export","JAWS_commodity_spread.xlsx",k+"_dl")

def panel_fed(k):
    import futures_data as fx
    rp=rate_path()
    if not rp.get("error") and rp["points"]:
        fig=go.Figure()
        _yv=[val for *_,val in rp["points"]]+([rp["effr"]] if rp["effr"] is not None else [])
        fig.add_trace(go.Scatter(x=[y for _,y,_ in rp["points"]], y=[val for *_,val in rp["points"]],
            mode="lines+markers+text", text=[f"{val:.2f}" for *_,val in rp["points"]],
            textposition="top center", textfont=dict(size=10,color=TEXT1), cliponaxis=False,
            line=dict(color=ACCENT,width=2.2), marker=dict(size=8), name="Implied avg rate"))
        if rp["effr"] is not None:
            fig.add_hline(y=rp["effr"], line=dict(color=TEXT3,dash="dash"),
                          annotation_text=f"current EFFR {rp['effr']:.2f}%")
        fig.update_xaxes(tickvals=[y for _,y,_ in rp["points"]], ticktext=[l for l,_,_ in rp["points"]])
        _sp=(max(_yv)-min(_yv)) or 0.5
        fig=base_layout(fig,f"Market-implied expected rate path · as of {rp['as_of']}","%",h=290)
        fig.update_yaxes(range=[min(_yv)-0.10*_sp, max(_yv)+0.22*_sp])   # headroom for top labels
        st.plotly_chart(fig, use_container_width=True, key=k+"_path")
        st.caption("Approximation from the front Treasury curve + EFFR (embeds term/liquidity premium). "
                   "Shows expected direction — NOT true meeting-by-meeting probabilities.")
    st.divider()
    st.markdown("**Meeting-implied hike/cut probabilities — Fed Funds futures (ZQ)**")
    strip=zq_strip_auto(); src="CBOT 30-Day Fed Funds via Yahoo (delayed settlements)" if strip else None
    with st.expander("Override with a manually pasted ZQ strip (optional)"):
        st.caption("Leave blank to use the automatic feed. To override, paste CME settlements as "
                   "`YYYY-MM, price` or `ZQN26, price` (one per line).")
        paste=st.text_area("Pasted strip", key=k+"_paste", height=110, label_visibility="collapsed",
                           placeholder="2026-07, 96.37\n2026-08, 96.32\n2026-09, 96.27")
        rows=[]
        for ln in paste.splitlines():
            parts=[x.strip() for x in ln.replace("\t",",").split(",") if x.strip()]
            if len(parts)>=2: rows.append((parts[0],parts[1]))
        if rows:
            ov=fx.parse_zq_upload(rows)
            if ov: strip=ov; src="pasted strip"
    if not strip:
        st.caption("Fed Funds futures strip is unavailable right now — hit ↻ Refresh, or paste one above.")
    if strip:
        mp=fx.fedwatch_meeting_probs(strip)
        if not mp:
            st.caption("No upcoming FOMC meetings within the available futures horizon."); return
        def _pcell(v, color):
            return f"<td style='color:{TEXT3}'>—</td>" if v<=0 else f"<td style='color:{color}'>{v:.0f}%</td>"
        def _movetxt(bps):
            n=round(bps/25); u="hike" if n>0 else "cut"
            return "no change" if n==0 else f"{n:+d} {u}{'s' if abs(n)!=1 else ''}"
        start_rate=mp[0]["r_in"]; cum_modal=0
        hdr=["FOMC meeting","Implied rate in→out","Cut ≥25bp","Hold","Hike ≥25bp","Most likely (this mtg)",
             "Cum priced from now","Modal path from now"]
        h='<div class="tbl-wrap"><table class="jaws"><tr>'+"".join(f"<th>{c}</th>" for c in hdr)+"</tr>"
        for r in mp:
            p_cut=p_hold=p_hike=0.0
            for kk,vv in r["outcomes"].items():
                b=int(kk)
                if b<0: p_cut+=vv
                elif b>0: p_hike+=vv
                else: p_hold+=vv
            mlb=r["most_likely_bps"]; cum_modal+=mlb
            mlc=GREEN if mlb<0 else (RED if mlb>0 else TEXT2)
            mll="hold" if mlb==0 else (f"{mlb:+d}bp "+("cut" if mlb<0 else "hike"))
            cum_ev_bps=(r["r_out"]-start_rate)*100.0          # EV cumulative from current rate
            ce=GREEN if cum_ev_bps<-0.5 else (RED if cum_ev_bps>0.5 else TEXT2)
            cm=GREEN if cum_modal<0 else (RED if cum_modal>0 else TEXT2)
            h+=(f"<tr><td>{r['date']}</td><td>{r['r_in']:.2f} → {r['r_out']:.2f}%</td>"
                f"{_pcell(p_cut,GREEN)}<td>{p_hold:.0f}%</td>{_pcell(p_hike,RED)}"
                f"<td style='color:{mlc}'>{mll} @ {r['p_most']:.0f}%</td>"
                f"<td style='color:{ce}'>{cum_ev_bps:+.0f} bps <span style='color:{TEXT3}'>"
                f"({cum_ev_bps/25:+.1f}×25)</span></td>"
                f"<td style='color:{cm}'>{_movetxt(cum_modal)}</td></tr>")
        st.markdown(h+"</table></div>", unsafe_allow_html=True)
        # Headline reconciliation of the two views through the last meeting shown.
        _last=mp[-1]; _cev=(_last["r_out"]-start_rate)*100.0
        st.caption(f"Through **{_last['date']}**: markets price **{_cev:+.0f} bps** cumulatively "
                   f"(≈ {_cev/25:+.1f} × 25bp in *expected value*), but the single most-likely path is "
                   f"**{_movetxt(cum_modal)}**. The gap is why 'X bps priced' overstates the number of "
                   "*probable* moves — the EV sums fractional meeting probabilities, while the modal path "
                   "counts only the most-likely 25bp step at each meeting.")
        st.caption(f"Source: {src}. **Meeting-date-weighted FedWatch method**: each contract month's "
                   "implied average rate (100 − ZQ price) is split by the FOMC meeting day to solve the "
                   "expected post-meeting rate, then distributed over the nearest 25bp outcomes; rates "
                   "chain meeting-to-meeting. **Cum priced from now** = EV change from the current rate "
                   "(fractional); **Modal path** = running count of the most-likely 25bp move per meeting. "
                   "2027 dates are the Fed's tentative schedule.")
        _cm2=0; _exp=[]
        for r in mp:
            _cm2+=r["most_likely_bps"]
            _exp.append({"Meeting":r["date"],"Rate_in":r["r_in"],"Rate_out":r["r_out"],
                         "Meeting_change_bps":r["change_bps"],"Cum_priced_bps":round((r["r_out"]-start_rate)*100,1),
                         "Cum_priced_x25":round((r["r_out"]-start_rate)*100/25,2),
                         "MostLikely_bps":r["most_likely_bps"],"Modal_cum_bps":_cm2,"P_most":r["p_most"],
                         **{f"P({kk}bp)":vv for kk,vv in r["outcomes"].items()}})
        dl(pd.DataFrame(_exp),"Export","JAWS_fed_meeting_probs.xlsx",k+"_dl")

def panel_global_cb(k):
    """Global central-bank monitor: current policy rate (FRED, where timely) + market-implied
    hike/hold/cut odds captured from prediction markets. Self-populating — a bank's odds appear
    only when a contract exists (today usually just the Fed), filling in automatically otherwise."""
    import html as _html, datetime as _dt, futures_data as _fx, cb_meetings as _cbm
    cbs=cb_rate_markets()
    live=[c for c in cbs if c["contracts"]]
    _today=_dt.date.today()
    def _next_meet(cb):
        """(date, is_authoritative) of the next decision. Fed = official FOMC calendar;
        ECB/BoE/BoJ/BoC/RBA = official published calendars (cb_meetings); otherwise the
        earliest matched-contract resolution date (a market-derived proxy)."""
        if cb["tag"]=="Fed":
            for (yy,mm,dd) in _fx.FOMC_DATES:
                d=_dt.date(yy,mm,dd)
                if d>=_today: return d, True
        off=_cbm.next_meeting(cb["tag"], _today)
        if off: return off, True
        ds=[]
        for c in cb["contracts"]:
            try: ds.append(_dt.date.fromisoformat((c.get("end") or "")[:10]))
            except Exception: pass
        fut=[d for d in ds if d>=_today]
        return (min(fut) if fut else (min(ds) if ds else None)), False
    def _bar(cb):
        # mini stacked cut/hold/hike bar; None-safe
        seg=[("cut",cb["cut"],GREEN),("hold",cb["hold"],TEXT2),("hike",cb["hike"],RED)]
        tot=sum(v for _,v,_ in seg if v) or 0
        if tot<=0: return "<span style='color:%s'>—</span>"%TEXT3
        cells=""
        for nm,v,col in seg:
            if not v: continue
            cells+=(f"<span style='display:inline-block;height:11px;width:{v/tot*100:.0f}%;"
                    f"background:{col};' title='{nm} {v:.0f}%'></span>")
        return f"<span style='display:inline-block;width:120px;vertical-align:middle;border:1px solid {BORDER}'>{cells}</span>"
    per=["MTD","QTD","YTD","1Y","2Y","3Y"]
    hdr=["Central bank","Rate","As of"]+per+["Next decision","Cut","Hold","Hike","Implied move (mkt)"]
    h='<div class="tbl-wrap"><table class="jaws"><tr>'+"".join(f"<th>{c}</th>" for c in hdr)+"</tr>"
    def _pc(v,col):
        return f"<td style='color:{TEXT3}'>—</td>" if v is None else f"<td style='color:{col}'>{v:.0f}%</td>"
    def _bps(v):
        if v is None: return f"<td style='color:{TEXT3}'>—</td>"
        col=RED if v>0 else (GREEN if v<0 else TEXT3)
        return f"<td style='color:{col}'>{v:+d}</td>" if v else f"<td style='color:{TEXT3}'>0</td>"
    exp_rates=[]
    for cb in cbs:
        rate="—"; asofs=""; moves={p:None for p in per}
        if cb.get("area"):
            s=cb_rate_series(cb["area"]); cur,asof,mv=cb_rate_moves(s)
            if cur is not None:
                rate=f"{cur:.2f}%"; asofs=str(asof.date()); moves=mv
        has=bool(cb["contracts"])
        best=None
        if has:
            cand=[(nm,cb[nm]) for nm in ("cut","hold","hike") if cb[nm] is not None]
            if cand: best=max(cand,key=lambda x:x[1])
        if best:
            bc={"cut":GREEN,"hold":TEXT2,"hike":RED}[best[0]]
            move=f"<span style='color:{bc}'>{best[0]} {best[1]:.0f}%</span>  {_bar(cb)}"
        else:
            move=f"<span style='color:{TEXT3}'>no live market</span>"
        rlbl=cb.get("rate_label") or ""
        nm_disp=(f"{cb['name']} <span style='color:{TEXT3}'>({cb['tag']})</span>"
                 + (f"<br><span style='color:{TEXT3};font-size:10px'>{rlbl}</span>" if rlbl else ""))
        nd,auth=_next_meet(cb); nd_iso=""
        if nd:
            nd_iso=nd.isoformat(); days=(nd-_today).days
            dtxt=("today" if days==0 else (f"in {days}d" if days>0 else f"{-days}d ago"))
            star="" if auth else " *"
            ndcell=(f"<td><span style='color:{TEXT1}'>{nd_iso}</span>"
                    f"<br><span style='color:{ACCENT};font-size:11px'>{dtxt}{star}</span></td>")
        else:
            ndcell=f"<td style='color:{TEXT3}'>—</td>"
        h+=(f"<tr><td style='text-align:left'>{nm_disp}</td><td>{rate}</td>"
            f"<td style='color:{TEXT3};font-size:11px'>{asofs or '—'}</td>"
            +"".join(_bps(moves[p]) for p in per)+ndcell
            +f"{_pc(cb['cut'],GREEN)}{_pc(cb['hold'],TEXT2)}{_pc(cb['hike'],RED)}<td>{move}</td></tr>")
        exp_rates.append({"Bank":cb["name"],"Tag":cb["tag"],"Rate_label":rlbl,"Rate_pct":rate,
                          "As_of":asofs,**{f"d{p}_bps":moves[p] for p in per},"Next_decision":nd_iso,
                          "Cut_pct":cb["cut"],"Hold_pct":cb["hold"],"Hike_pct":cb["hike"]})
    st.markdown(h+"</table></div>", unsafe_allow_html=True)
    st.caption("**Rate** = current policy rate from the **BIS** central-bank policy-rate dataset (daily, one "
               "consistent source for all banks — Fed target midpoint, ECB deposit rate, BoE Bank Rate, BoJ call "
               "rate, BoC overnight target, RBA cash rate, SNB policy rate). **MTD…3Y** = change in the policy "
               "rate over that trailing window, in **bps** (red = net hikes, green = net cuts). "
               "**Cut / Hold / Hike** = market-implied odds aggregated from Polymarket + Kalshi "
               "rate-decision contracts. **Next decision** = the bank's official scheduled decision date "
               "(Fed FOMC calendar + ECB/BoE/BoJ/BoC/RBA published calendars); a **\\*** marks a date derived "
               "from a prediction-market contract instead (used only where no official calendar is loaded). "
               "**Self-populating**: a bank's odds appear only once contracts exist — today usually just the Fed; "
               "others fill in automatically as markets list them. For the precise Fed meeting path, see the "
               "Fed Rate Expectations panel (Fed Funds futures).")
    dl(pd.DataFrame(exp_rates),"Export CB rate table","JAWS_global_cb_rates.xlsx",k+"_ratedl")
    # Transparency: list the matched contracts feeding the odds.
    if live:
        with st.expander("Matched rate-decision contracts (the markets behind the odds)"):
            lh=["Bank","Dir","Prob","Contract","Src","Ends"]
            lt='<div class="tbl-wrap"><table class="jaws"><tr>'+"".join(f"<th>{c}</th>" for c in lh)+"</tr>"
            for cb in live:
                for c in cb["contracts"]:
                    dcol={"hike":RED,"cut":GREEN,"hold":TEXT2}.get(c["move"],TEXT3)
                    q=_html.escape(c["question"][:70])
                    lt+=(f"<tr><td>{cb['tag']}</td><td style='color:{dcol}'>{c['move'] or '?'}</td>"
                         f"<td>{c['prob']:.1f}%</td><td style='text-align:left'>{q}</td>"
                         f"<td style='color:{TEXT3}'>{c['source']}</td>"
                         f"<td style='color:{TEXT3};font-size:11px'>{c['end'] or '—'}</td></tr>")
            st.markdown(lt+"</table></div>", unsafe_allow_html=True)
        _exp=[{"Bank":cb["name"],"Tag":cb["tag"],"Direction":c["move"],"Prob_pct":c["prob"],
               "Contract":c["question"],"Source":c["source"],"Ends":c["end"],"URL":c["url"]}
              for cb in live for c in cb["contracts"]]
        dl(pd.DataFrame(_exp),"Export CB rate-market odds","JAWS_global_cb_odds.xlsx",k+"_dl")
    else:
        st.caption("No central-bank rate-decision contracts are live on the feeds right now.")

def panel_prediction(k):
    import prediction_markets as pmkt
    c1,c2=st.columns(2)
    srcs=c1.multiselect("Sources",["Polymarket","Kalshi"],default=["Polymarket","Kalshi"],key=k+"_src")
    tops=c2.multiselect("Topics",list(pmkt.TOPICS.keys()),default=list(pmkt.TOPICS.keys()),key=k+"_top")
    if not srcs or not tops:
        st.info("Pick at least one source and topic."); return
    with st.spinner("Fetching prediction markets…"):
        rows=prediction_markets_data(tuple(srcs), tuple(tops))
    if not rows:
        st.info("No matching markets right now — try Refresh."); return
    rows=rows[:40]
    import html as _html
    hdr=["Implied","Contract","Topic","Src","24h Vol","Closes"]
    h='<div class="tbl-wrap"><table class="jaws"><tr>'+"".join(f"<th>{c}</th>" for c in hdr)+"</tr>"
    for r in rows:
        p=r["prob"]; pc=GREEN if p>=50 else TEXT1
        oc=f" · {r['outcome']}" if r["outcome"] not in ("Yes","top") else ""
        q=r["question"]; q=(q[:150].rstrip()+"…") if len(q)>150 else q
        q=_html.escape(q)
        h+=(f"<tr><td style='color:{pc};font-weight:700'>{p:.0f}%</td>"
            f"<td style='text-align:left;white-space:normal;min-width:240px;max-width:540px'>"
            f"<a href='{r['url']}' target='_blank' style='color:{TEXT1};text-decoration:none'>"
            f"{q}</a><span style='color:{TEXT3}'>{_html.escape(oc)}</span></td>"
            f"<td style='color:{TEXT3}'>{r['topic']}</td>"
            f"<td style='color:{_src_color(r['source'])}'>{r['source']}</td>"
            f"<td>{r['vol24']:,.0f}</td>"
            f"<td style='color:{TEXT3}'>{r['end']}</td></tr>")
    st.markdown(h+"</table></div>", unsafe_allow_html=True)
    st.caption("Market-implied probabilities (real-money crowd pricing), **not forecasts**. Polymarket = "
               "'Yes'/top-outcome price; Kalshi = last/mid price. Sorted by 24h volume. 24h Vol units differ "
               "by source (Polymarket ≈ USD, Kalshi = contracts). Click a contract to open it. Public APIs.")
    dl(pd.DataFrame(rows),"Export","JAWS_prediction_markets.xlsx",k+"_dl")

def _holdings_table(sym, subtitle, n=10):
    import html as _html
    rows=etf_top_holdings(sym)
    if not rows:
        st.caption(f"{sym} holdings unavailable right now."); return
    st.markdown(f"**{subtitle}** · <span style='color:{TEXT3};font-size:12px'>{sym}</span>",
                unsafe_allow_html=True)
    hdr=["#","Ticker","Name","Wgt%"]
    h='<div class="tbl-wrap"><table class="jaws"><tr>'+"".join(f"<th>{c}</th>" for c in hdr)+"</tr>"
    for i,(tk,nm,w) in enumerate(rows[:n],1):
        h+=(f"<tr><td style='color:{TEXT3}'>{i}</td><td>{_html.escape(tk)}</td>"
            f"<td style='text-align:left;white-space:normal;max-width:230px'>{_html.escape(nm)}</td>"
            f"<td>{w*100:.1f}%</td></tr>")
    st.markdown(h+"</table></div>", unsafe_allow_html=True)

_EQFIN={"S&P 500 (ES)":("S&P 500 E-mini (ES)","^GSPC","SPY","ES=F"),
        "Nasdaq-100 (NQ)":("Nasdaq-100 E-mini (NQ)","^IXIC","QQQ","NQ=F"),
        "Dow (YM)":("Dow E-mini (YM)","^DJI","DIA","YM=F"),
        "Russell 2000 (RTY)":("Russell 2000 E-mini (RTY)","^RUT","IWM","RTY=F")}

def _days_to_next_q(d):
    """Calendar days from date d to the next quarterly (Mar/Jun/Sep/Dec) 3rd-Friday expiry."""
    cands=[]
    for y in (d.year, d.year+1):
        for m in (3,6,9,12):
            first=date(y,m,1); ff=1+((4-first.weekday())%7); cands.append(date(y,m,ff+14))
    fut=[e for e in cands if e>=d]
    return (min(fut)-d).days if fut else None

@st.cache_data(ttl=1800, show_spinner=False)
def eq_financing_series(fut_sym, spot_sym, div_etf, yrs):
    """Historical implied financing spread over SOFR (bps) from the continuous front
    future vs cash index, using days to the next quarterly expiry for annualization."""
    import fi_spreads as fs
    fut=md_history(fut_sym); spot=md_history(spot_sym)
    if fut is None or spot is None or fut.empty or spot.empty: return None
    q=trailing_div_yield(div_etf) or 0.0
    d,v=fs._fred_fetch_all("SOFR")
    if not d: return None
    sofr=pd.Series(v, index=pd.to_datetime(d))/100.0
    df=pd.concat([fut.rename("F"),spot.rename("S")],axis=1,join="inner").dropna()
    cutoff=pd.Timestamp(datetime.today()-relativedelta(years=yrs)); df=df[df.index>=cutoff]
    if df.empty: return None
    df["sofr"]=sofr.reindex(df.index, method="ffill")
    out={}
    for tm,r in df.iterrows():
        dd=_days_to_next_q(tm.date())
        if not dd or dd<10: continue                 # skip last ~10d before roll (annualization noise)
        t=dd/365.0; net=(r["F"]/r["S"]-1.0)/t
        out[tm]=(net+q-r["sofr"])*10000.0
    s=pd.Series(out)
    s=s[(s>-300)&(s<600)]                            # drop roll/timing outliers
    return s if not s.empty else None

def panel_eq_financing(k):
    idx=st.selectbox("Index", list(_EQFIN), key=k+"_idx")
    prod,spot_sym,etf,futc=_EQFIN[idx]
    curve=(commodity_curves((prod,),12) or {}).get(prod) or {}
    pts=curve.get("points") or []
    spot_s=md_history(spot_sym)
    if spot_s is None or spot_s.empty or len(pts)<1:
        st.warning("Futures or spot data unavailable right now — hit ↻ Refresh."); return
    spot=float(spot_s.iloc[-1])
    q=trailing_div_yield(etf); qv=q if q is not None else 0.0
    sofr_s=_fred_series("SOFR")
    sofr=float(sofr_s.iloc[-1])/100 if (sofr_s is not None and not sofr_s.empty) else None
    rows=[]
    for lbl,F in pts[:4]:
        days=_days_to_expiry(lbl); t=days/365.0
        if t<=0: continue
        net=(F/spot-1.0)/t                 # r − q  (net cost of carry)
        rimp=net+qv                        # implied financing rate r
        spread=(rimp-sofr) if sofr is not None else None
        rows.append((lbl,F,days,net*100,qv*100,rimp*100,(spread*10000 if spread is not None else None)))
    hdr=["Contract","Future","Days","Net carry %","+ Div yld %","= Implied fin %","− SOFR (bps)"]
    h='<div class="tbl-wrap"><table class="jaws"><tr>'+"".join(f"<th>{c}</th>" for c in hdr)+"</tr>"
    for lbl,F,days,net,divp,rimp,sp in rows:
        spc=RED if (sp is not None and sp>0) else GREEN
        h+=(f"<tr><td>{lbl}</td><td>{F:,.0f}</td><td>{days}</td><td>{net:+.2f}%</td>"
            f"<td>{divp:.2f}%</td><td>{rimp:+.2f}%</td>"
            f"<td style='color:{spc}'>{(f'{sp:+.0f}' if sp is not None else '—')}</td></tr>")
    st.markdown(h+"</table></div>", unsafe_allow_html=True)
    front=rows[0] if rows else None
    m=st.columns(4)
    m[0].metric("Spot", f"{spot:,.0f}")
    m[1].metric("Div yield (12m)", f"{qv*100:.2f}%")
    m[2].metric("SOFR", f"{sofr*100:.2f}%" if sofr is not None else "—")
    if front and front[6] is not None:
        m[3].metric("Front financing spread", f"{front[6]:+.0f} bps",
                    help="Implied financing rate on the front contract minus SOFR.")
    st.caption("Implied financing = **(future ÷ spot − 1) annualized + dividend yield**; the spread is that "
               "minus SOFR — the market's synthetic cost to finance long index exposure. **Market-implied, "
               "not a dealer TRS quote** (bank total-return-swap spreads are bilateral/private).")
    dl(pd.DataFrame(rows,columns=["Contract","Future","Days","NetCarry%","DivYld%","ImpliedFin%","SpreadBps"]),
       "Export","JAWS_equity_financing.xlsx",k+"_dl")
    # ── Financing spread over time (the quarter-end funding-pressure pattern) ──
    st.divider()
    t1,t2,t3=st.columns([1.6,1,1])
    yrs=t1.select_slider("History (years)",[1,2,3,5],value=3,key=k+"_yr")
    show_avg=t2.checkbox("Avg", value=True, key=k+"_avg")
    show_sd=t3.checkbox("±2σ", value=True, key=k+"_sd")
    lo,hi=date_window(k, pd.Timestamp(datetime.today()-relativedelta(years=yrs)))
    with st.spinner("Building financing-spread history…"):
        s=eq_financing_series(futc, spot_sym, etf, max(yrs, (date.today()-lo.date()).days//365+1))
    if s is not None and not s.empty:
        s=s[(s.index>=lo)&(s.index<=hi)]
    if s is None or s.empty:
        st.caption("Financing-spread history unavailable for that range (SOFR history starts 2018).")
    else:
        f=go.Figure()
        f.add_trace(go.Scatter(x=s.index,y=s.values,mode="lines",line=dict(color=ACCENT,width=1.3),
            name="Implied financing spread"))
        f.add_hline(y=0,line=dict(color=TEXT3,dash="dash"))
        add_stat_bands(f, s.values, BLUE, "spread", show_avg, show_sd)
        add_today_marker(f, s)
        base_layout(f,f"{idx} implied financing spread vs SOFR · now {float(s.iloc[-1]):+.0f} bps","",h=440)
        f.update_layout(margin=dict(l=60,r=16,t=64,b=70)); f.update_yaxes(title="Spread over SOFR (bps)")
        apply_yrange(f, yaxis_range_controls(k))
        st.plotly_chart(f, use_container_width=True, key=k+"_ts")
        st.caption("From the **continuous front future** vs cash index (days to next quarterly expiry used for "
                   "annualization; dividend yield held at the current trailing rate). Watch the **spikes into "
                   "quarter-ends** — that's dealer balance-sheet/funding pressure, the signal this metric is best "
                   "for. Absolute level is approximate (spot/future timing); the *pattern* is the value.")
        dl(pd.DataFrame({"Date":s.index,"SpreadBps":s.values}),"Export history","JAWS_equity_financing_ts.xlsx",k+"_dl2")

@st.cache_data(ttl=21600, show_spinner=False)   # 6h; FINRA short interest is bi-monthly
def finra_most_shorted(min_adv, top_n, rank):
    """Highest short-interest US-listed names from FINRA's Consolidated Short Interest file
    (authoritative, one request). rank = 'daysToCoverQuantity' or 'currentShortPositionQuantity'."""
    import urllib.request, json
    H={"User-Agent":"Mozilla/5.0","Accept":"application/json","Content-Type":"application/json"}
    try:
        with urllib.request.urlopen(urllib.request.Request(
            "https://api.finra.org/partitions/group/otcMarket/name/consolidatedShortInterest",
            headers=H), timeout=20) as r:
            parts=json.loads(r.read())
        dates=sorted({p["partitions"][0] for p in parts.get("availablePartitions",[])}, reverse=True)
        if not dates: return None
        latest=dates[0]
        body={"limit":max(top_n*5,100),
              "compareFilters":[{"fieldName":"settlementDate","compareType":"EQUAL","fieldValue":latest},
                                {"fieldName":"averageDailyVolumeQuantity","compareType":"GTE","fieldValue":int(min_adv)}],
              "sortFields":["-"+rank]}
        req=urllib.request.Request("https://api.finra.org/data/group/otcMarket/name/consolidatedShortInterest",
                                   data=json.dumps(body).encode(), headers=H, method="POST")
        with urllib.request.urlopen(req, timeout=25) as r:
            data=json.loads(r.read())
        data=data if isinstance(data,list) else data.get("data",[])
        rows=[x for x in data if x.get("marketClassCode") in ("NYSE","NNM","NMS","NGS","NCM","AMEX")][:top_n]
        return {"date":latest, "rows":rows}
    except Exception:
        return None

@st.cache_data(ttl=3600, show_spinner=False)
def _load_crowding_shorts():
    """Point-in-time crowded-shorts index built by the daily job (data/crowding_shorts_index.json)."""
    import os, json
    here=os.path.dirname(os.path.abspath(__file__))
    for p in ("data/crowding_shorts_index.json",
              os.path.join(here,"..","data","crowding_shorts_index.json"),
              os.path.join(here,"data","crowding_shorts_index.json")):
        try:
            if os.path.exists(p):
                with open(p,encoding="utf-8") as f: return json.load(f)
        except Exception: pass
    return None

_CROWD_LB_DAYS={"6M":182,"1Y":365,"2Y":730,"3Y":1095,"5Y":1825,"All":36500}

@st.cache_data(ttl=3600, show_spinner=False)
def _crowding_perf(short_syms, lb):
    """Rebased (=100) total-return paths for crowded longs (GVIP), an equal-weight basket of the
    current most-shorted names, and SPY — over the chosen lookback. Returns (longs, shorts, spx, n)."""
    import market_data as _md
    _yrs={"6M":0.5,"1Y":1,"2Y":2,"3Y":3,"5Y":5,"All":100}[lb]
    start=(date.today()-relativedelta(days=int(_yrs*365)))
    px=_md.price_histories(list(short_syms)+["GVIP","SPY"], start=start.isoformat())
    def reb(s):
        if s is None: return None
        s=s.dropna(); s=s[s.index>=pd.Timestamp(start)]
        return (s/float(s.iloc[0])*100) if (len(s)>1 and float(s.iloc[0])) else None
    cols=[reb(px.get(t)).rename(t) for t in short_syms if reb(px.get(t)) is not None]
    shorts=pd.concat(cols,axis=1).dropna(how="all").mean(axis=1) if cols else None
    return reb(px.get("GVIP")), shorts, reb(px.get("SPY")), len(cols)

def panel_crowding(k):
    # Shared controls row above BOTH tables so the two columns start at the same height
    # and show the same number of rows (perfect left/right symmetry).
    rk={"Days to cover":"daysToCoverQuantity","Short shares":"currentShortPositionQuantity"}
    ct1,ct2,ct3=st.columns(3)
    rank=ct1.selectbox("Rank shorts by", list(rk), key=k+"_rank")
    adv=ct2.select_slider("Min avg vol (shorts)", [1e5,5e5,1e6,5e6], value=1e6,
                          format_func=lambda v:f"{v/1e6:g}M", key=k+"_adv")
    nrows=ct3.select_slider("Rows per table", [10,15,20,25], value=15, key=k+"_nrows")
    c1,c2=st.columns(2)
    with c1:
        _holdings_table("GVIP","Crowded LONGS — GS Hedge Fund VIP", n=nrows)
    with c2:
        si=finra_most_shorted(adv, nrows, rk[rank])
        st.markdown(f"**Crowded SHORTS — highest short interest** "
                    f"<span style='color:{TEXT3};font-size:12px'>FINRA · {si['date'] if si else 'n/a'}</span>",
                    unsafe_allow_html=True)
        if not si or not si["rows"]:
            st.caption("FINRA short-interest feed unavailable right now — hit ↻ Refresh.")
        else:
            import html as _html
            hdr=["#","Ticker","Name","DTC","Short (M)","Δ%","Exch"]
            h='<div class="tbl-wrap"><table class="jaws"><tr>'+"".join(f"<th>{c}</th>" for c in hdr)+"</tr>"
            for i,x in enumerate(si["rows"],1):
                try: dtc=float(x.get("daysToCoverQuantity") or 0)
                except Exception: dtc=0
                try: shm=int(x.get("currentShortPositionQuantity") or 0)/1e6
                except Exception: shm=0
                try: chg=float(x.get("changePercent") or 0)
                except Exception: chg=0
                chc=RED if chg>0 else (GREEN if chg<0 else TEXT2)
                nm=(x.get("issueName") or "").strip(); nm=(nm[:26].rstrip()+"…") if len(nm)>26 else nm
                h+=(f"<tr><td style='color:{TEXT3}'>{i}</td><td>{x.get('symbolCode','')}</td>"
                    f"<td style='text-align:left;white-space:normal;max-width:200px'>{_html.escape(nm)}</td>"
                    f"<td>{dtc:.1f}</td><td>{shm:,.1f}</td>"
                    f"<td style='color:{chc}'>{chg:+.0f}%</td>"
                    f"<td style='color:{TEXT3}'>{x.get('marketClassCode','')}</td></tr>")
            st.markdown(h+"</table></div>", unsafe_allow_html=True)
    st.caption("**GVIP** = stocks most-held among hedge funds' top-10 longs (Goldman 'Hedge Fund VIP' basket) — "
               "the free crowded-longs proxy. **Crowded shorts** = highest short interest from **FINRA's "
               "Consolidated Short Interest** file (the authoritative bi-monthly exchange data, ~2-week lag): "
               "**DTC** = days-to-cover (short ÷ avg daily volume), **Short (M)** = shares short in millions, "
               "**Δ%** = change vs prior report (red = shorts building). Filtered to liquid US-listed names.")
    # Export both tables (longs + shorts) to one workbook.
    try:
        _lr=etf_top_holdings("GVIP") or []
        longs_df=pd.DataFrame([{"#":i,"Ticker":tk,"Name":nm,"Weight%":round(w*100,2)}
                               for i,(tk,nm,w) in enumerate(_lr[:nrows],1)])
        _sr=(si["rows"] if si and si.get("rows") else [])
        shorts_df=pd.DataFrame([{"#":i,"Ticker":x.get("symbolCode",""),"Name":(x.get("issueName") or "").strip(),
                                 "DaysToCover":float(x.get("daysToCoverQuantity") or 0),
                                 "ShortShares_M":round(int(x.get("currentShortPositionQuantity") or 0)/1e6,2),
                                 "Change%":float(x.get("changePercent") or 0),"Exch":x.get("marketClassCode",""),
                                 "SettlementDate":(si.get("date") if si else "")}
                                for i,x in enumerate(_sr,1)])
        if not longs_df.empty or not shorts_df.empty:
            dl_multi({"Crowded longs (GVIP)":longs_df,"Crowded shorts (FINRA)":shorts_df},
                     "Export longs & shorts","JAWS_crowding.xlsx",k+"_dl")
    except Exception:
        pass

    # ── Performance index: crowded longs vs crowded shorts + the crowding spread ──
    st.markdown(f'<div style="margin-top:12px;color:{TEXT2};font-family:Consolas;font-size:12px;">'
                'Crowded longs vs shorts — relative performance &amp; the crowding spread</div>',
                unsafe_allow_html=True)
    lb=st.columns([1,3])[0].selectbox("Lookback", ["6M","1Y","2Y","3Y","5Y","All"], index=1, key=k+"_plb")
    start=pd.Timestamp(date.today()-timedelta(days=_CROWD_LB_DAYS[lb]))
    _ssyms=tuple(x.get("symbolCode","").strip() for x in (si["rows"] if si and si.get("rows") else [])
                 if x.get("symbolCode"))[:max(nrows,20)]
    try:
        longs_idx,shorts_proxy,spx_idx,nsh=_crowding_perf(_ssyms, lb)
    except Exception:
        longs_idx=shorts_proxy=spx_idx=None; nsh=0
    # Prefer the point-in-time historical crowded-shorts index (built by the daily job).
    sj=_load_crowding_shorts(); shorts_idx=None; shorts_name=""; _pit=False
    if sj and sj.get("dates"):
        _s=pd.Series(sj["level"], index=pd.to_datetime(sj["dates"])).dropna()
        _s=_s[_s.index>=start]
        if len(_s)>1:
            shorts_idx=_s/float(_s.iloc[0])*100.0; _pit=True
            shorts_name=f"Crowded shorts — point-in-time (top {sj.get('top_n',20)})"
    if shorts_idx is None and shorts_proxy is not None:
        shorts_idx=shorts_proxy; shorts_name=f"Crowded shorts — today's top {nsh} (proxy)"
    if longs_idx is None and shorts_idx is None:
        st.caption("Performance unavailable right now (price feed) — hit ↻ Refresh.")
    else:
        fig=go.Figure()
        if longs_idx is not None:
            fig.add_trace(go.Scatter(x=longs_idx.index,y=longs_idx.values,name="Crowded longs (GVIP)",
                                     line=dict(color=GREEN,width=1.9)))
        if shorts_idx is not None:
            fig.add_trace(go.Scatter(x=shorts_idx.index,y=shorts_idx.values,name=shorts_name,
                                     line=dict(color=RED,width=1.9)))
        if spx_idx is not None:
            fig.add_trace(go.Scatter(x=spx_idx.index,y=spx_idx.values,name="S&P 500 (SPY)",
                                     line=dict(color=TEXT3,width=1.2,dash="dot")))
        base_layout(fig,f"Crowded longs vs shorts — total return, rebased to 100 ({lb})","index",h=340)
        st.plotly_chart(fig,use_container_width=True,key=k+"_perf")
        if longs_idx is not None and shorts_idx is not None:
            pair=pd.concat([longs_idx.rename("L"),shorts_idx.rename("S")],axis=1,join="inner").dropna()
            if len(pair)>1:
                # re-normalize both legs to 100 at the first common date for a clean spread
                L=pair["L"]/float(pair["L"].iloc[0])*100.0; S=pair["S"]/float(pair["S"].iloc[0])*100.0
                sprd=(L/S-1.0)*100.0; cur=float(sprd.iloc[-1])
                f2=go.Figure()
                f2.add_trace(go.Scatter(x=sprd.index,y=sprd.values,mode="lines",name="Longs − Shorts",
                    line=dict(color=ACCENT,width=1.9),fill="tozeroy",
                    fillcolor="rgba(63,185,80,.10)" if cur>=0 else "rgba(248,81,73,.10)"))
                f2.add_hline(y=0,line=dict(color=TEXT3,dash="dash"))
                add_today_marker(f2,sprd)
                base_layout(f2,f"Crowding spread — crowded longs vs shorts (now {cur:+.1f}% over {lb})","%",h=300)
                st.plotly_chart(f2,use_container_width=True,key=k+"_sprd")
                if _pit:
                    st.caption("**Crowding spread** = crowded longs (**GVIP**) vs the **JAWS Crowded Short Index** — "
                               "a **point-in-time** basket of the most-crowded shorts at each bi-monthly FINRA report, "
                               "ranked by **days-to-cover** (shares short ÷ avg volume — size-neutral), then "
                               "**liquidity-floored** (avg vol ≥2M sh & ≥$10M/day) so it isn't dominated by one "
                               "illiquid name — which also spreads it across sectors. Equal-weight, top 25, "
                               "rebalanced each report back to 2018. "
                               "**Falling = crowded longs underperforming shorts** → hedge-fund **de-grossing / short "
                               "squeeze**; rising = crowding paying off. Delisted names captured as far as the price "
                               "feed has data.")
                else:
                    st.caption("**Crowding spread** = crowded longs (GVIP) vs an equal-weight basket of **today's** "
                               "most-shorted names projected back (proxy — the point-in-time index file isn't built "
                               "yet). Falling = crowded longs underperforming shorts (de-grossing / squeeze).")
                dl(pd.DataFrame({"Date":sprd.index,"CrowdedLongs_idx":L.values,
                                 "CrowdedShorts_idx":S.values,"Spread_pct":sprd.values}),
                   "Export spread","JAWS_crowding_spread.xlsx",k+"_sdl")

def panel_skew(k):
    c1,c2=st.columns([1,1])
    sym=c1.text_input("Underlying (optionable ticker)", "SPY", key=k+"_sym").strip().upper()
    dte=c2.select_slider("Target days to expiry",[7,14,30,60,90,120,180],value=30,key=k+"_dte")
    with st.spinner(f"Loading {sym} option chain…"):
        d=option_skew(sym, dte) if sym else None
    if not d:
        st.warning(f"No usable option chain for **{sym}** (not optionable, or data unavailable right now).")
    else:
        fig=go.Figure()
        mp=[(m,iv) for m,iv in zip(d["m"],d["iv"]) if m<=100]
        mc=[(m,iv) for m,iv in zip(d["m"],d["iv"]) if m>=100]
        if mp: fig.add_trace(go.Scatter(x=[m for m,_ in mp],y=[iv for _,iv in mp],mode="lines+markers",
            name="OTM puts (downside protection)",line=dict(color=RED,width=2),marker=dict(size=5)))
        if mc: fig.add_trace(go.Scatter(x=[m for m,_ in mc],y=[iv for _,iv in mc],mode="lines+markers",
            name="OTM calls (upside participation)",line=dict(color=GREEN,width=2),marker=dict(size=5)))
        fig.add_vline(x=100,line=dict(color=TEXT3,dash="dash"),annotation_text="ATM (spot)")
        base_layout(fig,f"{sym} implied-vol skew · exp {d['expiry']} ({d['dte']}d)","%",h=340)
        fig.update_layout(margin=dict(l=64,r=16,t=64,b=64))
        fig.update_xaxes(title="Strike as % of spot  (100 = at-the-money)")
        fig.update_yaxes(title="Implied volatility (annualized %)")
        st.plotly_chart(fig, use_container_width=True, key=k+"_curve")
        m=st.columns(4)
        m[0].metric("ATM IV", f"{d['atm']:.1f}%" if d['atm'] is not None else "—")
        m[1].metric("Risk reversal 90/110", f"{d['rr']:+.1f}" if d['rr'] is not None else "—",
                    help="Put IV(90% strike) − Call IV(110%). Positive = downside protection pricier than upside.")
        m[2].metric("Risk reversal 95/105", f"{d['rr5']:+.1f}" if d['rr5'] is not None else "—")
        m[3].metric("Spot", f"{d['spot']:,.2f}")
        if d['rr'] is not None:
            tone=("downside protection is **richer** than upside — the market is paying up to hedge (fearful/skewed)"
                  if d['rr']>0 else
                  "**upside** is priced above downside — unusual, a melt-up/greed signal")
            st.caption(f"Skew (90/110 risk reversal) = **{d['rr']:+.1f} vol pts** → {tone}. "
                       "Moneyness-based (not true 25-delta); yfinance IVs are delayed and can be noisy at thin strikes.")
        curve_df=pd.DataFrame({"Strike_pct_of_spot":d["m"],"ImpliedVol_pct":d["iv"]})
        meta_df=pd.DataFrame([{"Underlying":sym,"Expiry":d["expiry"],"DTE":d["dte"],"Spot":d["spot"],
                               "ATM_IV":d["atm"],"RiskReversal_90_110":d["rr"],"RiskReversal_95_105":d["rr5"]}])
        dl_multi({"Skew curve":curve_df,"Summary":meta_df},"Export skew",f"JAWS_skew_{sym}.xlsx",k+"_dl")
    st.caption("Live option-implied skew from the yfinance chain. The **CBOE SKEW index history** "
               "(tail-risk over time) is in its own full-width section below.")

def panel_skew_index(k):
    st.markdown(f'<span style="color:{TEXT2};font-family:Consolas;font-size:12px;">CBOE SKEW index — '
                'tail-risk pricing over time (100 = symmetric; higher = more crash-hedging demand)</span>',
                unsafe_allow_html=True)
    cc1,cc2,cc3=st.columns([1.6,1,1])
    yrs=cc1.select_slider("Lookback (years)",[1,2,3,5,10,20],value=5,key=k+"_yr")
    show_avg=cc2.checkbox("Avg", value=True, key=k+"_avg")
    show_sd=cc3.checkbox("±2σ", value=True, key=k+"_sd")
    lo,hi=date_window(k, pd.Timestamp(datetime.today()-relativedelta(years=yrs)))
    s=md_history("^SKEW")
    if s is None or s.empty:
        st.caption("CBOE SKEW index unavailable right now."); return
    s=s[(s.index>=lo)&(s.index<=hi)]
    if s.empty:
        st.caption("No SKEW data in that range."); return
    f2=go.Figure()
    f2.add_trace(go.Scatter(x=s.index,y=s.values,mode="lines",line=dict(color=ACCENT,width=1.6),name="CBOE SKEW"))
    add_stat_bands(f2, s.values, BLUE, "SKEW", show_avg, show_sd)
    base_layout(f2,f"CBOE SKEW index · now {float(s.iloc[-1]):.0f}","",h=440)
    f2.update_layout(margin=dict(l=64,r=16,t=64,b=70))
    add_today_marker(f2, s)
    f2.update_yaxes(title="SKEW index level (100 = symmetric)")
    apply_yrange(f2, yaxis_range_controls(k))
    st.plotly_chart(f2, use_container_width=True, key=k+"_skewidx")
    st.caption("CBOE SKEW distills S&P 500 option prices into a single tail-risk gauge — higher = the market "
               "is paying more for crash protection. Above the average/+2σ band = tail hedging is rich.")
    dl(pd.DataFrame({"Date":s.index,"SKEW":s.values}),"Export","JAWS_skew_index.xlsx",k+"_dl")

def panel_news(k):
    import time as _t
    with st.spinner("Fetching markets news…"):
        try: items=markets_news()
        except Exception as e: items=[]; st.error(f"News error: {e}")
    now=_t.time()
    # Keep today/yesterday (last ~36h). If feeds carried no usable dates, don't
    # drop everything — fall back to the full list so the section never goes blank.
    dated=[it for it in items if it.get("ts")]
    recent=[it for it in dated if (now-it["ts"])<=36*3600]
    pool=recent or dated or items
    # Cap to 3 per source, then rank newest-first (proxy for "most read today"),
    # with source quality as the tie-break.
    per={}; capped=[]
    for it in sorted(pool, key=lambda x: x.get("ts") or 0, reverse=True):
        s=it.get("source","")
        if per.get(s,0)>=3: continue
        per[s]=per.get(s,0)+1; capped.append(it)
    for it in capped:
        it["_w"]=max((v for kk,v in NEWS_WEIGHT.items() if kk in (it.get("source") or "").lower()), default=4)
    capped.sort(key=lambda it:(it.get("ts") or 0, it["_w"]), reverse=True)
    capped=capped[:20]
    if not capped:
        st.info("No recent stories available right now."); return
    cols=st.columns(2)
    for i,it in enumerate(capped):
        title=it.get("title") or "(no title)"; url=it.get("url") or "#"
        src=it.get("source") or "Unknown"; age=_fmt_age(it.get("ts"), now)
        scol=_src_color(src)
        with cols[i%2]:
            st.markdown(f'<div style="background:{CARD2};border:1px solid {BORDER};border-left:3px solid {scol};'
                f'border-radius:4px;padding:3px 7px;margin-bottom:4px;line-height:1.25;">'
                f'<span style="color:{scol};font-weight:700;font-size:10px;">{src}</span>'
                f'<span style="color:{TEXT3};font-size:9px;"> · {age}</span><br>'
                f'<a href="{url}" target="_blank" style="color:{TEXT1};text-decoration:none;font-size:12px;">'
                f'{title}</a></div>', unsafe_allow_html=True)
    import datetime as _dtn
    news_df=pd.DataFrame([{"Source":it.get("source",""),"Title":it.get("title",""),
                           "URL":it.get("url",""),"Age":_fmt_age(it.get("ts"),now),
                           "Published":(_dtn.datetime.fromtimestamp(it["ts"]).isoformat()
                                        if it.get("ts") else "")} for it in capped])
    dl(news_df,"Export headlines","JAWS_news.xlsx",k+"_dl")

@st.cache_data(ttl=86400, show_spinner=False)
def _erp_history():
    """Aligned month-end earnings yield (S&P 500, multpl) and US 10Y (FRED DGS10), plus their
    spread — the 'Fed model' equity risk-premium proxy. Returns [(date, ey%, y10%, erp%)], oldest
    first (empty on any fetch failure)."""
    try:
        ey=multpl_series(MULTPL["Earnings Yield"])
        import fi_spreads as fs
        d10,v10=fs._fred_fetch_all("DGS10")
    except Exception:
        return []
    if not ey or not d10: return []
    eys=pd.Series({pd.Timestamp(d):float(v) for d,v in ey}).resample("ME").last()
    y10=pd.Series(pd.to_numeric(v10,errors="coerce"),
                  index=pd.to_datetime(d10)).dropna().resample("ME").last()
    df=pd.concat([eys.rename("ey"),y10.rename("y10")],axis=1).dropna()
    if df.empty: return []
    df["erp"]=df["ey"]-df["y10"]
    return [(d.date(),float(r.ey),float(r.y10),float(r.erp)) for d,r in df.iterrows()]

@st.cache_data(ttl=86400, show_spinner=False)
def _cape_fwd_return(years_ahead=10):
    """Shiller CAPE vs the S&P 500's SUBSEQUENT annualized price return over the next
    `years_ahead` years. Returns (points, current_cape) with points = [(cape, fwd_ann_return%)].
    Price-only (ex-dividends), month-end sampled."""
    try:
        cape=multpl_series(MULTPL["Shiller CAPE"])
        px=md_history("^GSPC")
    except Exception:
        return [], None
    if not cape or px is None or len(px)==0: return [], None
    cs=pd.Series({pd.Timestamp(d):float(v) for d,v in cape}).resample("ME").last().dropna()
    pm=px.resample("ME").last().dropna()
    if cs.empty or pm.empty: return [], None
    n=int(years_ahead*12); last=pm.index[-1]; pts=[]
    for dt,cv in cs.items():
        fut=dt+pd.DateOffset(months=n)
        if fut>last: break
        p0=pm.asof(dt); p1=pm.asof(fut)
        if pd.notna(p0) and pd.notna(p1) and p0>0:
            pts.append((float(cv), (float(p1)/float(p0))**(12.0/n)-1.0))
    return [(c, r*100.0) for c,r in pts], (float(cs.iloc[-1]) if len(cs) else None)

def panel_valuation(k):
    # ── Current multiples cross-section ──
    ek=k+"_stk"
    if ek not in st.session_state: st.session_state[ek]={}
    if _HAS_SEARCHBOX:
        sel=st_searchbox(search_instruments, placeholder="Type to search & add a stock…", key=k+"_sb")
        if sel: st.session_state[ek][sel]=sel
    else:
        c1,c2=st.columns([3,1])
        q=c1.text_input("Add stock", key=k+"_q", label_visibility="collapsed",
                        placeholder="Add a stock by ticker or name…")
        if c2.button("Add", key=k+"_add") and q.strip():
            raw=q.strip()
            if len(raw)<=6 and raw.replace(".","").isalnum(): st.session_state[ek][raw.upper()]=raw.upper()
            else:
                res=yf_search(raw)
                if res: sym,nm=res[0]; st.session_state[ek][f"{nm[:18]} ({sym})"]=sym
    universe={**VAL_INDEX_ETFS, **st.session_state[ek]}
    hdr=["Name","Fwd P/E","Trail P/E","Earn Yld%","Fwd EY%","P/B","P/S","Fwd P/S","EV/EBITDA","PEG","EPS Gr%","Div Yld%"]
    def fnum(v,suf=""): return f'<span style="color:{TEXT3}">—</span>' if not isinstance(v,(int,float)) else f"{v:.1f}{suf}"
    h='<div class="tbl-wrap"><table class="jaws"><tr>'+"".join(f"<th>{c}</th>" for c in hdr)+"</tr>"
    exp=[]
    with st.spinner("Loading multiples…"):
        for name,sym in universe.items():
            m=yf_multiples(sym)
            gr=m['EPSgr']; grc=GREEN if (isinstance(gr,(int,float)) and gr>=0) else (RED if isinstance(gr,(int,float)) else TEXT3)
            h+=("<tr>"f"<td>{name}</td><td>{fnum(m['FwdPE'])}</td><td>{fnum(m['PE'])}</td>"
                f"<td>{fnum(m['EarnYld'],'%')}</td><td>{fnum(m['FwdEarnYld'],'%')}</td>"
                f"<td>{fnum(m['PB'])}</td><td>{fnum(m['PS'])}</td><td>{fnum(m['FwdPS'])}</td>"
                f"<td>{fnum(m['EVEBITDA'])}</td><td>{fnum(m['PEG'])}</td>"
                f"<td style='color:{grc}'>{fnum(gr,'%')}</td><td>{fnum(m['DivYld'],'%')}</td></tr>")
            exp.append({"Name":name,"Ticker":sym,"FwdPE":m['FwdPE'],"TrailPE":m['PE'],
                        "EarnYld%":m['EarnYld'],"FwdEarnYld%":m['FwdEarnYld'],"PB":m['PB'],
                        "PS":m['PS'],"FwdPS":m['FwdPS'],"EV/EBITDA":m['EVEBITDA'],"PEG":m['PEG'],
                        "EPSgr%":m['EPSgr'],"DivYld%":m['DivYld']})
    st.markdown(h+"</table></div>", unsafe_allow_html=True)
    st.caption("Forward P/E, Fwd P/S and EPS growth are built from consensus estimates — "
               "single stocks only. Index ETFs show trailing P/E, P/B, yield (Yahoo doesn't "
               "publish forward data for funds; index forward multiples need the JPM feed).")
    dl(pd.DataFrame(exp), "Export multiples", "JAWS_valuation.xlsx", k+"_dl")

    # ── S&P 500 valuation vs history ──
    st.divider()
    st.markdown(f'<span style="color:{TEXT2};font-family:Consolas;font-size:12px;">'
                'S&amp;P 500 valuation vs history</span>', unsafe_allow_html=True)
    cc1,cc2=st.columns([3,1])
    metric=cc1.radio("Metric", list(MULTPL), horizontal=True, key=k+"_m", label_visibility="collapsed")
    win=cc2.selectbox("Window", ["All","30Y","20Y","10Y"], key=k+"_w")
    try:
        full=multpl_series(MULTPL[metric])
    except Exception as e:
        st.info(f"History source unavailable: {e}"); return
    if not full: st.info("No history available."); return
    import statistics
    # Trailing 5y / 10y averages computed from the FULL history (FactSet-style bands).
    def _trailing_avg(yrs):
        c=date.today()-relativedelta(years=yrs); v=[v for d,v in full if d>=c]
        return statistics.mean(v) if v else None
    avg5=_trailing_avg(5); avg10=_trailing_avg(10)
    series=full
    if win!="All":
        yrs=int(win[:-1]); cutoff=date.today()-relativedelta(years=yrs)
        series=[(d,v) for d,v in full if d>=cutoff]
    ds=[d for d,_ in series]; vs=[v for _,v in series]
    cur=vs[-1]; n=len(vs)
    mean=statistics.mean(vs); std=statistics.pstdev(vs) if n>1 else 0
    pct=round(sum(1 for v in vs if v<=cur)/n*100)
    z=round((cur-mean)/std,2) if std else None
    _inv=metric in _VAL_INVERTED                       # yields: HIGH = cheap, so flip rich/cheap
    rich = pct<=20 if _inv else pct>=80                # "expensive" reading?
    cheap= pct>=80 if _inv else pct<=20
    pc = RED if rich else (GREEN if cheap else YELLOW)
    m1,m2,m3=st.columns(3)
    m1.metric("Current", f"{cur:.1f}")
    m2.markdown(f'<div style="font-family:Consolas"><span style="color:{TEXT2};font-size:12px">Percentile vs history</span><br>'
                f'<span style="color:{pc};font-size:22px;font-weight:700">{pct}th</span></div>', unsafe_allow_html=True)
    m3.markdown(f'<div style="font-family:Consolas"><span style="color:{TEXT2};font-size:12px">Z-score</span><br>'
                f'<span style="color:{pc};font-size:22px;font-weight:700">{(f"{z:+.2f}σ" if z is not None else "—")}</span></div>', unsafe_allow_html=True)
    fig=go.Figure()
    fig.add_trace(go.Scatter(x=ds,y=vs,mode="lines",name=metric,line=dict(color=BLUE,width=1.6)))
    # 5y / 10y trailing-average bands (FactSet style) drawn across the visible range.
    if avg5 is not None:
        fig.add_trace(go.Scatter(x=[ds[0],ds[-1]],y=[avg5,avg5],mode="lines",name=f"5Y avg {avg5:.1f}",
                                 line=dict(color=GREEN,width=1.4,dash="dash")))
    if avg10 is not None:
        fig.add_trace(go.Scatter(x=[ds[0],ds[-1]],y=[avg10,avg10],mode="lines",name=f"10Y avg {avg10:.1f}",
                                 line=dict(color=YELLOW,width=1.4,dash="dash")))
    # Current value marker + label at the right edge.
    fig.add_trace(go.Scatter(x=[ds[-1]],y=[cur],mode="markers+text",showlegend=False,
                             marker=dict(color=BLUE,size=8),text=[f" {cur:.1f}"],textposition="middle right",
                             textfont=dict(color=BLUE,size=12)))
    st.plotly_chart(base_layout(fig,f"S&P 500 {metric} — {ds[0].year}–{ds[-1].year} "
                    f"({'expensive' if rich else 'cheap' if cheap else 'mid'} vs history)",h=340),
                    use_container_width=True, key=k+"_chart")
    if _inv:
        st.caption("This is a **yield**, so the scale is inverted vs a P/E: a **high** reading (high percentile) "
                   "means stocks are **cheap**, a low reading means expensive.")
    dl(pd.DataFrame({"Date":ds,metric:vs}), "Export history", f"JAWS_SP500_{metric.replace('/','_')}.xlsx", k+"_dl2")

    # ── Equity risk premium (Fed model): earnings yield − 10Y ──
    st.divider()
    st.markdown(f'<span style="color:{TEXT2};font-family:Consolas;font-size:12px;">'
                'Equity risk premium — S&amp;P 500 earnings yield minus the 10Y Treasury '
                '(the &ldquo;Fed model&rdquo;): how much extra yield stocks offer over bonds</span>',
                unsafe_allow_html=True)
    erp=_erp_history()
    if not erp:
        st.info("Equity-risk-premium history unavailable right now (earnings-yield or 10Y source didn't load).")
    else:
        _ecol1,_ecol2=st.columns([3,1])
        ew=_ecol2.selectbox("Window ", ["All","30Y","20Y","10Y"], key=k+"_ew")
        e=erp
        if ew!="All":
            _cut=date.today()-relativedelta(years=int(ew[:-1])); e=[r for r in erp if r[0]>=_cut]
        if e:
            edt=[r[0] for r in e]; eey=[r[1] for r in e]; ey10=[r[2] for r in e]; eerp=[r[3] for r in e]
            import statistics as _stt
            ecur=eerp[-1]; emean=_stt.mean(eerp); estd=_stt.pstdev(eerp) if len(eerp)>1 else 0
            epct=round(sum(1 for v in eerp if v<=ecur)/len(eerp)*100)
            ez=round((ecur-emean)/estd,2) if estd else None
            # High ERP = stocks cheap vs bonds (green); low/negative = rich vs bonds (red).
            epc=GREEN if epct>=80 else (RED if epct<=20 else YELLOW)
            e1,e2,e3=st.columns(3)
            e1.metric("ERP now", f"{ecur:+.2f}%", help="Earnings yield minus 10Y. Higher = stocks cheaper vs bonds.")
            e2.markdown(f'<div style="font-family:Consolas"><span style="color:{TEXT2};font-size:12px">Percentile vs history</span><br>'
                        f'<span style="color:{epc};font-size:22px;font-weight:700">{epct}th</span></div>', unsafe_allow_html=True)
            e3.markdown(f'<div style="font-family:Consolas"><span style="color:{TEXT2};font-size:12px">Z-score</span><br>'
                        f'<span style="color:{epc};font-size:22px;font-weight:700">{(f"{ez:+.2f}σ" if ez is not None else "—")}</span></div>', unsafe_allow_html=True)
            efig=go.Figure()
            efig.add_trace(go.Scatter(x=edt,y=eey,mode="lines",name="Earnings yield",line=dict(color=GREEN,width=1.2)))
            efig.add_trace(go.Scatter(x=edt,y=ey10,mode="lines",name="10Y Treasury",line=dict(color=YELLOW,width=1.2)))
            efig.add_trace(go.Scatter(x=edt,y=eerp,mode="lines",name="ERP (EY−10Y)",line=dict(color=ACCENT,width=1.6)))
            efig.add_hline(y=0,line=dict(color=TEXT3,dash="dot"))
            efig.add_hline(y=emean,line=dict(color=TEXT3,dash="dash"),annotation_text=f"ERP avg {emean:.2f}%")
            st.plotly_chart(base_layout(efig,"Earnings yield vs 10Y — equity risk premium "
                            f"({'cheap' if epct>=80 else 'rich' if epct<=20 else 'mid'} vs bonds)","%",h=320),
                            use_container_width=True, key=k+"_erpchart")
            st.caption("The **Fed model** compares the S&P 500 earnings yield (≈ 1 ÷ trailing P/E) with the 10Y "
                       "Treasury. A **wide** premium = stocks look cheap vs bonds; **near zero / negative** = "
                       "expensive vs bonds. It's a rough gauge, not a precise fair-value model — it ignores growth, "
                       "inflation regimes and credit. Earnings yield: multpl.com; 10Y: FRED (DGS10).")
            dl(pd.DataFrame({"Date":edt,"EarningsYield%":eey,"UST10Y%":ey10,"ERP%":eerp}),
               "Export ERP history", "JAWS_SP500_ERP.xlsx", k+"_erpdl")

    # ── Starting valuation vs the next 10 years of returns ──
    st.divider()
    st.markdown(f'<span style="color:{TEXT2};font-family:Consolas;font-size:12px;">'
                'Does valuation predict returns? — starting Shiller CAPE vs the S&amp;P 500&rsquo;s '
                'realized annualized price return over the following 10 years</span>', unsafe_allow_html=True)
    _pts,_curcape=_cape_fwd_return(10)
    if not _pts:
        st.info("Not enough overlapping CAPE + price history to build the forward-return scatter right now.")
    else:
        import numpy as _np
        cx=_np.array([p[0] for p in _pts]); cy=_np.array([p[1] for p in _pts])
        sfig=go.Figure()
        sfig.add_trace(go.Scatter(x=cx,y=cy,mode="markers",
            marker=dict(color=BLUE,size=5,opacity=0.55),name="history",
            hovertemplate="CAPE %{x:.1f} → %{y:.1f}%/yr<extra></extra>"))
        _implied=None
        if len(cx)>2 and cx.std()>0:
            b1,b0=_np.polyfit(cx,cy,1); xr=_np.array([cx.min(),cx.max()])
            _corr=float(_np.corrcoef(cx,cy)[0,1])
            sfig.add_trace(go.Scatter(x=xr,y=b0+b1*xr,mode="lines",
                line=dict(color=ACCENT,width=2),name=f"fit (r={_corr:+.2f})"))
            if _curcape is not None: _implied=b0+b1*_curcape
        if _curcape is not None:
            sfig.add_vline(x=_curcape,line=dict(color=RED,dash="dash"),
                           annotation_text=f"now {_curcape:.1f}")
        base_layout(sfig,"Starting CAPE vs next-10Y annualized return","%",h=340)
        sfig.update_xaxes(title="Shiller CAPE at start"); sfig.update_yaxes(title="Next 10Y ann. return %")
        st.plotly_chart(sfig, use_container_width=True, key=k+"_capechart")
        _imp=(f" At today's CAPE of **{_curcape:.1f}**, the historical fit implies roughly "
              f"**{_implied:+.1f}%/yr** over the next decade." if (_implied is not None and _curcape) else "")
        st.caption("Each dot = one month: its CAPE then, and what the S&P 500 actually returned per year over the "
                   "next 10 years (**price only, ex-dividends**). Historically higher starting CAPE → lower "
                   "subsequent returns."+_imp+" This is a statistical tendency with wide scatter, **not** a forecast — "
                   "the recent tail is truncated because 10 years haven't elapsed yet.")
        dl(pd.DataFrame({"StartCAPE":cx,"Next10Y_ann_return%":cy}),
           "Export CAPE→return points", "JAWS_CAPE_forward_return.xlsx", k+"_capedl")

# ════════════════════════════════════════════════════════════════
# REGRESSION TOOL
# ════════════════════════════════════════════════════════════════
@st.cache_data(ttl=3600, show_spinner=False)
def reg_factors():
    """Flat {label: (dates, decimal_returns, is_daily)} for all L/S factors."""
    fd=factor_data()
    out={}
    for sect in ("daily","monthly"):
        for r in fd.get(sect,[]):
            if r.get("error"): continue
            out[f"{r['name']} ({'D' if r['is_daily'] else 'M'})"]=(
                r["raw_dates"], r["raw_rets"], r["is_daily"])
    return out

def _reg_build_series(src, sym, fred_id, upfile, fac, tf, freq):
    """Return a pd.Series (datetime index) for one regression variable."""
    s=None; is_factor=False
    if src=="Market ticker" and sym.strip():
        s=md_return_history(sym.strip())    # total-return basis for the return math
    elif src=="FRED series" and fred_id.strip():
        import fi_spreads as fs
        d,v=fs._fred_fetch_all(fred_id.strip())
        if d: s=pd.Series(v, index=pd.to_datetime(d))
    elif src=="L/S Factor" and fac:
        facs=reg_factors()
        if fac in facs:
            d,r,_=facs[fac]
            s=pd.Series(r, index=pd.to_datetime(d)); is_factor=True   # decimal periodic returns
    elif src=="Upload CSV" and upfile is not None:
        try:
            df=pd.read_csv(upfile)
            df.iloc[:,0]=pd.to_datetime(df.iloc[:,0], errors="coerce")
            s=pd.Series(pd.to_numeric(df.iloc[:,1],errors="coerce").values, index=df.iloc[:,0]).dropna()
        except Exception: s=None
    if s is None or len(s)==0: return None
    s=s.sort_index()
    if is_factor:
        # Factor values are periodic RETURNS already. Compound to the chosen
        # frequency, express in %. (Transform is ignored except 'Level' = cum.)
        if freq=="Monthly": s=(1+s).resample("ME").prod()-1
        if tf=="Level":     s=((1+s).cumprod()-1)*100   # cumulative growth %
        else:               s=s*100                     # periodic return %
        return s.dropna()
    if freq=="Monthly": s=s.resample("ME").last()
    s=s.dropna()
    if tf=="Return %":   s=s.pct_change()*100
    elif tf=="YoY %":    s=s.pct_change(12 if freq=="Monthly" else 252)*100
    elif tf=="Change":   s=s.diff()
    return s.dropna()

def _reg_var_ui(side, k):
    st.markdown(f"**{side} variable**")
    src=st.radio("Source",["Market ticker","FRED series","L/S Factor","Upload CSV"],
                 horizontal=True,key=f"{k}_{side}_src",label_visibility="collapsed")
    sym=fred=fac=""; up=None
    if src=="Market ticker":
        deflt="SPY" if side=="X" else "AGG"
        if _HAS_SEARCHBOX:
            sel=st_searchbox(search_instruments, placeholder=f"Type to search (default {deflt})…",
                             key=f"{k}_{side}_sb")
            sym=sel or deflt
        else:
            sym=st.text_input("Ticker", deflt, key=f"{k}_{side}_sym")
        if sym.strip():
            nm,px=resolve_ticker(sym.strip())
            if nm or px:
                st.markdown(f'<span style="color:{GREEN};font-size:12px;">✅ {sym.strip().upper()} — '
                            f'{nm or "found"}{f" · {px:,.2f}" if px else ""}</span>',
                            unsafe_allow_html=True)
            else:
                st.markdown(f'<span style="color:{RED};font-size:12px;">❌ {sym.strip().upper()} '
                            f'not recognized</span>', unsafe_allow_html=True)
    elif src=="FRED series":
        fred=st.text_input("FRED series id (e.g. BAA10Y, DGS10)", "BAA10Y", key=f"{k}_{side}_fred")
        if fred.strip():
            t=fred_title(fred.strip())
            if t:
                st.markdown(f'<span style="color:{GREEN};font-size:12px;">✅ {fred.strip().upper()} — '
                            f'{t[:48]}</span>', unsafe_allow_html=True)
            else:
                st.markdown(f'<span style="color:{YELLOW};font-size:12px;">⚠ {fred.strip().upper()} '
                            f'— could not verify (will still try)</span>', unsafe_allow_html=True)
    elif src=="L/S Factor":
        facs=list(reg_factors().keys())
        fac=st.selectbox("Factor", facs, key=f"{k}_{side}_fac") if facs else ""
        if fac:
            st.markdown(f'<span style="color:{GREEN};font-size:12px;">✅ {fac} · academic L/S return</span>',
                        unsafe_allow_html=True)
    else:
        up=st.file_uploader("CSV: first col = Date, second = Value", type=["csv"],
                            key=f"{k}_{side}_up")
        if up is not None:
            st.markdown(f'<span style="color:{GREEN};font-size:12px;">✅ {up.name} uploaded</span>',
                        unsafe_allow_html=True)
    # Factors are already returns → fix transform to Return %; others default Return %.
    if src=="L/S Factor":
        tf="Return %"; st.caption("Factor is already a return series.")
    else:
        tf=st.selectbox("Transform",["Level","Return %","YoY %","Change"],
                        index=1, key=f"{k}_{side}_tf")
    return src,sym,fred,fac,up,tf

def _ols_fit(y, X):
    """OLS with intercept. X: (n,k) design WITHOUT constant. Returns coeffs, t, p, R²,
    fitted, residuals — no statsmodels dependency (numpy + scipy)."""
    import numpy as np
    from scipy import stats
    y=np.asarray(y,float); X=np.atleast_2d(np.asarray(X,float))
    if X.shape[0]!=len(y): X=X.T
    n=len(y); Xd=np.column_stack([np.ones(n), X]); k=Xd.shape[1]
    if n<=k: return None
    beta,_,_,_=np.linalg.lstsq(Xd,y,rcond=None)
    resid=y-Xd@beta; sse=float(resid@resid); dof=n-k
    try: XtX_inv=np.linalg.inv(Xd.T@Xd)
    except np.linalg.LinAlgError: return None
    se=np.sqrt(np.maximum(np.diag((sse/dof)*XtX_inv),0)); se[se==0]=1e-12
    t=beta/se; p=2*(1-stats.t.cdf(np.abs(t),dof))
    sst=float(((y-y.mean())**2).sum()); r2=1-sse/sst if sst>0 else 0.0
    adj=1-(1-r2)*(n-1)/dof if dof>0 else r2
    return {"beta":beta,"se":se,"t":t,"p":p,"resid":resid,"fitted":Xd@beta,
            "r2":r2,"adj_r2":adj,"n":n,"dof":dof}

def _stepwise_backward(y, Xdf, cutoff):
    """Backward elimination: drop the least-significant factor while its p-value > cutoff."""
    import numpy as np
    cols=list(Xdf.columns)
    while len(cols)>1:
        fit=_ols_fit(y, Xdf[cols].values)
        if fit is None: break
        pv=fit["p"][1:]
        worst=int(np.argmax(pv))
        if pv[worst]>cutoff: cols.pop(worst)
        else: break
    return cols

def _vif(Xdf):
    """Variance Inflation Factor per column: VIF_i = 1/(1-R²_i), R²_i from regressing
    factor i on all the others. >5 = notable collinearity, >10 = severe."""
    import numpy as np
    cols=list(Xdf.columns); Xv=Xdf.values.astype(float); out={}
    for j,c in enumerate(cols):
        others=[k for k in range(len(cols)) if k!=j]
        if not others: out[c]=1.0; continue
        f=_ols_fit(Xv[:,j], Xv[:,others])
        r2=f["r2"] if f else 0.0
        out[c]=float("inf") if r2>=0.9999 else 1.0/max(1.0-r2,1e-9)
    return out

def _ridge_fit(y, X, alpha):
    """Ridge (L2-penalized) regression — shrinks correlated coefficients toward each other
    to tame multicollinearity. X standardized so the penalty is scale-free, then betas mapped
    back to raw units. t/p and R² use an effective-df approximation (ridge inference is
    approximate, not exact OLS). Same dict shape as _ols_fit so the rest of the panel is
    unchanged."""
    import numpy as np
    from scipy import stats
    y=np.asarray(y,float); X=np.atleast_2d(np.asarray(X,float))
    if X.shape[0]!=len(y): X=X.T
    n,k=X.shape
    if n<=k+1: return None
    mu=X.mean(0); sd=X.std(0,ddof=1); sd[sd==0]=1.0
    Xs=(X-mu)/sd; ybar=float(y.mean()); yc=y-ybar
    A=Xs.T@Xs+alpha*np.eye(k)
    try: Ainv=np.linalg.inv(A)
    except np.linalg.LinAlgError: return None
    bs=Ainv@Xs.T@yc                        # standardized slopes
    b=bs/sd                                # raw-unit slopes
    intercept=ybar-float(mu@b)
    beta=np.concatenate([[intercept],b])
    fitted=intercept+X@b; resid=y-fitted
    sse=float(resid@resid); sst=float(((y-ybar)**2).sum())
    r2=1-sse/sst if sst>0 else 0.0
    H=Xs@Ainv@Xs.T; edf=float(np.trace(H))     # effective degrees of freedom used by fit
    dof=max(n-edf-1.0,1.0)
    adj=1-(1-r2)*(n-1)/dof if dof>0 else r2
    sigma2=sse/dof
    Covs=sigma2*(Ainv@(Xs.T@Xs)@Ainv)          # approx cov of standardized slopes
    se_b=np.sqrt(np.maximum(np.diag(Covs),0))/sd
    se_int=np.sqrt(max(sigma2/n+float(mu@np.diag(1.0/sd)@Covs@np.diag(1.0/sd)@mu),0.0))
    se=np.concatenate([[se_int],se_b]); se[se==0]=1e-12
    t=beta/se; p=2*(1-stats.t.cdf(np.abs(t),dof))
    return {"beta":beta,"se":se,"t":t,"p":p,"resid":resid,"fitted":fitted,
            "r2":r2,"adj_r2":adj,"n":n,"dof":dof,"edf":edf,"ridge":True,"alpha":alpha}

def _ridge_gcv(y, X):
    """Data-driven ridge penalty via Generalized Cross-Validation. Sweeps a log grid of λ
    on the standardized design and returns the λ minimizing GCV(λ)=n·RSS/(n−edf−1)² — the
    standard 'let the data pick the penalty' default. Returns (lam, edf, gcv)."""
    import numpy as np
    y=np.asarray(y,float); X=np.atleast_2d(np.asarray(X,float))
    if X.shape[0]!=len(y): X=X.T
    n,k=X.shape
    if n<=k+1: return 1.0, float(k), None
    mu=X.mean(0); sd=X.std(0,ddof=1); sd[sd==0]=1.0
    Xs=(X-mu)/sd; yc=y-y.mean()
    try: _,s,_=np.linalg.svd(Xs, full_matrices=False)
    except np.linalg.LinAlgError: return 1.0, float(k), None
    U,s,_=np.linalg.svd(Xs, full_matrices=False)
    d=s**2; z=U.T@yc; ycc=float(yc@yc); zz=float(z@z)
    best=None
    for lam in np.logspace(-3,4,80):
        filt=d/(d+lam)                    # hat-matrix eigenvalues
        edf=float(filt.sum())
        rss=float((((1-filt)*z)**2).sum())+(ycc-zz)   # in-space + null-space residual
        denom=n-edf-1.0
        if denom<=0: continue
        gcv=n*rss/denom**2
        if best is None or gcv<best[2]: best=(lam,edf,gcv)
    return best if best else (1.0, float(k), None)

def _enet_fit(y, X, l1_grid):
    """Elastic Net / Lasso via scikit-learn, penalty chosen by cross-validation.

    l1_grid is the list of L1 ratios to search: [1.0] => pure Lasso; a mixed grid
    (e.g. [.1,.5,.7,.9,.95,1.0]) => Elastic Net that tunes itself between ridge-like and
    lasso-like, and collapses to Lasso when the data prefer it. X is standardized internally
    so the penalty is scale-free, then betas are mapped back to raw units. Same dict shape as
    _ols_fit so the rest of the panel is unchanged, PLUS 'cv_r2' (out-of-sample R² at the
    chosen penalty), 'alpha', 'l1_ratio', 'nz' (non-zero factor count).

    t/p are returned as NaN on purpose: after L1 selection, naive significance statistics are
    invalid (selective-inference bias), so the panel judges factors by coefficient magnitude and
    cross-validated R² instead of p-values. Raises ImportError if scikit-learn is unavailable."""
    import numpy as np
    from sklearn.linear_model import ElasticNetCV, ElasticNet
    from sklearn.model_selection import KFold, cross_val_score
    y=np.asarray(y,float); X=np.atleast_2d(np.asarray(X,float))
    if X.shape[0]!=len(y): X=X.T
    n,k=X.shape
    if n<=k+1: return None
    mu=X.mean(0); sd=X.std(0,ddof=1); sd[sd==0]=1.0
    Xs=(X-mu)/sd
    l1=list(l1_grid) if hasattr(l1_grid,"__iter__") else [float(l1_grid)]
    nsplits=5 if n>=25 else max(2, n//5)
    kf=KFold(n_splits=nsplits, shuffle=False)
    try:
        m=ElasticNetCV(l1_ratio=l1, cv=kf, max_iter=50000, fit_intercept=True)
        m.fit(Xs, y)
    except Exception:
        return None
    bs=np.asarray(m.coef_,float)                    # standardized slopes
    b=bs/sd                                         # raw-unit slopes
    intercept=float(m.intercept_)-float(mu@b)
    beta=np.concatenate([[intercept], b])
    fitted=intercept+X@b; resid=y-fitted
    sse=float(resid@resid); sst=float(((y-y.mean())**2).sum())
    r2=1-sse/sst if sst>0 else 0.0
    nz=int(np.sum(np.abs(bs)>1e-10)); dof=max(n-nz-1, 1)
    adj=1-(1-r2)*(n-1)/dof if dof>0 else r2
    l1r=float(np.ravel(m.l1_ratio_)[0]) if np.ndim(m.l1_ratio_) else float(m.l1_ratio_)
    try:
        _final=ElasticNet(alpha=float(m.alpha_), l1_ratio=l1r, max_iter=50000, fit_intercept=True)
        cv_r2=float(np.mean(cross_val_score(_final, Xs, y, cv=kf, scoring="r2")))
    except Exception:
        cv_r2=float("nan")
    nan=np.full(k+1, np.nan)
    return {"beta":beta,"se":nan.copy(),"t":nan.copy(),"p":nan.copy(),"resid":resid,"fitted":fitted,
            "r2":r2,"adj_r2":adj,"n":n,"dof":dof,"nz":nz,"alpha":float(m.alpha_),
            "l1_ratio":l1r,"cv_r2":cv_r2,"enet":True}

def _attrib_geo(ysub, Xsub, beta, cols, ppy):
    """Geometric (Cariño-linked) return attribution over a window. The total is the COMPOUNDED
    return Π(1+r)−1 (not the arithmetic sum), and the per-factor + idiosyncratic contributions are
    log-linked so they still sum exactly to that compounded total (and to the geometric annualized
    figure for >1y windows). Returns (R_cum, R_ann, cum{factor}, idio_cum, ann{factor}, idio_ann),
    all decimals."""
    import numpy as np
    y=np.asarray(ysub,float); n=len(y)
    R=float(np.prod(1.0+y)-1.0)                                   # compounded cumulative return
    contribs={c:(Xsub[:,j]*beta[j+1]) for j,c in enumerate(cols)}  # per-period βᵢ·Xᵢ
    idio_t=y-(sum(contribs.values()) if cols else 0.0)            # α + residual per period
    kt=np.where(np.abs(y)<1e-12, 1.0, np.log1p(y)/np.where(y==0,1.0,y))   # Cariño period coeffs
    K=1.0 if abs(R)<1e-12 else float(np.log1p(R)/R)
    w=kt/K                                                        # Σ wₜ·rₜ = R  ⇒ contributions reconcile
    cum={c:float(np.sum(w*contribs[c])) for c in cols}
    idio_cum=float(np.sum(w*idio_t))
    if n>ppy:
        R_ann=(1.0+R)**(ppy/n)-1.0                               # geometric CAGR
        sc=(R_ann/R) if abs(R)>1e-12 else 1.0
    else:
        R_ann=R; sc=1.0
    ann={c:cum[c]*sc for c in cols}; idio_ann=idio_cum*sc
    return R, R_ann, cum, idio_cum, ann, idio_ann

def panel_regression():
    st.markdown(f'<div style="margin-top:8px;"></div>', unsafe_allow_html=True)
    with st.container(border=True):
        st.markdown('<span class="jaws-logo" style="font-size:16px;padding:3px 10px;">REG</span> '
                    '<span class="jaws-title" style="font-size:15px;">Regression Lab</span> '
                    '<span class="jaws-sub">OLS · any tool data or your own monthly CSV</span>',
                    unsafe_allow_html=True)
        st.caption("Market-ticker variables use **total-return** data where a TR index exists (S&P 500 / "
                   "Nasdaq / Russell → ^SP500TR / ^XCMP / ^RUTTR); ETFs are dividend-adjusted — matching the "
                   "top return tables.")
        import numpy as np
        from scipy import stats
        cf1,cf2=st.columns([1,2])
        freq=cf1.radio("Frequency",["Monthly","Daily"],horizontal=True,key="reg_freq")
        _METHODS=["OLS (all factors)",
                  "Ridge (L2 — collinearity)",
                  "Lasso (L1 — sparse selection)",
                  "Elastic Net (L1+L2 — recommended)",
                  "Stepwise OLS (legacy)"]
        method=cf2.selectbox("Method", _METHODS, index=3, key="reg_method",
                             help="One coherent estimator per choice. OLS: no selection/shrinkage — clean, "
                                  "valid p-values; best when you deliberately picked a few factors. Ridge: keep "
                                  "every factor, shrink correlated ones (L2). Lasso: L1 selection, drives weak "
                                  "factors to zero. Elastic Net: L1 selection + L2 shrinkage together, "
                                  "cross-validated — the recommended default for many/correlated factors "
                                  "(collapses to Lasso when the data prefer it). Stepwise OLS: legacy p-value "
                                  "backward elimination — kept for continuity; its post-selection p-values are "
                                  "optimistic and not valid inference.")
        use_ridge=method.startswith("Ridge")
        use_lasso=method.startswith("Lasso")
        use_enet =method.startswith("Elastic")
        use_step =method.startswith("Stepwise")
        cutoff=0.05; lam_manual=1.0; lam_mode="Auto (GCV)"
        if use_step:
            cutoff=st.number_input("p-value cutoff (stepwise)", min_value=0.01, max_value=0.5, value=0.05,
                                   step=0.01, key="reg_cut")
        if use_ridge:
            rc1,rc2=st.columns([1,1])
            lam_mode=rc1.radio("Ridge λ", ["Auto (GCV)","Manual"], key="reg_lammode",
                               help="Auto picks the penalty that minimizes Generalized Cross-Validation error — "
                                    "the standard data-driven default. Manual lets you set λ yourself.")
            lam_manual=rc2.number_input("Manual λ", min_value=0.0, max_value=1000.0, value=1.0, step=0.5,
                                 key="reg_lambda", disabled=(lam_mode!="Manual"),
                                 help="Penalty strength on standardized factors. 0 ≈ OLS; larger λ shrinks "
                                      "harder. Typical range 0.1–10 for monthly factor returns.")
        ydict=ticker_picker("reg_y", ["S&P 500"])
        ylabel=list(ydict.keys())[0] if ydict else None
        ybasis=st.radio("Y returns basis", ["Raw","Excess (net T-bill)"], horizontal=True, key="reg_ybasis",
                        help="Excess subtracts the 1–3m T-bill (BIL) return from Y so the intercept is a clean "
                             "Jensen's alpha vs the already-excess factors. Factors/X are left unchanged.")
        st.caption("Dependent variable **Y** above; explanatory variable(s) **X** below. Pick **one X** for a "
                   "simple regression, or **several** to run multi-factor. Default X = the monthly L/S factors.")
        _fac_default=[l for l in factor_labels() if "(M)" in l]
        xdict=ticker_picker("reg_x", _fac_default or ["US 10Y"])
        if not ylabel or not xdict:
            st.caption("Select a Y series and at least one X."); return
        ys=_corr_change_series("auto", ydict[ylabel], freq)
        if ybasis.startswith("Excess") and ys is not None and not ys.empty:
            rf=md_history("BIL")                      # 1–3m T-bill total return = risk-free
            if rf is not None and not rf.empty:
                if freq=="Monthly": rf=rf.resample("ME").last()
                _jr=pd.concat([ys.rename("y"),rf.pct_change().rename("rf")],axis=1,join="inner").dropna()
                if not _jr.empty: ys=_jr["y"]-_jr["rf"]; ylabel=ylabel+" (excess)"
        xser={lbl:_corr_change_series("auto", sym, freq) for lbl,sym in xdict.items()}
        xser={l:s for l,s in xser.items() if s is not None and not s.empty}
        if ys is None or ys.empty or not xser:
            st.warning("Couldn't resolve the Y series or any X for that setup."); return
        frame=pd.concat([ys.rename("__Y__")]+[s.rename(l) for l,s in xser.items()],
                        axis=1, join="inner").dropna()
        if frame.empty:
            st.warning("No overlapping dates between Y and the selected factors."); return
        # Coverage diagnostic — the fit spans only dates where EVERY series has data (inner join),
        # so one short series clips the whole window. Show which one sets each edge.
        _cov=[("Y · "+ylabel, ys)]+[("X · "+l, s) for l,s in xser.items()]
        _cov=[(l,s) for l,s in _cov if s is not None and not s.empty]
        _sl=max(_cov, key=lambda r:r[1].index.min())[0]   # latest start → caps the start
        _el=min(_cov, key=lambda r:r[1].index.max())[0]    # earliest end → caps the end
        with st.expander(f"ℹ️ Common window {frame.index.min().date()} → {frame.index.max().date()}  ·  "
                         f"start set by {_sl}, end set by {_el}"):
            h='<div class="tbl-wrap"><table class="jaws"><tr><th>Series</th><th>From</th><th>To</th></tr>'
            for l,s in sorted(_cov, key=lambda r:r[1].index.max()):
                cc=YELLOW if (l==_sl or l==_el) else TEXT2
                h+=(f"<tr><td style='text-align:left;color:{cc}'>{l}</td>"
                    f"<td style='color:{cc}'>{s.index.min().date()}</td>"
                    f"<td style='color:{cc}'>{s.index.max().date()}</td></tr>")
            st.markdown(h+"</table></div>", unsafe_allow_html=True)
            st.caption("Regression & rolling betas use only dates where **every** series has data (inner join). "
                       "The highlighted series set the window edges — drop or swap one to extend the range.")
        # Default window = the full common overlap of Y and all factors; narrow it optionally.
        _lo, _hi = frame.index.min().date(), frame.index.max().date()
        if st.checkbox(f"Custom date range (default = full overlap {_lo} → {_hi})",
                       value=False, key="reg_daterange"):
            d1,d2=st.columns(2)
            start=d1.date_input("Start", value=_lo, min_value=_lo, max_value=_hi, key="reg_start")
            end=d2.date_input("End", value=_hi, min_value=_lo, max_value=_hi, key="reg_end")
            frame=frame[(frame.index>=pd.Timestamp(start))&(frame.index<=pd.Timestamp(end))]
        Xall=frame.drop(columns="__Y__"); yv=frame["__Y__"]
        if len(frame)<len(Xall.columns)+3:
            st.warning(f"Only {len(frame)} overlapping points — widen the range or reduce factors."); return
        cols=list(Xall.columns)
        if use_step: cols=_stepwise_backward(yv.values, Xall, cutoff)
        # Collinearity diagnostic (VIF) on the factors actually being fit.
        if len(cols)>1:
            vif=_vif(Xall[cols])
            hi=[c for c in cols if vif[c]>=5]
            vtxt=" · ".join(f"{c}: {('∞' if vif[c]==float('inf') else f'{vif[c]:.1f}')}"
                            f"{'⚠' if vif[c]>=5 else ''}" for c in cols)
            _vc=YELLOW if hi else TEXT2
            st.markdown(f'<span style="color:{_vc};font-family:Consolas;font-size:11px;">VIF '
                        f'(collinearity, &gt;5 = high, &gt;10 = severe): {vtxt}</span>',
                        unsafe_allow_html=True)
            if hi and not (use_ridge or use_enet or use_lasso):
                st.caption(f"High collinearity in {', '.join(hi)} — consider **Ridge** or **Elastic Net** "
                           "(Method above) to stabilize these betas, or drop one of the correlated factors.")
        lam=lam_manual; lam_auto=False
        if use_ridge and lam_mode.startswith("Auto"):
            lam,_gedf,_=_ridge_gcv(yv.values, Xall[cols].values); lam_auto=True
        if use_ridge:
            fit=_ridge_fit(yv.values, Xall[cols].values, lam)
        elif use_lasso or use_enet:
            _l1=[1.0] if use_lasso else [0.1,0.5,0.7,0.9,0.95,1.0]
            try:
                fit=_enet_fit(yv.values, Xall[cols].values, _l1)
            except ImportError:
                st.warning("Lasso / Elastic Net need **scikit-learn**. Add `scikit-learn` to "
                           "requirements.txt and reinstall, or pick OLS / Ridge / Stepwise."); return
            # Keep only the selected support (non-zero coefficients) for the table + decomposition.
            if fit is not None:
                _sl=fit["beta"][1:]
                _support=[c for c,b in zip(cols,_sl) if abs(b)>1e-10]
                if _support and len(_support)<len(cols):
                    _keep=[0]+[cols.index(c)+1 for c in _support]
                    for _kk in ("beta","se","t","p"): fit[_kk]=fit[_kk][_keep]
                    cols=_support
                elif not _support:
                    st.warning("Every factor was shrunk to zero at the cross-validated penalty — "
                               "widen the date range, add factors, or try Ridge."); return
        else:
            fit=_ols_fit(yv.values, Xall[cols].values)
        if fit is None:
            st.warning("Regression could not be estimated (singular design or too few points)."); return
        beta=fit["beta"]; tvals=fit["t"]; pvals=fit["p"]
        # ── Factor descriptions for the FULL starting list (not just survivors) ──
        import factors_data as _fd, html as _html
        _drows=[]
        for c in list(Xall.columns):
            d=_fd.factor_definition(c)
            if d:
                _drows.append({"Factor":c,"Region":d["region"],"Source / provider":d["source"],
                               "Data pulled from":d["pull_source"],"Definition":d["definition"],
                               "Long leg":d["long"],"Short leg":d["short"],
                               "Construction":d["construction"],"Source URL":d["pull_url"]})
            else:
                _drows.append({"Factor":c,"Region":"","Source / provider":"Market data",
                               "Data pulled from":"yfinance (ticker) / FRED (series id)",
                               "Definition":"User-selected instrument — periodic return of the price/level series.",
                               "Long leg":"","Short leg":"","Construction":"","Source URL":""})
        # Standalone, always-visible export of just the factor/description table.
        dl(pd.DataFrame(_drows), "Export factor descriptions (this table only)",
           "JAWS_factor_definitions.xlsx", "reg_defs_dl")
        with st.expander("ℹ️ Factor descriptions & sources (full starting list)"):
            _dh=["Factor","Data pulled from","Definition","Long leg","Short leg"]
            _dtbl='<div class="tbl-wrap"><table class="jaws"><tr>'+"".join(f"<th>{c}</th>" for c in _dh)+"</tr>"
            for r in _drows:
                _dtbl+=(f"<tr><td>{_html.escape(r['Factor'])}</td>"
                        f"<td style='text-align:left'>{_html.escape(r['Data pulled from'])}</td>"
                        f"<td style='text-align:left'>{_html.escape(r['Definition'])}</td>"
                        f"<td style='text-align:left'>{_html.escape(r['Long leg'])}</td>"
                        f"<td style='text-align:left'>{_html.escape(r['Short leg'])}</td></tr>")
            st.markdown(_dtbl+"</table></div>", unsafe_allow_html=True)
            st.caption("**Data pulled from** = the exact file/API we download each series from "
                       "(Ken French Data Library zip, AQR data-set xlsx, or yfinance/FRED). "
                       "The export button above includes Construction + full source URL.")
        _shrunk=use_enet or use_lasso        # L1-selected: naive p-values are invalid
        hdr=["Term","Beta","t-stat","p-value"]
        h='<div class="tbl-wrap"><table class="jaws"><tr>'+"".join(f"<th>{c}</th>" for c in hdr)+"</tr>"
        for i,term in enumerate(["Alpha (intercept)"]+cols):
            _pn=np.isnan(pvals[i]); _tn=np.isnan(tvals[i])
            sig=TEXT2 if _pn else (GREEN if pvals[i]<0.05 else (YELLOW if pvals[i]<0.10 else TEXT2))
            _tc="—" if _tn else f"{tvals[i]:+.2f}"
            _pc="—" if _pn else f"{pvals[i]:.4f}"
            h+=(f"<tr><td>{term}</td><td>{beta[i]:+.4f}</td>"
                f"<td>{_tc}</td><td style='color:{sig}'>{_pc}</td></tr>")
        st.markdown(h+"</table></div>", unsafe_allow_html=True)
        _has_cv=not np.isnan(fit.get("cv_r2", float("nan")))
        m=st.columns(5 if _has_cv else 4)
        m[0].metric("R²", f"{fit['r2']:.3f}")
        m[1].metric("Adj R²", f"{fit['adj_r2']:.3f}")
        if _has_cv: m[2].metric("CV R²", f"{fit['cv_r2']:.3f}")
        m[3 if _has_cv else 2].metric("N obs", f"{fit['n']}")
        _fnote=" (stepwise)" if use_step else ((" of "+str(len(Xall.columns))+" (selected)") if _shrunk else "")
        m[4 if _has_cv else 3].metric("Factors", f"{len(cols)}"+_fnote)
        if use_ridge:
            _lsrc="GCV-selected" if lam_auto else "manual"
            st.caption(f"**Ridge (λ={lam:.3g}, {_lsrc})** — coefficients shrunk toward zero to reduce collinearity "
                       f"variance; effective df ≈ {fit.get('edf',len(cols)):.1f} vs {len(cols)} factors. t-stats/"
                       "p-values are an effective-df approximation (ridge inference is not exact OLS). "
                       "'Auto (GCV)' minimizes generalized cross-validation error; switch to Manual to set λ (0 = OLS).")
        if _shrunk:
            _mname="Elastic Net" if use_enet else "Lasso"
            _mix=f", L1-ratio={fit.get('l1_ratio',1.0):.2g}" if use_enet else ""
            st.caption(f"**{_mname} (α={fit.get('alpha',float('nan')):.3g}{_mix}, cross-validated)** — "
                       f"kept **{len(cols)} of {len(Xall.columns)}** factors; the rest were shrunk to exactly zero. "
                       "Coefficients are penalized (biased toward zero), so **judge factors by magnitude and the "
                       "cross-validated R²**, not p-values — after L1 selection naive p-values are invalid, so they "
                       "are shown as '—'."
                       + (" Elastic Net's L2 term keeps correlated factors together (grouping) and it collapses "
                          "to Lasso when the data prefer it." if use_enet else ""))
        if use_step:
            st.caption("**Stepwise OLS (legacy)** — backward elimination on OLS p-values. ⚠ The p-values shown "
                       "above are **post-selection**: they don't account for the search that chose these factors, "
                       "so they're optimistic and **not valid inference**. Prefer Elastic Net for many factors, or "
                       "OLS on a deliberately chosen set for clean p-values.")
        if use_step and len(cols)<len(Xall.columns):
            st.caption(f"Stepwise dropped (p > {cutoff}): {', '.join(c for c in Xall.columns if c not in cols)}")
        # Scatter + fit line — only meaningful for a single X
        if len(cols)==1:
            xc=Xall[cols[0]].values
            fig=go.Figure()
            fig.add_trace(go.Scatter(x=xc,y=yv.values,mode="markers",
                marker=dict(color=BLUE,size=6,opacity=0.7),name="obs"))
            xr=np.array([xc.min(),xc.max()])
            fig.add_trace(go.Scatter(x=xr,y=beta[0]+beta[1]*xr,mode="lines",
                line=dict(color=ACCENT,width=2),name=f"fit β={beta[1]:.3f}"))
            base_layout(fig,f"{ylabel} vs {cols[0]}",h=320)
            fig.update_xaxes(title=cols[0]); fig.update_yaxes(title=ylabel)
            st.plotly_chart(fig, use_container_width=True, key="reg_chart")

        # ── Return attribution: Beta (β·X) vs idiosyncratic, by horizon ──
        st.markdown(f'<span style="color:{TEXT2};font-family:Consolas;font-size:12px;">'
                    'Return attribution — return split into Beta-driven (β·X) vs '
                    'idiosyncratic (α + residual) over each horizon</span>', unsafe_allow_html=True)
        ppy=12 if freq=="Monthly" else 252
        hz=[("1M",21),("1Y",252),("3Y",756),("5Y",1260),("10Y",2520),("Full",None)]
        if freq=="Monthly": hz=[("1M",1),("1Y",12),("3Y",36),("5Y",60),("10Y",120),("Full",None)]
        labels=[]; facv=[]; idiov=[]; totv=[]
        for lbl,N in hz:
            sub=frame if N is None else (frame.iloc[-N:] if N<=len(frame) else None)
            if sub is None or len(sub)<1: continue
            ysub=sub["__Y__"].values; Xsub=sub[cols].values
            R,R_ann,cum,idio_cum,annc,idio_ann=_attrib_geo(ysub,Xsub,beta,cols,ppy)
            use_ann=len(sub)>ppy                                 # annualize (geometric) for >1y
            fac=(sum(annc.values()) if use_ann else sum(cum.values()))
            idio=(idio_ann if use_ann else idio_cum); tot=(R_ann if use_ann else R)
            labels.append(lbl); facv.append(fac*100); idiov.append(idio*100); totv.append(tot*100)
        if labels:
            bar=go.Figure()
            bar.add_trace(go.Bar(x=labels,y=facv,name="From Beta(s) (β·X)",marker_color=BLUE))
            bar.add_trace(go.Bar(x=labels,y=idiov,name="Idiosyncratic (α+resid)",marker_color=YELLOW))
            base_layout(bar,f"{ylabel} — return attribution by horizon (annualized for >1Y)","%",h=330)
            bar.update_layout(barmode="relative")
            bar.add_hline(y=0,line=dict(color=TEXT3,dash="dash"))
            for i,l in enumerate(labels):
                bar.add_annotation(x=l,y=totv[i],text=f"{totv[i]:+.0f}%",showarrow=False,
                                   yshift=11 if totv[i]>=0 else -13,font=dict(size=11,color=TEXT1))
            st.plotly_chart(bar, use_container_width=True, key="reg_attr_bar")
            # Companion: share of return (each bar sums to 100%)
            pf=[(facv[i]/totv[i]*100 if abs(totv[i])>1e-9 else 0.0) for i in range(len(labels))]
            pi=[(idiov[i]/totv[i]*100 if abs(totv[i])>1e-9 else 0.0) for i in range(len(labels))]
            pbar=go.Figure()
            pbar.add_trace(go.Bar(x=labels,y=pf,name="From Beta(s) %",marker_color=BLUE,
                text=[f"{v:.0f}%" for v in pf],textposition="inside",insidetextanchor="middle"))
            pbar.add_trace(go.Bar(x=labels,y=pi,name="Idiosyncratic %",marker_color=YELLOW,
                text=[f"{v:.0f}%" for v in pi],textposition="inside",insidetextanchor="middle"))
            base_layout(pbar,f"{ylabel} — share of return (Beta(s) vs idiosyncratic = 100%)","%",h=300)
            pbar.update_layout(barmode="relative")
            pbar.add_hline(y=0,line=dict(color=TEXT3,dash="dash"))
            pbar.add_hline(y=100,line=dict(color=TEXT3,dash="dot"))
            st.plotly_chart(pbar, use_container_width=True, key="reg_attr_share")
            atab=pd.DataFrame({"Horizon":labels,"Total %":[round(x,1) for x in totv],
                               "From Beta(s) %":[round(x,1) for x in facv],
                               "Idiosyncratic %":[round(x,1) for x in idiov],
                               "Beta share %":[round(x,1) for x in pf],
                               "Idiosyncratic share %":[round(x,1) for x in pi]})
            st.caption("Top bars = total return split into **Beta-driven** (β·X, blue) and **idiosyncratic** "
                       "(α + residual, yellow); label is the total. Totals are **compounded** (Π(1+r)−1, so they "
                       "match a spreadsheet cumulative return); **1M/1Y are the cumulative period return, "
                       "3Y/5Y/10Y/Full are the geometric annualized (CAGR).** Contributions are **Cariño log-"
                       "linked** so Beta + idiosyncratic still sum exactly to the compounded total. Bottom bars = "
                       "the same split as a **share of total (100%)**; opposite-sign pieces can push a share past "
                       "100% while the other goes negative (they still net to 100%). Horizons longer than the "
                       "loaded history are skipped.")
            dl(atab, "Export attribution", "JAWS_regression_attribution.xlsx", "reg_attr_dl")

            # ── Per-factor breakout: return contribution & risk (variance) contribution ──
            import numpy as np
            hz_lbls=[]; ret_by={c:[] for c in cols}; ret_idio=[]
            rsk_by={c:[] for c in cols}; rsk_idio=[]
            vol_by={c:[] for c in cols}; vol_idio=[]; vol_tot=[]
            for hlbl,N in hz:
                sub=frame if N is None else (frame.iloc[-N:] if (N is not None and N<=len(frame)) else None)
                if sub is None or len(sub)<3: continue
                hz_lbls.append(hlbl)
                ysub=sub["__Y__"].values; Xsub=sub[cols].values
                # Geometric (Cariño-linked) return contributions — sum to the compounded total.
                _R,_Rann,_cum,_idc,_annc,_ida=_attrib_geo(ysub,Xsub,beta,cols,ppy)
                _use_ann=len(sub)>ppy
                for c in cols:
                    ret_by[c].append((_annc[c] if _use_ann else _cum[c])*100)
                ret_idio.append((_ida if _use_ann else _idc)*100)
                resid=ysub-(beta[0]+Xsub@beta[1:])
                parts={c:float(beta[j+1]*np.cov(ysub,Xsub[:,j],ddof=1)[0,1]) for j,c in enumerate(cols)}
                iv=float(np.var(resid,ddof=1)); tot=sum(parts.values())+iv
                if abs(tot)<1e-12: tot=1.0
                vol_ann=float(np.std(ysub,ddof=1))*np.sqrt(ppy)*100     # annualized vol of Y (%)
                vol_tot.append(vol_ann)
                for c in cols:
                    share=parts[c]/tot                                  # share of variance
                    rsk_by[c].append(share*100); vol_by[c].append(share*vol_ann)
                rsk_idio.append(iv/tot*100); vol_idio.append((iv/tot)*vol_ann)
            if hz_lbls:
                def _stacked(series_map, idio_vals, title, ysuf, key, tots=None, hundred=False):
                    fg=go.Figure()
                    for j,c in enumerate(cols):
                        fg.add_trace(go.Bar(x=hz_lbls,y=series_map[c],name=c,marker_color=PALETTE[j%len(PALETTE)]))
                    fg.add_trace(go.Bar(x=hz_lbls,y=idio_vals,name="Idiosyncratic",marker_color=TEXT3))
                    base_layout(fg,title,ysuf,h=340); fg.update_layout(barmode="relative")
                    fg.add_hline(y=0,line=dict(color=TEXT3,dash="dash"))
                    if hundred: fg.add_hline(y=100,line=dict(color=TEXT3,dash="dot"))
                    if tots:
                        for i,l in enumerate(hz_lbls):
                            fg.add_annotation(x=l,y=tots[i],text=f"{tots[i]:.1f}%",showarrow=False,
                                              yshift=10,font=dict(size=10,color=TEXT1))
                    st.plotly_chart(fg, use_container_width=True, key=key)
                _stacked(ret_by, ret_idio, f"{ylabel} — return contribution by factor (annualized >1Y)","%","reg_attr_byfac")
                _stacked(rsk_by, rsk_idio, f"{ylabel} — contribution to risk (variance %)","%","reg_attr_risk", hundred=True)
                _stacked(vol_by, vol_idio, f"{ylabel} — contribution to volatility (annualized %)","%","reg_attr_vol", tots=vol_tot)
                st.caption("**Return contribution** (top): each factor's βᵢ·Xᵢ per horizon + idiosyncratic, "
                           "**Cariño-linked** so they sum to the **compounded** total return (geometric annualized "
                           "for >1Y). **Risk (variance %)** (middle): each factor's share of total variance "
                           "(βᵢ·Cov(Y,Xᵢ)), normalized to 100%. **Volatility (bottom):** the same risk shares scaled by "
                           "the annualized vol so the bars sum to Y's annualized vol (e.g. a factor that is 50% of risk "
                           "on 15% vol = 7.5%). Stepwise is on by default to keep the breakout readable.")
                # ── One-click Excel export of the whole factor decomposition (all tables/chart data) ──
                import io as _io
                _terms=["Alpha (intercept)"]+cols
                _xbuf=_io.BytesIO()
                with pd.ExcelWriter(_xbuf, engine="xlsxwriter") as _xw:
                    pd.DataFrame({"Term":_terms,"Beta":[round(float(b),6) for b in beta],
                                  "t_stat":[round(float(t),4) for t in tvals],
                                  "p_value":[round(float(p),6) for p in pvals]}).to_excel(_xw,sheet_name="Coefficients",index=False)
                    pd.DataFrame([{"Y":ylabel,"Frequency":freq,"Estimator":("Ridge" if use_ridge else "OLS"),
                                   "Ridge_lambda":(lam if use_ridge else ""),"R2":round(fit["r2"],4),
                                   "Adj_R2":round(fit["adj_r2"],4),"N_obs":fit["n"],"Factors":len(cols),
                                   "Stepwise":use_step}]).to_excel(_xw,sheet_name="Fit stats",index=False)
                    atab.to_excel(_xw,sheet_name="Attribution",index=False)
                    pd.DataFrame({"Horizon":hz_lbls, **{c:ret_by[c] for c in cols},
                                  "Idiosyncratic":ret_idio}).to_excel(_xw,sheet_name="Return contribution",index=False)
                    pd.DataFrame({"Horizon":hz_lbls, **{c:rsk_by[c] for c in cols},
                                  "Idiosyncratic":rsk_idio}).to_excel(_xw,sheet_name="Risk variance pct",index=False)
                    pd.DataFrame({"Horizon":hz_lbls, **{c:vol_by[c] for c in cols},
                                  "Idiosyncratic":vol_idio,"Total ann vol":vol_tot}).to_excel(_xw,sheet_name="Volatility pct",index=False)
                    # Definitions & sources for every factor actually in the model.
                    import factors_data as _fd
                    _defrows=[]
                    for c in cols:
                        d=_fd.factor_definition(c)
                        if d:
                            _defrows.append({"Factor (in model)":c,"Name":d["factor"],"Region":d["region"],
                                             "Source / provider":d["source"],"Data pulled from":d["pull_source"],
                                             "Definition":d["definition"],"Long leg":d["long"],"Short leg":d["short"],
                                             "Construction":d["construction"],"Source URL":d["pull_url"]})
                        else:
                            _defrows.append({"Factor (in model)":c,"Name":c,"Region":"","Source / provider":
                                             "Market data","Data pulled from":"yfinance (ticker) / FRED (series id)",
                                             "Definition":"User-selected instrument — periodic return of the price/level series.",
                                             "Long leg":"","Short leg":"","Construction":"","Source URL":""})
                    pd.DataFrame(_defrows).to_excel(_xw,sheet_name="Factor definitions",index=False)
                st.download_button("⬇ Export full factor decomposition (Excel — all tables & chart data)",
                    data=_xbuf.getvalue(), file_name="JAWS_factor_decomposition.xlsx", key="reg_full_dl",
                    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    use_container_width=True)

        # ── Rolling multivariate betas of the model's factors (significance-styled) ──
        import numpy as np
        st.divider()
        st.markdown(f'<span style="color:{TEXT2};font-family:Consolas;font-size:12px;">'
                    'Rolling factor betas — multivariate β of each model factor over time; '
                    '<b>solid &amp; thick</b> where significant (p&lt;0.05), <b>dotted</b> where not</span>',
                    unsafe_allow_html=True)
        # Rolling betas run on ALL factors you entered (full rolling multivariate OLS), not just the
        # ones the main model (Lasso/Elastic Net) selected — so every input factor is available.
        _rbcols=list(Xall.columns)
        _wmin=len(_rbcols)+3
        if len(frame) <= _wmin+1:
            st.caption("Not enough observations for a rolling window here — widen the date range or reduce factors.")
        else:
            _sig_cols=[c for i,c in enumerate(cols) if pvals[i+1]<0.05]   # model-significant → default plot
            _unit="months" if freq=="Monthly" else "days"
            _wmax=len(frame)-1
            _wdef=max(_wmin, min(36 if freq=="Monthly" else 120, _wmax))
            rc1,rc2=st.columns([1,2])
            rw=int(rc1.number_input(f"Rolling window ({_unit})", min_value=_wmin, max_value=_wmax,
                                    value=_wdef, step=1, key="reg_mbwin"))
            pick=rc2.multiselect("Factors to plot", _rbcols,
                                 default=[c for c in (_sig_cols or _rbcols) if c in _rbcols][:6], key="reg_mbfac")
            if pick:
                _Y=frame["__Y__"].values; _X=frame[_rbcols].values; _idx=frame.index
                _ci={c:_rbcols.index(c) for c in pick}
                bser={c:[] for c in pick}; pser={c:[] for c in pick}; dts=[]
                for t in range(rw, len(frame)+1):
                    f2=_ols_fit(_Y[t-rw:t], _X[t-rw:t]); dts.append(_idx[t-1])
                    for c in pick:
                        if f2 is None: bser[c].append(np.nan); pser[c].append(np.nan)
                        else:
                            j=_ci[c]; bser[c].append(float(f2["beta"][j+1])); pser[c].append(float(f2["p"][j+1]))
                mbfig=go.Figure()
                for i,c in enumerate(pick):
                    col=PALETTE[i%len(PALETTE)]
                    bv=np.array(bser[c],float); pv=np.array(pser[c],float)
                    mbfig.add_trace(go.Scatter(x=dts,y=bv,mode="lines",name=c,opacity=0.6,
                        line=dict(color=col,width=1,dash="dot"),
                        hovertemplate=c+": β=%{y:.2f}<extra></extra>"))
                    sig=np.where(pv<0.05, bv, np.nan)
                    mbfig.add_trace(go.Scatter(x=dts,y=sig,mode="lines",showlegend=False,
                        line=dict(color=col,width=3),connectgaps=False,
                        hovertemplate=c+" (p&lt;0.05): β=%{y:.2f}<extra></extra>"))
                mbfig.add_hline(y=0,line=dict(color=TEXT3,dash="dash"))
                base_layout(mbfig,f"Rolling {rw}-{_unit[:2]} factor betas  ·  solid = significant (p<0.05)","",h=430)
                st.plotly_chart(mbfig, use_container_width=True, key="reg_mbchart")
                st.caption("Each line = a factor's β from a **rolling multivariate OLS on all the factors you "
                           "entered** (partial / holding-others-constant) — independent of the main model's "
                           "Lasso/Elastic-Net selection, so **every input factor is available here**, not just the "
                           "selected ones. **Solid & thick** where that factor is significant in the window "
                           "(p<0.05); **dotted** where it isn't. Default plots the full-sample significant factors — "
                           "add/remove any above.")
                try:
                    _xls=rolling_beta_xlsx(dts, bser, pser, pick, rw, _unit[:2]); _charted=True
                except Exception:
                    _mbdf=pd.DataFrame({"Date":[pd.Timestamp(d).tz_localize(None) if pd.Timestamp(d).tzinfo
                                                else pd.Timestamp(d) for d in dts]})
                    for c in pick: _mbdf[f"{c} beta"]=bser[c]; _mbdf[f"{c} p-value"]=pser[c]
                    _xls=xlsx_bytes(_mbdf); _charted=False
                st.download_button("⬇ Export rolling betas + p-values"+(" (Excel with charts)" if _charted else ""),
                    data=_xls, file_name="JAWS_rolling_factor_betas.xlsx", key="reg_mb_dl",
                    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
                st.caption("The Excel export includes each factor's rolling **β and p-value**"
                           +(", plus a native **Excel line chart per factor** (dotted = full β, solid = where "
                             "p<0.05) and green-highlighted significant p-values — formatted by significance "
                             "out of the box." if _charted else " (charts unavailable for this selection)."))

        # ── Rolling beta & p-value (own choice menu) ──
        st.divider()
        st.markdown(f'<span style="color:{TEXT2};font-family:Consolas;font-size:12px;">'
                    'Rolling beta &amp; p-value — pick X &amp; Y, window, and time frame</span>',
                    unsafe_allow_html=True)
        if "reg_rbx" not in st.session_state: st.session_state["reg_rbx"]="SPY"
        if "reg_rby" not in st.session_state: st.session_state["reg_rby"]="AGG"
        rb1,rb2=st.columns(2)
        with rb1:
            st.caption(f"X (independent) — currently **{st.session_state['reg_rbx']}**")
            if _HAS_SEARCHBOX:
                _x=st_searchbox(search_instruments, placeholder="Search a ticker / name / FRED id…", key="reg_rbx_sb")
                if _x: st.session_state["reg_rbx"]=_x
            else:
                st.session_state["reg_rbx"]=st.text_input("X", st.session_state["reg_rbx"], key="reg_rbx_ti",
                                                          label_visibility="collapsed").strip()
        with rb2:
            st.caption(f"Y (dependent) — currently **{st.session_state['reg_rby']}**")
            if _HAS_SEARCHBOX:
                _y=st_searchbox(search_instruments, placeholder="Search a ticker / name / FRED id…", key="reg_rby_sb")
                if _y: st.session_state["reg_rby"]=_y
            else:
                st.session_state["reg_rby"]=st.text_input("Y", st.session_state["reg_rby"], key="reg_rby_ti",
                                                          label_visibility="collapsed").strip()
        bx=str(st.session_state["reg_rbx"]).strip(); by=str(st.session_state["reg_rby"]).strip()
        unitf="months" if freq=="Monthly" else "days"
        rb3,rb4,rb5=st.columns([1,1,1])
        w=int(rb3.number_input(f"Rolling window ({unitf})", min_value=3, max_value=2000,
                               value=(24 if freq=="Monthly" else 120), step=1, key="reg_rw"))
        bs=rb4.date_input("Series start", value=date.today()-relativedelta(years=10),
                          min_value=date(1950,1,1), key="reg_rbs")
        be=rb5.date_input("Series end", value=date.today(), key="reg_rbe")
        bb1,bb2=st.columns(2)
        beta_avg=bb1.checkbox("Beta: show average", value=True, key="reg_rb_avg")
        beta_sd=bb2.checkbox("Beta: show ±2σ bands", value=True, key="reg_rb_sd")
        for lbl,sym in [("X",bx),("Y",by)]:
            if sym:
                nm,px=resolve_ticker(sym)
                col = GREEN if (nm or px) else YELLOW
                txtc = f"{nm or 'found'}" if (nm or px) else "trying as FRED id"
                st.markdown(f'<span style="color:{col};font-size:12px;">'
                            f'{"✅" if (nm or px) else "⚠"} {lbl}: {sym.upper()} — {txtc}</span>',
                            unsafe_allow_html=True)
        if not bx or not by or bx.upper()==by.upper():
            st.caption("Enter two different series for rolling beta."); return
        sxx=_corr_change_series("auto", bx, freq); syy=_corr_change_series("auto", by, freq)
        blo=pd.Timestamp(bs); bhi=pd.Timestamp(be)
        if sxx is not None: sxx=sxx[(sxx.index>=blo)&(sxx.index<=bhi)]
        if syy is not None: syy=syy[(syy.index>=blo)&(syy.index<=bhi)]
        rdf=pd.concat([sxx.rename("x"),syy.rename("y")],axis=1,join="inner").dropna() \
            if (sxx is not None and syy is not None) else pd.DataFrame()
        if len(rdf) <= w:
            st.caption(f"Need more than {w} overlapping points — widen the time frame "
                       f"or shrink the window."); return
        xv=rdf["x"].values; yv=rdf["y"].values; idx=rdf.index
        betas=[]; pvals=[]; rix=[]
        for i in range(w, len(rdf)+1):
            lr_w=stats.linregress(xv[i-w:i], yv[i-w:i])
            betas.append(lr_w.slope); pvals.append(lr_w.pvalue); rix.append(idx[i-1])
        rb=pd.Series(betas,index=rix); rp=pd.Series(pvals,index=rix)
        unit="mo" if freq=="Monthly" else "d"
        xlbl=bx.upper(); ylbl=by.upper()
        bcol,pcol=st.columns(2)
        with bcol:
            bf=go.Figure()
            bf.add_trace(go.Scatter(x=rb.index,y=rb.values,mode="lines",line=dict(color=ACCENT,width=1.6)))
            if beta_avg:
                bf.add_hline(y=float(rb.mean()),line=dict(color=BLUE,dash="dot"),
                             annotation_text=f"avg {float(rb.mean()):.2f}")
            if beta_sd:
                _bmu=float(rb.mean()); _bsd=float(rb.std())
                bf.add_hline(y=_bmu+2*_bsd,line=dict(color=RED,dash="dash"),annotation_text="+2σ")
                bf.add_hline(y=_bmu-2*_bsd,line=dict(color=GREEN,dash="dash"),annotation_text="-2σ")
            bf.add_hline(y=0,line=dict(color=TEXT3,dash="dash"))
            base_layout(bf,f"Rolling {w}{unit} Beta · {ylbl} on {xlbl}  (now {rb.iloc[-1]:.2f})",h=290)
            st.plotly_chart(bf, use_container_width=True, key="reg_rbeta")
        with pcol:
            pf=go.Figure()
            pf.add_trace(go.Scatter(x=rp.index,y=rp.values,mode="lines",
                line=dict(color=YELLOW,width=1.6)))
            pf.add_hline(y=0.05,line=dict(color=GREEN,dash="dash"),annotation_text="0.05 sig")
            pf.add_hline(y=0.01,line=dict(color=GREEN,dash="dot"),annotation_text="0.01")
            base_layout(pf,f"Rolling {w}{unit} p-value  (now {rp.iloc[-1]:.4f})",h=320)
            # extend axis a little below 0 so near-zero (highly significant) values
            # are clearly visible instead of pinned to the bottom edge
            top=min(1.0, max(0.15, float(rp.max())*1.1))
            pf.update_yaxes(range=[-0.03, top])
            st.plotly_chart(pf, use_container_width=True, key="reg_rp")
        rolldf=pd.DataFrame({"Date":rb.index,"Beta":rb.values,"p_value":rp.values})
        dl(rolldf, "Export rolling beta/p-value", "JAWS_rolling_regression.xlsx", "reg_roll_dl")

# ════════════════════════════════════════════════════════════════
# BULK DATA EXPORTER
# ════════════════════════════════════════════════════════════════
@st.cache_data(ttl=1800, show_spinner=False)
def tool_series_catalog():
    """Named time-series from the tool itself → {label: (kind, (dates, values))}.
    kind 'factor' = decimal periodic returns; kind 'level' = level series (already scaled)."""
    cat={}
    try:
        fd=factor_data()
        for sect in ("daily","monthly"):
            for r in fd.get(sect,[]):
                if r.get("error"): continue
                cat[f"Factor: {r['name']} ({'D' if r['is_daily'] else 'M'})"]=(
                    "factor",(r["raw_dates"], r["raw_rets"]))
    except Exception: pass
    for loader,pfx in [(spreads_analytics,"Spread"),(rates_analytics,"Rate"),
                       (funding_analytics,"Funding"),(inflation_analytics,"Inflation")]:
        try:
            for r in loader():
                if r.get("error") or not r.get("raw_dates"): continue
                cat[f"{pfx}: {r['name']}"]=("level",(r["raw_dates"], r["raw_values"]))
        except Exception: pass
    return cat

# ════════════════════════════════════════════════════════════════
# CORRELATION MATRIX
# ════════════════════════════════════════════════════════════════
@st.cache_data(ttl=900, show_spinner=False)
def seg_catalog():
    import market_data as md
    return {"Equity Indices":dict(md.INDICES),"Volatility & Correlation":dict(md.VOLATILITY),
            "FX":dict(md.FX),"Fixed Income":dict(md.FIXED_INCOME),"Municipals":dict(md.MUNIS),
            "Factor ETFs":dict(md.FACTORS),"Commodities":dict(md.COMMODITIES),"US Sectors":dict(md.SECTORS),
            "Hedge Funds":dict(getattr(md,"HEDGE_FUNDS",{})),
            "Risk Premia":dict(getattr(md,"RISK_PREMIA",{})),
            "AQR Strategies":dict(getattr(md,"AQR_FUNDS",{})),
            "Crypto":dict(getattr(md,"CRYPTO",{}))}

def _corr_change_series(kind, payload, freq):
    """Return a period-change series (returns for prices/factors, diff for levels)."""
    import fi_spreads as fs
    s=None
    if isinstance(payload,str) and payload.startswith("FRED:"):
        kind="level_series"                  # macro pseudo-instrument → diff, not pct
        s=md_history(payload)
    elif kind=="ticker":
        s=md_return_history(payload)         # total-return basis for the return math
    elif kind=="auto":                       # individual entry: ticker, else FRED
        s=md_return_history(payload)
        if s is None or s.empty:
            d,v=fs._fred_fetch_all(payload)
            if d: s=pd.Series(v,index=pd.to_datetime(d)); kind="level"
    elif kind=="level":
        d,v=payload; s=pd.Series(v,index=pd.to_datetime(d))
    elif kind=="factor":
        d,v=payload; s=pd.Series(v,index=pd.to_datetime(d))
    if s is None or len(s)==0: return None
    s=s.sort_index()
    if kind=="factor":
        if freq=="Monthly": s=(1+s).resample("ME").prod()-1
        return s.dropna()                    # periodic return (corr is scale-invariant)
    if freq=="Monthly": s=s.resample("ME").last()
    chg = s.diff() if kind in ("level","level_series") else s.pct_change()
    return chg.dropna()

def panel_corr():
    st.markdown('<div style="margin-top:8px;"></div>', unsafe_allow_html=True)
    with st.container(border=True):
        st.markdown('<span class="jaws-logo" style="font-size:16px;padding:3px 10px;">CORR</span> '
                    '<span class="jaws-title" style="font-size:15px;">Correlation Matrix</span> '
                    '<span class="jaws-sub">returns/changes · green = low, red = high</span>',
                    unsafe_allow_html=True)
        c1,c2,c3=st.columns([1,1,1])
        freq=c1.radio("Frequency",["Monthly","Daily"],horizontal=True,key="corr_freq")
        start=c2.date_input("Start", value=date.today()-relativedelta(years=3),
                            min_value=date(1950,1,1), key="corr_start")
        end=c3.date_input("End", value=date.today(), key="corr_end")

        segs=seg_catalog()
        seg_pick=st.multiselect("Add whole table segments", list(segs.keys()),
                                default=["FX"], key="corr_segs")
        catalog=tool_series_catalog()
        tool_pick=st.multiselect("Add factors · spreads · rates · funding",
                                 list(catalog.keys()), key="corr_tools")
        if "corr_syms" not in st.session_state: st.session_state["corr_syms"]=[]
        if _HAS_SEARCHBOX:
            sel=st_searchbox(search_instruments, placeholder="Search & add an individual ticker…",
                             key="corr_sb")
            if sel and sel not in st.session_state["corr_syms"]:
                st.session_state["corr_syms"].append(sel)
        import re as _re
        paste=st.text_input("…or paste tickers/IDs (comma separated)", "", key="corr_paste")
        pasted=[t.strip() for t in _re.split(r"[,\s]+", paste) if t.strip()]

        if st.button("Clear selections", key="corr_clear"):
            st.session_state["corr_syms"]=[]; st.rerun()

        # ── assemble selected items: label -> (kind, payload) ──
        items={}
        for seg in seg_pick:
            for name,sym in segs[seg].items(): items[name]=("ticker",sym)
        for t in tool_pick:
            kind,payload=catalog[t]; items[t.split(": ",1)[-1]]=(kind,payload)
        for sym in list(dict.fromkeys(st.session_state["corr_syms"]+pasted)):
            items[sym]=("auto",sym)
        if len(items)<2:
            st.info("Add at least 2 series (segments, factors, or tickers) to build the matrix.")
            return
        if len(items)>45:
            st.warning(f"{len(items)} series selected — showing first 45 for readability.")
            items=dict(list(items.items())[:45])

        lo=pd.Timestamp(start); hi=pd.Timestamp(end)
        cols={}
        with st.spinner(f"Building {freq.lower()} correlation for {len(items)} series…"):
            for label,(kind,payload) in items.items():
                s=_corr_change_series(kind,payload,freq)
                if s is None or s.empty: continue
                s=s[(s.index>=lo)&(s.index<=hi)]
                if len(s)>=3: cols[label]=s
        if len(cols)<2:
            st.warning("Not enough overlapping data — widen the date range."); return
        df=pd.concat(cols, axis=1, sort=True)
        corr=df.corr()                       # pairwise complete observations
        labels=list(corr.columns); n=len(labels)
        import numpy as np
        vals=corr.values                     # correlations (-1..1), shown as 2-dp decimals
        fsize=11 if n<=14 else (9 if n<=22 else 7)
        # Mask the diagonal (self-correlation = 1.00): no color, no number → black
        z=vals.astype(float).copy()
        np.fill_diagonal(z, np.nan)
        txt=np.empty((n,n), dtype=object)
        for i in range(n):
            for j in range(n):
                txt[i,j]="" if i==j else f"{vals[i,j]:.2f}"
        fig=go.Figure(go.Heatmap(
            z=z, x=labels, y=labels, zmin=-1, zmax=1,
            # Excel-style 3-colour scale: green (low) → yellow → red (high)
            colorscale=[[0.0,"#63be7b"],[0.5,"#ffeb84"],[1.0,"#f8696b"]],
            showscale=False, xgap=1, ygap=1, hoverongaps=False,
            text=txt, texttemplate="%{text}",
            textfont=dict(size=fsize, color="#1a1a1a")))
        fig.update_layout(template="plotly_dark", paper_bgcolor=BG, plot_bgcolor=BG,
            height=max(420, 30*n+150), margin=dict(l=10,r=10,t=34,b=10),
            font=dict(family="Consolas", color=TEXT2, size=10),
            title=dict(text=f"{freq} return correlation · {df.index[0].date()} → {df.index[-1].date()}",
                       font=dict(size=13)))
        fig.update_xaxes(side="top", tickangle=-90, tickfont=dict(size=10,color=TEXT1))
        fig.update_yaxes(autorange="reversed", tickfont=dict(size=10,color=TEXT1))
        st.plotly_chart(fig, use_container_width=True, key="corr_chart")
        out=corr.copy(); out.insert(0,"Series",out.index)
        dl(out, "Export matrix", "JAWS_correlation.xlsx", "corr_dl")
        st.caption("Equity-index returns use **total return** where a TR index exists (S&P 500 / Nasdaq / "
                   "Russell); other indexes are price return; FRED series are level changes — matching the "
                   "top return tables.")

        # ── Rolling correlation between two chosen series ──
        st.divider()
        st.markdown(f'<span style="color:{TEXT2};font-family:Consolas;font-size:12px;">'
                    'Rolling correlation — pick two series, window, and time frame</span>',
                    unsafe_allow_html=True)
        # Standalone pair (any instrument in the database) — type-ahead search; defaults SPY vs AGG.
        if "corr_a" not in st.session_state: st.session_state["corr_a"]="SPY"
        if "corr_b" not in st.session_state: st.session_state["corr_b"]="AGG"
        rc1,rc2=st.columns(2)
        with rc1:
            st.caption(f"Series A — currently **{st.session_state['corr_a']}**")
            if _HAS_SEARCHBOX:
                _sa=st_searchbox(search_instruments, placeholder="Search a ticker / name / FRED id…", key="corr_a_sb")
                if _sa: st.session_state["corr_a"]=_sa
            else:
                st.session_state["corr_a"]=st.text_input("Series A", st.session_state["corr_a"], key="corr_a_ti",
                                                         label_visibility="collapsed").strip()
        with rc2:
            st.caption(f"Series B — currently **{st.session_state['corr_b']}**")
            if _HAS_SEARCHBOX:
                _sb=st_searchbox(search_instruments, placeholder="Search a ticker / name / FRED id…", key="corr_b_sb")
                if _sb: st.session_state["corr_b"]=_sb
            else:
                st.session_state["corr_b"]=st.text_input("Series B", st.session_state["corr_b"], key="corr_b_ti",
                                                         label_visibility="collapsed").strip()
        a=str(st.session_state["corr_a"]).strip(); b=str(st.session_state["corr_b"]).strip()
        unit="months" if freq=="Monthly" else "days"
        rc3,rc4,rc5=st.columns([1,1,1])
        win=rc3.number_input(f"Rolling window ({unit})", min_value=2, max_value=2000,
                             value=(6 if freq=="Monthly" else 90), step=1, key="corr_win")
        rs=rc4.date_input("Series start", value=date.today()-relativedelta(years=10),
                          min_value=date(1950,1,1), key="corr_rstart")
        re_=rc5.date_input("Series end", value=date.today(), key="corr_rend")
        rcb1,rcb2=st.columns(2)
        rc_avg=rcb1.checkbox("Show average", value=True, key="corr_roll_avg")
        rc_sd=rcb2.checkbox("Show ±2σ bands", value=True, key="corr_roll_sd")
        # live confirmation
        for lbl,sym in [("A",a),("B",b)]:
            if sym:
                nm,px=resolve_ticker(sym)
                if nm or px:
                    st.markdown(f'<span style="color:{GREEN};font-size:12px;">✅ {lbl}: {sym.upper()} — '
                                f'{nm or "found"}</span>', unsafe_allow_html=True)
                else:
                    st.markdown(f'<span style="color:{YELLOW};font-size:12px;">⚠ {lbl}: {sym.upper()} '
                                f'— trying as FRED id</span>', unsafe_allow_html=True)
        if not a or not b or a.upper()==b.upper():
            st.caption("Enter two different series for a rolling correlation.")
        else:
            sa=_corr_change_series("auto", a, freq); sb=_corr_change_series("auto", b, freq)
            rlo=pd.Timestamp(rs); rhi=pd.Timestamp(re_)
            if sa is not None: sa=sa[(sa.index>=rlo)&(sa.index<=rhi)]
            if sb is not None: sb=sb[(sb.index>=rlo)&(sb.index<=rhi)]
            pair=pd.concat([sa.rename("a"),sb.rename("b")],axis=1,join="inner").dropna() \
                 if (sa is not None and sb is not None) else pd.DataFrame()
            roll=pair["a"].rolling(int(win)).corr(pair["b"]).dropna() if not pair.empty else pd.Series(dtype=float)
            if roll.empty:
                st.caption("Not enough overlapping data for that window / time frame.")
            else:
                rfig=go.Figure()
                rfig.add_trace(go.Scatter(x=roll.index,y=roll.values,mode="lines",
                    line=dict(color=ACCENT,width=1.6)))
                rfig.add_hline(y=0,line=dict(color=TEXT3,dash="dash"))
                if rc_avg:
                    rfig.add_hline(y=float(roll.mean()),line=dict(color=BLUE,dash="dot"),
                                   annotation_text=f"avg {float(roll.mean()):.2f}")
                _ylo,_yhi=-1.0,1.0
                if rc_sd:
                    _mu=float(roll.mean()); _sd=float(roll.std())
                    _up,_dn=_mu+2*_sd,_mu-2*_sd
                    rfig.add_hline(y=_up,line=dict(color=RED,dash="dash"),annotation_text=f"+2σ {_up:.2f}")
                    rfig.add_hline(y=_dn,line=dict(color=GREEN,dash="dash"),annotation_text=f"-2σ {_dn:.2f}")
                    # Correlation is bounded [-1,1] but mean±2σ can exceed it — widen the axis
                    # so the upper/lower bands stay visible instead of being clipped.
                    _ylo=min(_ylo,_dn); _yhi=max(_yhi,_up)
                base_layout(rfig,f"Rolling {win}-{'mo' if freq=='Monthly' else 'd'} correlation · "
                            f"{a} vs {b}  (now {roll.iloc[-1]:+.2f})", h=300)
                _pad=0.05*(_yhi-_ylo)
                rfig.update_yaxes(range=[_ylo-_pad,_yhi+_pad])
                st.plotly_chart(rfig, use_container_width=True, key="corr_roll")
                rdf=pd.DataFrame({"Date":roll.index,"RollingCorr":roll.values})
                dl(rdf, "Export rolling corr", "JAWS_rolling_corr.xlsx", "corr_roll_dl")

@st.cache_data(ttl=3600, show_spinner=False)
def _lseg_issuance(months, min_usd):
    import lseg_data as L
    return L.fetch_issuance_history(months_back=int(months), min_usd=int(min_usd))

@st.cache_data(ttl=3600, show_spinner=False)
def _lseg_convertibles(months, min_usd):
    import lseg_data as L
    return L.fetch_convertibles_history(months_back=int(months), min_usd=int(min_usd))

@st.cache_data(ttl=3600, show_spinner=False)
def _lseg_ipos(months, region, min_mktcap_usd):
    import lseg_data as L
    return L.fetch_ipos_history(months_back=int(months), region=region, min_mktcap_usd=int(min_mktcap_usd))

@st.cache_data(ttl=1800, show_spinner=False)
def _lseg_fwd_val(rics_tuple, fields_tuple):
    import lseg_data as L
    return L.fetch_forward_valuation(list(rics_tuple), list(fields_tuple))

@st.cache_data(ttl=3600, show_spinner=False)
def _lseg_fwd_pe(ric, years):
    import lseg_data as L
    return L.fetch_forward_pe_history(ric=ric, years=int(years))

@st.cache_data(ttl=300, show_spinner=False)
def _load_index_aggs():
    """Read the daily constituent-aggregate history (written by the GitHub Action)."""
    import os
    here=os.path.dirname(os.path.abspath(__file__))
    for p in ("data/index_aggregates.csv", os.path.join(here,"..","data","index_aggregates.csv"),
              os.path.join(here,"data","index_aggregates.csv")):
        try:
            if os.path.exists(p):
                return pd.read_csv(p)
        except Exception:
            pass
    return pd.DataFrame()

@st.cache_data(ttl=600, show_spinner=False)
def _lseg_search(term):
    """Type-ahead name/ticker → RIC search for the LSEG forward-valuation picker."""
    import lseg_data as L
    try: return L.search_lseg_instruments(term)
    except Exception: return []

def _cumulate(df, cols):
    """Return a copy of df with the given numeric columns replaced by their running sum."""
    out = df.copy()
    for c in cols:
        out[c] = out[c].astype(float).cumsum()
    return out

def _lseg_finish(fig, x, total, show_cum, roll, title, left_suffix, right_title, key):
    """Overlay cumulative and/or rolling-sum lines (right axis) on a monthly bar chart, then render.
    `total` = the monthly series the overlays are computed from; `roll` = list of window sizes."""
    tot = pd.Series([float(v) for v in total])
    _ROLLC = [CYAN, YELLOW, GREEN, BLUE]
    if show_cum:
        fig.add_trace(go.Scatter(x=list(x), y=tot.cumsum(), name="Cumulative", yaxis="y2",
                                 mode="lines", line=dict(color=TEXT1, width=2.4)))
    for i, w in enumerate(sorted(int(r) for r in roll)):
        fig.add_trace(go.Scatter(x=list(x), y=tot.rolling(w).sum(), name=f"Rolling {w}m", yaxis="y2",
                                 mode="lines", line=dict(color=_ROLLC[i % len(_ROLLC)], width=2)))
    base_layout(fig, title, left_suffix, h=440)
    if show_cum or roll:
        fig.update_layout(yaxis2=dict(overlaying="y", side="right", showgrid=False,
                                      title=right_title, rangemode="tozero"))
    st.plotly_chart(fig, use_container_width=True, key=key)

def panel_lseg():
    """PRIVATE, password-gated LSEG tab. Licensed data — never shown in the shared free app."""
    import lseg_data as L
    with st.expander("🔒  LSEG — Issuance & Analytics  (private · licensed · gated)",
                     expanded=bool(st.session_state.get("lseg_ok"))):
        if not L.available():
            st.info("LSEG not configured — add **LSEG_APP_KEY / LSEG_USER / LSEG_PASSWORD** to secrets or `.env`.")
            return
        # ── second password gate (personal) ──
        if not st.session_state.get("lseg_ok"):
            want=L.tab_password()
            if not want:
                st.warning("Set **LSEG_TAB_PASSWORD** in secrets/.env to protect this tab, then reload."); return
            pw=st.text_input("Enter LSEG tab password", type="password", key="lseg_pw")
            if pw:
                if pw==want:
                    st.session_state["lseg_ok"]=True; st.rerun()
                else:
                    st.error("Incorrect password")
            st.caption("This tab holds **licensed LSEG data** — visible only to you, behind your personal password.")
            return
        # ── unlocked ──
        lc1,lc2,lc3=st.columns([6,1,1])
        lc1.markdown(f'<span style="color:{TEXT2};font-family:Consolas;font-size:12px;">'
                     'Primary issuance monitor (LSEG) — monthly or cumulative, USD</span>',
                     unsafe_allow_html=True)
        if lc2.button("🔄 Reload", key="lseg_reload",
                      help="Reload lseg_data.py from disk after a code push — picks up new "
                           "functions/fixes without a full Streamlit Cloud reboot."):
            import importlib, lseg_data as _lm
            importlib.reload(_lm)
            st.cache_data.clear()
            st.rerun()
        if lc3.button("🔒 Lock", key="lseg_lock"):
            st.session_state["lseg_ok"]=False; st.rerun()
        m1,m2=st.columns([2,1])
        market=m1.radio("Market",["Bonds","Convertibles","Equity IPOs"],key="lseg_mkt",horizontal=True)
        months=m2.select_slider("Months back",[6,12,18,24,36,48,60],value=12,key="lseg_mo")
        o1,o2,o3=st.columns([1,1,2])
        show_bars=o1.checkbox("Monthly bars", value=True, key="lseg_bars")
        show_cum=o2.checkbox("Cumulative (right axis)", value=False, key="lseg_cum")
        roll=o3.multiselect("Rolling sum, trailing months (right axis)", [3,6,12,24],
                            default=[], key="lseg_roll",
                            help="Trailing N-month sum. Needs at least N months loaded — raise 'Months back' to see longer windows.")

        # ── BONDS ──────────────────────────────────────────────────
        if market=="Bonds":
            b1,b2=st.columns(2)
            seg=b1.radio("Segment",["Corporate","Government & Agency","All"],key="lseg_seg",horizontal=True)
            minm=b2.select_slider("Min deal size ($m)",[100,250,500,1000],value=100,key="lseg_min")
            with st.spinner("Loading LSEG bond issuance…"):
                try: rows=_lseg_issuance(months, int(minm)*1_000_000)
                except Exception as e:
                    st.error(f"LSEG fetch failed: {type(e).__name__}: {e}"); return
            if not rows: st.warning("No issuance data returned."); return
            df=pd.DataFrame(rows)
            seg_cols={"Corporate":["Corp IG","Corp HY","Corp NR"],
                      "Government & Agency":["Government","Agency"],
                      "All":["Corp IG","Corp HY","Corp NR","Government","Agency","Other"]}[seg]
            colors={"Corp IG":BLUE,"Corp HY":RED,"Corp NR":TEXT3,"Government":GREEN,"Agency":YELLOW,"Other":PURPLE}
            fig=go.Figure()
            if show_bars:
                for c in seg_cols:
                    fig.add_trace(go.Bar(x=df["month"],y=df[c],name=c,marker_color=colors.get(c,ACCENT)))
                fig.update_layout(barmode="stack")
            total=df[seg_cols].astype(float).sum(axis=1)
            _lseg_finish(fig, df["month"], total, show_cum, roll,
                         f"{seg} bond issuance — deals ≥ ${minm}m ($bn/month)",
                         " ($bn/month)", "$bn (cumulative / rolling)", "lseg_chart")
            hh=["Bucket","Latest $bn","Prev $bn","Avg $bn","Total $bn"]
            h='<div class="tbl-wrap"><table class="jaws"><tr>'+"".join(f"<th>{c}</th>" for c in hh)+"</tr>"
            for c in seg_cols:
                s=df[c].astype(float)
                h+=(f"<tr><td style='text-align:left'>{c}</td><td>{s.iloc[-1]:,.1f}</td>"
                    f"<td>{(s.iloc[-2] if len(s)>1 else 0):,.1f}</td><td>{s.mean():,.1f}</td><td>{s.sum():,.1f}</td></tr>")
            st.markdown(h+"</table></div>", unsafe_allow_html=True)
            st.caption(f"Source: **LSEG**. New bond issuance (FaceIssuedUSD) for deals ≥ **${minm}m**. "
                       "Corporate split by latest rating **IG / HY / NR** (NR = unrated: MTNs/private). "
                       "**Government** = sovereign; **Agency** = agencies/supranationals. Private, licensed data.")
            capped=[r["month"] for r in rows if r.get("capped")]
            if capped:
                st.caption("⚠ Row-capped months (raise the threshold): "+", ".join(capped))
            dl(df[["month"]+["Corp IG","Corp HY","Corp NR","Government","Agency","Other"]],
               "Export bond issuance","JAWS_lseg_bond_issuance.xlsx","lseg_dl")

        # ── CONVERTIBLES ───────────────────────────────────────────
        elif market=="Convertibles":
            minm=st.select_slider("Min deal size ($m)",[25,50,100,250,500],value=50,key="lseg_cvmin")
            with st.spinner("Loading LSEG convertible issuance…"):
                try: rows=_lseg_convertibles(months, int(minm)*1_000_000)
                except Exception as e:
                    st.error(f"LSEG fetch failed: {type(e).__name__}: {e}"); return
            if not rows: st.warning("No convertible data returned."); return
            df=pd.DataFrame(rows)
            fig=go.Figure()
            if show_bars:
                fig.add_trace(go.Bar(x=df["month"],y=df["Convertibles"],name="Convertibles",marker_color=PURPLE))
            _lseg_finish(fig, df["month"], df["Convertibles"].astype(float), show_cum, roll,
                         f"Convertible & exchangeable issuance — deals ≥ ${minm}m ($bn/month)",
                         " ($bn/month)", "$bn (cumulative / rolling)", "lseg_cvchart")
            s=df["Convertibles"].astype(float); cnt=df["count"].astype(float)
            hh=["Metric","Latest","Prev","Avg","Total"]
            h='<div class="tbl-wrap"><table class="jaws"><tr>'+"".join(f"<th>{c}</th>" for c in hh)+"</tr>"
            h+=(f"<tr><td style='text-align:left'>Issuance $bn</td><td>{s.iloc[-1]:,.1f}</td>"
                f"<td>{(s.iloc[-2] if len(s)>1 else 0):,.1f}</td><td>{s.mean():,.1f}</td><td>{s.sum():,.1f}</td></tr>")
            h+=(f"<tr><td style='text-align:left'>Deal count</td><td>{cnt.iloc[-1]:,.0f}</td>"
                f"<td>{(cnt.iloc[-2] if len(cnt)>1 else 0):,.0f}</td><td>{cnt.mean():,.0f}</td><td>{cnt.sum():,.0f}</td></tr>")
            st.markdown(h+"</table></div>", unsafe_allow_html=True)
            st.caption(f"Source: **LSEG**. Convertible & exchangeable bond issuance (FaceIssuedUSD), deals ≥ **${minm}m**. "
                       "Excludes CoCos (bank AT1) and reverse convertibles. Private, licensed data.")
            dl(df[["month","Convertibles","count"]],"Export convertibles","JAWS_lseg_convertibles.xlsx","lseg_cvdl")

        # ── EQUITY IPOs ────────────────────────────────────────────
        else:
            e1,e2=st.columns(2)
            region=e1.radio("Region (listing)",["Global","United States","Europe"],key="lseg_ipreg",horizontal=True)
            metric=e2.radio("Metric",["Market cap $bn","Deal count"],key="lseg_ipmetric",horizontal=True)
            with st.spinner("Loading LSEG IPOs…"):
                try: rows=_lseg_ipos(months, region, 0)
                except Exception as e:
                    st.error(f"LSEG fetch failed: {type(e).__name__}: {e}"); return
            if not rows: st.warning("No IPO data returned."); return
            df=pd.DataFrame(rows)
            mcol,mlbl,msuf=("IPO mktcap","IPO mkt cap $bn"," ($bn/month)") if metric=="Market cap $bn" \
                           else ("IPO count","IPO count"," (count/month)")
            fig=go.Figure()
            if show_bars:
                fig.add_trace(go.Bar(x=df["month"],y=df[mcol],name=mlbl,marker_color=ACCENT))
            rsuf=("$bn (cumulative / rolling)" if metric=="Market cap $bn" else "count (cumulative / rolling)")
            _lseg_finish(fig, df["month"], df[mcol].astype(float), show_cum, roll,
                         f"{region} IPOs — {mlbl}"+msuf, msuf, rsuf, "lseg_ipchart")
            mc=df["IPO mktcap"].astype(float); cnt=df["IPO count"].astype(float)
            hh=["Metric","Latest","Prev","Avg","Total"]
            h='<div class="tbl-wrap"><table class="jaws"><tr>'+"".join(f"<th>{c}</th>" for c in hh)+"</tr>"
            h+=(f"<tr><td style='text-align:left'>Mkt cap $bn</td><td>{mc.iloc[-1]:,.1f}</td>"
                f"<td>{(mc.iloc[-2] if len(mc)>1 else 0):,.1f}</td><td>{mc.mean():,.1f}</td><td>{mc.sum():,.1f}</td></tr>")
            h+=(f"<tr><td style='text-align:left'>IPO count</td><td>{cnt.iloc[-1]:,.0f}</td>"
                f"<td>{(cnt.iloc[-2] if len(cnt)>1 else 0):,.0f}</td><td>{cnt.mean():,.0f}</td><td>{cnt.sum():,.0f}</td></tr>")
            st.markdown(h+"</table></div>", unsafe_allow_html=True)
            st.caption("Source: **LSEG**. IPOs by **IPODate**; size = **market cap at issue** (MktCapIssueUsd), a proxy "
                       "for deal scale. The **most recent 1–2 months are incomplete** and get revised as listings are "
                       "populated. **Secondaries / follow-ons are not available** in the entitled search views "
                       "(they require LSEG's ECM New-Issues deal database). Private, licensed data.")
            dl(df[["month","IPO count","IPO mktcap"]],"Export IPOs","JAWS_lseg_ipos.xlsx","lseg_ipdl")

        # ── FORWARD VALUATION (IBES consensus estimates) ────────────
        st.divider()
        st.markdown(f'<span style="color:{TEXT2};font-family:Consolas;font-size:12px;">'
                    'Forward valuation (LSEG / IBES consensus) — forward P/E, forward EPS &amp; '
                    'growth for indices or single names</span>', unsafe_allow_html=True)
        _fvkey="lseg_fv_picked"
        if _fvkey not in st.session_state: st.session_state[_fvkey]={}
        _ric_names=list(L.INDEX_RICS.keys())
        # Search first — you shouldn't need to know RICs by heart.
        if _HAS_SEARCHBOX:
            sel=st_searchbox(_lseg_search, placeholder="🔎 Search any company or index by name (e.g. Apple, S&P 500)…",
                             key="lseg_fv_sb")
            if sel: st.session_state[_fvkey][sel]=sel
        fv1,fv2=st.columns([2,2])
        picks=fv1.multiselect("Common indices", _ric_names, default=["S&P 500"], key="lseg_fv_idx")
        extra=fv2.text_input("…or paste RICs (comma-sep, e.g. AAPL.O, .STOXX)", key="lseg_fv_extra",
                             help="Only needed if you already know the RIC. Otherwise use the search box above — "
                                  "single names like AAPL.O are the most broadly entitled for a first test.")
        # Show what search added, with a clear button.
        if st.session_state[_fvkey]:
            pc1,pc2=st.columns([5,1])
            pc1.caption("Added by search: "+", ".join(st.session_state[_fvkey].values()))
            if pc2.button("Clear", key="lseg_fv_clear"): st.session_state[_fvkey]={}; st.rerun()
        rics=[L.INDEX_RICS[p] for p in picks]+list(st.session_state[_fvkey].values()) \
             +[r.strip() for r in extra.split(",") if r.strip()]
        rics=list(dict.fromkeys(rics))            # dedupe, preserve order
        with st.expander("⚙️ Advanced — estimate fields (edit if your entitlement uses different codes)"):
            fld_txt=st.text_area("Fields (one per line)", value="\n".join(L.DEFAULT_FWD_FIELDS),
                                 height=170, key="lseg_fv_fields")
        fields=[l.strip() for l in fld_txt.splitlines() if l.strip()]
        if st.button("Load forward valuation", key="lseg_fv_go"):
            if not rics:
                st.warning("Pick at least one index or add a RIC.")
            else:
                with st.spinner("Loading LSEG forward estimates…"):
                    res=_lseg_fwd_val(tuple(rics), tuple(fields))
                if res.get("error"):
                    st.error("LSEG forward-valuation request failed:")
                    st.code(res["error"])
                    st.caption("If this mentions a field or entitlement, edit the field list above and retry. "
                               "Paste this message back to me and I'll lock in the correct field codes.")
                elif res.get("records"):
                    fvdf=pd.DataFrame(res["records"])
                    st.dataframe(fvdf, use_container_width=True)
                    st.caption("Columns returned: "+", ".join(res.get("columns",[])) +
                               "  ·  **LSEG / IBES — private, licensed data.** Once we confirm the exact columns "
                               "your login returns, I'll add forward earnings yield, a forward Fed-model (fwd "
                               "yield vs 10Y) and history.")
                    dl(fvdf, "Export forward valuation", "JAWS_lseg_forward_valuation.xlsx", "lseg_fvdl")
                else:
                    st.info("No rows returned — check the RIC(s) and your estimates entitlement.")

        # ── FORWARD 12-MONTH P/E HISTORY (FactSet-style) ────────────
        st.divider()
        st.markdown(f'<span style="color:{TEXT2};font-family:Consolas;font-size:12px;">'
                    'Forward 12-month P/E history — price ÷ blended forward consensus EPS, '
                    'over a chosen period with average &amp; ±2σ bands (FactSet-style)</span>', unsafe_allow_html=True)
        # Instrument: only the S&P is entitled for INDEX-level forward estimates on this login;
        # single names all work, so offer a name search + a RIC box alongside the S&P.
        _selric=None
        if _HAS_SEARCHBOX:
            _selric=st_searchbox(_lseg_search, key="lseg_fpe_sb",
                                 placeholder="🔎 Single name for forward P/E (e.g. Apple, Microsoft, JPMorgan)…")
        fpa,fpb,fpc=st.columns([2,2,1])
        _idx=fpa.selectbox("Index", ["S&P 500"], key="lseg_fpe_idx",
                           help="Only the S&P 500 is entitled for index-level forward estimates on this login. "
                                "For anything else, search a company above or type its RIC.")
        _ricbox=fpb.text_input("…or single-name RIC", key="lseg_fpe_ric", placeholder="AAPL.O")
        _fpwin=fpc.selectbox("Window", ["1Y","3Y","5Y","7Y","10Y","All","Custom"], index=4, key="lseg_fpe_win")
        if _selric:            _fpric=_selric;            _label=_selric
        elif _ricbox.strip():  _fpric=_ricbox.strip();    _label=_ricbox.strip().upper()
        else:                  _fpric=L.INDEX_RICS["S&P 500"]; _label="S&P 500"
        # Custom start/end pickers.
        _cst=_cen=None
        if _fpwin=="Custom":
            d1,d2=st.columns(2)
            _cst=d1.date_input("Start", value=date.today()-relativedelta(years=5), key="lseg_fpe_cs")
            _cen=d2.date_input("End", value=date.today(), key="lseg_fpe_ce")
        b1,b2=st.columns(2)
        _show_avg=b1.checkbox("Average line (shown period)", value=True, key="lseg_fpe_avg")
        _show_sd=b2.checkbox("±2σ band (shown period)", value=False, key="lseg_fpe_sd")
        with st.spinner("Loading forward P/E history…"):
            fpe=_lseg_fwd_pe(_fpric, 20)                 # fetch long history once; slice locally
        if fpe.get("error") and not fpe.get("dates"):
            _emsg=fpe["error"]
            if "no forward" in _emsg.lower() or "entitled" in _emsg.lower():
                st.info(f"No forward-estimate history for **{_label}** on this login. Index-level estimates "
                        "are only entitled for the **S&P 500** here — for other exposure, search a single "
                        "company name or enter its RIC (e.g. AAPL.O).")
            else:
                st.error("Forward P/E history failed:"); st.code(_emsg)
        elif fpe.get("dates"):
            _all=list(zip(fpe["dates"], fpe["fwd_pe"]))
            # Determine the display date range.
            if _fpwin=="All":
                _lo,_hi=_all[0][0], _all[-1][0]
            elif _fpwin=="Custom":
                _lo,_hi=(_cst or _all[0][0]),(_cen or date.today())
            else:
                _lo=date.today()-relativedelta(years=int(_fpwin[:-1])); _hi=date.today()
            _pair=[(d,v) for d,v in _all if _lo<=d<=_hi] or _all
            _fd=[p[0] for p in _pair]; _fv=[p[1] for p in _pair]
            import statistics as _stt
            _cur=_fv[-1]
            ffig=go.Figure()
            ffig.add_trace(go.Scatter(x=_fd,y=_fv,mode="lines",name="Forward 12m P/E",line=dict(color=BLUE,width=1.6)))
            # Average + ±2σ, both computed over the SHOWN period so they track the chosen dates.
            if (_show_avg or _show_sd) and len(_fv)>2:
                _mu=_stt.mean(_fv); _sd=_stt.pstdev(_fv)
                if _show_sd:
                    _up=_mu+2*_sd; _dn=_mu-2*_sd
                    ffig.add_hrect(y0=_dn,y1=_up,fillcolor=ACCENT,opacity=0.07,line_width=0)
                    ffig.add_trace(go.Scatter(x=[_fd[0],_fd[-1]],y=[_up,_up],mode="lines",name=f"+2σ {_up:.1f}",
                                              line=dict(color=RED,width=1.3,dash="dash")))
                    ffig.add_trace(go.Scatter(x=[_fd[0],_fd[-1]],y=[_dn,_dn],mode="lines",name=f"-2σ {_dn:.1f}",
                                              line=dict(color=GREEN,width=1.3,dash="dash")))
                if _show_avg:
                    ffig.add_trace(go.Scatter(x=[_fd[0],_fd[-1]],y=[_mu,_mu],mode="lines",name=f"avg {_mu:.1f}",
                                              line=dict(color=YELLOW,width=1.5,dash="dash")))
            ffig.add_trace(go.Scatter(x=[_fd[-1]],y=[_cur],mode="markers+text",showlegend=False,
                                      marker=dict(color=BLUE,size=8),text=[f" {_cur:.1f}"],
                                      textposition="middle right",textfont=dict(color=BLUE,size=12)))
            st.plotly_chart(base_layout(ffig,f"{_label} — Forward 12-Month P/E ({_fd[0].year}–{_fd[-1].year})",h=380),
                            use_container_width=True, key="lseg_fpe_chart")
            st.caption(f"Forward P/E = price ÷ NTM consensus EPS (FY1→FY2 blend). Average and ±2σ are computed "
                       f"over the **shown period** ({_fd[0]:%b %Y}–{_fd[-1]:%b %Y}). **LSEG / IBES — private, licensed data.**")
            dl(pd.DataFrame({"Date":_fd,"FwdPE":_fv}),"Export forward P/E","JAWS_lseg_forward_pe.xlsx","lseg_fpedl")
        else:
            st.info(f"No forward P/E history returned for **{_label}**.")

        # ── INDEX AGGREGATE VALUATION (constituent-built, daily) ────
        st.divider()
        st.markdown(f'<span style="color:{TEXT2};font-family:Consolas;font-size:12px;">'
                    'Index aggregate valuation — TOPIX &amp; S&amp;P forward P/E and P/B built cap-weighted '
                    'from constituents (for indices without an entitled index-level estimate). '
                    'Updated once daily pre-market; history accumulates over time.</span>',
                    unsafe_allow_html=True)
        _agg=_load_index_aggs()
        if _agg.empty:
            st.info("No aggregate history yet — the daily GitHub Action writes the first values pre-market "
                    "(TOPIX & S&P). It builds a time series from that point on.")
        else:
            ga1,ga2=st.columns(2)
            _aidx=ga1.selectbox("Index", sorted(_agg["index"].unique()), key="lseg_agg_idx")
            _amet=ga2.radio("Metric",["Forward P/E","P/B"],horizontal=True,key="lseg_agg_met")
            _acol="fwd_pe" if _amet=="Forward P/E" else "pb"
            sub=_agg[_agg["index"]==_aidx].copy()
            sub["date"]=pd.to_datetime(sub["date"]); sub=sub.sort_values("date")
            _ad=list(sub["date"]); _av=[float(x) for x in sub[_acol]]
            afig=go.Figure()
            afig.add_trace(go.Scatter(x=_ad,y=_av,mode="lines+markers",name=_amet,line=dict(color=BLUE,width=1.6)))
            if len(_av)>2:
                import statistics as _s2
                _amu=_s2.mean(_av); _asd=_s2.pstdev(_av)
                afig.add_trace(go.Scatter(x=[_ad[0],_ad[-1]],y=[_amu,_amu],mode="lines",name=f"avg {_amu:.1f}",
                                          line=dict(color=YELLOW,width=1.4,dash="dash")))
            st.plotly_chart(base_layout(afig,f"{_aidx} — {_amet} (constituent aggregate)",h=340),
                            use_container_width=True, key="lseg_agg_chart")
            _lr=sub.iloc[-1]
            st.caption(f"Latest **{_lr['date'].date()}**: Forward P/E **{_lr['fwd_pe']}**, P/B **{_lr['pb']}** · "
                       f"{int(_lr['n'])} constituents, {_lr['pe_cov']}% cap coverage. Price is current; book value "
                       "is each company's latest reported (refreshes at earnings). **LSEG — private, licensed data.**")
            dl(sub[["date","index","fwd_pe","pb","n","pe_cov","pb_cov"]],
               "Export aggregate history","JAWS_index_aggregates.xlsx","lseg_aggdl")

def panel_exporter():
    import re as _re
    st.markdown('<div style="margin-top:8px;"></div>', unsafe_allow_html=True)
    with st.container(border=True):
        st.markdown('<span class="jaws-logo" style="font-size:16px;padding:3px 10px;">DATA</span> '
                    '<span class="jaws-title" style="font-size:15px;">Bulk Data Export</span> '
                    '<span class="jaws-sub">add any tickers / FRED IDs → download prices or returns</span>',
                    unsafe_allow_html=True)
        if "exp_syms" not in st.session_state: st.session_state["exp_syms"]=[]
        if _HAS_SEARCHBOX:
            sel=st_searchbox(search_instruments, placeholder="Type to search & add a ticker…", key="exp_sb")
            if sel and sel not in st.session_state["exp_syms"]:
                st.session_state["exp_syms"].append(sel)
        paste=st.text_area("Or paste tickers / FRED IDs (comma, space, or new-line separated)", "",
                           key="exp_paste", height=70,
                           placeholder="e.g.  SPY, QQQ, AAPL, ^TNX, BAA10Y, CL=F")
        pasted=[t.strip() for t in _re.split(r"[,\s]+", paste) if t.strip()]
        syms=list(dict.fromkeys(st.session_state["exp_syms"]+pasted))

        # Tool's own named series: L/S factors, spreads, rates, funding
        catalog=tool_series_catalog()
        tool_pick=st.multiselect("Add tool series — L/S factors · spreads · rates · funding",
                                 list(catalog.keys()), key="exp_tool")

        c1,c2,c3,c4=st.columns(4)
        freq=c1.selectbox("Frequency",["Daily","Monthly","Quarterly","Annual"],key="exp_freq")
        dtp =c2.radio("Data",["Prices","Returns"],horizontal=True,key="exp_dt")
        _RULE={"Monthly":"ME","Quarterly":"QE","Annual":"YE"}
        rule=_RULE.get(freq)   # None for Daily
        start=c3.date_input("Start", value=date.today()-relativedelta(years=5),
                            min_value=date(1950,1,1), key="exp_start")
        end =c4.date_input("End", value=date.today(), key="exp_end")
        # Price basis toggle (returns are always total-return / adjusted)
        if dtp=="Prices":
            basis=st.radio("Price basis",
                           ["Adjusted (total return)","Actual (unadjusted)"],
                           horizontal=True, key="exp_basis")
            adjusted = basis.startswith("Adjusted")
        else:
            adjusted = True   # total-return basis for returns

        cc1,cc2=st.columns([1,4])
        if cc1.button("Clear added", key="exp_clear"):
            st.session_state["exp_syms"]=[]; st.rerun()
        total=len(syms)+len(tool_pick)
        cc2.caption(f"Series queued ({total}): " +
                    (", ".join(syms+tool_pick) if total else "none — add some above"))
        if total==0:
            return

        lo=pd.Timestamp(start); hi=pd.Timestamp(end)
        cols={}; missing=[]
        with st.spinner(f"Building {freq.lower()} {dtp.lower()} for {total} series…"):
            # 1) tickers / FRED IDs
            for sym in syms:
                # Total-return basis (returns, or adjusted prices) substitutes the TR index for
                # S&P/Nasdaq/Russell; "Actual (unadjusted)" keeps the raw market price.
                s=md_return_history(sym) if adjusted else md_history(sym, adjusted=False)
                if s is None or s.empty:           # fall back to FRED for economic IDs
                    import fi_spreads as fs
                    d,v=fs._fred_fetch_all(sym)
                    if d: s=pd.Series(v, index=pd.to_datetime(d))
                if s is None or s.empty:
                    missing.append(sym); continue
                s=s.sort_index()
                if rule: s=s.resample(rule).last()
                if dtp=="Returns":  s=s.pct_change()*100
                s=s[(s.index>=lo)&(s.index<=hi)]
                if not s.empty: cols[sym]=s
            # 2) tool series (factors / spreads / rates / funding)
            for label in tool_pick:
                kind,(d,v)=catalog[label]
                s=pd.Series(v, index=pd.to_datetime(d)).sort_index().dropna()
                if kind=="factor":                 # values are decimal returns
                    if rule: s=(1+s).resample(rule).prod()-1
                    s=((1+s).cumprod()*100) if dtp=="Prices" else (s*100)
                else:                              # level series (spreads/rates/funding)
                    if rule: s=s.resample(rule).last()
                    if dtp=="Returns": s=s.pct_change()*100
                s=s[(s.index>=lo)&(s.index<=hi)].dropna()
                if not s.empty: cols[label]=s
        if missing:
            st.warning("No data found for: " + ", ".join(missing))
        if not cols:
            st.info("Nothing to export yet."); return
        df=pd.concat(cols, axis=1, sort=True).dropna(how="all")
        df.insert(0,"Date",df.index)
        st.dataframe(df.tail(12), use_container_width=True, height=240, hide_index=True)
        st.caption(f"{len(df)} rows × {len(cols)} series · {freq.lower()} {dtp.lower()} · "
                   f"{df['Date'].iloc[0].date()} → {df['Date'].iloc[-1].date()}")
        if adjusted:
            st.caption("On a **total-return** basis, S&P 500 / Nasdaq / Russell use their TR indexes "
                       "(^SP500TR / ^XCMP / ^RUTTR); ETFs are dividend-adjusted — matching the top tables. "
                       "Use **Actual (unadjusted)** prices for raw market levels.")
        rmode = (dtp=="Returns")
        e1,e2=st.columns(2)
        with e1:
            st.download_button("⬇ Download Excel",
                export_series_xlsx(df, rmode),
                f"JAWS_export_{freq.lower()}_{dtp.lower()}.xlsx", key="exp_xls",
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
        with e2:
            csv_df=df.copy()
            csv_df["Date"]=pd.to_datetime(csv_df["Date"]).dt.strftime("%m/%d/%Y")
            st.download_button("⬇ Download CSV", csv_df.to_csv(index=False).encode(),
                f"JAWS_export_{freq.lower()}_{dtp.lower()}.csv", "text/csv", key="exp_csv")

# ── SG Trend Indicator (Société Générale CTA positioning & performance) ──
@st.cache_data(ttl=3600, show_spinner=False)
def _load_sg_trend():
    import os, json
    here=os.path.dirname(os.path.abspath(__file__))
    for p in ("data/sg_trend.json", os.path.join(here,"..","data","sg_trend.json"),
              os.path.join(here,"data","sg_trend.json")):
        try:
            if os.path.exists(p):
                with open(p,encoding="utf-8") as f: return json.load(f)
        except Exception: pass
    return None

def panel_sg_trend(k):
    d=_load_sg_trend()
    if not d:
        st.info("No SG Trend data yet — the daily job builds it from Société Générale's public feed. "
                "Check back after the next run."); return
    st.caption(f"**SG Trend Indicator** — a transparent, rules-based medium-term trend-following (CTA) model "
               f"from **Société Générale**, as of **{d.get('asof','')}**. The **SG CTA Index** / **SG Trend "
               "Index** are peer-group performance benchmarks. Free public daily feed.")
    # ── Headline performance ──
    _sm=d.get("summary",[])
    if _sm:
        hh=["Index","Daily","MTD","YTD"]
        h='<div class="tbl-wrap"><table class="jaws"><tr>'+"".join(f"<th>{c}</th>" for c in hh)+"</tr>"
        def _p(v): return (f'<span style="color:{TEXT3}">—</span>' if v is None
                           else f'<span style="color:{GREEN if v>=0 else RED}">{v:+.2f}%</span>')
        for r in _sm:
            h+=(f"<tr><td style='text-align:left'>{r['name']}</td>"
                f"<td>{_p(r.get('daily'))}</td><td>{_p(r.get('mtd'))}</td><td>{_p(r.get('ytd'))}</td></tr>")
        st.markdown(h+"</table></div>", unsafe_allow_html=True)
    # ── Sector P&L + net positioning ──
    mk=d.get("markets",[])
    cL,cR=st.columns(2)
    with cL:
        st.markdown(f'<div style="color:{TEXT2};font-family:Consolas;font-size:12px;">Sector contribution '
                    '(trend P&L, % of index)</div>', unsafe_allow_html=True)
        hh=["Sector","MTD","YTD"]
        h='<div class="tbl-wrap"><table class="jaws"><tr>'+"".join(f"<th>{c}</th>" for c in hh)+"</tr>"
        for s in d.get("sectors",[]):
            bold=";font-weight:700" if s["sector"]=="Portfolio" else ""
            def _c(v): return (f'<span style="color:{TEXT3}">—</span>' if v is None
                               else f'<span style="color:{GREEN if v>=0 else RED}">{v:+.2f}%</span>')
            h+=(f"<tr><td style='text-align:left{bold}'>{s['sector']}</td>"
                f"<td>{_c(s.get('mtd'))}</td><td>{_c(s.get('ytd'))}</td></tr>")
        st.markdown(h+"</table></div>", unsafe_allow_html=True)
    with cR:
        st.markdown(f'<div style="color:{TEXT2};font-family:Consolas;font-size:12px;">Net positioning '
                    '(markets long vs short, by sector)</div>', unsafe_allow_html=True)
        secs={}
        for m in mk:
            s=secs.setdefault(m["sector"],[0,0])
            if m["position"].lower().startswith("l"): s[0]+=1
            else: s[1]+=1
        hh=["Sector","Long","Short","Net"]
        h='<div class="tbl-wrap"><table class="jaws"><tr>'+"".join(f"<th>{c}</th>" for c in hh)+"</tr>"
        for sec,(lo,sh) in sorted(secs.items(), key=lambda x:-(x[1][0]-x[1][1])):
            net=lo-sh; nc=GREEN if net>0 else (RED if net<0 else TEXT2)
            h+=(f"<tr><td style='text-align:left'>{sec}</td>"
                f"<td style='color:{GREEN}'>{lo}</td><td style='color:{RED}'>{sh}</td>"
                f"<td style='color:{nc};font-weight:700'>{net:+d}</td></tr>")
        st.markdown(h+"</table></div>", unsafe_allow_html=True)
    # ── Per-market positioning (grouped by sector) ──
    with st.expander(f"📋 Full market positioning — {len(mk)} markets (long/short · days held · P&L)", expanded=True):
        secpick=st.multiselect("Filter sectors", sorted({m["sector"] for m in mk}),
                               default=sorted({m["sector"] for m in mk}), key=k+"_secf")
        hh=["Market","Sector","Position","Days held","Daily","MTD","YTD"]
        h='<div class="tbl-wrap"><table class="jaws"><tr>'+"".join(f"<th>{c}</th>" for c in hh)+"</tr>"
        def _c(v): return (f'<span style="color:{TEXT3}">—</span>' if v is None
                           else f'<span style="color:{GREEN if v>=0 else RED}">{v:+.2f}%</span>')
        for m in sorted(mk, key=lambda x:(x["sector"], x["market"])):
            if m["sector"] not in secpick: continue
            pc=GREEN if m["position"].lower().startswith("l") else RED
            h+=(f"<tr><td style='text-align:left'>{m['market']}</td>"
                f"<td style='color:{TEXT3}'>{m['sector']}</td>"
                f"<td style='color:{pc};font-weight:700'>{m['position']}</td>"
                f"<td>{m['days']}</td><td>{_c(m.get('daily'))}</td>"
                f"<td>{_c(m.get('mtd'))}</td><td>{_c(m.get('ytd'))}</td></tr>")
        st.markdown(h+"</table></div>", unsafe_allow_html=True)
        st.caption("**Position** = current trend signal (long/short). **Days held** = trading days in the "
                   "position. **Daily/MTD/YTD** = that market's contribution to the index's P&L (%). "
                   "Positive = the trend made money.")
        dl(pd.DataFrame(mk), "Export positioning", "JAWS_sg_trend_positioning.xlsx", k+"_mdl")
    # ── Recent position changes ──
    tr=d.get("trades",[])
    if tr:
        with st.expander(f"🔄 Recent position changes ({len(tr)} most recent)"):
            hh=["Date","Market","Sector","New position"]
            h='<div class="tbl-wrap"><table class="jaws"><tr>'+"".join(f"<th>{c}</th>" for c in hh)+"</tr>"
            for t in tr:
                pc=GREEN if t["position"].lower().startswith("l") else RED
                h+=(f"<tr><td>{t['date']}</td><td style='text-align:left'>{t['market']}</td>"
                    f"<td style='color:{TEXT3}'>{t['sector']}</td>"
                    f"<td style='color:{pc};font-weight:700'>{t['position']}</td></tr>")
            st.markdown(h+"</table></div>", unsafe_allow_html=True)
    # ── Performance history (rebased index levels) ──
    nav=d.get("nav",{})
    if nav.get("dates") and nav.get("series"):
        _idx=pd.to_datetime(nav["dates"])
        def _navprov(lab):
            arr=nav["series"].get(lab)
            if not arr: return None
            return pd.Series(arr, index=_idx).dropna()
        history_explorer(k+"_hx", _navprov, nav["names"],
                         default_sel=[n for n in nav["names"] if n!="SG CTA Index"],
                         unit="index", title="SG Trend — index performance (rebased)",
                         basis="price", rebase_default=True,
                         ranges=["1Y","3Y","5Y","10Y","All"], range_index=1)
    st.caption("Source: **Société Générale** SG Trend Indicator daily report (public). The SG Trend Indicator "
               "is a hypothetical, rules-based model shown for transparency — not investment advice.")

# ── S&P 500 average correlation — realized (computed) vs implied (CBOE) ──
@st.cache_data(ttl=3600, show_spinner=False)
def _load_realized_corr(key="sp500"):
    import os
    here=os.path.dirname(os.path.abspath(__file__))
    for p in (f"data/realized_corr_{key}.csv", os.path.join(here,"..","data",f"realized_corr_{key}.csv"),
              os.path.join(here,"data",f"realized_corr_{key}.csv")):
        try:
            if os.path.exists(p):
                df=pd.read_csv(p); df["date"]=pd.to_datetime(df["date"]); return df.sort_values("date")
        except Exception: pass
    return None

@st.cache_data(ttl=3600, show_spinner=False)
def _cboe_corr_vol_series(pairs):
    """{label: Series} for CBOE implied series (correlation or vol) by (label, symbol)."""
    out={}
    for lbl,sym in pairs:
        try:
            s=md_history(sym)
            if s is not None and not s.empty:
                s=s.copy(); s.index=pd.to_datetime(s.index); out[lbl]=s.dropna()
        except Exception: pass
    return out

def _implied_corr():
    return _cboe_corr_vol_series((("Implied 1M (CBOE)","^COR1M"),("Implied 3M (CBOE)","^COR3M")))
def _implied_vol():
    return _cboe_corr_vol_series((("VIX (implied index vol)","^VIX"),
                                  ("VIXEQ (implied avg-stock vol)","^VIXEQ")))

_CORR_IDX={"S&P 500":"sp500","Nasdaq 100":"nasdaq100","Dow 30":"dow"}
def panel_corr_monitor(k):
    idxlabel=st.columns([1,3])[0].selectbox("Index", list(_CORR_IDX), key=k+"_idx")
    ikey=_CORR_IDX[idxlabel]
    df=_load_realized_corr(ikey)
    imp=_implied_corr() if ikey=="sp500" else {}       # CBOE implied correlation is S&P 500 only
    prov={}
    if df is not None and not df.empty:
        idx=pd.to_datetime(df["date"])
        _cols={"cw_63d":"Realized cap-wt 63d","cw_21d":"Realized cap-wt 21d",
               "ew_63d":"Realized eq-wt 63d","ew_21d":"Realized eq-wt 21d"}
        for c,lab in _cols.items():
            if c in df.columns:
                s=pd.Series((df[c]*100).values, index=idx).dropna()
                if not s.empty: prov[lab]=s
    for lbl,s in imp.items(): prov[lbl]=s
    if not prov:
        st.info(f"No correlation data for **{idxlabel}** yet — the daily job computes realized correlation "
                "from its constituents after the close (starts after the next run)."); return
    _last=lambda s:(float(s.iloc[-1]) if (s is not None and len(s)) else None)
    # Default tenor matches CBOE Implied 1M (≈21 trading days / ~30 cal days) — compare like with
    # like. The 63d (~3M) measures stay available in the dropdown (pair with Implied 3M).
    rcw=_last(prov.get("Realized cap-wt 21d")); rew=_last(prov.get("Realized eq-wt 21d"))
    i1=_last(prov.get("Implied 1M (CBOE)")); prem=(i1-rcw) if (i1 is not None and rcw is not None) else None
    def tile(c,label,val,color=TEXT1):
        c.markdown(f'<div style="font-family:Consolas;line-height:1.25"><span style="color:{TEXT2};font-size:11px">'
                   f'{label}</span><br><span style="color:{color};font-size:23px;font-weight:700">'
                   f'{("—" if val is None else f"{val:.0f}")}</span></div>', unsafe_allow_html=True)
    cc=st.columns(4)
    tile(cc[0],"Realized cap-wt 21d", rcw, BLUE)
    tile(cc[1],"Realized eq-wt 21d", rew, GREEN)
    tile(cc[2],"Implied 1M (CBOE)", i1, ACCENT)
    tile(cc[3],"Premium (impl 1M − rlzd 21d)", prem, (GREEN if (prem or 0)>=0 else RED))
    _dsel=[x for x in ["Realized cap-wt 21d","Realized eq-wt 21d","Implied 1M (CBOE)"] if x in prov] or list(prov)[:1]
    history_explorer(k+"_hx", lambda lab: prov.get(lab), list(prov), default_sel=_dsel,
                     unit="", title=f"{idxlabel} constituent correlation ×100  ·  0 = none, 100 = lockstep  ·  pick measures below",
                     ranges=["YTD","6M","1Y","2Y","3Y","5Y","10Y","All"], range_index=5)
    _impnote=("**Implied** (coral) is **CBOE's Implied Correlation** (COR1M/3M) — the option market's forward, "
              "cap-weighted estimate, so compare it to the **cap-weighted** realized line; implied above realized "
              "= a correlation **risk premium** (normal, like vol). " if ikey=="sp500" else
              "Implied correlation (CBOE) is S&P 500 only, so this index shows realized only. ")
    st.caption(f"**How correlated {idxlabel} stocks are with each other**, 0–100 (100 = lockstep). Two realized "
               "measures from "
               "constituent returns (variance-decomposition): **cap-weighted** (blue) matches how CBOE builds "
               "implied correlation but uses *today's* weights, so it's shown only for the last **~5 years** (where "
               "that's a fair proxy); **equal-weight** (green, ≈ average pairwise) needs **no weights** and runs the "
               f"full **~20-year** history. " + _impnote +
               "Both use today's constituents (survivorship-biased in the deep past). Spikes toward 100 = broad "
               "correlated sell-offs (diversification stops working).")

    # ── Realized volatility companion: the market vs the average single stock ──
    vprov={}
    if df is not None and not df.empty:
        vidx=pd.to_datetime(df["date"])
        _vc={"idxvol_63d":"Index realized vol 63d","idxvol_21d":"Index realized vol 21d",
             "avgvol_63d":"Avg stock realized vol 63d","avgvol_21d":"Avg stock realized vol 21d"}
        for c,lab in _vc.items():
            if c in df.columns:
                s=pd.Series(df[c].values, index=vidx).dropna()
                if not s.empty: vprov[lab]=s
    if ikey=="sp500":
        for lbl,s in _implied_vol().items(): vprov[lbl]=s
    if vprov:
        st.markdown(f'<div style="margin-top:12px;color:{TEXT2};font-family:Consolas;font-size:12px;">'
                    'Realized volatility — the market vs the average single stock (the two pieces behind '
                    'correlation)</div>', unsafe_allow_html=True)
        # Default to 21d realized vol to match VIX (30-day implied ≈ 21 trading days); 63d stays available.
        iv=_last(vprov.get("Index realized vol 21d")); av=_last(vprov.get("Avg stock realized vol 21d"))
        vx=_last(vprov.get("VIX (implied index vol)"))
        vcc=st.columns(4)
        tile(vcc[0],"Index realized vol 21d", iv, BLUE)
        tile(vcc[1],"Avg stock realized vol 21d", av, GREEN)
        tile(vcc[2],"VIX (implied)", vx, ACCENT)
        tile(vcc[3],"Diversification gap (avg − idx)", (av-iv) if (av is not None and iv is not None) else None, YELLOW)
        _vdef=[x for x in ["Index realized vol 21d","Avg stock realized vol 21d"] if x in vprov] or list(vprov)[:1]
        history_explorer(k+"_vx", lambda lab: vprov.get(lab), list(vprov), default_sel=_vdef,
                         unit="%", title=f"{idxlabel} realized volatility — index vs average stock (annualized %)",
                         ranges=["YTD","6M","1Y","2Y","3Y","5Y","10Y","All"], range_index=5)
        st.caption("**Index realized vol** = realized vol of the actual index. **Avg stock realized vol** = the "
                   "simple average of the constituents' realized vols — always **higher** than the index, because "
                   "diversification cancels single-name moves. **The gap between them *is* the correlation** "
                   "(corr ≈ (index vol ÷ avg-stock vol)²): a wide gap = low correlation / high dispersion, a narrow "
                   "gap = everything moving together. Implied twins (S&P 500): **VIX** (index) and **VIXEQ** (CBOE "
                   "average single-stock implied vol). Annualized %.")

# ── Global sovereign rates (daily where available; see data/global_rates.json) ──
_GR_ORDER=["Policy","1M","3M","6M","1Y","2Y","3Y","5Y","7Y","10Y","15Y","20Y","25Y","30Y","40Y"]
# country code → (BIS area code for cb_rate_series, central-bank label)
_GR_CB={"US":("US","Fed funds"),"DE":("XM","ECB"),"FR":("XM","ECB"),"IT":("XM","ECB"),
        "ES":("XM","ECB"),"GB":("GB","BoE Bank Rate"),"JP":("JP","BoJ")}

@st.cache_data(ttl=3600, show_spinner=False)
def _load_global_rates():
    import os, json
    here=os.path.dirname(os.path.abspath(__file__))
    for p in ("data/global_rates.json", os.path.join(here,"..","data","global_rates.json"),
              os.path.join(here,"data","global_rates.json")):
        try:
            if os.path.exists(p):
                with open(p,encoding="utf-8") as f: return json.load(f)
        except Exception: pass
    return None

def _gr_tenorsort(ts):
    return sorted(ts, key=lambda t:_GR_ORDER.index(t) if t in _GR_ORDER else 99)

def _gr_series(country, tenor):
    """pd.Series (date-indexed) of a country's tenor yield, or None. 'Policy' = central-bank
    policy rate (BIS), attached to the country by panel_global_rates."""
    if tenor=="Policy":
        s=country.get("_policy")
        return s if (s is not None and not s.empty) else None
    ys=country.get("yields",{}).get(tenor)
    if not ys: return None
    s=pd.Series(ys, index=pd.to_datetime(country["dates"])).dropna()
    return s if not s.empty else None

def _gr_disp_tenors(c):
    """Display tenors for one country — policy rate first (when available), then the curve."""
    return (["Policy"] if c.get("_policy") is not None else []) + _gr_tenorsort(c.get("tenors",[]))

def _gr_freqbadge(freq):
    c={"daily":GREEN,"monthly":YELLOW,"intraday":BLUE}.get(freq,TEXT3)
    return f'<span style="color:{c};font-weight:700;font-size:10px">{freq.upper()}</span>'

def panel_global_rates(k):
    data=_load_global_rates()
    if not data or not data.get("countries"):
        st.info("No global-rates data yet — the daily job builds it from official sources "
                "(FRED, Bundesbank, Bank of England, Japan MOF). Check back after the next run."); return
    countries=data["countries"]
    by={c["code"]:c for c in countries}
    labels={c["code"]:c["label"] for c in countries}
    # Attach each country's central-bank policy rate (BIS, daily) as the shortest point.
    for c in countries:
        area,cbname=_GR_CB.get(c["code"],(None,None))
        c["_cbname"]=cbname; c["_policy"]=None
        if area:
            s=cb_rate_series(area)
            if s is not None and not s.empty: c["_policy"]=s.dropna()
    def _pol_latest(c):
        s=c.get("_policy"); return float(s.iloc[-1]) if (s is not None and not s.empty) else None
    import datetime as _dt
    # View toggle: cross-country curve snapshot, or a US-Rates-style movement-by-period table.
    _view=st.radio("View", ["Curve snapshot (all countries)","Rate movement by period (US-style)"],
                   horizontal=True, key=k+"_grview")
    _snap=(_view.startswith("Curve"))
    # ── Snapshot curve table: rows = tenors (policy first), cols = countries ──
    if _snap:
        all_ten=_gr_tenorsort({t for c in countries for t in c.get("tenors",[])})
        disp_ten=(["Policy"] if any(c.get("_policy") is not None for c in countries) else [])+all_ten
        hh=["Tenor"]+[f'{c["label"]}<br><span style="color:{TEXT3};font-size:9px">{c["bond"]}</span> '
                      f'{_gr_freqbadge(c["freq"])}' for c in countries]
        h='<div class="tbl-wrap"><table class="jaws"><tr>'+"".join(f"<th>{x}</th>" for x in hh)+"</tr>"
        for t in disp_ten:
            tlab=("Policy <span style='color:%s;font-size:9px'>CB o/n</span>"%TEXT3 if t=="Policy"
                  else t)
            h+=f"<tr><td style='font-weight:700'>{tlab}</td>"
            for c in countries:
                if t=="Policy":
                    pv=_pol_latest(c)
                    h+=(f"<td style='color:{BLUE}'>{pv:.2f}</td>" if pv is not None
                        else f"<td style='color:{TEXT3}'>—</td>")
                else:
                    lat=c.get("latest",{}).get(t)
                    h+=(f"<td>{lat['v']:.2f}</td>" if lat else f"<td style='color:{TEXT3}'>—</td>")
            h+="</tr>"
        st.markdown(h+"</table></div>", unsafe_allow_html=True)
        st.caption(f"**Sovereign yield curves** (%), latest available. As of **{data.get('asof','')}**. "
                   + " · ".join(f"{c['label']}: {c['source']} ({c['freq']})" for c in countries))
        st.caption(f"{_gr_freqbadge('daily')} updated every business day · {_gr_freqbadge('monthly')} "
                   "monthly (OECD 10y benchmark only — no free daily multi-tenor curve) · "
                   f"{_gr_freqbadge('intraday')} intraday. Germany/UK/Japan/US are **daily full/benchmark "
                   "curves**; France/Italy/Spain are **monthly 10y** until a free daily source is wired in.")
        _polsrc=", ".join(f"{labels[code]}={cb}" for code,(ar,cb) in _GR_CB.items()
                          if code in by and by[code].get("_policy") is not None)
        st.caption(f"<span style='color:{BLUE}'>**Policy**</span> row = current **central-bank policy rate** "
                   f"(BIS, daily): {_polsrc}. Euro-area countries share the **ECB** rate.", unsafe_allow_html=True)

    # ── Country movement-by-period table (same layout as the US Rates tab) ──
    _drows=[]
    if not _snap:
        st.markdown(f'<div style="margin-top:6px;color:{TEXT2};font-family:Consolas;font-size:12px;">'
                    'Rate movement — level and change over each period, by tenor (like US Rates)</div>',
                    unsafe_allow_html=True)
        _csel=st.selectbox("Country", [c["label"] for c in countries], key=k+"_dcty")
        _dc=next((x for x in countries if x["label"]==_csel), countries[0])
        _today=_dt.date.today()
        _wtd=_today-_dt.timedelta(days=int(pd.Timestamp(_today).weekday()))   # Monday of this week
        _periods=[("1D",None),("WTD",_wtd-_dt.timedelta(days=1)),
                  ("MTD",_today.replace(day=1)-_dt.timedelta(days=1)),
                  ("QTD",_dt.date(_today.year,3*((_today.month-1)//3)+1,1)-_dt.timedelta(days=1)),
                  ("YTD",_dt.date(_today.year-1,12,31)),
                  ("1Y",_today-relativedelta(years=1)),("3Y",_today-relativedelta(years=3)),
                  ("5Y",_today-relativedelta(years=5)),("10Y",_today-relativedelta(years=10))]
        def _chg_bps(s, ref):
            if s is None or s.empty: return None
            cur=float(s.iloc[-1])
            if ref is None:
                if len(s)<2: return None
                base=float(s.iloc[-2])
            else:
                prior=s[s.index<=pd.Timestamp(ref)]
                if prior.empty: return None
                base=float(prior.iloc[-1])
            return (cur-base)*100
        _ser={t:_gr_series(_dc,t) for t in _gr_disp_tenors(_dc)}
        _ser={t:s for t,s in _ser.items() if s is not None and not s.empty}
        hh3=["Tenor","Latest %","1D","WTD","MTD","QTD","YTD","1Y","3Y","5Y","10Y","52w range %"]
        h3='<div class="tbl-wrap"><table class="jaws"><tr>'+"".join(f"<th>{x}</th>" for x in hh3)+"</tr>"
        for t,s in _ser.items():
            cur=float(s.iloc[-1])
            s52=s[s.index>=pd.Timestamp(_today-relativedelta(years=1))]
            rng=f"{s52.min():.2f}–{s52.max():.2f}" if not s52.empty else "—"
            cell=f"{BLUE}" if t=="Policy" else TEXT1
            h3+=f"<tr><td style='font-weight:700'>{t}</td><td style='color:{cell}'>{cur:.2f}</td>"
            row={"Tenor":t,"Latest_pct":round(cur,3)}
            for lab,ref in _periods:
                v=_chg_bps(s,ref); row[lab+"_%"]=None if v is None else round(v/100,3)
                if v is None: h3+=f"<td style='color:{TEXT3}'>—</td>"
                else: h3+=f"<td style='color:{GREEN if v>=0 else RED}'>{v/100:+.2f}%</td>"
            h3+=f"<td style='color:{TEXT3}'>{rng}</td></tr>"; _drows.append(row)
        st.markdown(h3+"</table></div>", unsafe_allow_html=True)
        st.caption(f"**{_dc['label']} {_dc['bond']}** — level and change in **% (percentage points)** over each "
                   f"period, e.g. +0.40% = a 40 bp move (green = yield up, red = down). "
                   f"{_gr_freqbadge(_dc['freq'])} {_dc['source']}. "
                   + ("Monthly market — changes are at month granularity and short periods may be blank."
                      if _dc['freq']=="monthly" else "Policy = central-bank rate (BIS)."))
    if _drows:
        dl(pd.DataFrame(_drows), "Export drill-in", f"JAWS_global_rates_{_dc['code']}.xlsx", k+"_ddl")

    # ── Key spreads (vs Bund) + per-country 2s10s ──
    st.markdown(f'<div style="margin-top:10px;color:{TEXT2};font-family:Consolas;font-size:12px;">'
                'Key spreads — periphery/benchmark vs German Bund, plus curve slope (2s10s)</div>',
                unsafe_allow_html=True)
    def _latest(code, t):
        c=by.get(code); lat=c.get("latest",{}).get(t) if c else None
        return (lat["v"] if lat else None)
    de10=_latest("DE","10Y")
    sp_rows=[]
    for code in ["US","FR","IT","ES","GB","JP"]:
        if code in by and _latest(code,"10Y") is not None and de10 is not None:
            spr=(_latest(code,"10Y")-de10)          # percentage points
            fr=by[code]["freq"] if by[code]["freq"]=="daily" and by["DE"]["freq"]=="daily" else "monthly"
            sp_rows.append((f'{by[code]["bond"]} – Bund (10y)', spr, fr))
    for code in ["US","DE","JP"]:        # 2s10s where 2Y+10Y both daily
        if code in by and _latest(code,"2Y") is not None and _latest(code,"10Y") is not None:
            sp_rows.append((f'{labels[code]} 2s10s', (_latest(code,"10Y")-_latest(code,"2Y")),
                            by[code]["freq"]))
    if sp_rows:
        hh2=["Spread","Level %","Freq"]
        h2='<div class="tbl-wrap"><table class="jaws"><tr>'+"".join(f"<th>{x}</th>" for x in hh2)+"</tr>"
        for nm,val,fr in sp_rows:
            vc=GREEN if val>=0 else RED
            h2+=(f"<tr><td style='text-align:left'>{nm}</td>"
                 f"<td style='color:{vc};font-weight:700'>{val:+.2f}%</td>"
                 f"<td>{_gr_freqbadge(fr)}</td></tr>")
        st.markdown(h2+"</table></div>", unsafe_allow_html=True)
        st.caption("**Spread = yield difference**, in **% (percentage points)** — e.g. +0.91% = BTP yields "
                   "91 bp above Bund. A Bund spread uses the common 10y point; it's **daily** only when both "
                   "legs are daily (so OAT/BTP/Bonos–Bund are **monthly** for now). **2s10s** = 10y − 2y "
                   "(curve slope; positive = upward-sloping).")

    # ── Custom spread builder (A − B), any bond/tenor ──
    opts=[]; opt_map={}
    for c in countries:
        for t in _gr_disp_tenors(c):             # "Policy" first, then the curve
            lab=f'{c["bond"]} {t}'               # e.g. "Bund Policy", "Bund 10Y", "Treasury 2Y"
            opts.append(lab); opt_map[lab]=(c["code"], t)
    _def=lambda b,t:(f"{b} {t}" if f"{b} {t}" in opt_map else None)
    oc=st.columns([1,1,2])
    _a0=_def("Treasury","10Y") or opts[0]
    _b0=_def("Bund","10Y") or (opts[1] if len(opts)>1 else opts[0])
    aA=oc[0].selectbox("Leg A", opts, index=opts.index(_a0), key=k+"_spa")
    bB=oc[1].selectbox("Leg B (minus)", opts, index=opts.index(_b0), key=k+"_spb")
    def _pick(sel):
        code,t=opt_map[sel]; return _gr_series(by[code], t)
    sA=_pick(aA); sB=_pick(bB)
    if sA is not None and sB is not None:
        pair=pd.concat([sA.rename("a"),sB.rename("b")],axis=1,join="inner").dropna()
        if not pair.empty:
            spr=(pair["a"]-pair["b"])            # percentage points
            cur=float(spr.iloc[-1]); mu=float(spr.mean()); sd=float(spr.std(ddof=1)) if len(spr)>1 else 0.0
            z=(cur-mu)/sd if sd>1e-9 else None
            fig=go.Figure()
            fig.add_trace(go.Scatter(x=spr.index,y=spr.values,mode="lines",line=dict(color=ACCENT,width=1.6),
                                     name=f"{aA} − {bB}"))
            fig.add_hline(y=mu,line=dict(color=BLUE,dash="dot"),annotation_text=f"avg {mu:+.2f}%")
            add_today_marker(fig, spr)
            base_layout(fig,f"{aA} − {bB} spread (%) · now {cur:+.2f}% · avg {mu:+.2f}%"
                        + (f" · z {z:+.1f}" if z is not None else ""),"%",h=360)
            st.plotly_chart(fig, use_container_width=True, key=k+"_spchart")
            _sdf=pd.DataFrame({"Date":spr.index, f"{aA}-{bB}_%":spr.values})
            dl(_sdf,"Export spread","JAWS_global_rates_spread.xlsx",k+"_spdl")
            _bothd=(by[opt_map[aA][0]]["freq"]=="daily" and by[opt_map[bB][0]]["freq"]=="daily")
            st.caption(f"Spread history is **{'daily' if _bothd else 'monthly'}** "
                       f"({'both legs daily' if _bothd else 'one leg is monthly, so the overlap is monthly'}).")
        else:
            st.caption("No overlapping dates between those two legs.")

    # ── Yield history explorer (any bond-tenor series) ──
    _prov=lambda lab:(_gr_series(by[opt_map[lab][0]], opt_map[lab][1]) if lab in opt_map else None)
    _hxdef=[x for x in ["Treasury 10Y","Bund 10Y","Gilt 10Y","JGB 10Y"] if x in opt_map][:4] or opts[:1]
    history_explorer(k+"_hx", _prov, opts, default_sel=_hxdef,
                     unit="%", title="Sovereign yields — history",
                     ranges=["1Y","2Y","3Y","5Y","10Y","All"], range_index=2)

# ── Slot dispatcher ─────────────────────────────────────────────
def panel_levered_spread(k):
    """Spread of each leveraged ETF vs its unlevered underlying — the net leverage contribution
    (incl. volatility decay) over standard periods."""
    import market_data as md
    pairs=getattr(md,"LEVERED_PAIRS",[])
    if not pairs:
        st.info("No levered-ETF pairs configured."); return
    uni={}
    for lev,_lbl,und,_m in pairs: uni[lev]=lev; uni[und]=und
    with st.spinner("Loading levered vs unlevered…"):
        try: data=md.fetch_returns(uni)
        except Exception: data=None
    if not isinstance(data,dict) or not data:
        st.warning("Levered-ETF data unavailable right now (data source). Try again shortly."); return
    _periods=[("1D","change_1d"),("WTD","WTD"),("MTD","MTD"),("QTD","QTD"),("YTD","YTD"),
              ("1Y","1Y"),("3Y*","3Y"),("5Y*","5Y")]
    def _val(d,key): return (d.get("change_1d") if key=="change_1d" else (d.get("returns") or {}).get(key))
    hdr=["Levered ETF","Underlying","Mult"]+[p for p,_ in _periods]
    h='<div class="tbl-wrap"><table class="jaws"><tr>'+"".join(f"<th>{c}</th>" for c in hdr)+"</tr>"
    rows=[]
    for lev,label,und,mult in pairs:
        lv=data.get(lev); uv=data.get(und)
        if not isinstance(lv,dict) or not isinstance(uv,dict): continue
        cells=""; row={"Levered":lev,"Name":label,"Underlying":und,"Mult":f"{mult}x"}
        for plabel,pk in _periods:
            lvv=_val(lv,pk); uvv=_val(uv,pk)
            sp=(lvv-uvv) if (lvv is not None and uvv is not None) else None
            row[plabel]=(round(sp,2) if sp is not None else None)
            cells+=(f"<td style='color:{TEXT3}'>—</td>" if sp is None
                    else f"<td style='color:{GREEN if sp>=0 else RED}'>{sp:+.2f}%</td>")
        h+=(f"<tr><td style='text-align:left'>{label}</td><td style='color:{TEXT3}'>{und}</td>"
            f"<td>{mult}x</td>{cells}</tr>")
        rows.append(row)
    if not rows:
        st.warning("No levered-ETF rows available right now — data source hiccup. Try again shortly."); return
    st.markdown(h+"</table></div>", unsafe_allow_html=True)
    st.caption("**Spread = levered-ETF return − its unlevered underlying's return** (percentage points), per period "
               "— the **net contribution of the leverage**. Positive = the gearing paid off (a steady trending move); "
               "negative = **volatility decay / compounding drag** ate into the geared return (choppy or reversing "
               "markets). A 3× fund gains roughly 3× in a smooth up-trend but loses more than 3× on the downside and "
               "bleeds in chop — so this isn't simply (mult−1)× the underlying. **3Y*/5Y* are annualized (CAGR)**; the "
               "rest are cumulative. ETFs are total-return. Source: Yahoo.")
    if rows: dl(pd.DataFrame(rows),"Export","JAWS_levered_spread.xlsx",k+"_dl")

# ── AI build-out theme tab (equities by subsector + indices + fixed-income backdrop) ──
@st.cache_data(ttl=900, show_spinner=False)
def _ai_closes(tickers, start):
    """Batched adjusted-close history for the AI universe → {ticker: Series}."""
    import market_data as md
    try: h=md.price_histories(list(tickers), start=start)
    except Exception: h={}
    out={}
    for t in tickers:
        s=h.get(t)
        if s is None or getattr(s,"empty",True):
            try: s=md.price_history(t, start=start)
            except Exception: s=None
        if s is not None and not getattr(s,"empty",True):
            out[t]=pd.Series(s).dropna()
    return out

def _ai_ew_index(closes, tickers):
    """Equal-weight, daily-rebalanced index (≈100 at start) from {ticker: Series}."""
    cols={t:closes[t] for t in tickers if t in closes and not closes[t].empty}
    if not cols: return None
    P=pd.DataFrame(cols).sort_index()
    ew=P.pct_change(fill_method=None).mean(axis=1, skipna=True)
    ew=ew[ew.notna()]
    if ew.empty: return None
    return (1.0+ew).cumprod()*100.0

@st.cache_data(ttl=900, show_spinner=False)
def _ai_credit_series():
    import fi_spreads as fs, market_data as md
    out={}
    for lbl,sid in getattr(md,"AI_BUILDOUT_CREDIT",{}).items():
        try:
            dd,vv=fs._fred_fetch_all(sid)
            if dd: out[lbl]=pd.Series(vv,index=pd.to_datetime(dd)).dropna().sort_index()
        except Exception: pass
    return out

def _ai_ret_table(groups, data):
    """Render a subsector-grouped returns table over the standard RET_HDR columns."""
    h='<div class="tbl-wrap"><table class="jaws"><tr>'+"".join(f"<th>{c}</th>" for c in RET_HDR)+"</tr>"
    for sub,members in groups.items():
        h+=f'<tr><td class="jaws-cat" colspan="{len(RET_HDR)}">{sub}</td></tr>'
        for name,tk in members.items():
            info=data.get(name) or {}; r=info.get("returns",{})
            _fl,_fcol=_fresh_badge(tk)
            nm=name+(f' <sup style="color:{_fcol};font-size:8.5px;">{_fl}</sup>' if _fl else "")
            h+=("<tr>"f"<td>{nm}</td><td style='color:{TEXT3}'>{tk}</td>"
                f"<td>{f_price(info.get('price'),name)}</td><td>{f_pct(info.get('change_1d'))}</td>"
                f"<td>{f_pct(r.get('WTD'))}</td><td>{f_pct(r.get('MTD'))}</td><td>{f_pct(r.get('QTD'))}</td>"
                f"<td>{f_pct(r.get('YTD'))}</td><td>{f_pct(r.get('1Y'))}</td>"
                f"<td>{f_pct(r.get('3Y'))}</td><td>{f_pct(r.get('5Y'))}</td><td>{f_pct(r.get('10Y'))}</td>"
                f"<td>{f_pct(r.get('Custom'))}</td></tr>")
    st.markdown(h+"</table></div>", unsafe_allow_html=True)

def panel_ai_buildout(k):
    import market_data as md
    groups=getattr(md,"AI_BUILDOUT",{})
    if not groups:
        st.info("AI build-out universe unavailable."); return
    st.markdown(f'<div style="color:{TEXT2};font-family:Consolas;font-size:12px;">'
                'The AI capex chain — chips, the hyperscalers spending, the data centres / neoclouds that house '
                'compute, and the power / grid / nuclear complex feeding it — individual names, subsector indices, '
                'and the credit backdrop.</div>', unsafe_allow_html=True)
    cs=st.session_state.get(k+"_cs"); ce=st.session_state.get(k+"_ce")
    with st.spinner("Loading AI build-out…"):
        data,tmap=md_returns("ai_buildout", custom_start=cs.isoformat() if cs else None,
                             custom_end=ce.isoformat() if ce else None)
    data={n:i for n,i in (data or {}).items() if isinstance(i,dict)}
    if not data:
        st.warning("AI build-out data temporarily unavailable (data source may be rate-limiting)."); return
    _ai_ret_table(groups, data)
    st.caption("Total return (dividend-adjusted). Newly listed names (e.g. CoreWeave, Nebius) show blank "
               "longer-period columns until they build history. **Thematic ETFs** are benchmarks, not single names.")
    c1,c2,c3=st.columns([1,1,1])
    c1.date_input("Custom start", value=cs, key=k+"_cs", min_value=date(1900,1,1))
    c2.date_input("Custom end", value=ce, key=k+"_ce", min_value=date(1900,1,1))
    _df=pd.DataFrame([{"Subsector":sub,"Name":n,"Ticker":t,"Price":(data.get(n) or {}).get("price"),
        **{p:((data.get(n) or {}).get("returns",{}) or {}).get(p) for p in ["WTD","MTD","QTD","YTD","1Y","3Y","5Y","10Y","Custom"]}}
        for sub,mem in groups.items() for n,t in mem.items()])
    with c3: dl(_df,"Export","JAWS_AI_buildout.xlsx",k+"_dl")

    # Composite + subsector indices and individual components (all rebased to 100).
    start=(date.today()-relativedelta(years=10)).isoformat()
    closes=_ai_closes(tuple(sorted(md.AI_BUILDOUT_ALL.values())), start)
    idxmap={}
    for sub in getattr(md,"AI_BUILDOUT_INDEX_GROUPS",[]):
        s=_ai_ew_index(closes, list(groups.get(sub,{}).values()))
        if s is not None: idxmap[f"{sub} — index (EW)"]=s
    comp=_ai_ew_index(closes, [t for sub in md.AI_BUILDOUT_INDEX_GROUPS for t in groups.get(sub,{}).values()])
    if comp is not None: idxmap["AI Build-out Index (EW)"]=comp
    _n2t=md.AI_BUILDOUT_ALL
    def _prov(label):
        if label in idxmap: return idxmap[label]
        tk=_n2t.get(label)
        if tk and tk in closes: return closes[tk]
        return md_history(tk) if tk else None
    _labels=list(idxmap)+list(_n2t)
    _dsel=[x for x in ["AI Build-out Index (EW)","Chips & Equipment — index (EW)",
                       "Power, Grid & Electrical — index (EW)"] if x in idxmap] or _labels[:1]
    history_explorer(k+"_hx", _prov, _labels, default_sel=_dsel, basis="price", rebase_default=True,
                     title="AI build-out — composite & subsector indices + individual names (rebased to 100)")
    st.caption("Indices are **equal-weight, daily-rebalanced** baskets of the single names in each subsector "
               "(Thematic ETFs excluded), rebased to 100 at the window start — add any individual component "
               "alongside. Rebase keeps names and indices on one comparable scale.")

    # Fixed-income companion — credit backdrop + the instruments AI issuers actually use.
    st.markdown(f'<div style="margin-top:12px;color:{TEXT2};font-family:Consolas;font-size:12px;">'
                'Fixed income — credit backdrop &amp; the debt instruments AI issuers use</div>',
                unsafe_allow_html=True)
    cred=_ai_credit_series()
    if cred:
        history_explorer(k+"_cr", lambda lab: cred.get(lab), list(cred), default_sel=list(cred),
                         unit="%", title="Corporate credit spreads — ICE BofA OAS (FRED), %",
                         ranges=["YTD","6M","1Y","2Y","3Y","5Y","10Y","All"], range_index=4)
    with st.spinner("Loading AI fixed-income proxies…"):
        fidata,_=md_returns("ai_buildout_fi")
    fidata={n:i for n,i in (fidata or {}).items() if isinstance(i,dict)}
    if fidata:
        _ai_ret_table({"Convertible & credit ETFs": md.AI_BUILDOUT_FI}, fidata)
    st.caption("**Convertibles (CWB / ICVT)** are where many AI / neocloud names raise optionality-laden debt; "
               "**LQD / VCIT / HYG** are the IG / HY credit tide. Single-name **CDS**, per-issuer **bond "
               "yields / spreads** and primary **issuance** need paid data (Markit / Bloomberg / SIFMA) and "
               "aren't shown.")

RETURN_CATS={"Equity Indices":"indices","Volatility & Correlation":"volatility","FX":"fx",
             "Fixed Income":"fixed_income","Municipals":"munis","Factor ETFs":"factors",
             "Commodities":"commodities","US Sectors":"sectors",
             "Global Sectors":"intl_sectors","International Factors":"intl_factors",
             "Levered ETFs":"levered",
             "Hedge Funds":"hedge_funds",
             "Risk Premia":"risk_premia","AQR Strategies":"aqr","Crypto":"crypto"}
# Tabs shown above each quadrant (radio = lazy: only the selected one loads).
TABLE_TABS=["Watchlist","Custom Data"]+list(RETURN_CATS.keys())+["AI Buildout","Levered Spread","FI Spreads","US Rates","Global Rates","Funding","Inflation","L/S Factors","Valuation"]
PANEL_TABS=["Yield Curve","Chart","Realized Vol","Scanner"]

def _dispatch(sel, k):
    if sel in RETURN_CATS:    panel_returns(RETURN_CATS[sel], sel, k)
    elif sel=="AI Buildout":  panel_ai_buildout(k)
    elif sel=="FI Spreads":   panel_analytics(spreads_analytics,"Spreads","JAWS_FI_Spreads.xlsx",k)
    elif sel=="Levered Spread": panel_levered_spread(k)
    elif sel=="US Rates":     panel_rates(k)
    elif sel=="Global Rates": panel_global_rates(k)
    elif sel=="Funding":      panel_analytics(funding_analytics,"Funding","JAWS_Funding.xlsx",k)
    elif sel=="Inflation":    panel_analytics(inflation_analytics,"Inflation","JAWS_Inflation.xlsx",k)
    elif sel=="L/S Factors":  panel_factors(k)
    elif sel=="Valuation":    panel_valuation(k)
    elif sel=="Yield Curve":  panel_yield(k)
    elif sel=="Chart":        panel_chart(k)
    elif sel=="Realized Vol": panel_rvol(k)
    elif sel=="Scanner":      panel_scanner(k)
    elif sel=="Watchlist":    panel_watchlist(k)
    elif sel=="Custom Data":  panel_custom(k)

def render_slot(k, tabs, default):
    # Horizontal radio acts as a tab strip but only renders the selected panel
    sel=st.radio("tabs", tabs, index=tabs.index(default), key=k+"_sel",
                 horizontal=True, label_visibility="collapsed")
    try:
        _dispatch(sel, k)
    except Exception as e:
        import traceback
        st.error(f"⚠ {sel}: {type(e).__name__}: {e}")
        with st.expander("details"):
            st.code(traceback.format_exc())

# Style the radio strips to read like tabs
st.markdown(f"""
<style>
  div[role="radiogroup"] {{ gap:3px !important; flex-wrap:wrap; }}
  div[role="radiogroup"] label {{ background:{CARD2}; border:1px solid {BORDER};
      border-radius:5px 5px 0 0; padding:3px 11px !important; margin:0 !important; }}
  div[role="radiogroup"] label:hover {{ background:{BORDER}; }}
  /* Bright, bold tab text */
  div[role="radiogroup"] label p {{ color:#ffffff !important; font-weight:700 !important;
      font-size:13px !important; }}
  /* Selected tab: accent highlight */
  div[role="radiogroup"] label:has(input:checked) {{ background:{ACCENT}; border-color:{ACCENT}; }}
  div[role="radiogroup"] label:has(input:checked) p {{ color:#0d1117 !important; }}
</style>""", unsafe_allow_html=True)

# ════════════════════════════════════════════════════════════════
# TOP BAR + 4-QUADRANT GRID  (top = data tables, bottom = panels)
# ════════════════════════════════════════════════════════════════
def _now_et():
    """Current time in US Eastern (market) time — the server runs in UTC."""
    try:
        from zoneinfo import ZoneInfo
        return datetime.now(ZoneInfo("America/New_York"))
    except Exception:
        return datetime.utcnow()-timedelta(hours=4)   # crude EDT fallback
tb1,tb2,tb3=st.columns([4,1.3,1])
with tb1:
    _ts=_now_et().strftime("%a %b %d, %Y · %I:%M %p ET").replace(" 0"," ").replace("·  ","· ")
    st.markdown('<div class="topbar"><span class="jaws-logo">JAWS</span>'
                '<span class="jaws-title">JW Market &amp; News Monitor</span>'
                f'<span class="jaws-sub">&nbsp;&nbsp;Updated {_ts}</span>'
                '</div>', unsafe_allow_html=True)
with tb2:
    st.markdown("<div style='height:34px'></div>", unsafe_allow_html=True)
    nc=len(custom_store())
    with st.popover(f"⬆ Upload data{f' ({nc})' if nc else ''}", use_container_width=True):
        st.caption("Upload a spreadsheet of time series. **Column 1 = dates**, each other "
                   "column = one identifier (its header becomes the ticker). Series become "
                   "available in every section (chart, correlation, regression, scanner, watchlist…).")
        st.download_button("⬇ Download template (.xlsx)", data=build_upload_template(),
                           file_name="JAWS_upload_template.xlsx",
                           mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                           use_container_width=True, key="cust_tmpl",
                           help="Pre-formatted sheet — paste your dates/tickers/values in, then upload.")
        up=st.file_uploader("CSV or Excel (.csv, .xlsx, .xls)", type=["csv","xlsx","xls"], key="cust_up")
        kind=st.radio("Values are", ["Prices","Returns %","Returns (decimal)"],
                      horizontal=True, key="cust_kind",
                      help="Returns are compounded into a price index (base 100) so all tools work.")
        if up is not None and st.button("Add to dashboard", key="cust_add", use_container_width=True):
            try:
                parsed=parse_uploaded_series(up, kind)
                for sym,(nm,px) in parsed.items():
                    custom_store()[sym]={"name":nm,"prices":px}
                st.cache_data.clear()
                st.success(f"Added {len(parsed)}: {', '.join(parsed.keys())}")
                st.rerun()
            except Exception as e:
                st.error(f"Could not parse: {type(e).__name__}: {e}")
with tb3:
    st.markdown("<div style='height:34px'></div>", unsafe_allow_html=True)
    if st.button("↻ Refresh", use_container_width=True):
        st.cache_data.clear(); st.rerun()
    _AUTO_OPTS={"Off":0,"5 min":5,"15 min":15,"30 min":30,"60 min":60}
    auto_choice=st.selectbox("Auto-refresh", list(_AUTO_OPTS), index=2, key="auto_rf",
                             help="Re-pull data on this interval automatically.") \
                if _HAS_AUTOREFRESH else "Off"
    st.selectbox("News ticker", ["All markets","Bloomberg","Top wires"], key="tick_src",
                 help="Which sources feed the scrolling headline ticker at the top. "
                      "'Top wires' = Bloomberg, WSJ, FT, Economist, Reuters.")
_auto_min=_AUTO_OPTS.get(auto_choice,0) if _HAS_AUTOREFRESH else 0
if _auto_min>0:
    # Rerun on the chosen interval; cache TTLs mean data re-fetches when stale.
    try:
        st_autorefresh(interval=_auto_min*60*1000, key="auto_refresh_tick")
    except Exception:
        pass

# Futures / implied-open + pre/post-market movers strip, right under the title.
try:
    render_futures_strip()
except Exception:
    pass
# Ticker tapes sit just below the top controls, right above the tables.
try:
    render_news_ticker()
except Exception:
    pass
try:
    render_price_ticker()
except Exception:
    pass

# Private LSEG tab as a collapsible button at the very top (like Upload/Export controls).
try:
    panel_lseg()
except Exception as _e:
    st.error(f"⚠ LSEG: {type(_e).__name__}: {_e}")

@st.cache_data(ttl=300, show_spinner=False)
def _load_heatmap(idxkey):
    import os, json
    here=os.path.dirname(os.path.abspath(__file__))
    for p in (f"data/heatmap_{idxkey}.json",
              os.path.join(here,"..","data",f"heatmap_{idxkey}.json"),
              os.path.join(here,"data",f"heatmap_{idxkey}.json")):
        try:
            if os.path.exists(p):
                with open(p,encoding="utf-8") as f: return json.load(f)
        except Exception: pass
    return None

_HEATMAP_IDX={"S&P 500":"sp500","Nasdaq 100":"nasdaq100","Dow 30":"dow"}
_HEATMAP_PERIODS=["1D","WTD","MTD","QTD","YTD","1Y"]
# Symmetric color range (±%) per period so the scale stays readable.
_HEATMAP_CAP={"1D":4.0,"WTD":6.0,"MTD":10.0,"QTD":15.0,"YTD":40.0,"1Y":60.0}

@st.cache_data(ttl=600, show_spinner=False)
def _gics_sector_weights(idxkey):
    """GICS sector → weight fraction, from the constituent heatmap dataset (full-cap sums).
    Same taxonomy the heatmap uses, so the heatmap and composition chart agree."""
    d=_load_heatmap(idxkey)
    if not d or not d.get("names"): return None
    sec={}
    for n in d["names"]:
        if n.get("mktcap"): sec[n.get("sector") or "—"]=sec.get(n.get("sector") or "—",0.0)+n["mktcap"]
    tot=sum(sec.values()) or 1.0
    return {s:v/tot for s,v in sec.items()}

# MSCI World (developed markets) geography: (region, country, single-country ETF, approx weight %).
# Weights are MSCI World country weights (periodically updated); US via SPY proxy. URTH tracks the whole.
_WORLD_COUNTRIES=[
    ("Americas","United States","SPY",70.9),("Americas","Canada","EWC",3.1),
    ("Europe","United Kingdom","EWU",3.7),("Europe","France","EWQ",3.0),
    ("Europe","Switzerland","EWL",2.6),("Europe","Germany","EWG",2.4),
    ("Europe","Netherlands","EWN",1.2),("Europe","Sweden","EWD",1.0),
    ("Europe","Denmark","EDEN",0.9),("Europe","Italy","EWI",0.8),("Europe","Spain","EWP",0.7),
    ("Europe","Finland","EFNL",0.3),("Europe","Belgium","EWK",0.3),("Europe","Norway","ENOR",0.2),
    ("Europe","Ireland","EIRL",0.2),("Europe","Austria","EWO",0.1),
    ("Asia-Pacific","Japan","EWJ",5.8),("Asia-Pacific","Australia","EWA",1.9),
    ("Asia-Pacific","Hong Kong","EWH",0.7),("Asia-Pacific","Singapore","EWS",0.4),
    ("Asia-Pacific","New Zealand","ENZL",0.1),("Middle East","Israel","EIS",0.2),
]

@st.cache_data(ttl=900, show_spinner=False)
def _geo_returns():
    import market_data as md
    return md.fetch_returns({etf: etf for _,_,etf,_ in _WORLD_COUNTRIES})

# SPDR sector ETF → GICS sector (SPDR sectors ARE GICS, so they line up with the heatmap).
_ETF2GICS={"XLK":"Information Technology","XLF":"Financials","XLV":"Health Care",
           "XLY":"Consumer Discretionary","XLP":"Consumer Staples","XLE":"Energy",
           "XLI":"Industrials","XLB":"Materials","XLU":"Utilities","XLRE":"Real Estate",
           "XLC":"Communication Services"}

def _heatmap_fig(ids, labels, parents, values, colors, custom, rng, period, title_price="Mkt cap"):
    fig=go.Figure(go.Treemap(
        ids=ids, labels=labels, parents=parents, values=values, branchvalues="total",
        marker=dict(colors=colors, colorscale=[[0,"#c0392b"],[0.5,"#2a2f37"],[1,"#1e8e4e"]],
                    cmid=0, cmin=-rng, cmax=rng, line=dict(width=1,color=BG)),
        customdata=custom, texttemplate="%{label}", textposition="middle center", tiling=dict(pad=2),
        hovertemplate=("<b>%{customdata[1]}</b><br>"+period+" return %{customdata[0]:+.2f}%"
                       "<br>"+title_price+" %{customdata[2]}<extra></extra>"),
    ))
    fig.update_layout(template="plotly_dark", paper_bgcolor=BG, plot_bgcolor=BG,
                      height=430, margin=dict(l=2,r=2,t=6,b=2),
                      font=dict(family="Consolas", color="#ffffff", size=11), coloraxis_showscale=False)
    return fig

def _render_sector_heatmap(k, period):
    """Live, intraday sector heatmap: SPDR sector ETFs sized by GICS weight, colored by return
    (same data as the US Sectors table). Consistent with the composition chart (both GICS)."""
    import market_data as md
    data,_tmap=md_returns("sectors")
    gw=_gics_sector_weights("sp500") or {}
    rows=[]
    for nm,etf in md.SECTORS.items():
        g=_ETF2GICS.get(etf)
        if not g: continue
        info=data.get(nm) or {}
        ret=info.get("change_1d") if period=="1D" else (info.get("returns") or {}).get(period)
        w=gw.get(g)
        if ret is None or not w: continue
        rows.append((etf,g,float(w),float(ret)))
    if not rows:
        st.info("Live sector data isn't available right now (Yahoo)."); return
    ids=[f"S::{g}" for e,g,w,r in rows]
    labels=[f"<b>{g}</b><br>{e} · {r:+.2f}%" for e,g,w,r in rows]
    parents=[""]*len(rows); values=[w for e,g,w,r in rows]; colors=[r for e,g,w,r in rows]
    custom=[[r, f"{g} ({e})", f"{w*100:.1f}% wt"] for e,g,w,r in rows]
    _abs=sorted(abs(r[3]) for r in rows); _p95=_abs[max(0,int(len(_abs)*0.9)-1)] if _abs else 1.0
    rng=max(0.8, min(_HEATMAP_CAP.get(period,40.0), _p95 or 1.0))
    st.plotly_chart(_heatmap_fig(ids,labels,parents,values,colors,custom,rng,period,"Weight"),
                    use_container_width=True, key=k+"_tm")
    st.caption(f"**Live S&P 500 sectors** — SPDR sector ETFs (XLK, XLF, …) sized by **GICS weight**, colored by "
               f"**{period} return** (intraday, ~15-min delayed — same data as the US Sectors table). "
               "GICS taxonomy, consistent with the Index Composition chart.")
    tot=sum(values) or 1.0
    hh=["Sector","ETF","Weight %",f"{period} ret %"]
    hc='<div class="tbl-wrap"><table class="jaws"><tr>'+"".join(f"<th>{c}</th>" for c in hh)+"</tr>"
    for e,g,w,r in sorted(rows,key=lambda x:x[3],reverse=True):
        cc=GREEN if r>=0 else RED
        hc+=(f"<tr><td style='text-align:left'>{g}</td><td style='color:{TEXT3}'>{e}</td>"
             f"<td>{w/tot*100:.1f}</td><td style='color:{cc}'>{r:+.2f}</td></tr>")
    with st.expander("Breakdown table", expanded=False):
        st.markdown(hc+"</table></div>", unsafe_allow_html=True)
        _edf=pd.DataFrame([{"Sector":g,"ETF":e,"Weight_pct":round(w/tot*100,1),f"{period}_ret_pct":round(r,2)}
                           for e,g,w,r in sorted(rows,key=lambda x:x[3],reverse=True)])
        dl(_edf, "Export table", f"JAWS_sector_heatmap_{period}.xlsx", k+"_dl")

def _render_geo_heatmap(k, period):
    """Live MSCI World geography: single-country ETFs sized by MSCI World weight, grouped by
    region, colored by selected-period return (intraday)."""
    data=_geo_returns()
    recs=[]
    for region,ctry,etf,w in _WORLD_COUNTRIES:
        info=data.get(etf) or {}
        ret=info.get("change_1d") if period=="1D" else (info.get("returns") or {}).get(period)
        if ret is None: continue
        recs.append((region,ctry,etf,float(w),float(ret)))
    if not recs:
        st.info("Live country data isn't available right now (Yahoo)."); return
    regions=sorted({r[0] for r in recs})
    reg_w={s:0.0 for s in regions}; reg_wr={s:0.0 for s in regions}
    for region,ctry,etf,w,ret in recs:
        reg_w[region]+=w; reg_wr[region]+=w*ret
    for s in regions:
        reg_wr[s]=(reg_wr[s]/reg_w[s]) if reg_w[s] else 0.0
    ids=[]; labels=[]; parents=[]; values=[]; colors=[]; custom=[]
    for s in regions:
        ids.append("R::"+s); labels.append(s); parents.append(""); values.append(reg_w[s])
        colors.append(reg_wr[s]); custom.append([reg_wr[s], s+" (region)", f"{reg_w[s]:.1f}% wt"])
    for region,ctry,etf,w,ret in recs:
        ids.append("C::"+etf); labels.append(f"<b>{ctry}</b><br>{etf} · {ret:+.2f}%"); parents.append("R::"+region)
        values.append(w); colors.append(ret); custom.append([ret, f"{ctry} ({etf})", f"{w:.1f}% wt"])
    _abs=sorted(abs(r[4]) for r in recs); _p95=_abs[max(0,int(len(_abs)*0.9)-1)] if _abs else 1.0
    rng=max(0.8, min(_HEATMAP_CAP.get(period,40.0), _p95 or 1.0))
    st.plotly_chart(_heatmap_fig(ids,labels,parents,values,colors,custom,rng,period,"Weight"),
                    use_container_width=True, key=k+"_tm")
    st.caption(f"**MSCI World geography** — single-country ETFs (EWJ, EWU, …; US via SPY) sized by **MSCI World "
               f"weight**, grouped by region, colored by **{period} return** (intraday, ~15-min delayed). "
               "URTH tracks the whole index; country weights are MSCI World's (periodically updated).")
    tot=sum(reg_w.values()) or 1.0
    hh=["Country","ETF","World wt %",f"{period} ret %"]
    hc='<div class="tbl-wrap"><table class="jaws"><tr>'+"".join(f"<th>{c}</th>" for c in hh)+"</tr>"
    for region,ctry,etf,w,ret in sorted(recs,key=lambda x:x[3],reverse=True):
        cc=GREEN if ret>=0 else RED
        hc+=(f"<tr><td style='text-align:left'>{ctry}</td><td style='color:{TEXT3}'>{etf}</td>"
             f"<td>{w:.1f}</td><td style='color:{cc}'>{ret:+.2f}</td></tr>")
    with st.expander("Breakdown table", expanded=False):
        st.markdown(hc+"</table></div>", unsafe_allow_html=True)
        _edf=pd.DataFrame([{"Region":region,"Country":ctry,"ETF":etf,"World_wt_pct":round(w,1),
                            f"{period}_ret_pct":round(ret,2)}
                           for region,ctry,etf,w,ret in sorted(recs,key=lambda x:x[3],reverse=True)])
        dl(_edf, "Export table", f"JAWS_geo_heatmap_{period}.xlsx", k+"_dl")

def _render_constituent_heatmap(k, idxkey, idxlabel, period):
    data=_load_heatmap(idxkey)
    if not data or not data.get("names"):
        st.info(f"No constituent data for **{idxlabel}** yet — the daily job builds it after the US close "
                "(S&P 500 is seeded first). Try S&P 500, or check back after the next run."); return
    recs=[]
    for n in data["names"]:
        ret=(n.get("r") or {}).get(period)
        if n.get("mktcap") and ret is not None:
            recs.append((n["t"], (n.get("sector") or "—"), float(n["mktcap"]), float(ret), n.get("name","")))
    if not recs:
        st.info(f"No **{period}** returns available for {idxlabel} yet."); return
    sectors=sorted({r[1] for r in recs})
    sec_cap={s:0.0 for s in sectors}; sec_wr={s:0.0 for s in sectors}
    for t,s,mc,ret,nm in recs:
        sec_cap[s]+=mc; sec_wr[s]+=mc*ret
    for s in sectors:
        sec_wr[s]=(sec_wr[s]/sec_cap[s]) if sec_cap[s] else 0.0
    ids=[]; labels=[]; parents=[]; values=[]; colors=[]; custom=[]
    for s in sectors:
        ids.append("S::"+s); labels.append(s); parents.append(""); values.append(sec_cap[s])
        colors.append(sec_wr[s]); custom.append([sec_wr[s], s+" (sector)", ""])
    for t,s,mc,ret,nm in recs:
        ids.append("T::"+t); labels.append(f"<b>{t}</b><br>{ret:+.2f}%"); parents.append("S::"+s)
        values.append(mc); colors.append(ret); custom.append([ret, f"{t} · {nm}", f"${mc/1e9:,.0f}B"])
    _abs=sorted(abs(r[3]) for r in recs)
    _p95=_abs[max(0,int(len(_abs)*0.95)-1)] if _abs else 1.0
    rng=max(1.0, min(_HEATMAP_CAP.get(period,40.0), _p95 or 1.0))
    st.plotly_chart(_heatmap_fig(ids,labels,parents,values,colors,custom,rng,period),
                    use_container_width=True, key=k+"_tm")
    st.caption(f"**{idxlabel}** — boxes sized by **market cap / index weight**, colored by **{period} return** "
               f"(green = up, red = down), grouped by **GICS sector**. As of **{data.get('asof','')}** "
               f"· {data.get('count','?')} names · updated **daily after the US close** (not intraday). "
               "Source: Wikipedia constituents + Yahoo prices (free data).")
    tot=sum(sec_cap.values()) or 1.0
    hh=["Sector","Weight %",f"{period} ret %"]
    hc='<div class="tbl-wrap"><table class="jaws"><tr>'+"".join(f"<th>{c}</th>" for c in hh)+"</tr>"
    for s in sorted(sectors, key=lambda s: sec_wr[s], reverse=True):
        cc=GREEN if sec_wr[s]>=0 else RED
        hc+=(f"<tr><td style='text-align:left'>{s}</td><td>{sec_cap[s]/tot*100:.1f}</td>"
             f"<td style='color:{cc}'>{sec_wr[s]:+.2f}</td></tr>")
    with st.expander("Breakdown table", expanded=False):
        st.markdown(hc+"</table></div>", unsafe_allow_html=True)
        _edf=pd.DataFrame([{"Ticker":t,"Name":nm,"Sector":s,"MktCap_$B":round(mc/1e9,1),
                            f"{period}_ret_pct":round(ret,2)}
                           for t,s,mc,ret,nm in sorted(recs,key=lambda x:x[3],reverse=True)])
        dl(_edf, "Export constituents", f"JAWS_{idxkey}_constituents_{period}.xlsx", k+"_dl")

def panel_heatmap(k):
    c0,c1,c2=st.columns([2.4,2,1.6])
    mode=c0.radio("View", ["Sectors (live)","Geography (live)","Constituents (daily)"], key=k+"_mode",
                  help="Sectors = intraday SPDR sector ETFs. Geography = MSCI World country ETFs (live). "
                       "Constituents = the full stock-level map (updated daily after the close).")
    period=c2.selectbox("Return period", _HEATMAP_PERIODS, key=k+"_per")
    if mode=="Sectors (live)":
        c1.selectbox("Scope", ["S&P 500 sectors"], key=k+"_sidx",
                     help="Live sector view uses the 11 SPDR S&P 500 sector ETFs.")
        _render_sector_heatmap(k, period)
    elif mode=="Geography (live)":
        c1.selectbox("Scope", ["MSCI World (URTH)"], key=k+"_gidx",
                     help="Developed-market country ETFs that make up MSCI World.")
        _render_geo_heatmap(k, period)
    else:
        idxlabel=c1.selectbox("Index", list(_HEATMAP_IDX), key=k+"_idx")
        _render_constituent_heatmap(k, _HEATMAP_IDX[idxlabel], idxlabel, period)

# ── Economic calendar (FRED release schedule + latest actuals) ──
# (release_id, display name, headline FRED series, transform)
_ECON_REL=[
    (50,  "Employment Situation (NFP)",      "PAYEMS",            "level_chg_k"),
    (10,  "Consumer Price Index (CPI)",      "CPIAUCSL",          "yoy"),
    (54,  "Personal Income & Outlays (PCE)", "PCEPI",             "yoy"),
    (46,  "Producer Price Index (PPI)",      "PPIFIS",            "yoy"),
    (9,   "Retail Sales",                    "RSAFS",             "mom"),
    (192, "JOLTS Job Openings",              "JTSJOL",            "level_k"),
    (53,  "GDP (advance/2nd/3rd)",           "A191RL1Q225SBEA",   "level_pct"),
    (13,  "Industrial Production",           "INDPRO",            "mom"),
    (27,  "Housing Starts",                  "HOUST",             "level_k"),
]

def _fred_next_date(rid, key):
    import urllib.request, urllib.parse, json, datetime
    today=datetime.date.today().isoformat()
    u="https://api.stlouisfed.org/fred/release/dates?"+urllib.parse.urlencode(
       {"api_key":key,"file_type":"json","release_id":str(rid),
        "include_release_dates_with_no_data":"true","sort_order":"asc","realtime_start":today,"limit":"6"})
    try:
        dd=json.loads(urllib.request.urlopen(u,timeout=12).read()).get("release_dates",[])
        fut=[x["date"] for x in dd if x.get("date","")>=today]
        return fut[0] if fut else None
    except Exception:
        return None

def _fred_latest(sid, kind):
    import fi_spreads as fs
    try:
        d,v=fs._fred_fetch_all(sid)
    except Exception:
        d=v=None
    if not d:
        return None, None
    last=float(v[-1]); per=str(d[-1])
    if kind=="yoy" and len(v)>12:       return f"{(last/v[-13]-1)*100:+.1f}% y/y", per
    if kind=="mom" and len(v)>1:        return f"{(last/v[-2]-1)*100:+.1f}% m/m", per
    if kind=="level_chg_k" and len(v)>1:return f"{(last-v[-2]):+,.0f}k", per
    if kind=="level_k":                 return f"{last:,.0f}k", per
    if kind=="level_pct":               return f"{last:+.1f}% SAAR", per
    return f"{last:,.2f}", per

@st.cache_data(ttl=21600, show_spinner=False)
def _econ_calendar():
    try:
        key=st.secrets.get("FRED_API_KEY","")
    except Exception:
        key=""
    key=key or os.environ.get("FRED_API_KEY","")
    out=[]
    for rid,name,sid,kind in _ECON_REL:
        nd=_fred_next_date(rid,key) if key else None
        lv,per=_fred_latest(sid,kind)
        out.append({"next":nd,"name":name,"last":lv,"period":per})
    out.sort(key=lambda r:(r["next"] or "9999"))
    return out

def panel_econ_calendar(k):
    import datetime
    cal=_econ_calendar()
    if not cal:
        st.info("Economic calendar unavailable (FRED)."); return
    today=datetime.date.today()
    if not any(r.get("next") for r in cal):
        st.warning("Couldn't load the FRED **release schedule** (future dates) — the latest actuals still show "
                   "below. This usually means FRED_API_KEY isn't set in the app's secrets, or FRED was slow. "
                   "The schedule *is* available — add the key and reload.")
    hh=["Next release","Report","Latest actual","As of"]
    h='<div class="tbl-wrap"><table class="jaws"><tr>'+"".join(f"<th>{c}</th>" for c in hh)+"</tr>"
    for r in cal:
        nd=r["next"]; soon=False
        if nd:
            try:
                dd=datetime.date.fromisoformat(nd); soon=(dd-today).days<=7
                ndisp=dd.strftime("%a %b %d").replace(" 0"," ")
            except Exception: ndisp=nd
        else: ndisp="—"
        dc=ACCENT if soon else TEXT1
        h+=(f"<tr><td style='color:{dc};text-align:left'>{ndisp}</td>"
            f"<td style='text-align:left'>{r['name']}</td>"
            f"<td>{r['last'] or '—'}</td><td style='color:{TEXT3}'>{r['period'] or ''}</td></tr>")
    st.markdown(h+"</table></div>", unsafe_allow_html=True)
    st.caption("**Upcoming US data releases** (FRED schedule) with the **latest actual** print. Dates within "
               "**7 days** are highlighted. Consensus estimates aren't available free, so only the scheduled date "
               "and the most recent actual are shown. (Central-bank meeting dates are in the Global CB Monitor.)")

# ── Market breadth (S&P 500 internals) ────────────────────────
@st.cache_data(ttl=3600, show_spinner=False)
def _load_breadth():
    import os
    here=os.path.dirname(os.path.abspath(__file__))
    for p in ("data/breadth_sp500.csv", os.path.join(here,"..","data","breadth_sp500.csv"),
              os.path.join(here,"data","breadth_sp500.csv")):
        try:
            if os.path.exists(p):
                df=pd.read_csv(p); df["date"]=pd.to_datetime(df["date"]); return df.sort_values("date")
        except Exception: pass
    return None

def panel_breadth(k):
    df=_load_breadth()
    if df is None or df.empty:
        st.info("No breadth history yet — the daily job computes it from S&P 500 constituents "
                "after the close (starts accumulating from the first run)."); return
    last=df.iloc[-1]
    def tile(col,label,val,fmt,color,suf=""):
        col.markdown(f'<div style="font-family:Consolas;line-height:1.25">'
                     f'<span style="color:{TEXT2};font-size:10.5px">{label}</span><br>'
                     f'<span style="color:{color};font-size:22px;font-weight:700">'
                     f'{("—" if val is None else format(val,fmt))}{suf}</span></div>', unsafe_allow_html=True)
    a50=float(last["pct_above_50dma"]); a200=float(last["pct_above_200dma"])
    nnh=int(last["net_new_highs"]); adv=int(last.get("advancers",0)); dec=int(last.get("decliners",0))
    hi=int(last["new_highs_52w"]); lo=int(last["new_lows_52w"])
    cols=st.columns(5)
    tile(cols[0],"% above 50-DMA",a50,".0f",(GREEN if a50>=55 else RED if a50<=45 else YELLOW),"%")
    tile(cols[1],"% above 200-DMA",a200,".0f",(GREEN if a200>=55 else RED if a200<=45 else YELLOW),"%")
    tile(cols[2],"Net new highs (52w)",nnh,"+d",(GREEN if nnh>=0 else RED))
    tile(cols[3],"52w highs / lows",hi,"d",(GREEN if hi>=lo else RED),f" / {lo}")
    tile(cols[4],"Advancers / decliners",adv,"d",(GREEN if adv>=dec else RED),f" / {dec}")
    st.caption(f"**S&P 500 internals**, as of **{last['date'].date()}** · {int(last['n'])} names. "
               "**% above 50/200-DMA** = share of constituents in uptrends, as a **% of the index** (above = "
               "bullish breadth). **Net new highs**, **52w highs/lows** and **advancers/decliners** are "
               "**counts of companies**, not percentages. Built from constituent prices (free); accumulates "
               "daily after the close.")
    # Two kinds of series: percentages (0–100) and raw company counts. They go on separate axes.
    _pct_cols={"% above 50-DMA (%)":"pct_above_50dma","% above 200-DMA (%)":"pct_above_200dma"}
    _cnt_cols={"Net new highs (count)":"net_new_highs","52w new highs (count)":"new_highs_52w",
               "52w new lows (count)":"new_lows_52w"}
    _cols={**_pct_cols,**_cnt_cols}
    def _prov(lab):
        c=_cols.get(lab)
        if c is None or c not in df.columns: return None
        return pd.Series(df[c].astype(float).values, index=df["date"].values)
    _bdf=df.copy(); _bdf["date"]=_bdf["date"].dt.date.astype(str)
    dl(_bdf, "Export breadth history", "JAWS_breadth_history.xlsx", k+"_dl")
    history_explorer(k+"_hx", _prov, list(_cols),
                     default_sel=["% above 200-DMA (%)","Net new highs (count)"],
                     unit="%", right_unit="count", right_default=list(_cnt_cols),
                     title="Market breadth — history (% of index on left · company counts on right)",
                     ranges=["1M","3M","6M","YTD","1Y","All"], range_index=1)

# ── CFTC Commitments of Traders (positioning) ─────────────────
@st.cache_data(ttl=3600, show_spinner=False)
def _load_cot():
    import os, json
    here=os.path.dirname(os.path.abspath(__file__))
    for p in ("data/cot.json", os.path.join(here,"..","data","cot.json"),
              os.path.join(here,"data","cot.json")):
        try:
            if os.path.exists(p):
                with open(p,encoding="utf-8") as f: return json.load(f)
        except Exception: pass
    return None

def panel_cot(k):
    data=_load_cot()
    if not data or not data.get("markets"):
        st.info("No COT data yet — the daily job builds it from the CFTC (published weekly)."); return
    series={}; rows=[]
    for m in data["markets"]:
        pts=m.get("points") or []
        if not pts: continue
        s=pd.Series([float(v) for _,v in pts], index=pd.to_datetime([d for d,_ in pts])).dropna()
        if s.empty: continue
        series[m["name"]]=s
        net=float(s.iloc[-1]); prev=float(s.iloc[-2]) if len(s)>1 else net
        pct=float(s.rank(pct=True).iloc[-1])*100
        grp="Financials" if "financ" in m.get("category","").lower() else "Commodities"
        rows.append((m["name"],grp,net,net-prev,pct))
    if not rows:
        st.info("No COT series available."); return
    hh=["Market","Group","Net spec","1-wk Δ","3Y %ile"]
    h='<div class="tbl-wrap"><table class="jaws"><tr>'+"".join(f"<th>{c}</th>" for c in hh)+"</tr>"
    for name,grp,net,chg,pct in rows:
        nc=GREEN if net>=0 else RED; cc=GREEN if chg>=0 else RED
        pc=(RED if pct>=90 else (ACCENT if pct<=10 else (YELLOW if (pct>=75 or pct<=25) else TEXT2)))
        h+=(f"<tr><td style='text-align:left'>{name}</td><td style='color:{TEXT3}'>{grp}</td>"
            f"<td style='color:{nc}'>{net:+,.0f}</td><td style='color:{cc}'>{chg:+,.0f}</td>"
            f"<td style='color:{pc};font-weight:700'>{pct:.0f}</td></tr>")
    st.markdown(h+"</table></div>", unsafe_allow_html=True)
    st.caption(f"**Net speculative positioning** (long − short), as of **{data.get('asof','')}** · weekly (CFTC, free). "
               "Financials = **Leveraged Funds** (TFF report); commodities = **Managed Money** (disaggregated). "
               "**3Y %ile**: how stretched positioning is — **≥90 = crowded long** (red), **≤10 = crowded short** "
               "(coral). Treasuries / USD aren't in the free *current* dataset, so they're omitted.")
    _cdf=pd.DataFrame([{"Market":n,"Group":g,"Net_spec":round(net),"Wk_chg":round(chg),
                        "Pctile_3y":round(pct,1)} for n,g,net,chg,pct in rows])
    dl(_cdf, "Export positioning table", "JAWS_cot_positioning.xlsx", k+"_dl")
    history_explorer(k+"_hx", lambda lab: series.get(lab), list(series.keys()),
                     default_sel=["S&P 500"], unit="contracts", title="COT net positioning — history",
                     ranges=["3M","6M","1Y","2Y","3Y","All"], range_index=4)

# ── Macro nowcast & recession monitor (FRED) ──────────────────
# (short label, long label, FRED id, unit, kind)
_MACRO=[
    ("GDPNow","GDPNow — real GDP (SAAR %)","GDPNOW","%","growth"),
    ("Sahm Rule","Sahm Rule (≥0.50 ⇒ recession)","SAHMREALTIME","pp","sahm"),
    ("10Y–3M","Yield curve: 10Y − 3M","T10Y3M","%","curve"),
    ("10Y–2Y","Yield curve: 10Y − 2Y","T10Y2Y","%","curve"),
    ("Rec. prob","Smoothed recession probability (%)","RECPROUSM156N","%","recprob"),
    ("NFCI","Chicago Fed NFCI (fin. conditions)","NFCI","idx","nfci"),
    ("Adj NFCI","Adjusted NFCI","ANFCI","idx","nfci"),
    ("StL Stress","St. Louis Fed Financial Stress","STLFSI4","idx","nfci"),
]

@st.cache_data(ttl=86400, show_spinner=False)
def _usrec_blocks():
    """NBER recession periods (from FRED USREC) as [(start, end), ...] + the raw 0/1 series."""
    import fi_spreads as fs
    d, v = fs._fred_fetch_all("USREC")
    s = pd.Series(v, index=pd.to_datetime(d))
    blocks = []; start = None; prev = None
    for dt, val in s.items():
        if val == 1 and start is None: start = dt
        if val == 0 and start is not None: blocks.append((start, prev)); start = None
        prev = dt
    if start is not None: blocks.append((start, prev))
    return blocks, s

@st.cache_data(ttl=3600, show_spinner=False)
def _macro_data():
    import fi_spreads as fs
    out={}
    for short,lbl,sid,unit,kind in _MACRO:
        try:
            d,v=fs._fred_fetch_all(sid)
            if d: out[lbl]={"short":short,"dates":d,"values":v,"unit":unit,"kind":kind,
                            "latest":float(v[-1]),"asof":str(d[-1])}
        except Exception: pass
    return out

def _macro_color(kind,val):
    if kind=="growth":  return GREEN if val>=2 else (YELLOW if val>=0 else RED)
    if kind=="sahm":    return RED if val>=0.5 else (YELLOW if val>=0.3 else GREEN)
    if kind=="curve":   return RED if val<0 else (YELLOW if val<0.25 else GREEN)
    if kind=="recprob": return RED if val>=20 else (YELLOW if val>=5 else GREEN)
    if kind=="nfci":    return RED if val>=0.5 else (YELLOW if val>=0 else GREEN)
    return TEXT1

def panel_macro_nowcast(k):
    import datetime as _dt
    data=_macro_data()
    if not data:
        st.warning("Macro data unavailable (FRED)."); return
    _thr={"growth":"< 0 (contraction)","sahm":"≥ 0.50","curve":"< 0 (inverted)",
          "recprob":"> 20%","nfci":"> 0 (tight)"}
    _lab={GREEN:"OK",YELLOW:"Watch",RED:"⚠ Stress"}
    def _fmt(v,kind,unit):
        suf="%" if (unit=="%" or kind=="recprob") else ""
        if kind in ("curve","sahm"): return f"{v:+.2f}{suf}"
        if kind=="nfci": return f"{v:+.2f}"
        return f"{v:.1f}{suf}"
    hh=["Indicator","Latest","As of","Problematic","3-mo trend","Status"]
    h='<div class="tbl-wrap"><table class="jaws"><tr>'+"".join(f"<th>{c}</th>" for c in hh)+"</tr>"
    cut=_dt.date.today()-relativedelta(months=3)
    for short,lbl,sid,unit,kind in _MACRO:
        d=data.get(lbl)
        if not d: continue
        v=d["latest"]; col=_macro_color(kind,v)
        vals=d["values"]; dts=d["dates"]
        past=[x for x,dd in zip(vals,dts)
              if (dd if isinstance(dd,_dt.date) else _dt.date.fromisoformat(str(dd)[:10]))<=cut]
        prev=past[-1] if past else (vals[0] if vals else None)
        if prev is not None and v is not None:
            tr=v-prev; arr=("▲" if tr>0 else ("▼" if tr<0 else "–")); trd=f"{arr} {tr:+.2f}"
        else: trd="—"
        h+=(f"<tr><td style='text-align:left'>{short}</td>"
            f"<td style='color:{col};font-weight:700'>{_fmt(v,kind,unit)}</td>"
            f"<td style='color:{TEXT3}'>{d['asof']}</td>"
            f"<td style='color:{TEXT3}'>{_thr.get(kind,'')}</td>"
            f"<td style='color:{TEXT2}'>{trd}</td>"
            f"<td style='color:{col};font-weight:700'>{_lab.get(col,'')}</td></tr>")
    st.markdown(h+"</table></div>", unsafe_allow_html=True)
    st.caption("Where the US cycle stands. **Latest** is color-coded (green = benign, yellow = watch, red = "
               "stressed); **Problematic** = the level that historically signals trouble; **3-mo trend** = change "
               "vs ~3 months ago. GDPNow = growth nowcast; Sahm Rule & yield curve = recession gauges; "
               "NFCI / StL-Stress = financial conditions (positive = tight). Source: **FRED** (free).")
    _mrows=[{"Indicator":short,"FRED_series":sid,"Latest":data[lbl]["latest"],"As_of":data[lbl]["asof"],
             "Problematic":_thr.get(kind,""),"Status":_lab.get(_macro_color(kind,data[lbl]["latest"]),"")}
            for short,lbl,sid,unit,kind in _MACRO if data.get(lbl)]
    dl(pd.DataFrame(_mrows), "Export dashboard", "JAWS_macro_dashboard.xlsx", k+"_dl")
    with st.expander("ℹ️  What each indicator is & the data behind it"):
        _DEF=[
            ("GDPNow","GDPNOW","The Atlanta Fed's **running nowcast of current-quarter real GDP growth** (annualized %), "
             "rebuilt as each data input arrives — a real-time read before the official GDP print. Low/negative = the economy is stalling."),
            ("Sahm Rule","SAHMREALTIME","The **3-month-average unemployment rate minus its lowest point over the prior 12 months** (in pp). "
             "**≥ 0.50 has coincided with the start of every US recession since the 1970s** — the most reliable real-time trigger."),
            ("10Y–3M / 10Y–2Y","T10Y3M / T10Y2Y","**Yield-curve slope** (long minus short Treasury yield, %). A **negative (inverted) curve** "
             "has preceded recessions by ~6–18 months (the 10Y–3M is the Fed's preferred version); it re-steepens once the Fed cuts."),
            ("Recession prob.","RECPROUSM156N","**Smoothed probability the economy is *currently* in recession** (%), from a Markov-switching model on four "
             "coincident indicators (payrolls, income, production, sales). A coincident gauge — high = likely already in one."),
            ("NFCI / Adj-NFCI","NFCI / ANFCI","Chicago Fed **National Financial Conditions Index** — 100+ money/credit/leverage measures into one. "
             "**Positive = tighter than average** (stress), negative = loose. Adjusted-NFCI strips out the part explained by the economy."),
            ("StL Stress","STLFSI4","St. Louis Fed **Financial Stress Index** — 18 rate spreads, yields and vol series. **Positive = above-average stress**, "
             "negative = calm. Spikes during crises."),
        ]
        _hh=["Indicator","FRED series","What it is / how to read it"]
        _h='<div class="tbl-wrap"><table class="jaws"><tr>'+"".join(f"<th>{c}</th>" for c in _hh)+"</tr>"
        for nm,sid,desc in _DEF:
            _h+=(f"<tr><td style='text-align:left'><b>{nm}</b></td><td style='color:{TEXT3}'>{sid}</td>"
                 f"<td style='text-align:left;white-space:normal'>{desc}</td></tr>")
        st.markdown(_h+"</table></div>", unsafe_allow_html=True)
        st.caption("All series are published by **FRED** (Federal Reserve Bank of St. Louis) and are free. "
                   "Leading gauges (curve, Sahm) warn *ahead*; coincident gauges (recession prob, conditions) describe *now*.")
    with st.expander("📈 Chart an indicator over time (with NBER recessions shaded)"):
        ind=st.selectbox("Indicator", list(data.keys()), key=k+"_rc")
        di=data[ind]; s=pd.Series(di["values"], index=pd.to_datetime(pd.Series(di["dates"]))).dropna().sort_index()
        blocks,_urs=_usrec_blocks()
        rf=go.Figure()
        rf.add_trace(go.Scatter(x=s.index,y=s.values,mode="lines",line=dict(color=ACCENT,width=1.6)))
        lo,hi=s.index[0],s.index[-1]
        for a,b in blocks:
            a=max(a,lo); b=min(b,hi)
            if a<=b: rf.add_vrect(x0=a,x1=b,fillcolor=TEXT3,opacity=0.22,line_width=0)
        rf.add_trace(go.Scatter(x=[s.index[-1]],y=[float(s.iloc[-1])],mode="markers",showlegend=False,
                                marker=dict(size=10,color="#fff",line=dict(color=ACCENT,width=2))))
        base_layout(rf,f"{di['short']} — vs NBER recessions (grey) · now {float(s.iloc[-1]):.2f}","",h=320)
        st.plotly_chart(rf, use_container_width=True, key=k+"_rcchart")
        _lead=di["kind"] in ("curve","sahm")
        st.caption("**Leading:** watch the **turn** into the grey zones — the curve inverts ~6–18 months *before* "
                   "recessions; the Sahm Rule rises through 0.50 as one begins." if _lead else
                   "Grey bands = NBER recessions; compare today's dot with past cycles.")

# ── Volatility monitor (VIX term structure, vol-risk-premium, MOVE/SKEW/VVIX) ──
@st.cache_data(ttl=900, show_spinner=False)
def _vol_data():
    import numpy as _np, market_data as md
    start=(date.today()-relativedelta(years=5)).isoformat()
    def _px(sym):
        s=md.price_history(sym, start=start)
        if s is None or s.empty: return None
        s=s.copy(); s.index=pd.to_datetime(s.index); return s
    out={}
    vix=_px("^VIX"); move=_px("^MOVE"); g=_px("^GSPC"); tnx=_px("^TNX")
    if vix is not None: out["eq_impl"]=vix
    if g is not None:
        out["eq_real"]=(_np.log(g/g.shift(1)).rolling(21).std()*(252**0.5)*100).dropna()
    if move is not None: out["rt_impl"]=move
    if tnx is not None:
        out["rt_real"]=(tnx.diff().rolling(21).std()*(252**0.5)*100).dropna()   # 10Y-yield vol, bp/yr
    return out

def panel_vol_monitor(k):
    d=_vol_data()
    if not d:
        st.warning("Volatility data unavailable (Yahoo)."); return
    rng=st.selectbox("Range",["YTD","6M","1Y","2Y","3Y","5Y","All"],index=3,key=k+"_rng")
    if rng=="All":   lo=None
    elif rng=="YTD": lo=pd.Timestamp(date(date.today().year,1,1))
    elif rng=="6M":  lo=pd.Timestamp(date.today()-relativedelta(months=6))
    else:            lo=pd.Timestamp(date.today()-relativedelta(years=int(rng[:-1])))
    def _w(s): return s if (s is None or lo is None) else s[s.index>=lo]
    def _l(s): return (float(s.iloc[-1]) if s is not None and not s.empty else None)
    c1,c2=st.columns(2)
    ei,er=d.get("eq_impl"),d.get("eq_real")
    with c1:
        if ei is not None and er is not None:
            f=go.Figure()
            f.add_trace(go.Scatter(x=_w(ei).index,y=_w(ei).values,mode="lines",name="Implied (VIX)",line=dict(color=BLUE,width=1.7)))
            f.add_trace(go.Scatter(x=_w(er).index,y=_w(er).values,mode="lines",name="Realized (21d)",line=dict(color=ACCENT,width=1.5)))
            vp=_l(ei)-_l(er)
            base_layout(f,f"Equity vol (annualized %) — implied {_l(ei):.1f} vs realized {_l(er):.1f}  ·  premium {vp:+.1f}","%",h=330)
            st.plotly_chart(f,use_container_width=True,key=k+"_eq")
        else:
            st.caption("Equity vol data unavailable.")
    ri,rr=d.get("rt_impl"),d.get("rt_real")
    with c2:
        if ri is not None and rr is not None:
            f=go.Figure()
            f.add_trace(go.Scatter(x=_w(ri).index,y=_w(ri).values,mode="lines",name="Implied (MOVE)",line=dict(color=BLUE,width=1.7)))
            f.add_trace(go.Scatter(x=_w(rr).index,y=_w(rr).values,mode="lines",name="Realized (10Y yield)",line=dict(color=ACCENT,width=1.5)))
            vp=_l(ri)-_l(rr)
            base_layout(f,f"Rates vol (bp/yr) — implied {_l(ri):.0f} vs realized {_l(rr):.0f}  ·  premium {vp:+.0f}","",h=330)
            st.plotly_chart(f,use_container_width=True,key=k+"_rt")
        else:
            st.caption("MOVE (rates implied vol) unavailable right now — equity shown at left.")
    st.caption("**Implied vs realized volatility.** Equity: **VIX** (30-day implied) vs **21-day realized** S&P vol "
               "(both annualized %). Rates: **MOVE** (implied Treasury vol) vs **21-day realized 10Y-yield** vol "
               "(both bp/yr). **Implied above realized = a vol premium** (normal — vol sellers get paid); "
               "**realized above implied = a shock** (vol caught the market short). Source: Yahoo / CBOE / FRED (free).")
    _vexp={}
    for _lbl,_kk in [("Equity implied (VIX)","eq_impl"),("Equity realized 21d (%)","eq_real"),
                     ("Rates implied (MOVE)","rt_impl"),("Rates realized 10Y (bp/yr)","rt_real")]:
        _s=d.get(_kk)
        if _s is not None and not _s.empty: _vexp[_lbl]=_w(_s)
    if _vexp:
        try:
            _vdf=pd.concat(_vexp,axis=1).sort_index(); _vdf.insert(0,"Date",_vdf.index)
            dl(_vdf, "Export vol data", "JAWS_implied_vs_realized_vol.xlsx", k+"_dl")
        except Exception: pass

r1=st.columns(2)
with r1[0]:
    with st.container(border=True): render_slot("q1", TABLE_TABS, "Equity Indices")
with r1[1]:
    with st.container(border=True): render_slot("q2", TABLE_TABS, "Factor ETFs")
def _hdr(tag, title):
    st.markdown(f'<span class="jaws-logo" style="font-size:15px;padding:2px 9px;">{tag}</span> '
                f'<span class="jaws-title" style="font-size:15px;">{title}</span>',
                unsafe_allow_html=True)
def _sec(tag, title, fn, *a):
    with st.container(border=True):
        _hdr(tag, title)
        try: fn(*a)
        except Exception as e:
            st.error(f"⚠ {title}: {type(e).__name__}: {e}")
            with st.expander("details"): st.code(_tb.format_exc())

# Market heatmap — right under the two tables, before the sector/composition section.
_sec("MAP","Market Heatmap (constituents · sized by weight · colored by return)", panel_heatmap, "sechm")
# Return-distribution explorer sits up top (full-width), above the curves grid.
_sec("MACRO","Macro & Recession Dashboard (growth · curve · financial conditions — now vs problematic)", panel_macro_nowcast, "secmacro")
_sec("VOL","Implied vs Realized Volatility (equity: VIX vs realized · rates: MOVE vs realized)", panel_vol_monitor, "secvol")
_sec("CORR","Index Constituent Correlation — Realized (cap- & equal-weighted) vs Implied", panel_corr_monitor, "seccorr")
_sec("BRDTH","Market Breadth (S&P 500 internals — % above MA · new highs/lows · adv/decl)", panel_breadth, "secbrdth")
_sec("COT","Futures Positioning — CFTC Commitments of Traders (net speculative)", panel_cot, "seccot")
_sec("SGTR","SG Trend Indicator — CTA positioning & performance (Société Générale)", panel_sg_trend, "secsgtr")
_sec("COMP","Index Composition (GICS sectors / credit quality)", panel_composition, "seccomp")
_sec("DIST","Return Distribution (histogram + move/probability calculator)", panel_return_dist, "secdist")
_sec("RMTX","Monthly Return Matrix (compare assets)", panel_return_matrix, "secrmtx")
# ── Half-width grid: curves & rate/vol snapshots right under the two tables ──
_g1=st.columns(2)
with _g1[0]: _sec("CRV","Curves", panel_curves, "q3")
with _g1[1]: _sec("FED","Fed Rate Expectations & Hike/Cut Odds", panel_fed, "secfed")
# Global CB monitor sits right under the Fed/yield-curve panels (full-width table).
_sec("GCB","Global Central-Bank Monitor (rates + market-implied odds)", panel_global_cb, "secgcb")
_g2=st.columns(2)
with _g2[0]:
    _sec("VIXT","VIX Term Structure", panel_vix_term, "secvixt")
    _sec("SKEW","Volatility Skew (protection vs upside)", panel_skew, "secskew")
with _g2[1]: _sec("CURV","Futures Curves & Roll Yield", panel_energy_curve, "secenrg")

# ── Full-width sections (stacked) ──
_sec("STEEP","Term-Structure Steepness (vol & rates)", panel_steepness, "secsteep")
_sec("CROWD","Crowded Positioning (longs & shorts)", panel_crowding, "seccrowd")
_sec("EQFIN","Implied Equity Financing (futures vs SOFR)", panel_eq_financing, "seceqfin")
_sec("SKEWIX","CBOE SKEW Index (tail-risk over time)", panel_skew_index, "secskewix")
_sec("PRED","Prediction Markets (implied odds)", panel_prediction, "secpred")
_sec("M/T","Muni / Treasury Ratio (rich vs cheap)", panel_muni_ratio, "secmt")
_sec("RRET","Rolling Returns", panel_rolling_returns, "secrr")
_sec("RSHP","Rolling Sharpe Ratio (ex-T-bill)", panel_rolling_sharpe, "secrshp")
_sec("CHRT","Chart", panel_chart, "secchart")
_sec("PRET","Periodic Returns (compare monthly/quarterly/annual)", panel_periodic_returns, "secpret")
_sec("REL","Relative Performance (A vs B)", panel_outperf, "secrel")
_sec("RVOL","Realized Volatility", panel_rvol, "secrvol")
_sec("SPRD","Commodity Spreads (crack · crush · ratios)", panel_commodity_spreads, "secsprd")
_sec("DISL","Dislocation Scanner", panel_scanner, "secscan")

# Self-headed analytical sections
for _name,_fn in [("Correlation",panel_corr),("Regression",panel_regression),
                  ("Bulk Export",panel_exporter)]:
    try:
        _fn()
    except Exception as _e:
        st.error(f"⚠ {_name}: {type(_e).__name__}: {_e}")
        with st.expander("details"):
            st.code(_tb.format_exc())
