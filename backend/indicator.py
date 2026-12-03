# backend/indicator.py
import yfinance as yf
import pandas as pd
import numpy as np
from datetime import datetime

# --- FIX FOR PANDAS_TA WITH NUMPY 2.0+ ---
# pandas_ta tries to import NaN from numpy, which was removed in NumPy 2.0.
# We temporarily add it back to the numpy namespace before importing pandas_ta.
if not hasattr(np, 'NaN'):
    np.NaN = np.nan

import pandas_ta as ta

# ---------------------- Utilities ----------------------
def normalize_columns(df: pd.DataFrame) -> pd.DataFrame:
    """Flatten MultiIndex and normalize column names to lowercase."""
    df = df.copy()
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = [col[0].lower() for col in df.columns]
    else:
        df.columns = [str(c).strip().lower() for c in df.columns]
    return df


def find_price_columns(df: pd.DataFrame):
    """Detect and return the column names for high, low, close/price."""
    high = next((c for c in df.columns if "high" in c), None)
    low = next((c for c in df.columns if "low" in c), None)
    close = next((c for c in df.columns if c in ["price", "close", "adjclose", "adj close"]), None)
    return high, low, close


def ensure_numeric(series: pd.Series) -> pd.Series:
    """Convert a Series to numeric, coercing errors and squeezing to 1D."""
    s = pd.to_numeric(series.squeeze(), errors="coerce")
    return s


def fill_or_empty(df: pd.DataFrame, cols: list, fill_value="NO_DATA"):
    """Return DataFrame aligned to index with columns and fill."""
    df = df.reindex(df.index).fillna(fill_value)
    return df[cols]

# ---------------------- RSI ----------------------
def calc_rsi(df, period: int = 14):
    prices = df["Price"].astype(float)
    delta = prices.diff()
    gain = delta.clip(lower=0)
    loss = -delta.clip(upper=0)

    avg_gain = gain.rolling(window=period, min_periods=1).mean()
    avg_loss = loss.rolling(window=period, min_periods=1).mean()

    rs = avg_gain / avg_loss
    rsi = 100 - (100 / (1 + rs))
    rsi = rsi.fillna(0)
    rsi.name = "RSI"  #  Give it a name so df["RSI"] works cleanly
    return rsi


# ---------------------- MACD ----------------------

def calc_macd(df, fast=12, slow=26, signal=9):
    """Calculate MACD using pandas_ta on the 'Price' column."""
    df = normalize_columns(df)
    if "price" not in df.columns:
        print("⚠️ 'Price' column not found.")
        return pd.DataFrame({"MACD": [pd.NA] * len(df)}, index=df.index)

    try:
        price = ensure_numeric(df["price"])
        macd_df = ta.macd(close=price, fast=fast, slow=slow, signal=signal)

        if macd_df is None or macd_df.empty:
            print("⚠️ MACD calculation returned empty DataFrame.")
            return pd.DataFrame({"MACD": [pd.NA] * len(df)}, index=df.index)

        rename_map = {col: "MACD" if "macd_" in col.lower()
                      else "MACD_signal" if "macds_" in col.lower()
                      else "MACD_hist" if "macdh_" in col.lower()
                      else col for col in macd_df.columns}
        macd_df = macd_df.rename(columns=rename_map)

        macd_df = macd_df.reindex(df.index).fillna(pd.NA)
        return macd_df[["MACD", "MACD_signal", "MACD_hist"]]

    except Exception as e:
        print(f"⚠️ Error calculating MACD: {e}")
        return pd.DataFrame({"MACD": [pd.NA] * len(df)}, index=df.index)




# ---------------------- Stochastic ----------------------
def calc_stoch(df, k_period=14, d_period=3, smooth_k=3):
    """Calculate Stochastic Oscillator using pandas_ta."""
    df = normalize_columns(df)
    high_col, low_col, close_col = find_price_columns(df)

    if not all([high_col, low_col, close_col]):
        print(f"⚠️ Missing columns for Stochastic: {high_col}, {low_col}, {close_col}")
        return pd.DataFrame({"StochK": ["NO_DATA"] * len(df), "StochD": ["NO_DATA"] * len(df)})

    try:
        high = ensure_numeric(df[high_col])
        low = ensure_numeric(df[low_col])
        close = ensure_numeric(df[close_col])

        stoch_df = ta.stoch(high=high, low=low, close=close,
                            k=k_period, d=d_period, smooth_k=smooth_k)

        if stoch_df is None or stoch_df.empty:
            print("⚠️ pandas_ta returned empty Stochastic output.")
            return pd.DataFrame({"StochK": ["NO_DATA"] * len(df), "StochD": ["NO_DATA"] * len(df)})

        # Dynamic renaming
        rename_map = {col: "StochK" if "stochk" in col.lower()
                      else "StochD" if "stochd" in col.lower()
                      else col for col in stoch_df.columns}
        stoch_df = stoch_df.rename(columns=rename_map)

        keep_cols = [c for c in ["StochK", "StochD"] if c in stoch_df.columns]
        stoch_df = stoch_df[keep_cols]
        stoch_df = stoch_df.reindex(df.index).fillna("NO_DATA")

        print(f"[DEBUG] Stochastic computed successfully ({len(df)} rows).")
        return stoch_df

    except Exception as e:
        print(f"⚠️ Error calculating Stochastic: {e}")
        return pd.DataFrame({"StochK": ["NO_DATA"] * len(df), "StochD": ["NO_DATA"] * len(df)})




# ---------------------- ADX ----------------------
def calc_adx(df: pd.DataFrame, period: int = 14) -> pd.DataFrame:
    """Calculate Average Directional Index (ADX) using pandas-ta."""
    df = normalize_columns(df)
    high_col, low_col, close_col = find_price_columns(df)
    if not all([high_col, low_col, close_col]):
        raise ValueError("Missing high, low, or price column for ADX calculation.")

    adx = ta.adx(df[high_col], df[low_col], df[close_col], length=period)
    if adx is None or adx.empty:
        return pd.DataFrame({"ADX": [None] * len(df)})

    if "ADX_14" in adx.columns:
        adx = adx.rename(columns={"ADX_14": "ADX"})
    return adx.reindex(df.index)[["ADX"]]


# ---------------------- P/E Ratio ----------------------
class HistoricalPERatio:
    def __init__(self, ticker):
        self.ticker = yf.Ticker(ticker)
        self.eps_cache = {}

    def get_latest_eps(self, date_obj):
        """Return EPS from the most recent fiscal report <= given date."""
        income_stmt = self.ticker.financials
        if income_stmt.empty or "Net Income" not in income_stmt.index:
            return None

        net_income_row = income_stmt.loc["Net Income"]
        fiscal_dates = sorted(net_income_row.index)

        past_reports = [d for d in fiscal_dates if d <= date_obj]
        if not past_reports:
            chosen_col = fiscal_dates[0]
        else:
            chosen_col = past_reports[-1]

        if chosen_col in self.eps_cache:
            return self.eps_cache[chosen_col]

        try:
            net_income = float(net_income_row[chosen_col])
            shares_outstanding = float(self.ticker.info.get("sharesOutstanding", 0))
            if shares_outstanding == 0:
                return None
            eps = net_income / shares_outstanding
            self.eps_cache[chosen_col] = eps
            return eps
        except Exception:
            return None


def calc_pe(df, ticker: str):
    """Calculate PE ratio using the latest known EPS (never future EPS)."""
    pe_calc = HistoricalPERatio(ticker)
    pe_values = []

    for date in df["Date"]:
        try:
            date_obj = pd.to_datetime(date)
            close_price = float(df.loc[df["Date"] == date, "Price"].iloc[0])
            eps = pe_calc.get_latest_eps(date_obj)
            if eps and eps != 0:
                pe_values.append(float(close_price / eps))
            else:
                pe_values.append(float("nan"))
        except Exception:
            pe_values.append(float("nan"))

    return pd.Series(pe_values, index=df.index, dtype="float64")



# ---------------------- Trend Indicators ----------------------
def _apply_ta_function(df, func, **kwargs):
    """Utility to safely apply pandas_ta functions."""
    df = normalize_columns(df)
    _, _, close_col = find_price_columns(df)
    if close_col is None:
        return pd.DataFrame({"NO_DATA": ["NO_DATA"] * len(df)})

    try:
        close = ensure_numeric(df[close_col])
        out = func(close=close, **kwargs)
        if out is None or out.empty:
            return pd.DataFrame({"NO_DATA": ["NO_DATA"] * len(df)})
        out = out.reindex(df.index)
        return out.fillna("NO_DATA")
    except Exception as e:
        print(f"⚠️ Error in {func.__name__}: {e}")
        return pd.DataFrame({"NO_DATA": ["NO_DATA"] * len(df)})


def calc_amat(df, length=20, fast=2, slow=30):
    return _apply_ta_function(df, ta.amat, length=length, fast=fast, slow=slow)

def calc_atr(df, length=14):
    df = normalize_columns(df)
    high, low, close = find_price_columns(df)
    if not all([high, low, close]):
        return pd.DataFrame({"ATR": ["NO_DATA"] * len(df)})
    out = ta.atr(high=df[high], low=df[low], close=df[close], length=length)
    return out.reindex(df.index).fillna("NO_DATA")

def calc_dema(df, length=20):
    return _apply_ta_function(df, ta.dema, length=length)

def calc_ema(df, length=20):
    return _apply_ta_function(df, ta.ema, length=length)

def calc_hma(df, length=20):
    return _apply_ta_function(df, ta.hma, length=length)

def calc_kama(df, length=10):
    return _apply_ta_function(df, ta.kama, length=length)

def calc_linreg(df, length=14):
    return _apply_ta_function(df, ta.linreg, length=length)

def calc_mcgd(df, length=14):
    return _apply_ta_function(df, ta.mcgd, length=length)

def calc_mom(df, length=10):
    return _apply_ta_function(df, ta.mom, length=length)

def calc_psar(df):
    df = normalize_columns(df)
    high, low, close = find_price_columns(df)
    if not all([high, low, close]):
        return pd.DataFrame({"PSAR": ["NO_DATA"] * len(df)})
    out = ta.psar(high=df[high], low=df[low], close=df[close])
    return out.reindex(df.index).fillna("NO_DATA")

def calc_qstick(df, length=10):
    df = normalize_columns(df)
    high, low, close = find_price_columns(df)
    if not all([high, low, close]):
        return pd.DataFrame({"QSTICK": ["NO_DATA"] * len(df)})
    out = ta.qstick(open_=df["openprice"] if "openprice" in df.columns else df[close], close=df[close], length=length)
    return out.reindex(df.index).fillna("NO_DATA")

def calc_rma(df, length=14):
    return _apply_ta_function(df, ta.rma, length=length)

def calc_sma(df, length=20):
    return _apply_ta_function(df, ta.sma, length=length)

def calc_ssf(df, length=10):
    return _apply_ta_function(df, ta.ssf, length=length)

def calc_supertrend(df, length=10, multiplier=3.0):
    df = normalize_columns(df)
    high, low, close = find_price_columns(df)
    if not all([high, low, close]):
        return pd.DataFrame({"SUPERT": ["NO_DATA"] * len(df)})
    out = ta.supertrend(high=df[high], low=df[low], close=df[close], length=length, multiplier=multiplier)
    return out.reindex(df.index).fillna("NO_DATA")

def calc_trima(df, length=10):
    return _apply_ta_function(df, ta.trima, length=length)

def calc_ttm_trend(df, length=6):
    """TTM Trend indicator."""
    df = normalize_columns(df)
    high, low, close = find_price_columns(df)
    if not all([high, low, close]):
        return pd.DataFrame({"TTM_TREND": ["NO_DATA"] * len(df)})
    try:
        out = ta.ttm_trend(high=df[high], low=df[low], close=df[close], length=length)
        return out.reindex(df.index).fillna("NO_DATA")
    except Exception as e:
        print(f"⚠️ Error calculating TTM Trend: {e}")
        return pd.DataFrame({"TTM_TREND": ["NO_DATA"] * len(df)})

def calc_vortex(df, length=14):
    df = normalize_columns(df)
    high, low, close = find_price_columns(df)
    if not all([high, low, close]):
        return pd.DataFrame({"VORTEX": ["NO_DATA"] * len(df)})
    out = ta.vortex(high=df[high], low=df[low], close=df[close], length=length)
    return out.reindex(df.index).fillna("NO_DATA")

def calc_zlma(df, length=20):
    return _apply_ta_function(df, ta.zlma, length=length)

def calc_trend_return(df, length=10):
    """Simple % return over a moving average trend."""
    df = normalize_columns(df)
    _, _, close_col = find_price_columns(df)
    if close_col is None:
        return pd.DataFrame({"TREND_RETURN": ["NO_DATA"] * len(df)})
    price = ensure_numeric(df[close_col])
    trend = price.rolling(length).mean()
    trend_return = (price / trend - 1) * 100
    return pd.DataFrame({"TREND_RETURN": trend_return.fillna("NO_DATA")})

# ---------------------- Momentum Indicators ----------------------
def _apply_ta_momentum(df, func, **kwargs):
    """Utility to apply pandas_ta momentum functions on close prices."""
    df = normalize_columns(df)
    _, _, close_col = find_price_columns(df)
    if close_col is None:
        return pd.DataFrame({"NO_DATA": ["NO_DATA"] * len(df)})

    try:
        close = ensure_numeric(df[close_col])
        out = func(close=close, **kwargs)
        if out is None or out.empty:
            return pd.DataFrame({"NO_DATA": ["NO_DATA"] * len(df)})
        out = out.reindex(df.index)
        return out.fillna("NO_DATA")
    except Exception as e:
        print(f"⚠️ Error in {func.__name__}: {e}")
        return pd.DataFrame({"NO_DATA": ["NO_DATA"] * len(df)})


def calc_apo(df, fast=12, slow=26):
    return _apply_ta_momentum(df, ta.apo, fast=fast, slow=slow)

def calc_bop(df):
    df = normalize_columns(df)
    if not all(x in df.columns for x in ["openprice", "high", "low", "price"]):
        return pd.DataFrame({"BOP": ["NO_DATA"] * len(df)})
    out = ta.bop(df["openprice"], df["high"], df["low"], df["price"])
    return out.reindex(df.index).fillna("NO_DATA")

def calc_cci(df, length=20):
    df = normalize_columns(df)
    high, low, close = find_price_columns(df)
    if not all([high, low, close]):
        return pd.DataFrame({"CCI": ["NO_DATA"] * len(df)})
    out = ta.cci(df[high], df[low], df[close], length=length)
    return out.reindex(df.index).fillna("NO_DATA")

def calc_cfo(df, length=9):
    return _apply_ta_momentum(df, ta.cfo, length=length)

def calc_cg(df, length=10):
    return _apply_ta_momentum(df, ta.cg, length=length)

def calc_cmo(df, length=14):
    return _apply_ta_momentum(df, ta.cmo, length=length)

def calc_dpo(df, length=20):
    return _apply_ta_momentum(df, ta.dpo, length=length)

def calc_kdj(df, k=14, d=3, smooth=3):
    df = normalize_columns(df)
    high, low, close = find_price_columns(df)
    if not all([high, low, close]):
        return pd.DataFrame({"KDJ_K": ["NO_DATA"] * len(df), "KDJ_D": ["NO_DATA"] * len(df), "KDJ_J": ["NO_DATA"] * len(df)})
    out = ta.kdj(high=df[high], low=df[low], close=df[close], k=k, d=d, smooth=smooth)
    return out.reindex(df.index).fillna("NO_DATA")

def calc_mfi(df, length=14):
    df = normalize_columns(df)
    high, low, close = find_price_columns(df)
    vol_col = next((c for c in df.columns if "volume" in c), None)
    if not all([high, low, close, vol_col]):
        return pd.DataFrame({"MFI": ["NO_DATA"] * len(df)})
    out = ta.mfi(df[high], df[low], df[close], df[vol_col], length=length)
    return out.reindex(df.index).fillna("NO_DATA")

def calc_ppo(df, fast=12, slow=26, signal=9):
    return _apply_ta_momentum(df, ta.ppo, fast=fast, slow=slow, signal=signal)

def calc_pvo(df, fast=12, slow=26, signal=9):
    df = normalize_columns(df)
    vol_col = next((c for c in df.columns if "volume" in c), None)
    if vol_col is None:
        return pd.DataFrame({"PVO": ["NO_DATA"] * len(df)})
    vol = ensure_numeric(df[vol_col])
    out = ta.pvo(volume=vol, fast=fast, slow=slow, signal=signal)
    return out.reindex(df.index).fillna("NO_DATA")

def calc_roc(df, length=12):
    return _apply_ta_momentum(df, ta.roc, length=length)


def calc_slope(df, length=5):
    return _apply_ta_momentum(df, ta.slope, length=length)

def calc_smi(df, length=14, r=3, s=3):
    df = normalize_columns(df)
    high, low, close = find_price_columns(df)
    if not all([high, low, close]):
        return pd.DataFrame({"SMI": ["NO_DATA"] * len(df)})
    out = ta.smi(df[high], df[low], df[close], length=length, r=r, s=s)
    return out.reindex(df.index).fillna("NO_DATA")

def calc_srsi(df, length=14):
    try:
        if hasattr(ta, "srsi"):
            return ta.srsi(df["Price"], length=length)
        elif hasattr(ta, "stochrsi"):
            return ta.stochrsi(df["Price"], length=length)
        else:
            return pd.DataFrame({"SRSI": ["NO_DATA"] * len(df)})
    except Exception:
        return pd.DataFrame({"SRSI": ["NO_DATA"] * len(df)})


def calc_trix(df, length=30):
    return _apply_ta_momentum(df, ta.trix, length=length)

def calc_tsi(df, fast=13, slow=25):
    return _apply_ta_momentum(df, ta.tsi, fast=fast, slow=slow)

def calc_uo(df, fast=7, mid=14, slow=28):
    df = normalize_columns(df)
    high, low, close = find_price_columns(df)
    if not all([high, low, close]):
        return pd.DataFrame({"UO": ["NO_DATA"] * len(df)})
    out = ta.uo(df[high], df[low], df[close], fast=fast, medium=mid, slow=slow)
    return out.reindex(df.index).fillna("NO_DATA")

def calc_willr(df, length=14):
    df = normalize_columns(df)
    high, low, close = find_price_columns(df)
    if not all([high, low, close]):
        return pd.DataFrame({"WILLR": ["NO_DATA"] * len(df)})
    out = ta.willr(df[high], df[low], df[close], length=length)
    return out.reindex(df.index).fillna("NO_DATA")

def calc_wr(df, length=14):
    """Alias for Williams %R"""
    return calc_willr(df, length=length)

def calc_rvgi(df, length=14):
    """Relative Vigor Index"""
    df = normalize_columns(df)
    high, low, close = find_price_columns(df)
    open_col = next((c for c in df.columns if "open" in c), None)

    if not all([open_col, high, low, close]):
        return pd.DataFrame({"RVGI": ["NO_DATA"] * len(df)})

    try:
        out = ta.rvgi(open_=df[open_col], high=df[high], low=df[low], close=df[close], length=length)
        if out is None or out.empty:
            return pd.DataFrame({"RVGI": ["NO_DATA"] * len(df)})
        return out.reindex(df.index).fillna("NO_DATA")
    except Exception as e:
        print(f"⚠️ Error calculating RVGI: {e}")
        return pd.DataFrame({"RVGI": ["NO_DATA"] * len(df)})
    
    # ---------------------- Volume Indicators ----------------------
def _apply_ta_volume(df, func, **kwargs):
    """Utility to apply pandas_ta volume indicators safely."""
    df = normalize_columns(df)
    vol_col = next((c for c in df.columns if "volume" in c), None)
    _, _, close_col = find_price_columns(df)
    if vol_col is None or close_col is None:
        return pd.DataFrame({"NO_DATA": ["NO_DATA"] * len(df)})

    try:
        close = ensure_numeric(df[close_col])
        volume = ensure_numeric(df[vol_col])
        out = func(close=close, volume=volume, **kwargs)
        if out is None or out.empty:
            return pd.DataFrame({"NO_DATA": ["NO_DATA"] * len(df)})
        return out.reindex(df.index).fillna("NO_DATA")
    except Exception as e:
        print(f"⚠️ Error in {func.__name__}: {e}")
        return pd.DataFrame({"NO_DATA": ["NO_DATA"] * len(df)})


def calc_ad(df):
    df = normalize_columns(df)
    high, low, close = find_price_columns(df)
    vol_col = next((c for c in df.columns if "volume" in c), None)
    if not all([high, low, close, vol_col]):
        return pd.DataFrame({"AD": ["NO_DATA"] * len(df)})
    out = ta.ad(high=df[high], low=df[low], close=df[close], volume=df[vol_col])
    return out.reindex(df.index).fillna("NO_DATA")


def calc_adosc(df, fast=3, slow=10):
    df = normalize_columns(df)
    high, low, close = find_price_columns(df)
    vol_col = next((c for c in df.columns if "volume" in c), None)
    if not all([high, low, close, vol_col]):
        return pd.DataFrame({"ADOSC": ["NO_DATA"] * len(df)})
    out = ta.adosc(high=df[high], low=df[low], close=df[close], volume=df[vol_col], fast=fast, slow=slow)
    return out.reindex(df.index).fillna("NO_DATA")


def calc_aobv(df, length=10):
    return _apply_ta_volume(df, ta.aobv, length=length)


def calc_cmfp(df, length=20):
    """Alias CMFP → Chaikin Money Flow."""
    try:
        return ta.cmf(df["High"], df["Low"], df["Price"], df["Volume"], length=length)
    except Exception:
        return pd.DataFrame({"CMFP": ["NO_DATA"] * len(df)})



def calc_efi(df, length=13):
    df = normalize_columns(df)
    close_col = next((c for c in df.columns if "price" in c or "close" in c), None)
    vol_col = next((c for c in df.columns if "volume" in c), None)
    if not all([close_col, vol_col]):
        return pd.DataFrame({"EFI": ["NO_DATA"] * len(df)})
    out = ta.efi(close=df[close_col], volume=df[vol_col], length=length)
    return out.reindex(df.index).fillna("NO_DATA")


def calc_mfi(df, length=14):
    """Money Flow Index (duplicate from momentum, included for completeness)"""
    df = normalize_columns(df)
    high, low, close = find_price_columns(df)
    vol_col = next((c for c in df.columns if "volume" in c), None)
    if not all([high, low, close, vol_col]):
        return pd.DataFrame({"MFI": ["NO_DATA"] * len(df)})
    out = ta.mfi(df[high], df[low], df[close], df[vol_col], length=length)
    return out.reindex(df.index).fillna("NO_DATA")


def calc_nvi(df):
    return _apply_ta_volume(df, ta.nvi)


def calc_obv(df):
    return _apply_ta_volume(df, ta.obv)


def calc_pvi(df):
    return _apply_ta_volume(df, ta.pvi)


def calc_pvol(df, fast=12, slow=26, signal=9):
    """Percentage Volume Oscillator"""
    df = normalize_columns(df)
    vol_col = next((c for c in df.columns if "volume" in c), None)
    if vol_col is None:
        return pd.DataFrame({"PVOL": ["NO_DATA"] * len(df)})
    vol = ensure_numeric(df[vol_col])
    out = ta.pvo(volume=vol, fast=fast, slow=slow, signal=signal)
    return out.reindex(df.index).fillna("NO_DATA")


def calc_vwap(df):
    df = normalize_columns(df)
    high, low, close = find_price_columns(df)
    vol_col = next((c for c in df.columns if "volume" in c), None)
    if not all([high, low, close, vol_col]):
        return pd.DataFrame({"VWAP": ["NO_DATA"] * len(df)})
    out = ta.vwap(high=df[high], low=df[low], close=df[close], volume=df[vol_col])
    return out.reindex(df.index).fillna("NO_DATA")


def calc_vzo(df, length=14):
    """Volume Zone Oscillator."""
    try:
        vol = df["Volume"]
        close = df["Price"]
        delta = close.diff()
        pos_vol = np.where(delta > 0, vol, 0)
        neg_vol = np.where(delta < 0, vol, 0)
        vzo = 100 * (pd.Series(pos_vol).rolling(length).sum() -
                     pd.Series(neg_vol).rolling(length).sum()) / vol.rolling(length).sum()
        return pd.DataFrame({"VZO": vzo.fillna("NO_DATA")})
    except Exception:
        return pd.DataFrame({"VZO": ["NO_DATA"] * len(df)})


# ---------------------- Volatility Indicators ----------------------
def _apply_ta_volatility(df, func, **kwargs):
    """Utility to safely apply volatility-based pandas_ta indicators."""
    df = normalize_columns(df)
    high, low, close = find_price_columns(df)
    if not all([high, low, close]):
        return pd.DataFrame({"NO_DATA": ["NO_DATA"] * len(df)})

    try:
        out = func(high=df[high], low=df[low], close=df[close], **kwargs)
        if out is None or out.empty:
            return pd.DataFrame({"NO_DATA": ["NO_DATA"] * len(df)})
        out = out.reindex(df.index)
        return out.fillna("NO_DATA")
    except Exception as e:
        print(f"⚠️ Error in {func.__name__}: {e}")
        return pd.DataFrame({"NO_DATA": ["NO_DATA"] * len(df)})


def calc_atr(df, length=14):
    return _apply_ta_volatility(df, ta.atr, length=length)


def calc_bbands(df, length=20, std=2.0):
    return _apply_ta_volatility(df, ta.bbands, length=length, std=std)


def calc_donchian(df, lower_length=20, upper_length=20):
    return _apply_ta_volatility(df, ta.donchian, lower_length=lower_length, upper_length=upper_length)


def calc_hwc(df, length=10):
    return _apply_ta_volatility(df, ta.hwc, length=length)


def calc_kc(df, length=20, multiplier=2):
    df = normalize_columns(df)
    high, low, close = find_price_columns(df)
    if not all([high, low, close]):
        return pd.DataFrame({"KC": ["NO_DATA"] * len(df)})
    out = ta.kc(high=df[high], low=df[low], close=df[close], length=length, scalar=multiplier)
    return out.reindex(df.index).fillna("NO_DATA")


def calc_natr(df, length=14):
    return _apply_ta_volatility(df, ta.natr, length=length)


def calc_pdist(df):
    """Price Distance."""
    df = normalize_columns(df)
    open_col = next((c for c in df.columns if "open" in c), None)
    high, low, close = find_price_columns(df)
    if not all([open_col, high, low, close]):
        return pd.DataFrame({"PDIST": ["NO_DATA"] * len(df)})
    try:
        out = ta.pdist(open_=df[open_col], high=df[high], low=df[low], close=df[close])
        return out.reindex(df.index).fillna("NO_DATA")
    except Exception as e:
        print(f"⚠️ Error calculating PDIST: {e}")
        return pd.DataFrame({"PDIST": ["NO_DATA"] * len(df)})



def calc_th(df):
    _, _, close = find_price_columns(df)
    high = next((c for c in df.columns if "high" in c.lower()), None)
    prev_close = df[close].shift(1)
    return pd.DataFrame({"TH": np.maximum(df[high], prev_close)})

def calc_tl(df):
    _, _, close = find_price_columns(df)
    low = next((c for c in df.columns if "low" in c.lower()), None)
    prev_close = df[close].shift(1)
    return pd.DataFrame({"TL": np.minimum(df[low], prev_close)})

def calc_trange(df):
    th = calc_th(df)["TH"]
    tl = calc_tl(df)["TL"]
    return pd.DataFrame({"TRANGE": th - tl})



def calc_vhf(df, length=28):
    return _apply_ta_volatility(df, ta.vhf, length=length)


def calc_vwma(df, length=20):
    df = normalize_columns(df)
    close_col = next((c for c in df.columns if "price" in c or "close" in c), None)
    vol_col = next((c for c in df.columns if "volume" in c), None)
    if not all([close_col, vol_col]):
        return pd.DataFrame({"VWMA": ["NO_DATA"] * len(df)})
    out = ta.vwma(close=df[close_col], volume=df[vol_col], length=length)
    return out.reindex(df.index).fillna("NO_DATA")

# ---------------------- Cycle / Oscillator Indicators ----------------------
def _apply_ta_cycle(df, func, **kwargs):
    """Utility for Hilbert Transform (cycle) indicators."""
    df = normalize_columns(df)
    _, _, close_col = find_price_columns(df)
    if close_col is None:
        return pd.DataFrame({"NO_DATA": ["NO_DATA"] * len(df)})

    try:
        close = ensure_numeric(df[close_col])
        out = func(close=close, **kwargs)
        if out is None or out.empty:
            return pd.DataFrame({"NO_DATA": ["NO_DATA"] * len(df)})
        return out.reindex(df.index).fillna("NO_DATA")
    except Exception as e:
        print(f"⚠️ Error in {func.__name__}: {e}")
        return pd.DataFrame({"NO_DATA": ["NO_DATA"] * len(df)})


def calc_ht_dcperiod(df):
    return _apply_ta_cycle(df, ta.ht_dcperiod)


def calc_ht_dcphase(df):
    return _apply_ta_cycle(df, ta.ht_dcphase)


def calc_ht_phasor(df):
    return _apply_ta_cycle(df, ta.ht_phasor)


def calc_ht_sine(df):
    return _apply_ta_cycle(df, ta.ht_sine)


def calc_ht_trendline(df):
    return _apply_ta_cycle(df, ta.ht_trendline)

# ---------------------- Statistics & Math Tools ----------------------
def _apply_ta_stats(df, func, **kwargs):
    """Utility to apply statistical pandas_ta functions safely."""
    df = normalize_columns(df)
    _, _, close_col = find_price_columns(df)
    if close_col is None:
        return pd.DataFrame({"NO_DATA": ["NO_DATA"] * len(df)})

    try:
        close = ensure_numeric(df[close_col])
        out = func(close=close, **kwargs)
        if out is None or out.empty:
            return pd.DataFrame({"NO_DATA": ["NO_DATA"] * len(df)})
        out = out.reindex(df.index)
        return out.fillna("NO_DATA")
    except Exception as e:
        print(f"⚠️ Error in {func.__name__}: {e}")
        return pd.DataFrame({"NO_DATA": ["NO_DATA"] * len(df)})


def calc_corr(df, length=20):
    """Rolling correlation between Price and its lag."""
    df = normalize_columns(df)
    _, _, close_col = find_price_columns(df)
    if close_col is None:
        return pd.DataFrame({"CORR": ["NO_DATA"] * len(df)})
    try:
        close = ensure_numeric(df[close_col])
        corr = close.rolling(length).corr(close.shift(1))
        return pd.DataFrame({"CORR": corr.fillna("NO_DATA")})
    except Exception as e:
        print(f"⚠️ Error calculating correlation: {e}")
        return pd.DataFrame({"CORR": ["NO_DATA"] * len(df)})


def calc_covariance(df, length=20):
    """Rolling covariance between Price and its lag."""
    df = normalize_columns(df)
    _, _, close_col = find_price_columns(df)
    if close_col is None:
        return pd.DataFrame({"COVARIANCE": ["NO_DATA"] * len(df)})
    try:
        close = ensure_numeric(df[close_col])
        cov = close.rolling(length).cov(close.shift(1))
        return pd.DataFrame({"COVARIANCE": cov.fillna("NO_DATA")})
    except Exception as e:
        print(f"⚠️ Error calculating covariance: {e}")
        return pd.DataFrame({"COVARIANCE": ["NO_DATA"] * len(df)})



def calc_mad(df, length=20):
    return _apply_ta_stats(df, ta.mad, length=length)


def calc_mean(df, length=20):
    _, _, c = find_price_columns(df)
    return pd.DataFrame({"MEAN": df[c].rolling(length).mean().fillna("NO_DATA")})

def calc_mode(df, length=20):
    _, _, c = find_price_columns(df)
    m = df[c].rolling(length).apply(lambda x: x.mode().iloc[0] if not x.mode().empty else np.nan)
    return pd.DataFrame({"MODE": m.fillna("NO_DATA")})


def calc_median(df, length=20):
    return _apply_ta_stats(df, ta.median, length=length)


def calc_stdev(df, length=20):
    return _apply_ta_stats(df, ta.stdev, length=length)


def calc_var(df, length=20):
    _, _, c = find_price_columns(df)
    return pd.DataFrame({"VAR": df[c].rolling(length).var().fillna("NO_DATA")})


def calc_zscore(df, length=20):
    return _apply_ta_stats(df, ta.zscore, length=length)


def calc_skew(df, length=20):
    return _apply_ta_stats(df, ta.skew, length=length)


def calc_kurtosis(df, length=20):
    return _apply_ta_stats(df, ta.kurtosis, length=length)


def calc_percent_return(df, length=1):
    """Simple rolling percentage return."""
    df = normalize_columns(df)
    _, _, close_col = find_price_columns(df)
    if close_col is None:
        return pd.DataFrame({"PERCENT_RETURN": ["NO_DATA"] * len(df)})
    price = ensure_numeric(df[close_col])
    pct_ret = price.pct_change(periods=length) * 100
    return pd.DataFrame({"PERCENT_RETURN": pct_ret.fillna("NO_DATA")})


def calc_percent_change(df, length=1):
    """Alias for percent return."""
    return calc_percent_return(df, length=length)

# ---------------------- Overlap Indicators (Bands / Moving Averages) ----------------------
def _apply_ta_overlap(df, func, **kwargs):
    """Utility for overlap indicators like moving averages and bands."""
    df = normalize_columns(df)
    _, _, close_col = find_price_columns(df)
    if close_col is None:
        return pd.DataFrame({"NO_DATA": ["NO_DATA"] * len(df)})

    try:
        close = ensure_numeric(df[close_col])
        out = func(close=close, **kwargs)
        if out is None or out.empty:
            return pd.DataFrame({"NO_DATA": ["NO_DATA"] * len(df)})
        return out.reindex(df.index).fillna("NO_DATA")
    except Exception as e:
        print(f"⚠️ Error in {func.__name__}: {e}")
        return pd.DataFrame({"NO_DATA": ["NO_DATA"] * len(df)})


def calc_alma(df, length=9, sigma=6, offset=0.85):
    return _apply_ta_overlap(df, ta.alma, length=length, sigma=sigma, offset=offset)


def calc_bbands(df, length=20, std=2):
    df = normalize_columns(df)
    _, _, close_col = find_price_columns(df)
    if close_col is None:
        return pd.DataFrame({"BBANDS": ["NO_DATA"] * len(df)})
    out = ta.bbands(close=df[close_col], length=length, std=std)
    return out.reindex(df.index).fillna("NO_DATA")


def calc_dema(df, length=20):
    return _apply_ta_overlap(df, ta.dema, length=length)


def calc_ema(df, length=20):
    return _apply_ta_overlap(df, ta.ema, length=length)


def calc_hma(df, length=20):
    return _apply_ta_overlap(df, ta.hma, length=length)


def calc_kama(df, length=10):
    return _apply_ta_overlap(df, ta.kama, length=length)


def calc_sma(df, length=20):
    return _apply_ta_overlap(df, ta.sma, length=length)


def calc_t3(df, length=10, vfactor=0.7):
    return _apply_ta_overlap(df, ta.t3, length=length, vfactor=vfactor)


def calc_trima(df, length=10):
    return _apply_ta_overlap(df, ta.trima, length=length)


def calc_vwma(df, length=20):
    df = normalize_columns(df)
    _, _, close_col = find_price_columns(df)
    vol_col = next((c for c in df.columns if "volume" in c), None)
    if not all([close_col, vol_col]):
        return pd.DataFrame({"VWMA": ["NO_DATA"] * len(df)})
    out = ta.vwma(close=df[close_col], volume=df[vol_col], length=length)
    return out.reindex(df.index).fillna("NO_DATA")


def calc_wma(df, length=20):
    return _apply_ta_overlap(df, ta.wma, length=length)


def calc_zlma(df, length=20):
    return _apply_ta_overlap(df, ta.zlma, length=length)

# ---------------------- Candlestick Pattern Recognition ----------------------
def calc_cdl_pattern(df):
    """Detects standard candlestick patterns."""
    df = normalize_columns(df)
    cols = ["openprice", "high", "low", "price"]
    if not all(c in df.columns for c in cols):
        return pd.DataFrame({"CDL_PATTERN": ["NO_DATA"] * len(df)})

    try:
        out = ta.cdl_pattern(open_=df["openprice"], high=df["high"], low=df["low"], close=df["price"])
        return out.reindex(df.index).fillna("NO_DATA")
    except Exception as e:
        print(f"⚠️ Error calculating candle patterns: {e}")
        return pd.DataFrame({"CDL_PATTERN": ["NO_DATA"] * len(df)})


def calc_cdl_z(df, length=14):
    """Candlestick pattern z-score filter."""
    df = normalize_columns(df)
    if "CDL_PATTERN" not in df.columns:
        try:
            pattern = ta.cdl_pattern(open_=df["openprice"], high=df["high"], low=df["low"], close=df["price"])
            df["CDL_PATTERN"] = pattern
        except Exception:
            return pd.DataFrame({"CDL_Z": ["NO_DATA"] * len(df)})

    try:
        out = ta.cdl_z(df["CDL_PATTERN"], length=length)
        return out.reindex(df.index).fillna("NO_DATA")
    except Exception as e:
        print(f"⚠️ Error calculating CDL_Z: {e}")
        return pd.DataFrame({"CDL_Z": ["NO_DATA"] * len(df)})

# ---------------------- Custom Combinations & Meta Tools ----------------------
def calc_cross(df, col1="EMA_12", col2="EMA_26"):
    """Detect crossovers between two columns (returns +1/-1 signals)."""
    df = normalize_columns(df)
    if col1 not in df.columns or col2 not in df.columns:
        return pd.DataFrame({"CROSS": ["NO_DATA"] * len(df)})

    try:
        sig = np.where(df[col1] > df[col2], 1, np.where(df[col1] < df[col2], -1, 0))
        return pd.DataFrame({"CROSS": sig})
    except Exception as e:
        print(f"⚠️ Error calculating cross: {e}")
        return pd.DataFrame({"CROSS": ["NO_DATA"] * len(df)})


def calc_strategy(df, name="All"):
    """
    Run pandas_ta built-in strategy bundles.
    Example:
      calc_strategy(df, "All")
      calc_strategy(df, "Momentum")
    """
    import pandas_ta as ta

    try:
        # Ensure the DataFrame has the pandas_ta accessor attached
        if not hasattr(df, "ta"):
            df.ta = ta
        # Run the built-in strategy (adds columns directly to df)
        ta.Strategy(name=name)
        df.ta.strategy(name=name)
        return df
    except Exception as e:
        print(f"⚠️ Error running ta.strategy: {e}")
        return pd.DataFrame({"STRATEGY": ["NO_DATA"] * len(df)})




def calc_percent_return(df, length=1):
    """Alias for percent return (already defined in stats)."""
    return calc_percent_return(df, length=length)

# ---------------------- MORE (Uncategorized / Advanced Indicators) ----------------------
def _apply_ta_more(df, func, **kwargs):
    """Generic safe executor for any remaining pandas_ta indicator."""
    df = normalize_columns(df)
    high, low, close = find_price_columns(df)
    open_col = next((c for c in df.columns if "open" in c), None)
    vol_col = next((c for c in df.columns if "volume" in c), None)
    try:
        args = {}
        if "open_" in func.__code__.co_varnames and open_col:
            args["open_"] = df[open_col]
        if "high" in func.__code__.co_varnames and high:
            args["high"] = df[high]
        if "low" in func.__code__.co_varnames and low:
            args["low"] = df[low]
        if "close" in func.__code__.co_varnames and close:
            args["close"] = df[close]
        if "volume" in func.__code__.co_varnames and vol_col:
            args["volume"] = df[vol_col]
        args.update(kwargs)

        out = func(**args)
        if out is None or out.empty:
            return pd.DataFrame({"NO_DATA": ["NO_DATA"] * len(df)})
        return out.reindex(df.index).fillna("NO_DATA")
    except Exception as e:
        print(f"⚠️ Error in {func.__name__}: {e}")
        return pd.DataFrame({"NO_DATA": ["NO_DATA"] * len(df)})


# --- Trend & Directional Extras ---
def calc_adx(df, length=14):
    return _apply_ta_more(df, ta.adx, length=length)

def calc_aroon(df, length=14):
    return _apply_ta_more(df, ta.aroon, length=length)

def calc_chop(df, length=14):
    return _apply_ta_more(df, ta.chop, length=length)

def calc_cksp(df, p=10, x=9):
    return _apply_ta_more(df, ta.cksp, p=p, x=x)

def calc_decay(df, length=10):
    return _apply_ta_more(df, ta.decay, length=length)

def calc_decreasing(df, length=5):
    return _apply_ta_more(df, ta.decreasing, length=length)

def calc_increasing(df, length=5):
    return _apply_ta_more(df, ta.increasing, length=length)


# --- Volatility Extras ---
def calc_accbands(df, length=20):
    return _apply_ta_more(df, ta.accbands, length=length)

def calc_rvi(df, length=14):
    return _apply_ta_more(df, ta.rvi, length=length)

def calc_thermo(df, length=10):
    return _apply_ta_more(df, ta.thermo, length=length)

def calc_ui(df, length=14):
    return _apply_ta_more(df, ta.ui, length=length)

def calc_massi(df, length=25):
    return _apply_ta_more(df, ta.massi, length=length)


# --- Overlap / Bands / MAs Extras ---
def calc_fwma(df, length=20):
    return _apply_ta_more(df, ta.fwma, length=length)

def calc_hilo(df, length=20):
    return _apply_ta_more(df, ta.hilo, length=length)

def calc_hl2(df):
    return _apply_ta_more(df, ta.hl2)

def calc_hlc3(df):
    return _apply_ta_more(df, ta.hlc3)

def calc_ichimoku(df):
    """Ichimoku Cloud."""
    df = normalize_columns(df)
    high, low, close = find_price_columns(df)
    if not all([high, low, close]):
        return pd.DataFrame({"ICHIMOKU": ["NO_DATA"] * len(df)})
    try:
        result = ta.ichimoku(high=df[high], low=df[low], close=df[close])
        if isinstance(result, tuple):
            result = pd.concat(result, axis=1)
        return result.reindex(df.index).fillna("NO_DATA")
    except Exception as e:
        print(f"⚠️ Error calculating Ichimoku: {e}")
        return pd.DataFrame({"ICHIMOKU": ["NO_DATA"] * len(df)})


def calc_jma(df, length=20):
    return _apply_ta_more(df, ta.jma, length=length)

def calc_midpoint(df, length=2):
    return _apply_ta_more(df, ta.midpoint, length=length)

def calc_midprice(df, length=2):
    return _apply_ta_more(df, ta.midprice, length=length)

def calc_pwma(df, length=20):
    return _apply_ta_more(df, ta.pwma, length=length)

def calc_sinwma(df, length=14):
    return _apply_ta_more(df, ta.sinwma, length=length)

def calc_swma(df, length=10):
    return _apply_ta_more(df, ta.swma, length=length)

def calc_tema(df, length=10):
    return _apply_ta_more(df, ta.tema, length=length)

def calc_vidya(df, length=14):
    return _apply_ta_more(df, ta.vidya, length=length)


# --- Momentum & Oscillator Extras ---
def calc_macd(df, fast=12, slow=26, signal=9):
    return _apply_ta_more(df, ta.macd, fast=fast, slow=slow, signal=signal)

def calc_rsi(df, length=14):
    return _apply_ta_more(df, ta.rsi, length=length)

def calc_fisher(df, length=9):
    return _apply_ta_more(df, ta.fisher, length=length)

def calc_kst(df, r1=10, r2=15, r3=20, r4=30, n1=10, n2=10, n3=10, n4=15):
    return _apply_ta_more(df, ta.kst, r1=r1, r2=r2, r3=r3, r4=r4, n1=n1, n2=n2, n3=n3, n4=n4)

def calc_qqe(df, length=14):
    return _apply_ta_more(df, ta.qqe, length=length)

def calc_psl(df, length=20):
    return _apply_ta_more(df, ta.psl, length=length)

def calc_bias(df, length=14):
    return _apply_ta_more(df, ta.bias, length=length)


# --- Volume Extras ---
def calc_eom(df, length=14):
    return _apply_ta_more(df, ta.eom, length=length)

def calc_kvo(df, fast=34, slow=55, signal=13):
    return _apply_ta_more(df, ta.kvo, fast=fast, slow=slow, signal=signal)

def calc_pvt(df):
    return _apply_ta_more(df, ta.pvt)

def calc_aberration(df, length=20):
    return _apply_ta_more(df, ta.aberration, length=length)