import customtkinter as ctk


class TickerBrowser(ctk.CTkToplevel):
    def __init__(self, root, ticker_entry):
        super().__init__(root)
        self.title("Browse Tickers")
        self.geometry("400x500")
        self.ticker_entry = ticker_entry

        # Search box
        self.search_entry = ctk.CTkEntry(self, placeholder_text="Search tickers...")
        self.search_entry.pack(pady=10, padx=10, fill="x")
        self.search_entry.bind("<KeyRelease>", lambda e: self.filter_tickers(self.search_entry.get()))

        # Listbox (simulated with CTkTextbox)
        self.ticker_textbox = ctk.CTkTextbox(self, height=350)
        self.ticker_textbox.pack(pady=10, padx=10, fill="both", expand=True)
        self.ticker_textbox.bind("<Double-Button-1>", self.select_ticker)

        self.populate_ticker_list()

        # Buttons
        ctk.CTkButton(self, text="Select Ticker", command=self.select_ticker).pack(pady=10)
        ctk.CTkButton(self, text="Close", command=self.destroy).pack(pady=5)

    def populate_ticker_list(self):
        self.tickers = [
            "AAPL", "MSFT", "GOOGL", "AMZN", "TSLA", "META", "NVDA", "JPM", "V", "WMT",
            "SPY", "QQQ", "DIA", "IWM", "GLD", "SLV", "USO", "TLT", "BND", "VTI",
            "BTC-USD", "ETH-USD", "BNB-USD", "SOL-USD", "ADA-USD", "XRP-USD", "DOGE-USD", "DOT-USD"
        ]
        self.display_tickers(self.tickers)

    def display_tickers(self, tickers):
        self.ticker_textbox.configure(state="normal")
        self.ticker_textbox.delete("1.0", "end")
        for t in tickers:
            self.ticker_textbox.insert("end", f"{t}\n")
        self.ticker_textbox.configure(state="disabled")

    def filter_tickers(self, term):
        filtered = [t for t in self.tickers if term.lower() in t.lower()]
        self.display_tickers(filtered)

    def select_ticker(self, event=None):
        try:
            # Get clicked line number
            index = int(self.ticker_textbox.index("@%s,%s linestart" % (event.x, event.y)).split('.')[0]) - 1
            selected = self.tickers[index]
        except Exception:
            return
        self.ticker_entry.delete(0, "end")
        self.ticker_entry.insert(0, selected)
        self.destroy()
