import customtkinter as ctk
import threading
from backend.api_data_downloader import download_asset_data
from ui.ticker_browser import TickerBrowser
from ui.indicator_browser import IndicatorBrowser
import os


class DownloadTab(ctk.CTkFrame):
    def __init__(self, parent, root):
        super().__init__(parent)
        self.root = root
        self.pack(fill="both", expand=True)  
        self.init_ui()

    def init_ui(self):
        ctk.CTkLabel(self, text="Ticker:").pack(pady=5)
        self.ticker_entry = ctk.CTkEntry(self, width=250)
        self.ticker_entry.pack(pady=5)

        ctk.CTkLabel(self, text="Start Date (YYYY-MM-DD):").pack(pady=5)
        self.start_date_entry = ctk.CTkEntry(self, width=250)
        self.start_date_entry.pack(pady=5)

        ctk.CTkLabel(self, text="End Date (YYYY-MM-DD):").pack(pady=5)
        self.end_date_entry = ctk.CTkEntry(self, width=250)
        self.end_date_entry.pack(pady=5)

        ctk.CTkLabel(self, text="Output Filename:").pack(pady=5)
        self.output_file_entry = ctk.CTkEntry(self, width=250)
        self.output_file_entry.pack(pady=5)

        ctk.CTkLabel(self, text="Interval (e.g., 1d, 1h, 1wk):").pack(pady=5)
        self.interval_entry = ctk.CTkEntry(self, width=250)
        self.interval_entry.pack(pady=5)
        self.interval_entry.insert(0, "1d")

        self.overwrite_var = ctk.BooleanVar()
        ctk.CTkCheckBox(self, text="Overwrite if exists", variable=self.overwrite_var).pack(pady=5)

        # Indicators (browse window)
        self.indicator_vars = {}
        ctk.CTkButton(self, text="Browse Indicators", command=self.open_indicator_browser).pack(pady=5)

        ctk.CTkButton(self, text="Browse Tickers", command=self.open_ticker_browser).pack(pady=5)
        ctk.CTkButton(self, text="Download Data", command=self.download_data).pack(pady=10)

        self.status_label = ctk.CTkLabel(self, text="", text_color="red")
        self.status_label.pack(pady=5)
        self.loading_label = ctk.CTkLabel(self, text="Downloading data...", text_color="blue")
        self.loading_label.pack(pady=5)
        self.loading_label.pack_forget()

    def download_data(self):
        ticker = self.ticker_entry.get()
        start_date = self.start_date_entry.get()
        end_date = self.end_date_entry.get()
        base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        my_data_path = os.path.join(base_dir, "my_data")
        os.makedirs(my_data_path, exist_ok=True)
        output_file = os.path.join(my_data_path, self.output_file_entry.get())

        interval = self.interval_entry.get()
        overwrite = self.overwrite_var.get()

        selected_columns = ["Open Price", "High Price", "Low Price", "Close Price", "Volume"]
        selected_indicators = [f for f, v in self.indicator_vars.items() if v.get()]

        if not all([ticker, start_date, end_date, output_file]):
            self.status_label.configure(text="All fields are required!", text_color="red")
            return

        self.loading_label.pack()
        self.root.update()

        def thread_fn():
            success, msg = download_asset_data(
                ticker, start_date, end_date, output_file,
                interval=interval, overwrite=overwrite,
                selected_columns=selected_columns,
                indicators=selected_indicators
            )
            self.root.after(0, lambda: self.update_download_status(success, msg))

        threading.Thread(target=thread_fn).start()

    def update_download_status(self, success, msg):
        self.loading_label.pack_forget()
        self.status_label.configure(text=msg, text_color="green" if success else "red")

    def open_ticker_browser(self):
        TickerBrowser(self.root, self.ticker_entry)

    def open_indicator_browser(self):
        IndicatorBrowser(self.root, self.indicator_vars)
