import customtkinter as ctk
import inspect
from backend import indicator 


class IndicatorBrowser(ctk.CTkToplevel):
    def __init__(self, parent, indicator_vars):
        super().__init__(parent)
        self.title("Select Indicators")
        self.geometry("400x500")

        self.indicator_vars = indicator_vars

        # --- Scrollable Frame Setup (equivalent to ttk.Frame + Canvas + Scrollbar) ---
        container = ctk.CTkFrame(self)
        container.pack(fill="both", expand=True)

        self.scrollable_frame = ctk.CTkScrollableFrame(container)
        self.scrollable_frame.pack(fill="both", expand=True, padx=10, pady=10)

        # --- Auto-discover indicators (same as original) ---
        indicator_funcs = [
            name.replace("calc_", "").upper()
            for name, obj in inspect.getmembers(indicator, inspect.isfunction)
            if name.startswith("calc_")
        ]

        # --- Remove duplicates & sort alphabetically ---
        indicator_funcs = sorted(set(indicator_funcs))

        # --- Generate checkboxes (same loop as before) ---
        for ind in indicator_funcs:
            var = self.indicator_vars.get(ind, ctk.BooleanVar(value=False))
            self.indicator_vars[ind] = var
            ctk.CTkCheckBox(self.scrollable_frame, text=ind, variable=var).pack(anchor="w", padx=10, pady=2)

        # --- Confirm button (same command as before) ---
        ctk.CTkButton(self, text="Confirm", command=self.destroy).pack(pady=10)
