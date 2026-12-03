# Main.py
import customtkinter as ctk
from ui.download_tab import DownloadTab
from ui.analyse_tab import AnalyseTab
from ui.simulation_tab import SimulationTab
from ui.home_tab import HomeBackground
import sys
import matplotlib
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg


class App(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title("Swigat")
        ctk.set_appearance_mode("dark")
        ctk.set_default_color_theme("blue")

        # Window sizing
        screen_width = self.winfo_screenwidth()
        screen_height = self.winfo_screenheight()
        window_width = 1920
        window_height = 1080
        x = (screen_width // 2) - (window_width // 2)
        y = (screen_height // 2) - (window_height // 2)
        self.geometry(f"{window_width}x{window_height}+{x}+{y}")

        # Toggle button (hamburger) for menu
        self.toggle_button = ctk.CTkButton(
            self,
            text="☰",
            width=40,
            height=40,
            command=self.toggle_menu
        )
        self.toggle_button.place(x=10, y=10)

        # Sidebar menu (initially hidden)
        self.left_frame = ctk.CTkFrame(self, width=200, fg_color="gray20")
        self.left_frame.place(x=0, y=0, relheight=1)

        # Close button inside the menu
        self.close_button = ctk.CTkButton(
            self.left_frame,
            text="×",
            width=40,
            height=30,
            command=self.toggle_menu
        )
        self.close_button.pack(anchor="ne", padx=5, pady=5)

        # Sidebar buttons
        self.home_button = ctk.CTkButton(
            self.left_frame, text="Home", width=200, height=40,
            fg_color="gray20", hover_color="gray30", anchor="w",
            command=lambda: self.show_tab("home")
        )
        self.home_button.pack(fill="x", pady=0)

        self.download_button = ctk.CTkButton(
            self.left_frame, text="Download Data", width=200, height=40,
            fg_color="gray20", hover_color="gray30", anchor="w",
            command=lambda: self.show_tab("download")
        )
        self.download_button.pack(fill="x", pady=0)

        self.analyse_button = ctk.CTkButton(
            self.left_frame, text="Analyse", width=200, height=40,
            fg_color="gray20", hover_color="gray30", anchor="w",
            command=lambda: self.show_tab("analyse")
        )
        self.analyse_button.pack(fill="x", pady=0)

        self.simulation_button = ctk.CTkButton(
            self.left_frame, text="Simulation", width=200, height=40,
            fg_color="gray20", hover_color="gray30", anchor="w",
            command=lambda: self.show_tab("simulation")
        )
        self.simulation_button.pack(fill="x", pady=0)

        # Content area (right side)
        self.right_frame = ctk.CTkFrame(self, fg_color="gray15")
        self.right_frame.place(relx=0, rely=0, relwidth=1, relheight=1)

        # Initialize tab frames with your actual imported tabs
        self.home_tab = ctk.CTkFrame(self.right_frame)
        self.download_tab = DownloadTab(self.right_frame, self)
        self.analyse_tab = AnalyseTab(self.right_frame)
        self.simulation_tab = SimulationTab(self.right_frame, self)
        self.home_bg = HomeBackground(self.home_tab, self)

        # Place all tab frames
        for tab in [self.home_tab, self.download_tab, self.analyse_tab, self.simulation_tab]:
            tab.place(relx=0, rely=0, relwidth=1, relheight=1)

        # Show home tab by default
        self.show_tab("home")

        # Hide the menu initially
        self.left_frame.place_forget()
        self.toggle_button.lift()

        # Graph frame counter (retained from your code)
        self.graph_frame_count = 0

    def show_tab(self, tab_name):
        # Hide all
        for tab in [self.home_tab, self.download_tab, self.analyse_tab, self.simulation_tab]:
            tab.place_forget()
        # Show selected
        if tab_name == "home":
            self.home_tab.place(relx=0, rely=0, relwidth=1, relheight=1)
        elif tab_name == "download":
            self.download_tab.place(relx=0, rely=0, relwidth=1, relheight=1)
        elif tab_name == "analyse":
            self.analyse_tab.place(relx=0, rely=0, relwidth=1, relheight=1)
        elif tab_name == "simulation":
            self.simulation_tab.place(relx=0, rely=0, relwidth=1, relheight=1)

    def toggle_menu(self):
        if self.left_frame.winfo_ismapped():
            self.left_frame.place_forget()
            self.right_frame.place(relx=0, rely=0, relwidth=1, relheight=1)
            self.toggle_button.place(x=10, y=10)
        else:
            self.left_frame.place(relx=0, rely=0, relwidth=0.1, relheight=1)
            self.right_frame.place(relx=0.1, rely=0, relwidth=0.9, relheight=1)
            self.toggle_button.place_forget()

if __name__ == "__main__":
    # Disable DPI auto-checking (prevents background scaling thread)
    try:
        ctk.deactivate_automatic_dpi_awareness()
    except Exception:
        pass

    app = App()

    def safe_exit():
        """Completely stop background callbacks and safely close the app."""
        try:
            # Cancel all tkinter 'after' callbacks
            after_ids = app.tk.eval('after info').split()
            for after_id in after_ids:
                try:
                    app.after_cancel(after_id)
                except Exception:
                    pass
        except Exception:
            pass

        try:
            # Destroy all Matplotlib canvases
            for widget in app.winfo_children():
                _destroy_canvases_recursive(widget)
        except Exception:
            pass

        try:
            # Close all open Matplotlib figures
            matplotlib.pyplot.close('all')
        except Exception:
            pass

        try:
            app.quit()   # stop mainloop
        except Exception:
            pass

        try:
            app.destroy()
        except Exception:
            pass

        sys.exit(0)

    def _destroy_canvases_recursive(widget):
        """Recursively destroy any Matplotlib canvases inside frames."""
        try:
            if isinstance(widget, FigureCanvasTkAgg):
                widget.get_tk_widget().destroy()
            elif hasattr(widget, "winfo_children"):
                for child in widget.winfo_children():
                    _destroy_canvases_recursive(child)
        except Exception:
            pass

    app.protocol("WM_DELETE_WINDOW", safe_exit)
    app.mainloop()