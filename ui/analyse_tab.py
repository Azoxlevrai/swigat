import customtkinter as ctk
from tkinter import filedialog
import os
import pandas as pd
from backend.graph import plot_graph, plot_json_actions, read_rsist_file


class AnalyseTab(ctk.CTkFrame):
    def __init__(self, parent):
        super().__init__(parent)
        self.graph_frame_count = 0
        self.pack(fill="both", expand=True)
        self.init_ui()

    def init_ui(self):
        ctk.CTkButton(self, text="Select File(s)", command=self.select_file).pack(pady=10)

    # -------------------------------------------------------------------------
    # --------------------------- FILE SELECTION ------------------------------
    # -------------------------------------------------------------------------
    def select_file(self):
        base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        my_data_path = os.path.join(base_dir, "my_data")
        file_paths = filedialog.askopenfilenames(
            initialdir=my_data_path,
            title="Select Data File(s)",
            filetypes=(
                ("Data Files", "*.csv *.rsist"),
                ("CSV Files", "*.csv"),
                ("RSIST Files", "*.rsist"),
                ("All Files", "*.*"),
            ),
        )
        for fp in file_paths:
            if fp:
                ext = os.path.splitext(fp)[1].lower()
                if ext == ".csv":
                    df = pd.read_csv(fp)
                    if "Price" in df.columns:
                        price_img = plot_graph(fp, ["Price"])
                    else:
                        price_img = None
                    self.create_graph_frame(fp, df, price_img)
                elif ext == ".rsist":
                    self.create_rsist_graph_frame(fp)

    # -------------------------------------------------------------------------
    # ----------------------------- CSV GRAPHS -------------------------------
    # -------------------------------------------------------------------------
    def create_graph_frame(self, fp, df, img):
        offset = 30 * self.graph_frame_count
        frame = ctk.CTkFrame(self, corner_radius=8)
        frame.configure(fg_color="white")
        frame.place(x=50 + offset, y=50 + offset)

        # CSV name
        ctk.CTkLabel(
            frame, text=os.path.basename(fp), font=("Arial", 10, "bold"), text_color="black"
        ).pack(pady=2)

        # Store frame info
        frame.file_path = fp
        frame.df = df
        frame.variables = ["Price"] if img else []
        frame.img_label = None

        # Graph image or placeholder
        if img:
            lbl = ctk.CTkLabel(frame, image=img, text="")
            lbl.image = img
            lbl.pack(pady=5)
            frame.img_label = lbl
        else:
            lbl = ctk.CTkLabel(frame, text="No Price column found", text_color="black")
            lbl.pack(pady=20)
            frame.img_label = lbl

        # Buttons
        ctk.CTkButton(
            frame, text="Add Graph",
            command=lambda: self.open_column_selector(frame, new_graph=True)
        ).pack(pady=5)

        ctk.CTkButton(
            frame, text="Modify Graph",
            command=lambda: self.open_column_selector(frame, new_graph=False)
        ).pack(pady=5)

        ctk.CTkButton(frame, text="Close", command=frame.destroy).pack(pady=5)

        # Enable dragging + resizing
        self.make_draggable(frame)
        self.make_resizable(frame)
        self.graph_frame_count += 1

    # -------------------------------------------------------------------------
    # ---------------------------- RSIST GRAPHS -------------------------------
    # -------------------------------------------------------------------------
    def create_rsist_graph_frame(self, fp):
        rsist_blocks = read_rsist_file(fp)
        if not rsist_blocks:
            return
        # show only first CSV block initially
        self._show_rsist_block(fp, rsist_blocks, 0)

    def _show_rsist_block(self, fp, blocks, index):
        block = blocks[index]
        offset = 30 * self.graph_frame_count
        frame = ctk.CTkFrame(self, corner_radius=8)
        frame.configure(fg_color="white")
        frame.place(x=50 + offset, y=50 + offset)

        # CSV name
        ctk.CTkLabel(
            frame, text=block["csv_name"], font=("Arial", 10, "bold"), text_color="black"
        ).pack(pady=2)

        # Container for graph + variables
        content_frame = ctk.CTkFrame(frame, fg_color="white")
        content_frame.pack(fill="both", expand=True, padx=10, pady=5)

        # Graph
        graph_frame = ctk.CTkFrame(content_frame, fg_color="white")
        graph_frame.pack(side="left", fill="both", expand=True, padx=(0, 10))
        plot_json_actions(graph_frame, prices=block["prices"], actions=block["actions"],
                          title=f"{block['csv_name']}")

        # Variables
        vars_frame = ctk.CTkFrame(content_frame, fg_color="white")
        vars_frame.pack(side="right", fill="y", padx=10)
        if block["variables"]:
            for k, v in block["variables"].items():
                text = f"{k}: {v if v is not None else 'N/A'}"
                ctk.CTkLabel(vars_frame, text=text, text_color="black", anchor="w").pack(anchor="w", pady=1)

        # Buttons
        btn_frame = ctk.CTkFrame(frame, fg_color="white")
        btn_frame.pack(pady=5)
        if len(blocks) > 1:
            ctk.CTkButton(
                btn_frame, text="Add Graph",
                command=lambda: self._open_rsist_selector(fp, blocks)
            ).pack(side="left", padx=5)
        ctk.CTkButton(btn_frame, text="Close", command=frame.destroy).pack(side="left", padx=5)

        # Enable dragging + resizing
        self.make_draggable(frame)
        self.make_resizable(frame)
        self.graph_frame_count += 1

    def _open_rsist_selector(self, fp, blocks):
        popup = ctk.CTkToplevel(self)
        popup.title("Select RSIST CSV")
        popup.geometry(
            "300x150+{}+{}".format(
                self.winfo_screenwidth() // 2 - 150, self.winfo_screenheight() // 2 - 75
            )
        )
        
        # --- MODIFIED ---
        popup.transient(self)  # Keep popup on top
        popup.focus_set()  # Give focus to the popup

        # Define a function to bind FocusOut
        def bind_focus_out(event=None):
            # Check if popup still exists before binding
            if popup.winfo_exists():
                popup.bind("<FocusOut>", lambda e: popup.destroy())
        
        # Schedule the binding after 100ms
        popup.after(100, bind_focus_out)
        # ----------------

        names = [b["csv_name"] for b in blocks]
        selected = ctk.StringVar()
        combo = ctk.CTkComboBox(popup, values=names, variable=selected)
        combo.pack(pady=10)

        def confirm():
            name = selected.get()
            for i, b in enumerate(blocks):
                if b["csv_name"] == name:
                    self._show_rsist_block(fp, blocks, i)
                    break
            popup.destroy()

        ctk.CTkButton(popup, text="Confirm", command=confirm).pack(pady=10)

    # -------------------------------------------------------------------------
    # --------------------------- UTILITIES ----------------------------------
    # -------------------------------------------------------------------------
    def open_column_selector(self, frame, new_graph=False):
        popup = ctk.CTkToplevel(self)
        popup.title("Select Variable")
        popup.geometry(
            "300x150+{}+{}".format(
                self.winfo_screenwidth() // 2 - 150, self.winfo_screenheight() // 2 - 75
            )
        )
        
        # --- MODIFIED ---
        popup.transient(self)  # Keep popup on top
        popup.focus_set()  # Give focus to the popup

        # Define a function to bind FocusOut
        def bind_focus_out(event=None):
             # Check if popup still exists before binding
            if popup.winfo_exists():
                popup.bind("<FocusOut>", lambda e: popup.destroy())
        
        # Schedule the binding after 100ms
        popup.after(100, bind_focus_out)
        # ----------------

        ctk.CTkLabel(popup, text="Choose a variable to plot:").pack(pady=10)
        cols = [c for c in frame.df.columns if c != "Date"]
        selected = ctk.StringVar()
        combo = ctk.CTkComboBox(popup, values=cols, variable=selected)
        combo.pack(pady=5)

        def confirm():
            col = selected.get()
            if not col:
                popup.destroy()
                return

            if new_graph:
                img = plot_graph(frame.file_path, [col])
                self.create_graph_frame(frame.file_path, frame.df, img)
            else:
                if col not in frame.variables:
                    frame.variables.append(col)
                img = plot_graph(frame.file_path, frame.variables)
                if frame.img_label:
                    frame.img_label.destroy()
                lbl = ctk.CTkLabel(frame, image=img, text="")
                lbl.image = img
                lbl.pack(pady=5)
                frame.img_label = lbl
            popup.destroy()

        ctk.CTkButton(popup, text="Confirm", command=confirm).pack(pady=10)

    def make_draggable(self, widget):
        def start(e):
            widget._drag_start_x = e.x
            widget._drag_start_y = e.y

        def drag(e):
            x = widget.winfo_x() - widget._drag_start_x + e.x
            y = widget.winfo_y() - widget._drag_start_y + e.y
            widget.place(x=x, y=y)

        widget.bind("<Button-1>", start)
        widget.bind("<B1-Motion>", drag)

    def make_resizable(self, widget):
        # This is a placeholder. A real implementation would be more complex,
        # often requiring a grip handle and binding to <B1-Motion>
        # For simplicity, we'll just add a small grip area
        grip = ctk.CTkLabel(widget, text=":::", cursor="bottom_right_corner")
        grip.place(relx=1.0, rely=1.0, anchor="se")

        def start_resize(e):
            widget._resize_start_x = e.x_root
            widget._resize_start_y = e.y_root
            widget._resize_start_width = widget.winfo_width()
            widget._resize_start_height = widget.winfo_height()

        def do_resize(e):
            dx = e.x_root - widget._resize_start_x
            dy = e.y_root - widget._resize_start_y
            new_width = widget._resize_start_width + dx
            new_height = widget._resize_start_height + dy
            
            # Add minimum size constraint
            if new_width > 100 and new_height > 100:
                widget.configure(width=new_width, height=new_height)

        grip.bind("<Button-1>", start_resize)
        grip.bind("<B1-Motion>", do_resize)