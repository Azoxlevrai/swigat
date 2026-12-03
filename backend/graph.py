import pandas as pd
import matplotlib.pyplot as plt
from matplotlib.backends.backend_agg import FigureCanvasAgg as FigureCanvas
from matplotlib.ticker import FuncFormatter
from PIL import Image, ImageTk
import io
import numpy as np
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
import tkinter as tk


def plot_graph(file_path, columns):
    """
    Reads a CSV and returns a Tkinter PhotoImage with the selected columns.
    :param file_path: path to CSV
    :param columns: list of column names to plot
    :return: PhotoImage or None if failed
    """
    try:
        df = pd.read_csv(file_path)

        # Ensure Date column is datetime
        if "Date" in df.columns:
            df["Date"] = pd.to_datetime(df["Date"])

        if not columns or not all(c in df.columns for c in columns):
            return None

        # Clean data: replace "NO_DATA" with NaN and drop rows
        for col in columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")  # turn NO_DATA into NaN
        df = df.dropna(subset=columns)  # drop rows where selected column(s) have NaN

        if df.empty:
            print("No valid data to plot.")
            return None

        # Function to set ~15 x-axis ticks
        def set_xticks(ax, dates):
            if len(dates) > 15:
                idxs = np.linspace(0, len(dates) - 1, 15, dtype=int)
                tick_dates = pd.to_datetime(dates[idxs]).to_pydatetime()
                ax.set_xticks(tick_dates)
                ax.set_xticklabels([d.strftime("%Y-%m-%d") for d in tick_dates],
                                   rotation=45, ha="right")
            else:
                tick_dates = pd.to_datetime(dates).to_pydatetime()
                ax.set_xticks(tick_dates)
                ax.set_xticklabels([d.strftime("%Y-%m-%d") for d in tick_dates],
                                   rotation=45, ha="right")

        # --- Plot ---
        fig, ax = plt.subplots(figsize=(8, 4))
        for col in columns:
            ax.plot(df["Date"], df[col], label=col)

        ax.set_title(" / ".join(columns))
        ax.set_xlabel("Date")
        ax.set_ylabel("Value")
        ax.legend()
        ax.grid(True)

        # Apply $ formatting only if PRICE is being plotted
        if "Price" in columns:
            money_formatter = FuncFormatter(lambda x, _: f"{int(x):,}$")
            ax.yaxis.set_major_formatter(money_formatter)

        set_xticks(ax, df["Date"].values)

        # Save to PhotoImage
        buf = io.BytesIO()
        fig.savefig(buf, format="png", bbox_inches="tight")
        buf.seek(0)
        img = Image.open(buf)
        tk_img = ImageTk.PhotoImage(img)
        plt.close(fig)

        return tk_img

    except Exception as e:
        print(f"Error plotting CSV: {e}")
        return None


def plot_json_actions(parent, file_path=None, prices=None, actions=None, title="Price with Buy/Sell signals"):
    """
    Reads a JSON-like action file OR accepts in-memory data and embeds an interactive
    matplotlib plot into a Tkinter frame.
    """
    try:
        # If data is not given, read from file
        if prices is None or actions is None:
            prices, actions = [], []
            with open(file_path, "r") as f:
                for line in f:
                    parts = line.strip().split(",")
                    if len(parts) == 2:
                        prices.append(float(parts[0]))
                        actions.append(parts[1].strip().upper())

        df = pd.DataFrame({"Price": prices, "ACTION": actions})

        fig, ax = plt.subplots(figsize=(8, 4))
        ax.plot(df.index, df["Price"], marker="o", label="Price", color="blue")
        ax.set_title(title)
        ax.set_xlabel("Index")
        ax.set_ylabel("Price")
        ax.grid(True)

        annotations = []
        for i, row in df.iterrows():
            if row["ACTION"] == "BUY":
                ann = ax.annotate("B", (i, row["Price"]),
                                  xytext=(0, 10), textcoords="offset points",
                                  ha="center", va="bottom",
                                  fontsize=8, color="green",
                                  weight="bold")
                annotations.append(ann)
            elif row["ACTION"] == "SELL":
                ann = ax.annotate("S", (i, row["Price"]),
                                  xytext=(0, 10), textcoords="offset points",
                                  ha="center", va="bottom",
                                  fontsize=8, color="red",
                                  weight="bold")
                annotations.append(ann)

        ax.legend()

        # Zoom handler
        def on_zoom(event_ax):
            y_range = event_ax.get_ylim()[1] - event_ax.get_ylim()[0]
            scale = max(6, min(12, 300 / y_range))
            for ann in annotations:
                ann.set_fontsize(scale)
            fig.canvas.draw_idle()

        ax.callbacks.connect("ylim_changed", on_zoom)
        ax.callbacks.connect("xlim_changed", on_zoom)

        canvas = FigureCanvasTkAgg(fig, master=parent)
        canvas.draw()
        widget = canvas.get_tk_widget()
        widget.pack(pady=5)

        return canvas

    except Exception as e:
        print(f"Error plotting JSON/RSIST data: {e}")
        return None


def read_rsist_file(file_path):
    """
    Parses a .rsist file and returns a list of dicts:
    [
        {
            "csv_name": str,
            "variables": {var_name: float},
            "prices": [float],
            "actions": [str]
        },
        ...
    ]
    """
    try:
        VARIABLE_NAMES = [
            "PROFIT/LOSS",
            "PROFIT FACTOR",
            "ANNUAL RETURN",
            "STARTING AMOUNT OF MONEY",
            "ENDING AMOUNT OF MONEY",
            "$AMOUNT (sold)",
            "HOLDINGS AMOUNT (not sold)",
            "NUMBER OF TRADES",
            "WIN RATE",
            "NUMBER OF WINS",
            "WINNING TRADES AVERAGE",
            "NUMBER OF LOSSES",
            "LOSING TRADE AVERAGE",
            "AVERAGE TRADE DURATION",
        ]

        with open(file_path, "r") as f:
            content = f.read().strip()

        blocks = [b.strip() for b in content.split("&&&&&") if b.strip()]
        result = []

        for block in blocks:
            lines = [l.strip() for l in block.splitlines() if l.strip()]
            if not lines:
                continue

            csv_name = lines[0]
            try:
                sep_index = lines.index("-----")
                second_sep_index = lines.index("-----", sep_index + 1)
            except ValueError:
                continue  # malformed block

            # Variable numeric values only
            var_value_lines = lines[sep_index + 1:second_sep_index]
            variables = {}
            for i, line in enumerate(var_value_lines):
                try:
                    val = float(line)
                except ValueError:
                    val = None
                name = VARIABLE_NAMES[i] if i < len(VARIABLE_NAMES) else f"Var{i+1}"
                variables[name] = val

            # Graph data
            data_lines = lines[second_sep_index + 1:]
            prices, actions = [], []
            for line in data_lines:
                parts = [p.strip() for p in line.split(",")]
                if len(parts) == 2:
                    try:
                        prices.append(float(parts[0]))
                        actions.append(parts[1].upper())
                    except ValueError:
                        continue

            result.append({
                "csv_name": csv_name,
                "variables": variables,
                "prices": prices,
                "actions": actions,
            })

        return result

    except Exception as e:
        print(f"Error reading RSIST: {e}")
        return []
