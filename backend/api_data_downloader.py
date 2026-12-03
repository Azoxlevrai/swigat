import yfinance as yf
import pandas as pd
import os
from backend.indicator import calc_rsi, calc_macd, calc_stoch, calc_adx, calc_pe

def download_asset_data(
    ticker,
    start_date,
    end_date,
    output_file,
    interval,
    overwrite=False,
    selected_columns=None,
    indicators=None
):
    """
    Download asset data and optional indicators, save as CSV.
    Prints debug info in terminal.
    """
    if not output_file.lower().endswith(".csv"):
        output_file += ".csv"

    if os.path.exists(output_file) and not overwrite:
        return False, f"File {output_file} already exists."

    try:
        # Download OHLCV data
        df = yf.download(ticker, start=start_date, end=end_date, interval=interval)
        if df.empty:
            return False, f"No data found for {ticker}."

        # --- Normalize and flatten Yahoo Finance output ---
        if isinstance(df.columns, pd.MultiIndex):
            # Flatten multi-ticker format (('High', 'AAPL') → 'high')
            df.columns = [col[0].lower() for col in df.columns]
        else:
            df.columns = [str(col).strip().lower() for col in df.columns]

        # --- Standardize names used in the project ---
        df.rename(columns={
            "open": "Openprice",
            "high": "High",
            "low": "Low",
            "close": "Price",
            "adj close": "AdjClose",
            "volume": "Volume"
        }, inplace=True)

        # Always keep Date as a column
        df.reset_index(inplace=True)

        # Move Date from index to column
        df.reset_index(inplace=True)

        # Keep only selected OHLCV columns + Date
        col_map = {
            "Open Price": "Openprice",
            "Close Price": "Price",
            "High Price": "High",
            "Low Price": "Low",
            "Volume": "Volume"
        }
        keep_cols = ["Date"]
        if selected_columns:
            for c in selected_columns:
                if c in col_map:
                    keep_cols.append(col_map[c])

        df = df[keep_cols]

        # Calculate indicators and append them
        if indicators:
            import inspect
            import backend.indicator as indmod

            for ind in indicators:
                ind_lower = ind.lower()
                func_name = f"calc_{ind_lower}"
                if hasattr(indmod, func_name):
                    func = getattr(indmod, func_name)
                    try:
                        print(f"[DEBUG] Calculating indicator: {ind}")
                        result = func(df)
                        if isinstance(result, pd.Series):
                            df[ind.upper()] = result
                        elif isinstance(result, pd.DataFrame):
                            df = pd.concat([df, result], axis=1)
                    except Exception as e:
                        print(f"[WARN] Could not compute {ind}: {e}")
                else:
                    print(f"[WARN] Indicator function not found: {func_name}")


        # ✅ Flatten MultiIndex column names and remove ticker references
        df.columns = [
            str(col[0]) if isinstance(col, tuple) else str(col)
            for col in df.columns
        ]
        df.columns = [c.replace(ticker, "").replace("_", "").strip() for c in df.columns]

        print(f"[DEBUG] Final CSV columns for {ticker}: {list(df.columns)}")
        print(f"[DEBUG] First 5 rows of final DataFrame:\n{df.head()}")

        # Replace NaN, None, <NA> with "NO_DATA" globally
        df = df.fillna("NO_DATA")
        # Save to CSV (clean format, no ticker in headers or data)
        df.to_csv(output_file, index=False)
        return True, f"Data successfully downloaded to {output_file}"

    except Exception as e:
        return False, f"Error downloading data: {e}"

