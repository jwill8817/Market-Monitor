#!/usr/bin/env python
"""Daily global sovereign-rates dataset.

Pulls government-bond yields for the major markets from free official sources and writes
data/global_rates.json (per country: tenor curve + aligned daily/monthly history), read by
the app's Global Rates tab. Each market is tagged with its data frequency and source so the
tab can be explicit about what is daily vs monthly.

Sources (all free, no key except FRED which also has a keyless fallback):
  US  Treasury  — FRED constant-maturity (DGS…)          daily, full curve
  DE  Bund      — Deutsche Bundesbank (Svensson curve)    daily, full curve
  GB  Gilt      — Bank of England (IADB par yields)       daily, 5y/10y/20y
  JP  JGB       — Japan MOF (interest_rate CSV)           daily, full curve
  FR  OAT  }    — FRED / OECD long-term rate              monthly, 10y only
  IT  BTP  }                                              (daily curves = future work)
  ES  Bonos}
"""
import datetime as dt
import io
import json
import os
import pathlib
import re
import ssl
import time
import urllib.request
import zipfile

ROOT = pathlib.Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "global_rates.json"
HIST_YEARS = 10                                   # trim each series to the last N years

# SSL context (certifi where available — ECB/MOF/Bundesbank need a good CA bundle).
try:
    import certifi
    _CTX = ssl.create_default_context(cafile=certifi.where())
except Exception:
    _CTX = ssl.create_default_context()


def _load_dotenv():
    """Make FRED_API_KEY available locally without exporting it (no dependency)."""
    if os.environ.get("FRED_API_KEY"):
        return
    env = ROOT / ".env"
    if env.exists():
        for line in env.read_text(encoding="utf-8", errors="ignore").splitlines():
            m = re.match(r"\s*FRED_API_KEY\s*=\s*(.+)\s*$", line)
            if m:
                os.environ["FRED_API_KEY"] = m.group(1).strip().strip('"').strip("'")
                break


def _http(url, timeout=45, tries=4):
    last = None
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0", "Accept": "*/*"})
            return urllib.request.urlopen(req, timeout=timeout, context=_CTX).read().decode("utf-8", "replace")
        except Exception as e:
            last = e
            time.sleep(1.5 * (i + 1))
    raise last if last else RuntimeError("no data")


def _cutoff_iso():
    return (dt.date.today() - dt.timedelta(days=int(HIST_YEARS * 366))).isoformat()


# ── FRED (keyless fredgraph first; API key as fallback) ───────────────────────
def _fred(series_id):
    """Return {date_str: value} for a FRED series. Tries the keyless CSV endpoint first
    (works on CI), then the keyed API."""
    cutoff = _cutoff_iso()
    # 1) keyless CSV (fast-fail so a blocked network drops through to the keyed API quickly;
    #    on CI this succeeds on the first try)
    try:
        csv = _http(f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={series_id}", timeout=12, tries=1)
        out = {}
        for line in csv.splitlines()[1:]:
            parts = line.split(",")
            if len(parts) >= 2 and parts[1] not in ("", "."):
                d = parts[0][:10]
                if d >= cutoff:
                    try:
                        out[d] = float(parts[1])
                    except ValueError:
                        pass
        if out:
            return out
    except Exception:
        pass
    # 2) keyed API
    key = os.environ.get("FRED_API_KEY", "")
    if key:
        try:
            import urllib.parse
            u = "https://api.stlouisfed.org/fred/series/observations?" + urllib.parse.urlencode(
                {"series_id": series_id, "api_key": key, "file_type": "json",
                 "observation_start": cutoff})
            js = json.loads(_http(u))
            out = {}
            for o in js.get("observations", []):
                if o.get("value") not in ("", "."):
                    try:
                        out[o["date"]] = float(o["value"])
                    except ValueError:
                        pass
            return out
        except Exception:
            pass
    return {}


# ── Deutsche Bundesbank (German Bund term structure, Svensson), daily ─────────
_BBK_TENORS = {"1Y": "R01XX", "2Y": "R02XX", "3Y": "R03XX", "5Y": "R05XX",
               "7Y": "R07XX", "10Y": "R10XX", "15Y": "R15XX", "20Y": "R20XX", "30Y": "R30XX"}


def _bundesbank(tenor_code):
    sid = f"D.I.ZST.ZI.EUR.S1311.B.A604.{tenor_code}.R.A.A._Z._Z.A"
    csv = _http(f"https://api.statistiken.bundesbank.de/rest/data/BBSIS/{sid}?format=csv&lang=en")
    cutoff = _cutoff_iso()
    out = {}
    for line in csv.splitlines():
        m = re.match(r"^(\d{4}-\d{2}-\d{2}),\s*([-\d.]+)", line)
        if m and m.group(1) >= cutoff:
            try:
                out[m.group(1)] = float(m.group(2))
            except ValueError:
                pass
    return out


# ── Bank of England GLC nominal spot curve (full curve incl. short end), daily ──
# The simple IADB feed only carries 5y/10y/20y par yields, so the UK curve had no 1y/2y/3y.
# The BoE "yield curve" spreadsheets publish the fitted nominal SPOT curve at 0.5y steps —
# we pull the long archive (last ~10y members) + the current-month file and keep whole-year tenors.
_BOE_GLC_WANT = {"1Y": 1.0, "2Y": 2.0, "3Y": 3.0, "5Y": 5.0, "7Y": 7.0,
                 "10Y": 10.0, "15Y": 15.0, "20Y": 20.0, "30Y": 30.0}
_BOE_ARCHIVE = ("https://www.bankofengland.co.uk/-/media/boe/files/statistics/"
                "yield-curves/glcnominalddata.zip")
_BOE_LATEST = ("https://www.bankofengland.co.uk/-/media/boe/files/statistics/"
               "yield-curves/latest-yield-curve-data.zip")
_GLC_SHEET = "4. spot curve"


def _glc_parse(xlsx_bytes):
    """Parse one BoE GLC nominal workbook → {tenor: {date: yield}} for the wanted whole-year points.
    Layout: row index 3 holds maturities in years across the columns; data rows start at index 5
    with the date in column 0."""
    import pandas as pd
    df = pd.read_excel(io.BytesIO(xlsx_bytes), sheet_name=_GLC_SHEET, header=None)
    mats = df.iloc[3]
    colmap = {}
    for lbl, yr in _BOE_GLC_WANT.items():
        for c in range(1, df.shape[1]):
            try:
                if abs(float(mats.iloc[c]) - yr) < 1e-9:
                    colmap[lbl] = c
                    break
            except (ValueError, TypeError):
                pass
    cutoff = _cutoff_iso()
    out = {lbl: {} for lbl in colmap}
    for r in range(5, df.shape[0]):
        try:
            iso = pd.Timestamp(df.iloc[r, 0]).date().isoformat()
        except Exception:
            continue
        if iso < cutoff:
            continue
        for lbl, c in colmap.items():
            v = df.iloc[r, c]
            if pd.notna(v):
                try:
                    out[lbl][iso] = round(float(v), 3)
                except (ValueError, TypeError):
                    pass
    return {t: s for t, s in out.items() if s}


def _boe_glc():
    """Full UK nominal gilt spot curve (1y..30y) from the BoE GLC spreadsheets: historical archive
    (only the per-era members covering the last ~10y) + the current-month file. {tenor:{date:yield}}."""
    merged = {}

    def _merge(parsed):
        for t, s in parsed.items():
            merged.setdefault(t, {}).update(s)

    def _fetch(url, timeout):
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0", "Accept": "*/*"})
        return urllib.request.urlopen(req, timeout=timeout, context=_CTX).read()

    cutoff_year = int(_cutoff_iso()[:4])
    # Historical archive — one big zip of per-era workbooks; read only those overlapping the window.
    try:
        z = zipfile.ZipFile(io.BytesIO(_fetch(_BOE_ARCHIVE, 180)))
        for n in z.namelist():
            if not n.lower().endswith(".xlsx"):
                continue
            yrs = re.findall(r"(\d{4})", n)
            end_year = int(yrs[-1]) if yrs else 9999
            if "present" in n.lower() or end_year >= cutoff_year:
                _merge(_glc_parse(z.read(n)))
    except Exception as e:
        print(f"  GB GLC archive: {e}")
    # Current-month file — the few most-recent days not yet in the archive.
    try:
        z = zipfile.ZipFile(io.BytesIO(_fetch(_BOE_LATEST, 90)))
        for n in z.namelist():
            if "nominal" in n.lower() and n.lower().endswith(".xlsx"):
                _merge(_glc_parse(z.read(n)))
    except Exception as e:
        print(f"  GB GLC latest: {e}")
    return {t: s for t, s in merged.items() if s}


# ── Japan MOF (JGB interest rates), daily full curve ─────────────────────────
_JP_KEEP = ["1Y", "2Y", "5Y", "10Y", "20Y", "30Y", "40Y"]


def _mof():
    """Return {tenor: {date: yield}} for JGBs. Uses the full-history file; falls back to
    the current-year file."""
    csv = None
    for u in ("https://www.mof.go.jp/english/policy/jgbs/reference/interest_rate/historical/jgbcme_all.csv",
              "https://www.mof.go.jp/english/policy/jgbs/reference/interest_rate/jgbcme.csv"):
        try:
            csv = _http(u)
            if csv and "Date" in csv:
                break
        except Exception:
            csv = None
    if not csv:
        return {}
    lines = [l for l in csv.splitlines() if l.strip()]
    # find the header row that starts with "Date"
    hi = next((i for i, l in enumerate(lines) if l.split(",")[0].strip().lower() == "date"), None)
    if hi is None:
        return {}
    cols = [c.strip() for c in lines[hi].split(",")]
    cutoff = _cutoff_iso()
    out = {t: {} for t in _JP_KEEP}
    for line in lines[hi + 1:]:
        parts = line.split(",")
        if not parts or not re.match(r"^\d{4}/\d{1,2}/\d{1,2}$", parts[0].strip()):
            continue
        y, m, d = parts[0].strip().split("/")
        iso = f"{int(y):04d}-{int(m):02d}-{int(d):02d}"
        if iso < cutoff:
            continue
        for t in _JP_KEEP:
            if t in cols:
                v = parts[cols.index(t)].strip()
                if v not in ("", "-"):
                    try:
                        out[t][iso] = float(v)
                    except ValueError:
                        pass
    return {t: s for t, s in out.items() if s}


# ── Assemble one country record (aligned arrays) ─────────────────────────────
def _pack(code, label, bond, freq, source, note, tenor_series):
    """tenor_series: {tenor: {date: value}} → aligned {dates, yields{tenor:[...]}} record."""
    tenor_series = {t: s for t, s in tenor_series.items() if s}
    if not tenor_series:
        return None
    dates = sorted(set().union(*[set(s) for s in tenor_series.values()]))
    yields = {}
    for t, s in tenor_series.items():
        yields[t] = [round(s[d], 3) if d in s else None for d in dates]
    # latest non-null per tenor (for the snapshot curve)
    latest = {}
    for t, arr in yields.items():
        for i in range(len(arr) - 1, -1, -1):
            if arr[i] is not None:
                latest[t] = {"v": arr[i], "d": dates[i]}
                break
    return {"code": code, "label": label, "bond": bond, "freq": freq, "source": source,
            "note": note, "tenors": list(tenor_series.keys()), "dates": dates,
            "yields": yields, "latest": latest}


def main():
    _load_dotenv()
    countries = []

    # US — FRED daily constant maturity
    us_map = {"1M": "DGS1MO", "3M": "DGS3MO", "6M": "DGS6MO", "1Y": "DGS1", "2Y": "DGS2",
              "3Y": "DGS3", "5Y": "DGS5", "7Y": "DGS7", "10Y": "DGS10", "20Y": "DGS20", "30Y": "DGS30"}
    us = {t: _fred(sid) for t, sid in us_map.items()}
    r = _pack("US", "United States", "Treasury", "daily", "FRED (DGS constant maturity)",
              "Daily constant-maturity Treasury yields.", us)
    if r: countries.append(r); print(f"US  tenors={len(r['tenors'])} obs={len(r['dates'])}")

    # DE — Bundesbank daily Svensson curve
    de = {}
    for t, code in _BBK_TENORS.items():
        try:
            de[t] = _bundesbank(code)
        except Exception as e:
            print(f"  DE {t}: {e}")
    r = _pack("DE", "Germany", "Bund", "daily", "Deutsche Bundesbank (Svensson curve)",
              "Daily fitted Bund yields (listed Federal securities).", de)
    if r: countries.append(r); print(f"DE  tenors={len(r['tenors'])} obs={len(r['dates'])}")

    # GB — Bank of England GLC nominal spot curve (full curve incl. 1y/2y/3y short end)
    try:
        gb = _boe_glc()
    except Exception as e:
        gb = {}; print(f"  GB: {e}")
    r = _pack("GB", "United Kingdom", "Gilt", "daily", "Bank of England (GLC nominal spot curve)",
              "Daily fitted gilt spot yields across the curve (1y–30y).", gb)
    if r: countries.append(r); print(f"GB  tenors={len(r['tenors'])} obs={len(r['dates'])}")

    # JP — Japan MOF daily full curve
    try:
        jp = _mof()
    except Exception as e:
        jp = {}; print(f"  JP: {e}")
    r = _pack("JP", "Japan", "JGB", "daily", "Japan Ministry of Finance",
              "Daily JGB yields across the curve.", jp)
    if r: countries.append(r); print(f"JP  tenors={len(r['tenors'])} obs={len(r['dates'])}")

    # FR / IT / ES — FRED OECD long-term (monthly, 10y only)
    oecd = {"FR": ("France", "OAT", "IRLTLT01FRM156N"),
            "IT": ("Italy", "BTP", "IRLTLT01ITM156N"),
            "ES": ("Spain", "Bonos", "IRLTLT01ESM156N")}
    for code, (label, bond, sid) in oecd.items():
        s = _fred(sid)
        r = _pack(code, label, bond, "monthly", "FRED / OECD long-term rate",
                  "Monthly 10y benchmark only — daily multi-tenor curve not freely available.",
                  {"10Y": s})
        if r: countries.append(r); print(f"{code}  tenors={len(r['tenors'])} obs={len(r['dates'])}")

    asof = max((c["dates"][-1] for c in countries if c["dates"]), default=None)
    out = {"asof": asof, "generated": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
           "countries": countries}
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(out), encoding="utf-8")
    print(f"Wrote {len(countries)} countries (asof {asof}) -> {OUT}  [{OUT.stat().st_size//1024} KB]")


if __name__ == "__main__":
    main()
