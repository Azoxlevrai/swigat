# ui/home_tab.py
import customtkinter as ctk


class HomeBackground:
    def __init__(self, parent, root):
        """
        Home tab background and welcome text.
        Provides a simple colored background with a centered title.
        """
        self.parent = parent
        self.root = root

        self.bg_label = None
        self.welcome_label = None
        self.last_width = 0
        self.last_height = 0
        self.resize_id = None

        # ✅ Defer initialization until parent has a real size
        self.root.after(50, self._initialize_background)

    def _initialize_background(self):
        """Wait until parent has a proper size, then set up background."""
        width = self.parent.winfo_width()
        height = self.parent.winfo_height()
        if width == 0 or height == 0:
            # Try again later if layout is not ready
            self.root.after(50, self._initialize_background)
            return

        self.last_width = width
        self.last_height = height

        # ✅ Create a full-size background color
        self.bg_label = ctk.CTkLabel(
            self.parent,
            text="",
            fg_color="#111418"  # dark slate background
        )
        self.bg_label.place(x=0, y=0, relwidth=1, relheight=1)

        # ✅ Add a centered welcome label
        self.welcome_label = ctk.CTkLabel(
            self.parent,
            text="Welcome to SWIGAT",
            font=("Arial", 36, "bold"),
            text_color="#00BFFF"
        )
        self.welcome_label.place(relx=0.5, rely=0.45, anchor="center")

        # Optional subtitle or instructions
        subtitle = ctk.CTkLabel(
            self.parent,
            text="Start by downloading data or creating a simulation.",
            font=("Arial", 16),
            text_color="#CCCCCC"
        )
        subtitle.place(relx=0.5, rely=0.55, anchor="center")

        # Bind resize handler for responsive layout
        self.parent.bind("<Configure>", self.on_resize)

    def on_resize(self, event):
        """Handle dynamic resizing for responsive visuals."""
        if self.resize_id:
            self.root.after_cancel(self.resize_id)

        # Only trigger logic if dimensions changed significantly
        if abs(event.width - self.last_width) > 5 or abs(event.height - self.last_height) > 5:
            self.last_width = event.width
            self.last_height = event.height

            # Example: reposition welcome label dynamically
            if self.welcome_label:
                self.welcome_label.place(relx=0.5, rely=0.45, anchor="center")

            self.resize_id = self.root.after(100, lambda: None)
