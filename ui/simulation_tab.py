# ui/simulation_tab.py
import sys
import os
import re
import numpy as np
import pandas as pd
import threading
import time
from PIL import Image 

# ensure project root in path
project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if project_root not in sys.path:
    sys.path.insert(0, project_root)

import customtkinter as ctk
from tkinter import Menu, filedialog, messagebox, ttk 
from backend import simulation  # simulation backend
from backend.block_logic import VariableStore, PythonTranslator, SimulationDataStore 
from backend.ide_style import SyntaxHighlighter  
# --- IMPORT UPDATED FILE TREE ---
from ui.FileTree import FileTree 
# --- IMPORT EXCEL EXPORTER (New File) ---
from backend.export_to_excel import export_simulation_to_excel

from openpyxl import Workbook
from openpyxl.utils.dataframe import dataframe_to_rows

class SimulationTab(ctk.CTkFrame):
    
    # Constantes pour le zoom
    EDITOR_FONT_NAME = "Courier New"
    DEFAULT_FONT_SIZE = 11
    MIN_FONT_SIZE = 8
    MAX_FONT_SIZE = 30
    ZOOM_STEP = 1
    
    def __init__(self, notebook, root):
        super().__init__(notebook)
        self.pack(fill="both", expand=True)  
        self.root = root

        # bookkeeping
        self.variable_names = set()
        self.variable_auto_blocks = {}
        self.file_columns = {}
        
        # Chain management
        self.chains = []
        self.selected_chain_data = None
        self.chain_id_counter = 0

        # Variable store (backend) for Blocks
        self.var_store = VariableStore.get_instance()
        
        # Simulation Data Store (backend) for Python strategy
        self.data_store = SimulationDataStore() 

        # last results containers
        self.last_results = {}
        self.last_numeric_stats = {}
        
        # Editor mode state
        self.editor_mode = "block" # 'block' or 'code'
        self.syntax_highlighter = None 
        self.current_file_path = None 
        self.save_status_job = None 
        
        # --- Stocke le chemin du dossier de projet ouvert ---
        self.current_project_root = None 
        
        # --- Gestion de la taille de police pour le zoom ---
        self.editor_font_size = self.DEFAULT_FONT_SIZE
        
        # --- Progress Window State (Modified for Overlay) ---
        self.overlay_frame = None
        self.progress_bar = None
        self.progress_label = None
        self.cancellation_requested = False
        
        # --- Load Save Icon ---
        self.save_icon = None
        try:
            icon_path = os.path.join(project_root, "images", "save.png")
            if os.path.exists(icon_path):
                self.save_icon = ctk.CTkImage(Image.open(icon_path), size=(20, 20))
            else:
                pass
        except Exception as e:
            print(f"Error loading save_icon: {e}")
        
        # --- Configure ttk.Treeview style to match CustomTkinter ---
        self.style = ttk.Style()
        self.style.theme_use("default") 
        
        # Get theme colors
        bg_color = self.root._apply_appearance_mode(ctk.ThemeManager.theme["CTkFrame"]["fg_color"][1])
        text_color = self.root._apply_appearance_mode(ctk.ThemeManager.theme["CTkLabel"]["text_color"][1])
        selected_color = self.root._apply_appearance_mode(ctk.ThemeManager.theme["CTkButton"]["fg_color"][1])
        selected_text_color = self.root._apply_appearance_mode(ctk.ThemeManager.theme["CTkButton"]["text_color"][1])

        self.style.configure("Treeview", 
                             background=bg_color, 
                             foreground=text_color, 
                             fieldbackground=bg_color, 
                             borderwidth=0,
                             rowheight=25) 
        self.style.map("Treeview", 
                       background=[("selected", selected_color)],
                       foreground=[("selected", selected_text_color)])
        self.style.layout("Treeview", [('Treeview.treearea', {'sticky': 'nswe'})]) 

        # Call the layout initializer
        self.init_simulation_tab_layout()

    # ----------------- UI Initialization -----------------
    
    def init_simulation_tab_layout(self):
        """Initializes the main grid layout for the simulation tab."""
        self.grid_rowconfigure(0, weight=1)  # Top row (Files, Console)
        self.grid_rowconfigure(1, weight=6)  # Bottom row (Info, Editor) - More space
        self.grid_columnconfigure(0, weight=0, minsize=200) # Left col fixed ~200px
        self.grid_columnconfigure(1, weight=1) # Right col takes remaining space

        self.create_file_panel()
        self.create_console_panel()
        self.create_info_panel()
        self.create_editor_panel()
        
        self.switch_editor_mode(self.editor_mode)

    def create_file_panel(self):
        """Top-left panel: File loading, fund settings, and file list."""
        panel = ctk.CTkFrame(self)
        panel.grid(row=0, column=0, padx=(10, 5), pady=(10, 5), sticky="nsew")
        
        panel.grid_rowconfigure(2, weight=1) 
        panel.grid_columnconfigure(0, weight=1)
        
        header_frame = ctk.CTkFrame(panel, fg_color="transparent")
        header_frame.grid(row=0, column=0, pady=(5,10), sticky="ew", padx=10)
        
        ctk.CTkLabel(header_frame, text="Files", font=("Arial", 12, "bold")).pack(side="left")
        ctk.CTkButton(header_frame, text="Load File(s)", command=self.select_simulation_file, width=80).pack(side="right")

        funds_frame = ctk.CTkFrame(panel)
        funds_frame.grid(row=1, column=0, sticky="ew", padx=10, pady=5)

        ctk.CTkLabel(funds_frame, text="Funds:").pack(side="left", padx=5)
        
        self.initial_funds_entry = ctk.CTkEntry(funds_frame)
        self.initial_funds_entry.insert(0, "10000")
        self.initial_funds_entry.pack(side="left", padx=5, fill="x", expand=True)

        self.allocation_mode = ctk.StringVar(value="per_file") 
        
        self.simulation_files_frame = ctk.CTkScrollableFrame(panel, label_text="Loaded CSV Files")
        self.simulation_files_frame.grid(row=2, column=0, sticky="nsew", padx=10, pady=(5, 10))

    def create_console_panel(self):
        """Top-right panel: Console output."""
        panel = ctk.CTkFrame(self)
        panel.grid(row=0, column=1, padx=(5, 10), pady=(10, 5), sticky="nsew")
        panel.grid_rowconfigure(1, weight=1) 
        panel.grid_columnconfigure(0, weight=1)
        
        button_frame = ctk.CTkFrame(panel, fg_color="transparent")
        button_frame.grid(row=0, column=0, sticky="ew", padx=10, pady=(5,0))
        
        ctk.CTkButton(button_frame, text="Save Result", command=self.save_simulation_result, width=100).pack(side="right", padx=5)
        ctk.CTkButton(button_frame, text="Run Simulation", command=self.run_simulation, width=100).pack(side="right", padx=5)
        
        self.simulation_output = ctk.CTkTextbox(panel, height=100)
        self.simulation_output.grid(row=1, column=0, sticky="nsew", padx=10, pady=(5, 10))

    def create_info_panel(self):
        """Bottom-left panel: Contextual info (Blocks or Python File Explorer)."""
        self.info_panel = ctk.CTkFrame(self)
        self.info_panel.grid(row=1, column=0, padx=(10, 5), pady=(5, 10), sticky="nsew")
        self.info_panel.grid_rowconfigure(0, weight=1)
        self.info_panel.grid_columnconfigure(0, weight=1)

        self.block_selector = ctk.CTkScrollableFrame(self.info_panel, label_text="Blocks")
        self.block_selector.grid_columnconfigure(0, weight=1)
        
        self.block_categories = {}

        self.actions_frame = self.add_category("Actions")
        self.operations_frame = self.add_category("Operations")
        self.comparisons_frame = self.add_category("Comparisons")
        self.conditions_frame = self.add_category("Conditions")
        self.variables_frame = self.add_category("Variables")

        def add_block_btn(parent, text, color):
             ctk.CTkButton(parent, text=text, fg_color=color, width=130, height=30,
                          text_color="black",
                          command=lambda t=text, c=color: self.add_block_to_selected_chain(t, c)).pack(pady=2, padx=5)

        for name, color in [("BUY", "green"), ("SELL", "red"), ("BUY-X", "green"), ("SELL-X", "red"), ("-->", "gray")]:
            add_block_btn(self.actions_frame, name, color)

        for op, color in [("+", "lightblue"), ("-", "lightblue"), ("/", "lightblue"), ("*", "lightblue"), ("(", "lightgray"), (")", "lightgray")]:
             add_block_btn(self.operations_frame, op, color)

        for comp in ["<", ">", "=", "!="]:
             add_block_btn(self.comparisons_frame, comp, "lightblue")

        for cond, color in [("IF", "yellow"), ("AND", "orange"), ("OR", "orange")]:
             add_block_btn(self.conditions_frame, cond, color)

        ctk.CTkButton(self.variables_frame, text="New Variable", width=130, height=30, 
                      command=self.create_variable_block_dialog).pack(pady=2, padx=5)
                      
        # --- NEW PREVIOUS VALUE BUTTON ---
        ctk.CTkButton(self.variables_frame, text="Previous value", width=130, height=30,
                      fg_color="#5B2C6F", hover_color="#6C3483",
                      command=self.create_previous_value_dialog).pack(pady=2, padx=5)
        # ---------------------------------

        # --- Python File Explorer Setup ---
        self.python_file_explorer = ctk.CTkFrame(self.info_panel)
        self.python_file_explorer.grid_rowconfigure(2, weight=1) 
        self.python_file_explorer.grid_columnconfigure(0, weight=1) 

        # Header frame for Open Folder 
        button_header_frame = ctk.CTkFrame(self.python_file_explorer, fg_color="transparent")
        button_header_frame.grid(row=0, column=0, padx=10, pady=(10, 5), sticky="ew")
        button_header_frame.grid_columnconfigure(0, weight=1) 

        open_folder_btn = ctk.CTkButton(button_header_frame, text="Open Folder", command=self.open_folder_dialog, height=28)
        open_folder_btn.grid(row=0, column=0, sticky="ew")
        
        self.main_sim_button = ctk.CTkButton(
            self.python_file_explorer,
            text="main_simulation.py",
            fg_color="transparent",
            hover_color=self.root._apply_appearance_mode(ctk.ThemeManager.theme["CTkFrame"]["fg_color"][0]),
            anchor="w",
            height=28,
            command=self.on_main_sim_click
        )
        self.main_sim_button.grid(row=1, column=0, sticky="ew", padx=10, pady=(0, 5))

        # --- NEW FILE TREE IMPLEMENTATION ---
        # Replaces the previous manual Treeview with the robust FileTree component
        self.file_tree = FileTree(
            self.python_file_explorer,
            on_file_open=self.load_content_into_editor,
            on_run_simulation=self.run_single_file_simulation
        )
        self.file_tree.grid(row=2, column=0, sticky="nsew", padx=10, pady=(5, 10))
        
        self.block_selector.grid(row=0, column=0, sticky="nsew")

    def create_editor_panel(self):
        """Bottom-right panel: Main editor (Block Chains or Python Code)."""
        panel = ctk.CTkFrame(self)
        panel.grid(row=1, column=1, padx=(5, 10), pady=(5, 10), sticky="nsew")
        
        panel.grid_rowconfigure(1, weight=1)
        panel.grid_columnconfigure(0, weight=1)
        
        toggle_frame = ctk.CTkFrame(panel, fg_color="transparent")
        toggle_frame.grid(row=0, column=0, sticky="ew", padx=10, pady=(5,0))
        
        # CHANGED: "Python" -> "Code"
        self.editor_toggle = ctk.CTkSegmentedButton(
            toggle_frame,
            values=["Block", "Code"],
            command=self.switch_editor_mode
        )
        self.editor_toggle.set("Block")
        self.editor_toggle.pack(side="left")

        # --- Button Save (icon) ---
        self.save_file_btn = ctk.CTkButton(
            toggle_frame,
            text="", 
            image=self.save_icon,
            command=self.save_current_file,
            width=28,
            height=28,
            fg_color="transparent",
            hover_color=self.root._apply_appearance_mode(ctk.ThemeManager.theme["CTkFrame"]["fg_color"][0]) 
        )
        if self.save_icon is None:
            self.save_file_btn.configure(text="S", width=28) 

        self.save_status_label = ctk.CTkLabel(toggle_frame, text="", width=60, anchor="w")

        self.new_chain_btn = ctk.CTkButton(toggle_frame, text="+ New Chain", 
                                           fg_color="#27AE60", hover_color="#2ECC71", # Green
                                           width=100, height=24,
                                           command=self.create_new_chain)

        self.delete_chain_btn = ctk.CTkButton(toggle_frame, text="Delete Chain",
                                             fg_color="#C0392B", hover_color="#E74C3C", # Red
                                             width=100, height=24,
                                             command=self.prompt_delete_chain)

        self.chain_container = ctk.CTkScrollableFrame(panel, label_text="Logic Chains")
        self.chain_container.grid(row=1, column=0, sticky="nsew", padx=10, pady=(5,10))
        
        self.code_input_frame = ctk.CTkFrame(panel)
        self.code_input_frame.grid(row=1, column=0, sticky="nsew") 
        
        self.code_input_frame.grid_rowconfigure(0, weight=1)
        self.code_input_frame.grid_columnconfigure(0, weight=1)

        self.v_scrollbar = ctk.CTkScrollbar(self.code_input_frame, orientation="vertical")
        self.v_scrollbar.grid(row=0, column=1, sticky="ns") 

        self.code_input = ctk.CTkTextbox(
            self.code_input_frame, 
            fg_color="#2e2e2e", 
            text_color="white", 
            font=(self.EDITOR_FONT_NAME, self.editor_font_size),
            undo=True,
            wrap="none", 
            yscrollcommand=self.v_scrollbar.set 
        )
        self.code_input.grid(row=0, column=0, sticky="nsew")
        
        self.v_scrollbar.configure(command=self.code_input.yview)
        
        self.syntax_highlighter = SyntaxHighlighter(self.code_input)
        
        # Bindings
        self.code_input.bind("<KeyRelease>", self.on_code_input_keyrelease)
        self.code_input.bind("<Tab>", self.handle_tab_key)
        self.code_input.bind("<Return>", self.handle_enter_key)
        self.code_input.bind("<KeyPress>", self.handle_auto_pair) 
        
        # --- Bind Zoom ---
        self.code_input.bind("<Control-MouseWheel>", self.handle_zoom)
        self.code_input.bind("<Control-Button-4>", lambda e: self.handle_zoom(e, direction=1))
        self.code_input.bind("<Control-Button-5>", lambda e: self.handle_zoom(e, direction=-1))
        
        # --- Bind Undo/Redo/Save actions ---
        self.code_input.bind("<Control-z>", self.on_undo)
        self.code_input.bind("<Control-Shift-z>", self.on_redo)
        self.code_input.bind("<Control-Shift-S>", self.save_current_file)
        self.root.bind("<Control-s>", self.save_current_file)

    # ----------------- UI Logic -----------------

    def handle_zoom(self, event, direction=None):
        """Zooms the text editor in or out by changing the font size."""
        # CHANGED: "python" -> "code"
        if self.editor_mode != "code":
            return "break"

        if direction is None:
            if event.delta > 0:
                direction = 1
            elif event.delta < 0:
                direction = -1
            else:
                return "break" 
        
        new_size = self.editor_font_size + (direction * self.ZOOM_STEP)
        
        if self.MIN_FONT_SIZE <= new_size <= self.MAX_FONT_SIZE:
            self.editor_font_size = new_size
            new_font = (self.EDITOR_FONT_NAME, self.editor_font_size)
            self.code_input.configure(font=new_font)
            self.on_code_input_keyrelease() 

        return "break" 

    def handle_tab_key(self, event):
        """Inserts 4 spaces instead of a tab character for Python standard indentation."""
        try:
            if self.code_input.tag_ranges("sel"):
                start, end = self.code_input.tag_ranges("sel")
                start_line = start.split('.')[0]
                end_line = end.split('.')[0]
                
                if end.split('.')[-1] != '0':
                    end_line_num = int(end_line)
                else:
                    end_line_num = int(end_line) - 1
                
                start_line_num = int(start_line)
                
                for i in range(start_line_num, end_line_num + 1):
                    line_start = f"{i}.0"
                    self.code_input.insert(line_start, "    ") 
                    
                self.code_input.tag_remove("sel", "1.0", ctk.END)
                new_start = self.code_input.index(f"{start_line}.0 + 4c")
                new_end = self.code_input.index(f"{end_line_num+1}.0")
                self.code_input.tag_add("sel", new_start, new_end)

            else:
                self.code_input.insert(ctk.INSERT, "    ") 
        except Exception as e:
            print(f"Error handling tab: {e}")
            
        return "break" 

    def handle_enter_key(self, event):
        """Inserts a newline and maintains indentation."""
        
        current_index = self.code_input.index(ctk.INSERT)
        current_line_start = current_index.split('.')[0] + ".0"
        line_content = self.code_input.get(current_line_start, current_index)
        
        match = re.match(r"^(\s*)", line_content)
        indentation = match.group(1) if match else ""
        
        line_content_stripped = line_content.rstrip()
        
        if line_content_stripped.endswith(':') and not line_content_stripped.startswith('#'):
            indentation += "    " 

        self.code_input.insert(ctk.INSERT, "\n" + indentation)
        
        return "break" 

    def handle_auto_pair(self, event):
        """Automatically inserts closing character for quotes and parentheses."""
        
        char = event.char
        current_index = self.code_input.index(ctk.INSERT)
        
        pairs = {
            '"': '"',
            '(': ')',
            '{': '}'
        }

        if char in pairs:
            closing_char = pairs[char]
            self.code_input.insert(current_index, char + closing_char)
            self.code_input.mark_set(ctk.INSERT, f"{current_index}+1c")
            return "break" 

    def load_content_into_editor(self, file_path):
        """Helper to read a file and load its content into the editor."""
        try:
            if not os.path.exists(file_path):
                self.code_input.delete("1.0", ctk.END)
                self.code_input.insert("1.0", f"# File not found at: {file_path}\n# Please load a project folder or create this file.")
                self.current_file_path = file_path
                self.syntax_highlighter.highlight_text()
                self.code_input.edit_reset()
                return
                
            try:
                with open(file_path, "r", encoding="utf-8") as f:
                    content = f.read()
            except UnicodeDecodeError:
                with open(file_path, "r", encoding="latin-1") as f:
                    content = f.read()
            
            self.code_input.delete("1.0", ctk.END)
            self.code_input.insert("1.0", content)
            
            self.current_file_path = file_path 
            self.code_input.edit_reset()
            
            if self.syntax_highlighter:
                self.syntax_highlighter.highlight_text()
                
        except Exception as e:
            self.code_input.delete("1.0", ctk.END)
            self.code_input.insert("1.0", f"--- Error reading {os.path.basename(file_path)} ---\n{e}")
            print(f"Error loading file {file_path}: {e}")
            
    def switch_editor_mode(self, mode):
        """Toggles the UI between 'Block' and 'Code' editor modes."""
        self.editor_mode = mode.lower()
        
        if self.editor_mode == "block":
            self.chain_container.grid(row=1, column=0, sticky="nsew")
            self.block_selector.grid(row=0, column=0, sticky="nsew")
            self.new_chain_btn.pack(side="right", padx=5)
            self.delete_chain_btn.pack(side="right")
            
            self.code_input_frame.grid_remove()
            self.python_file_explorer.grid_remove()
            
            self.save_file_btn.pack_forget()
            self.save_status_label.pack_forget()
            
        elif self.editor_mode == "code": # CHANGED: "python" -> "code"
            self.code_input_frame.grid(row=1, column=0, sticky="nsew")
            self.python_file_explorer.grid(row=0, column=0, sticky="nsew")
            
            self.chain_container.grid_remove()
            self.block_selector.grid_remove()
            self.new_chain_btn.pack_forget()
            self.delete_chain_btn.pack_forget()

            self.save_file_btn.pack(side="left", padx=(5, 0))
            self.save_status_label.pack(side="left", padx=(5, 0))

            if self.current_file_path:
                self.load_content_into_editor(self.current_file_path)
            else:
                project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
                default_file_path = os.path.join(project_root, "backend", "main_simulation.py")
                self.load_content_into_editor(default_file_path)

    def add_category(self, name):
        cat_frame = ctk.CTkFrame(self.block_selector)
        lbl = ctk.CTkLabel(cat_frame, text=name, font=("Arial", 11, "bold"))
        lbl.pack(padx=6, pady=4) 
        cat_frame.grid(sticky="ew", padx=5, pady=5)
        return cat_frame
    
    # ----------------- Chain Management -----------------
    
    def create_new_chain(self):
        """Creates a new row (chain) in the chain container."""
        self.chain_id_counter += 1
        chain_id = self.chain_id_counter
        
        chain_row = ctk.CTkFrame(self.chain_container, border_width=2, border_color="gray20")
        chain_row.pack(fill="x", expand=True, padx=5, pady=5)

        chain_label = ctk.CTkLabel(chain_row, text=f"Chain {chain_id}:", font=("Arial", 12, "bold"), width=70, anchor="w")
        chain_label.pack(side="left", padx=(5,0), pady=5)

        blocks_frame = ctk.CTkScrollableFrame(chain_row, orientation="horizontal", fg_color="transparent", height=45)
        blocks_frame.pack(side="left", fill="both", expand=True, padx=5, pady=5)

        chain_data = {
            "id": chain_id,
            "widget": chain_row,
            "blocks_frame": blocks_frame,
            "blocks": {}
        }
        
        self.chains.append(chain_data)
        
        chain_row.bind("<Button-1>", lambda e, d=chain_data: self.select_chain(d))
        chain_label.bind("<Button-1>", lambda e, d=chain_data: self.select_chain(d))
        blocks_frame.bind("<Button-1>", lambda e, d=chain_data: self.select_chain(d))
        
        self.select_chain(chain_data)

    def select_chain(self, chain_data):
        """Selects a chain visually and sets it as active."""
        if self.selected_chain_data:
            try:
                self.selected_chain_data["widget"].configure(border_color="gray20")
            except Exception:
                pass 

        self.selected_chain_data = chain_data
        self.selected_chain_data["widget"].configure(border_color="#3498DB")

    def prompt_delete_chain(self):
        """Asks for confirmation if the selected chain is not empty, then deletes."""
        chain_to_delete = self.selected_chain_data

        if not chain_to_delete:
            messagebox.showwarning("No Chain Selected", "Please select the chain you want to delete.")
            return

        if not chain_to_delete["blocks"]:
            self._execute_delete(chain_to_delete)
            return

        dialog = ctk.CTkToplevel(self.root)
        dialog.title("Confirm Delete")
        dialog.geometry("350x120")
        dialog.grab_set()
        
        dialog.update_idletasks()
        x = (self.root.winfo_screenwidth() // 2) - (350 // 2)
        y = (self.root.winfo_screenheight() // 2) - (120 // 2)
        dialog.geometry(f"+{x}+{y}")
        dialog.resizable(False, False)

        label = ctk.CTkLabel(dialog, text="This chain is not empty.\nAre you sure you want to delete it?")
        label.pack(pady=20)

        btn_frame = ctk.CTkFrame(dialog, fg_color="transparent")
        btn_frame.pack(fill="x", padx=20)
        btn_frame.grid_columnconfigure((0, 1), weight=1)

        cancel_btn = ctk.CTkButton(btn_frame, text="Cancel", command=dialog.destroy)
        cancel_btn.grid(row=0, column=0, padx=(0, 5), sticky="ew")
        
        delete_btn = ctk.CTkButton(btn_frame, text="Yes, Delete", 
                                   fg_color="#C0392B", hover_color="#E74C3C",
                                   command=lambda: [self._execute_delete(chain_to_delete), dialog.destroy()])
        delete_btn.grid(row=0, column=1, padx=(5, 0), sticky="ew")

    def _execute_delete(self, chain_to_delete):
        """Performs the actual deletion of the chain."""
        if chain_to_delete not in self.chains:
            return 

        try:
            chain_to_delete["widget"].destroy()
        except Exception:
            pass 
            
        self.chains.remove(chain_to_delete)

        if self.selected_chain_data == chain_to_delete:
            self.selected_chain_data = None
            if self.chains:
                self.select_chain(self.chains[-1])

    def add_block_to_selected_chain(self, text, color):
        """Adds a block to the currently selected chain."""
        if not self.selected_chain_data:
            messagebox.showwarning("No Chain", "Please create or select a chain first.")
            return
            
        if text in ("BUY-X", "SELL-X"):
            self._configure_buy_sell_x_block(text, color)
        else:
            self._add_block_widget(self.selected_chain_data, text, color)

    def _add_block_widget(self, chain_data, block_text, block_color):
        """Internal logic to create and place the block widget."""
        blocks_dict = chain_data["blocks"]
        occupied_indices = set(blocks_dict.keys())
        new_index = 0
        while new_index in occupied_indices:
            new_index += 1
            
        block_wrapper = ctk.CTkFrame(chain_data["blocks_frame"], fg_color="transparent")
        
        block_label = ctk.CTkLabel(
            block_wrapper, 
            text=block_text, 
            fg_color=block_color,
            text_color="black",
            font=("Arial", 10, "bold"),
            corner_radius=5,
            width=max(80, 8 * len(block_text))
        )
        block_label.pack(side="left", padx=(0, 2))

        delete_btn = ctk.CTkButton(
            block_wrapper, 
            text="X", 
            width=20, 
            height=20, 
            fg_color="#922B21", 
            hover_color="#C0392B",
            command=lambda d=chain_data, idx=new_index: self.delete_block_from_chain(d, idx)
        )
        delete_btn.pack(side="left")
        
        block_wrapper.grid(row=0, column=new_index, padx=3, pady=3)
        
        block_wrapper.bind("<Button-1>", lambda e, d=chain_data: self.select_chain(d))
        block_label.bind("<Button-1>", lambda e, d=chain_data: self.select_chain(d))

        blocks_dict[new_index] = {
            "widget_wrapper": block_wrapper,
            "text": block_text
        }

    def delete_block_from_chain(self, chain_data, block_index):
        """Removes a block from a chain."""
        if block_index in chain_data["blocks"]:
            block_data = chain_data["blocks"].pop(block_index)
            block_data["widget_wrapper"].destroy()
            self.select_chain(chain_data)

    def _configure_buy_sell_x_block(self, base_text, color):
        """Dialog for BUY-X / SELL-X."""
        dialog = ctk.CTkToplevel(self.root)
        action = base_text.replace('-X', '')
        dialog.title(f"Configure {action}")
        dialog.geometry("+{}+{}".format(
            self.root.winfo_screenwidth() // 2 - 100,
            self.root.winfo_screenheight() // 2 - 50
        ))
        dialog.grab_set()

        ctk.CTkLabel(dialog, text="Enter amount:").grid(row=0, column=0, padx=5, pady=5)
        entry = ctk.CTkEntry(dialog, width=100)
        entry.grid(row=0, column=1, padx=5, pady=5)

        unit_var = ctk.StringVar(value="%")
        ctk.CTkRadioButton(dialog, text="%", variable=unit_var, value="%").grid(row=0, column=2, padx=5)
        ctk.CTkRadioButton(dialog, text="$", variable=unit_var, value="$").grid(row=0, column=3, padx=5)

        def on_ok():
            value = entry.get().strip()
            if not value:
                return
            new_text = f"{action}-{value}{unit_var.get()}"
            dialog.destroy()
            self._add_block_widget(self.selected_chain_data, new_text, color)

        ctk.CTkButton(dialog, text="OK", command=on_ok).grid(row=1, column=0, columnspan=4, pady=5)
        entry.focus_set()


    def create_variable_block_dialog(self):
        """Dialog for creating a new variable block."""
        dialog = ctk.CTkToplevel(self.root)
        dialog.title("Create Variable")
        dialog.geometry("+{}+{}".format(
            self.root.winfo_screenwidth() // 2 - 120,
            self.root.winfo_screenheight() // 2 - 60
        ))
        dialog.grab_set()

        ctk.CTkLabel(dialog, text="Enter variable name or value:").pack(padx=12, pady=(10, 5))
        entry = ctk.CTkEntry(dialog, width=220, placeholder_text="e.g. myVar or 42")
        entry.pack(padx=12, pady=5)

        def on_ok(event=None):
            value = entry.get().strip()
            if value:
                self._add_block_widget(self.selected_chain_data, value, "purple")
            dialog.destroy()

        ctk.CTkButton(dialog, text="OK", command=on_ok).pack(pady=(8, 10))
        entry.bind("<Return>", on_ok)
        entry.focus_set()

    # --- NEW METHOD: Create Previous Value Dialog ---
    def create_previous_value_dialog(self):
        """Opens a dialog to configure and create a PREV() block."""
        if not self.selected_chain_data:
            messagebox.showwarning("No Chain", "Please create or select a chain first.")
            return

        dialog = ctk.CTkToplevel(self.root)
        dialog.title("Previous Value")
        dialog.geometry("+{}+{}".format(
            self.root.winfo_screenwidth() // 2 - 150,
            self.root.winfo_screenheight() // 2 - 75
        ))
        dialog.grab_set()

        # Variable Selection
        ctk.CTkLabel(dialog, text="Select Variable:").grid(row=0, column=0, padx=10, pady=5, sticky="w")
        
        # Populate with available variables (from loaded files + manually added)
        # We can use self.variable_names set for quick access
        available_vars = sorted(list(self.variable_names))
        if not available_vars:
            available_vars = ["Price", "Close", "Open"] # Fallback defaults

        var_combo = ctk.CTkComboBox(dialog, values=available_vars, width=150)
        var_combo.grid(row=0, column=1, padx=10, pady=5)
        if available_vars:
            var_combo.set(available_vars[0])

        # Lookback Input
        ctk.CTkLabel(dialog, text="Lookback (rows):").grid(row=1, column=0, padx=10, pady=5, sticky="w")
        lookback_entry = ctk.CTkEntry(dialog, width=60)
        lookback_entry.insert(0, "1")
        lookback_entry.grid(row=1, column=1, padx=10, pady=5, sticky="w")

        def on_ok():
            var_name = var_combo.get().strip()
            lookback_str = lookback_entry.get().strip()
            
            if not var_name or not lookback_str.isdigit():
                messagebox.showerror("Error", "Please select a valid variable and integer lookback.")
                return
                
            # Create block text in the format: PREV(lookback, "Variable")
            # This format is easy for the Block Translator to parse later
            block_text = f'PREV({lookback_str}, "{var_name}")'
            
            self._add_block_widget(self.selected_chain_data, block_text, "#5B2C6F") # Purple color matching variables
            dialog.destroy()

        ctk.CTkButton(dialog, text="OK", command=on_ok).grid(row=2, column=0, columnspan=2, pady=10)
    # ------------------------------------------------

    # ----------------- Code Editor File Tree & Save Logic -----------------

    def on_main_sim_click(self):
        """Loads and displays the backend/main_simulation.py file in the editor."""
        self.switch_editor_mode("code") # CHANGED: "python" -> "code"

        # Calculate the path to main_simulation.py relative to project root
        project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        file_path = os.path.join(project_root, "backend", "main_simulation.py")
        
        self.load_content_into_editor(file_path)

    def on_code_input_keyrelease(self, event=None):
        """Callback to apply syntax highlighting when the user types."""
        if not self.syntax_highlighter:
            return
            
        if event and event.keysym in ('z', 'Z', 's', 'S'): 
            if event.state & 0x4: 
                return

        insert_index = self.code_input.index(ctk.INSERT)
        scroll_pos = self.code_input.yview()

        self.code_input.configure(state="disabled")
        self.syntax_highlighter.highlight_text()
        self.code_input.configure(state="normal")

        self.code_input.mark_set(ctk.INSERT, insert_index)
        self.code_input.yview_moveto(scroll_pos[0])

    def on_undo(self, event=None):
        """Performs an undo action and re-highlights the text."""
        try:
            self.code_input.edit_undo()
            self.on_code_input_keyrelease() 
        except ctk.tk.TclError:
            pass 
        return "break" 

    def on_redo(self, event=None):
        """Performs an undo action and re-highlights the text."""
        try:
            self.code_input.edit_redo()
            self.on_code_input_keyrelease()
        except ctk.tk.TclError:
            pass 
        return "break" 
    
    def clear_save_status(self):
        """Efface le label de statut de sauvegarde."""
        self.save_status_label.configure(text="")
        self.save_status_job = None
        
    def save_current_file(self, event=None):
        """Saves the content of the code editor to the current file, or 'Save As' if no file."""
        # CHANGED: "python" -> "code"
        if self.editor_mode != "code":
            return "break"
            
        if self.save_status_job:
            self.root.after_cancel(self.save_status_job)
            self.save_status_job = None
        
        default_color = self.root._apply_appearance_mode(ctk.ThemeManager.theme["CTkLabel"]["text_color"][1])
        self.save_status_label.configure(text="Saving...", text_color=default_color)
        self.root.update_idletasks() 
            
        save_path = self.current_file_path
        
        if not save_path or not os.path.exists(os.path.dirname(save_path)):
            self.save_file_as() 
            return "break" 

        try:
            content = self.code_input.get("1.0", ctk.END)
            if content.endswith('\n'):
                content = content[:-1]
                
            with open(save_path, "w", encoding="utf-8") as f:
                f.write(content)
            
            self.save_status_label.configure(text="Saved", text_color="green")
            self.save_status_job = self.root.after(4000, self.clear_save_status)
            
        except Exception as e:
            self.save_status_label.configure(text="Error", text_color="red")
            self.save_status_job = self.root.after(4000, self.clear_save_status)
            messagebox.showerror("Save Error", f"Could not save file:\n{e}")
            
        return "break" 

    def save_file_as(self):
        """Opens a dialog to save the current editor content to a new file."""
        initial_dir = os.path.dirname(self.current_file_path) if self.current_file_path else os.path.expanduser("~")
        
        file_path = filedialog.asksaveasfilename(
            parent=self.root,
            title="Save File As",
            initialdir=initial_dir,
            defaultextension=".py",
            filetypes=[("Python Files", "*.py"), ("Text Files", "*.txt"), ("All Files", "*.*")]
        )
        
        if not file_path:
            self.clear_save_status() 
            return 

        try:
            content = self.code_input.get("1.0", ctk.END)
            if content.endswith('\n'):
                content = content[:-1]
                
            with open(file_path, "w", encoding="utf-8") as f:
                f.write(content)
                
            self.current_file_path = file_path 
            messagebox.showinfo("File Saved", f"Successfully saved as:\n{os.path.basename(file_path)}")
            
            self.save_status_label.configure(text="Saved", text_color="green")
            self.save_status_job = self.root.after(4000, self.clear_save_status)
            
            # Refresh tree if saved in current folder
            self.file_tree.refresh_tree()
            
        except Exception as e:
            self.save_status_label.configure(text="Error", text_color="red")
            self.save_status_job = self.root.after(4000, self.clear_save_status)
            messagebox.showerror("Save Error", f"Could not save file:\n{e}")

    def open_folder_dialog(self):
        """Opens a dialog to select a folder and populates the file tree."""
        folder_path = filedialog.askdirectory(title="Select Project Folder")
        if folder_path:
            self.populate_file_tree(folder_path)

    def populate_file_tree(self, folder_path):
        """Clears the existing tree and starts the recursive population via FileTree component."""
        self.code_input.delete("1.0", ctk.END)
        self.code_input.edit_reset()
        if self.syntax_highlighter:
            self.syntax_highlighter.clear_highlighting()
        self.current_file_path = None
        self.current_project_root = folder_path
        
        # Use the FileTree component to populate
        self.file_tree.populate_tree(folder_path)

    # ----------------- File Handling -----------------
    def run_single_file_simulation(self, file_path):
        """Adds a specific file to the simulation (if compatible) and runs it."""
        if not file_path or not os.path.isfile(file_path):
            return

        # Check if CSV
        if not file_path.lower().endswith(".csv"):
             messagebox.showwarning("Invalid File", "Simulation requires a CSV file.")
             return

        # 1. Process columns to ensure validity
        cols = self.process_file_columns(file_path)
        if cols is None:
            return

        # 2. Add to simulation list if not present
        current_files = simulation.get_files()
        if file_path not in current_files:
            simulation.add_file(file_path)
            self.file_columns[file_path] = cols
            
            try:
                df = pd.read_csv(file_path)
                self.data_store.load_data(file_path, df, cols)
                self.add_simulation_file_ui(file_path)
            except Exception as e:
                self._show_error("File Read Error", f"Could not read '{os.path.basename(file_path)}':\n{e}")
                return

        # 3. Run Simulation
        self.run_simulation()

    def process_file_columns(self, file_path):
        try:
            # We only read the first few lines to determine columns
            df_head = pd.read_csv(file_path, nrows=5) 
            cols = [str(c).strip() for c in df_head.columns.tolist()]
        except Exception as e:
            self._show_error("File Read Error", f"Could not read the header of '{os.path.basename(file_path)}':\n{e}")
            return None

        duplicates = [name for name in set(cols) if cols.count(name) > 1]
        if duplicates:
            dup_str = ", ".join(duplicates)
            self._show_error(
                "Invalid CSV Header",
                f"File '{os.path.basename(file_path)}' has duplicate column name(s): {dup_str}\n"
                "The name(s) of the file's variables are incorrect. File not added."
            )
            return None

        return cols

    def update_allocation_mode(self):
        mode = self.allocation_mode.get()
        simulation.set_allocation_mode(mode)

        for w in self.simulation_files_frame.winfo_children():
            w.destroy()

        for p in simulation.get_files():
            self.add_simulation_file_ui(p)

    def select_simulation_file(self):
        store = VariableStore.get_instance()
        base_dir = os.path.dirname(os.path.abspath(__file__))
        my_data_path = os.path.join(os.path.dirname(base_dir), "my_data")

        file_paths = filedialog.askopenfilenames(
            parent=self.root,
            initialdir=my_data_path,
            title="Select Simulation File(s)",
            filetypes=(("CSV Files", "*.csv"), ("All Files", "*.*"))
        )

        if not file_paths:
            return

        for fp in file_paths:
            if not fp:
                continue

            cols = self.process_file_columns(fp)
            if cols is None:
                continue

            simulation.add_file(fp)
            self.file_columns[fp] = cols

            try:
                df = pd.read_csv(fp)
                # Load data into the SimulationDataStore
                self.data_store.load_data(fp, df, cols) 
            except Exception as e:
                self._show_error("File Read Error", f"Could not read '{os.path.basename(fp)}':\n{e}")
                continue

            for col in cols:
                if col in self.variable_names:
                    continue

                btn = ctk.CTkButton(
                    self.variables_frame,
                    text=col,
                    fg_color="#5B2C6F",
                    hover_color="#6C3483",
                    width=130, height=30,
                    command=lambda c=col: self.add_block_to_selected_chain(c, "purple")
                )
                btn.pack(side="top", pady=2, padx=5)
                self.variable_auto_blocks[col] = btn
                self.variable_names.add(col)

                if len(df) > 1:
                    store.set_variable(col, df.iloc[1].get(col))
                elif len(df) > 0:
                    store.set_variable(col, df.iloc[0].get(col))

            self.add_simulation_file_ui(fp)

    def add_simulation_file_ui(self, file_path):
        row = ctk.CTkFrame(self.simulation_files_frame)
        row.pack(pady=3, padx=5, anchor="w")

        file_label = ctk.CTkLabel(row, text=os.path.basename(file_path))
        file_label.pack(side="left", padx=5, pady=3)

        if self.allocation_mode.get() == "for_all":
            perc_entry = ctk.CTkEntry(row, width=50, placeholder_text="%")

            def on_key(e=None, fp=file_path, entry=perc_entry):
                try:
                    val = float(entry.get())
                    simulation.set_allocation(fp, val)
                except Exception:
                    pass

            perc_entry.bind("<KeyRelease>", on_key)
            perc_entry.pack(side="left", padx=5)

        ctk.CTkButton(
            row, text="X", fg_color="#922B21", hover_color="#C0392B", width=30, height=24,
            command=lambda p=file_path, r=row: self.remove_simulation_file(p, r)
        ).pack(side="right", padx=5, pady=3)

    def remove_simulation_file(self, file_path, row):
        simulation.remove_file(file_path)
        # Remove data from store
        self.data_store.dataframes.pop(file_path, None)
        self.data_store.file_cols.pop(file_path, None)
        self.data_store.current_row_data.pop(file_path, None)
        row.destroy()

        cols = self.file_columns.pop(file_path, [])
        remaining_cols = set()
        for c_list in self.file_columns.values():
            remaining_cols.update(c_list)

        to_remove = [name for name in list(self.variable_names) if name not in remaining_cols]
        for name in to_remove:
            btn = self.variable_auto_blocks.get(name)
            if btn:
                try:
                    btn.destroy()
                except Exception:
                    pass
                self.variable_auto_blocks.pop(name, None)
            self.variable_names.discard(name)

    # ----------------- Run Simulation -----------------
    def _parse_and_execute_trade(self, action_str, current_file_path, portfolio, wallet, file_stats, stop_loss_orders, take_profit_orders, trailing_stop_orders, sim_settings):
        """
        Parses the action string and executes trades using a SHARED wallet.
        Supports: BUY, SELL, SHORT, COVER.
        Short selling is represented by negative holdings.
        """
        # --- Parsing the Action String ---
        
        # 1. Try to find targeted file name (format: ...-FILE.CSV or ...--FILE.CSV)
        match_target = re.search(r"-(?:(\d+(?:\.\d+)?)([%\\$]))?-(\w+\.csv)$|--(\w+\.csv)$", action_str, re.IGNORECASE)
        
        target_file_name = None
        amount_spec = None
        
        if match_target:
            if match_target.group(4): # Case: BUY--File.csv (no amount)
                target_file_name = match_target.group(4)
                action_type_raw = action_str.split('--')[0].strip()
            else: # Case: BUY-X%-File.csv (with amount)
                target_file_name = match_target.group(3)
                amount_spec = f"{match_target.group(1)}{match_target.group(2)}"
                action_type_raw = action_str.rsplit(f"-{amount_spec}-{target_file_name}", 1)[0].strip()
        else:
            # Local trade (e.g., "BUY", "SELL-50%", "SHORT", "COVER")
            target_file_name = os.path.basename(current_file_path)
            action_type_raw = action_str.strip()

        # 2. Determine Action Type (BUY, SELL, SHORT, COVER) and Amount
        base_action = "NONE"
        if action_type_raw.startswith("BUY"):
            base_action = "BUY"
            if action_type_raw != "BUY": amount_spec = action_type_raw[3:].strip("-")
        elif action_type_raw.startswith("SELL"):
            base_action = "SELL"
            if action_type_raw != "SELL": amount_spec = action_type_raw[4:].strip("-")
        elif action_type_raw.startswith("SHORT"):
            base_action = "SHORT"
            if action_type_raw != "SHORT": amount_spec = action_type_raw[5:].strip("-")
        elif action_type_raw.startswith("COVER"):
            base_action = "COVER"
            if action_type_raw != "COVER": amount_spec = action_type_raw[5:].strip("-")
        else:
            return 0, 0, "NONE", 0, 0 

        # --- Execution Logic ---
        
        # Find the full path of the target file
        target_file_path = None
        for fp in self.file_columns.keys():
            if os.path.basename(fp) == target_file_name:
                target_file_path = fp
                break
        
        if not target_file_path or target_file_path not in self.file_columns:
            return 0, 0, "ERROR: Target file not loaded", 0, 0

        # Find price column for the target file
        cols = self.file_columns[target_file_path]
        price_col = next((c for c in cols if c.strip().lower() == "price"), None)
        
        if not price_col:
            return 0, 0, "ERROR: No PRICE column in target file", 0, 0

        # Get current price for the target file
        target_df = self.data_store.dataframes[target_file_path]
        current_index = self.data_store.current_row_data.get(target_file_path)
        
        if current_index is None or current_index >= len(target_df):
             return 0, 0, "ERROR: Target file index out of bounds", 0, 0

        current_price = target_df.iloc[current_index][price_col]

        # Get portfolio data
        # Note: money is now in 'wallet', holding/avg_price in 'portfolio'
        holding = portfolio[target_file_path]["holding"]
        avg_price = portfolio[target_file_path].get("avg_price", 0.0)
        
        invested_change = 0
        profit = 0
        commission_paid = 0
        slippage_paid = 0
        
        # Action Log Helper
        def log_action(a_type, qty, price, val):
            file_stats[target_file_path]['actions'].append({
                'row': current_index,
                'type': a_type,
                'qty': qty,
                'price': price,
                'value': val,
                'time': target_df.iloc[current_index].get('Date', target_df.iloc[current_index].get('DATE', current_index))
            })

        # --- BUY Logic (Go Long) ---
        if base_action == "BUY":
            if holding < 0: return 0, 0, "ERROR: Cannot BUY while Short. Use COVER.", 0, 0
            
            # Use SHARED wallet cash
            funds_to_use = wallet["cash"]
            if amount_spec:
                amount_val = float(re.match(r"(\d+(\.\d+)?)", amount_spec).group(0))
                unit = amount_spec[-1]
                if unit == '%': funds_to_use = wallet["cash"] * (amount_val / 100)
                elif unit == '$': funds_to_use = min(wallet["cash"], amount_val)

            if funds_to_use > 0 and current_price > 0:
                slippage_val = sim_settings.get("slippage", 0.0)
                exec_price = current_price * (1.0 + slippage_val)
                slippage_paid = 0 # Calculate based on Qty below
                
                comm_val = sim_settings.get("commission_val", 0.0)
                comm_type = sim_settings.get("commission_type", "$")
                
                qty = 0
                
                if comm_type == "%":
                    qty = funds_to_use / (exec_price * (1 + comm_val))
                    commission_paid = (qty * exec_price) * comm_val
                else: 
                    remaining_funds = funds_to_use - comm_val
                    if remaining_funds > 0:
                        qty = remaining_funds / exec_price
                        commission_paid = comm_val
                
                if qty > 0:
                    slippage_paid = qty * (exec_price - current_price)
                    total_cost = (qty * exec_price) + commission_paid
                    
                    old_cost = holding * avg_price
                    new_cost = total_cost 
                    total_qty = holding + qty
                    if total_qty > 0:
                        portfolio[target_file_path]["avg_price"] = (old_cost + new_cost) / total_qty
                    
                    portfolio[target_file_path]["holding"] += qty
                    # Update SHARED wallet
                    wallet["cash"] -= total_cost
                    invested_change = total_cost
                    
                    log_action("BUY", qty, exec_price, total_cost)
                    
                    if target_file_path not in file_stats or file_stats[target_file_path]['in_trade_price'] is None:
                        file_stats[target_file_path]['in_trade_price'] = exec_price

        # --- SELL Logic (Close Long) ---
        elif base_action == "SELL":
            if holding <= 0: return 0, 0, "ERROR: Cannot SELL if not Long.", 0, 0
            
            qty_to_sell = holding
            if amount_spec:
                amount_val = float(re.match(r"(\d+(\.\d+)?)", amount_spec).group(0))
                unit = amount_spec[-1]
                if unit == '%': qty_to_sell = holding * (amount_val / 100)
                elif unit == '$': 
                    value_to_sell = amount_val
                    qty_to_sell = min(holding, value_to_sell / current_price)
            
            if qty_to_sell > 0 and current_price > 0:
                slippage_val = sim_settings.get("slippage", 0.0)
                exec_price = current_price * (1.0 - slippage_val)
                slippage_paid = qty_to_sell * (current_price - exec_price)
                
                gross_proceeds = qty_to_sell * exec_price
                comm_val = sim_settings.get("commission_val", 0.0)
                comm_type = sim_settings.get("commission_type", "$")
                
                commission_fee = gross_proceeds * comm_val if comm_type == "%" else comm_val
                commission_paid = commission_fee
                net_proceeds = gross_proceeds - commission_fee
                
                cost_basis_of_sold = qty_to_sell * avg_price
                trade_profit = net_proceeds - cost_basis_of_sold
                
                if file_stats[target_file_path]['in_trade_price'] is not None:
                    file_stats[target_file_path]['trade_profits'].append(trade_profit)
                    file_stats[target_file_path]['file_trades'] += 1
                    profit = trade_profit
                    if trade_profit > 0: file_stats[target_file_path]['wins'] += 1
                    else: file_stats[target_file_path]['losses'] += 1
                
                portfolio[target_file_path]["holding"] -= qty_to_sell
                # Update SHARED wallet
                wallet["cash"] += net_proceeds
                invested_change = -net_proceeds 
                
                log_action("SELL", qty_to_sell, exec_price, net_proceeds)

                if portfolio[target_file_path]["holding"] < 1e-6:
                    file_stats[target_file_path]['in_trade_price'] = None
                    portfolio[target_file_path]["avg_price"] = 0.0 
                    stop_loss_orders[target_file_path].clear()
                    take_profit_orders[target_file_path].clear()
                    trailing_stop_orders[target_file_path].clear()
        
        # --- SHORT Logic (Open Short) ---
        elif base_action == "SHORT":
            if holding > 0: return 0, 0, "ERROR: Cannot SHORT while Long. Use SELL.", 0, 0
            
            # For Shorting, amount_spec based on % usually means % of Equity/Cash to use as margin/value.
            # We treat it as Target Short Value = % of SHARED Cash
            target_val = wallet["cash"] # Default: Short max possible (100% Cash)
            if amount_spec:
                 amount_val = float(re.match(r"(\d+(\.\d+)?)", amount_spec).group(0))
                 unit = amount_spec[-1]
                 if unit == '%': target_val = wallet["cash"] * (amount_val / 100)
                 elif unit == '$': target_val = amount_val

            if target_val > 0 and current_price > 0:
                slippage_val = sim_settings.get("slippage", 0.0)
                exec_price = current_price * (1.0 - slippage_val) # Sell Low (Slippage hurts)
                slippage_paid = 0 # Calc below
                
                # Qty to Short = Value / Price
                qty_to_short = target_val / exec_price
                slippage_paid = qty_to_short * (current_price - exec_price)
                
                # Check Commission
                comm_val = sim_settings.get("commission_val", 0.0)
                comm_type = sim_settings.get("commission_type", "$")
                commission_fee = (qty_to_short * exec_price) * comm_val if comm_type == "%" else comm_val
                commission_paid = commission_fee

                # Proceeds from Short Sale (Cash increases, but we have negative holding)
                proceeds = (qty_to_short * exec_price) - commission_fee
                
                # Update Avg Price (Entry Price for Short)
                old_val = abs(holding) * avg_price
                new_val = qty_to_short * exec_price # Gross value for avg price calc
                total_qty = abs(holding) + qty_to_short
                if total_qty > 0:
                     portfolio[target_file_path]["avg_price"] = (old_val + new_val) / total_qty

                portfolio[target_file_path]["holding"] -= qty_to_short # Becomes more negative
                # Update SHARED wallet
                wallet["cash"] += proceeds
                
                log_action("SHORT", qty_to_short, exec_price, proceeds)

                if target_file_path not in file_stats or file_stats[target_file_path]['in_trade_price'] is None:
                    file_stats[target_file_path]['in_trade_price'] = exec_price

        # --- COVER Logic (Close Short) ---
        elif base_action == "COVER":
            if holding >= 0: return 0, 0, "ERROR: Cannot COVER if not Short.", 0, 0
            
            qty_to_cover = abs(holding)
            if amount_spec:
                amount_val = float(re.match(r"(\d+(\.\d+)?)", amount_spec).group(0))
                unit = amount_spec[-1]
                if unit == '%': qty_to_cover = abs(holding) * (amount_val / 100)
                elif unit == '$': 
                    value_to_cover = amount_val
                    qty_to_cover = min(abs(holding), value_to_cover / current_price)
            
            if qty_to_cover > 0 and current_price > 0:
                slippage_val = sim_settings.get("slippage", 0.0)
                exec_price = current_price * (1.0 + slippage_val) # Buy High (Slippage hurts)
                slippage_paid = qty_to_cover * (exec_price - current_price)
                
                gross_cost = qty_to_cover * exec_price
                comm_val = sim_settings.get("commission_val", 0.0)
                comm_type = sim_settings.get("commission_type", "$")
                commission_fee = gross_cost * comm_val if comm_type == "%" else comm_val
                commission_paid = commission_fee
                
                total_cost = gross_cost + commission_fee
                
                # Calculate P&L
                # Entry Value (Avg Price * Qty) - Exit Cost
                entry_value = qty_to_cover * avg_price
                trade_profit = entry_value - total_cost
                
                if file_stats[target_file_path]['in_trade_price'] is not None:
                    file_stats[target_file_path]['trade_profits'].append(trade_profit)
                    file_stats[target_file_path]['file_trades'] += 1
                    profit = trade_profit
                    if trade_profit > 0: file_stats[target_file_path]['wins'] += 1
                    else: file_stats[target_file_path]['losses'] += 1

                portfolio[target_file_path]["holding"] += qty_to_cover # Move towards 0
                # Update SHARED wallet
                wallet["cash"] -= total_cost
                
                log_action("COVER", qty_to_cover, exec_price, total_cost)

                if abs(portfolio[target_file_path]["holding"]) < 1e-6:
                    file_stats[target_file_path]['in_trade_price'] = None
                    portfolio[target_file_path]["avg_price"] = 0.0
                    stop_loss_orders[target_file_path].clear()
                    take_profit_orders[target_file_path].clear()
                    trailing_stop_orders[target_file_path].clear()

        return invested_change, profit, base_action, commission_paid, slippage_paid

    # ----------------- Progress Bar Helper -----------------
    def create_progress_overlay(self):
        """Creates an overlay frame within the tab to block interaction."""
        # Ensure cleanup
        self.close_progress_overlay()
        
        # Create overlay frame that covers the entire SimulationTab
        # We use a color that matches the theme to act as a solid blocker
        is_dark = ctk.get_appearance_mode() == "Dark"
        overlay_color = "#1a1a1a" if is_dark else "#f0f0f0"
        
        # This frame covers everything (relwidth=1, relheight=1)
        self.overlay_frame = ctk.CTkFrame(self, fg_color=overlay_color, corner_radius=0)
        self.overlay_frame.place(relx=0, rely=0, relwidth=1, relheight=1)
        
        # To prevent interaction with widgets behind, the frame itself acts as a shield.
        # We place a centered container for the progress info
        # FIX: width and height passed to constructor, not place
        container_bg = "#2b2b2b" if is_dark else "#dcdcdc"
        container = ctk.CTkFrame(self.overlay_frame, corner_radius=10, border_width=2, border_color="#555", 
                                 fg_color=container_bg, width=350, height=200)
        container.place(relx=0.5, rely=0.5, anchor="center")
        
        # Prevent container from shrinking to fit content (keeps it 350x200)
        container.pack_propagate(False)
        
        ctk.CTkLabel(container, text="Simulation Running...", font=("Arial", 16, "bold")).pack(pady=(30, 10))
        
        self.progress_bar = ctk.CTkProgressBar(container, width=280)
        self.progress_bar.set(0.0)
        self.progress_bar.pack(pady=(10, 10))
        
        self.progress_label = ctk.CTkLabel(container, text="Initializing...", font=("Arial", 12))
        self.progress_label.pack(pady=(0, 15))
        
        # Cancel Button
        ctk.CTkButton(container, text="CANCEL", fg_color="#C0392B", hover_color="#E74C3C", 
                      command=self.cancel_simulation, width=120).pack(pady=5)
        
        # Reset cancellation flag
        self.cancellation_requested = False
        
        # Force the overlay to the top and force a UI update
        self.overlay_frame.lift()
        self.update()

    def close_progress_overlay(self):
        """Removes the overlay."""
        def _close():
            if self.overlay_frame is not None:
                self.overlay_frame.destroy()
                self.overlay_frame = None
                self.progress_bar = None
                self.progress_label = None
        self.after(0, _close)

    def cancel_simulation(self):
        """Sets the cancellation flag."""
        self.cancellation_requested = True
        if self.progress_label:
            self.progress_label.configure(text="Cancelling...")

    def update_progress(self, current_step, total_steps):
        """Updates the progress bar from a thread."""
        def _update():
            if self.progress_bar is not None and self.progress_label is not None and self.overlay_frame is not None:
                try:
                    fraction = current_step / total_steps if total_steps > 0 else 0
                    self.progress_bar.set(fraction)
                    self.progress_label.configure(text=f"{current_step} / {total_steps} rows")
                except Exception:
                    pass
        self.after(0, _update)

    def log_to_console(self, text):
        """Thread-safe logging to the simulation console."""
        def _log():
            self.simulation_output.insert(ctk.END, text + "\n")
            self.simulation_output.see(ctk.END)
        self.after(0, _log)

    def clear_console(self):
        """Thread-safe clear console."""
        def _clear():
            self.simulation_output.delete("1.0", ctk.END)
        self.after(0, _clear)

    # ----------------- Main Simulation Entry -----------------
    def run_simulation(self):
        """Dispatcher for running simulations. Now creates a thread and a progress overlay."""
        if not self.editor_mode == "block" and not self.current_file_path:
             # Just use python logic if no file
             pass

        # Determine file type
        ext = ".py" # Default
        if self.editor_mode == "code" and self.current_file_path:
            _, ext = os.path.splitext(self.current_file_path)
        ext = ext.lower()

        if ext not in [".py", ".cpp"]:
            messagebox.showerror("Execution Error", f"Cannot run file type '{ext}'.\nOnly .py and .cpp are supported.")
            return

        # Prepare inputs for the thread (read UI elements here)
        try:
            funds_val = float(self.initial_funds_entry.get())
        except ValueError:
            messagebox.showerror("Error", "Initial funds must be a number.")
            return

        code_val = ""
        if self.editor_mode == "code":
            code_val = self.code_input.get("1.0", ctk.END)

        # Open Progress Overlay
        self.create_progress_overlay()
        
        # Start Thread
        t = threading.Thread(target=self._threaded_simulation_entry, args=(ext, funds_val, code_val))
        t.start()

    def _threaded_simulation_entry(self, ext, funds_val, code_val):
        """The threaded worker function."""
        try:
            if ext == ".cpp":
                self.run_cpp_simulation(funds_val, code_val)
            else:
                self.run_python_simulation(funds_val, code_val)
        except Exception as e:
            self.log_to_console(f"[CRITICAL ERROR] Thread failed: {e}")
        finally:
            self.close_progress_overlay()

    def run_cpp_simulation(self, funds_val, user_code):
        """Runs the C++ simulation logic (Blocking per file, updates progress after file)."""
        self.clear_console()
        self.log_to_console("[C++] Starting C++ Simulation (Shared Funds)...")

        # 1. Get Simulation Files
        sim_files = simulation.get_files()
        if not sim_files:
            self.log_to_console("[Error] No CSV files loaded for simulation.")
            return
            
        # 2. Progress Update (Single block update since C++ is monolithic now)
        # We can't track row-by-row in UI easily without complex piping.
        self.update_progress(10, 100) # Initial progress

        # 3. Instantiate Runner
        try:
            runner = simulation.CPPSimulationRunner()
        except AttributeError:
             self.log_to_console("[Error] CPPSimulationRunner not found in backend.")
             return

        # 4. Run Monolithic Simulation
        # This will block until the C++ process finishes all files
        output = runner.run(user_code, sim_files, initial_funds=funds_val)
        
        self.update_progress(90, 100) # Almost done
        
        # 5. Parse Output
        self.last_numeric_stats = {} 
        
        # Regex to find blocks: <<<DATA_START:filename>>> ... <<<DATA_END>>>
        # We iterate through the output to find these blocks
        
        blocks = re.split(r'<<<DATA_START:(.*?)>>>', output)
        # re.split returns [preamble, filename1, content1, filename2, content2, ...]

        # --- FIX: Always print the preamble (Standard Human Output from C++) ---
        if len(blocks) > 0:
            self.log_to_console(blocks[0]) 
        # ---------------------------------------------------------------------
        
        # Print preamble (compilation errors etc) if present and blocks length indicates issues
        if len(blocks) < 2:
             # self.log_to_console(output) # Already handled above
             self.update_progress(100, 100)
             return
             
        for i in range(1, len(blocks), 2):
            fname = blocks[i].strip()
            content = blocks[i+1]
            
            # Remove DATA_END
            content = content.split("<<<DATA_END>>>")[0]
            
            stats_data = {
                'profit_loss': 0, 'profit_factor': 0, 'annual_return': 0,
                'funds_start': funds_val, 'final_value': 0, 
                'total_fees': 0, 'total_commission': 0, 'total_slippage': 0,
                'win_rate': 0, 'file_trades': 0, 'wins': 0, 'losses': 0,
                'sum_gains': 0, 'final_holding_value': 0, 'avg_win': 0, 'avg_loss': 0,
                'avg_duration': 0,
                'history': [], 
                'actions': [],
                'raw_output': ""
            }
            
            lines = content.splitlines()
            for line in lines:
                if line.startswith("STAT:"):
                    try:
                        key, val = line[5:].split("=")
                        stats_data[key] = float(val)
                    except Exception: 
                        pass
                elif line.startswith("HIST:"):
                    try:
                        parts = line[5:].split("|")
                        if len(parts) >= 8:
                            row_idx = int(parts[0])
                            cash_val = float(parts[1])
                            h_val = float(parts[2])
                            total_val = float(parts[3])
                            act_str = parts[4]
                            comm = float(parts[5])
                            slip = float(parts[6])
                            price = float(parts[7])
                            
                            hist_entry = {
                                "row_idx": row_idx,
                                "sim_cash": cash_val,
                                "sim_holdings": h_val,
                                "sim_value": total_val,
                                "sim_action": act_str,
                                "sim_comm": comm,
                                "sim_slip": slip,
                                "price": price
                            }
                            stats_data['history'].append(hist_entry)
                            
                            if act_str:
                                sub_actions = [s.strip() for s in act_str.split(",")]
                                for sa in sub_actions:
                                    if sa:
                                        stats_data['actions'].append({"price": price, "type": sa})
                    except Exception:
                        pass
                        
            # Map full path back if possible, or just use filename as key
            # The C++ outputs filename (basename). We need to match it to sim_files full path for consistency
            full_path_key = fname
            for fp in sim_files:
                if os.path.basename(fp) == fname:
                    full_path_key = fp
                    break
            
            self.last_numeric_stats[full_path_key] = stats_data
            # self.log_to_console(f"Processed results for {fname}")

        # --- Print Standardized Results ---
        self._print_formatted_results(self.last_numeric_stats)

        self.update_progress(100, 100)
        self.log_to_console("\n[C++] Simulation Finished.")
            
    def run_python_simulation(self, funds_val, custom_code_val):
        """Original python simulation logic (renamed), now thread-safe with progress."""
        translator = PythonTranslator(self.var_store)

        # Clear output
        self.clear_console()
        self.log_to_console(f"[DEBUG] Mode actif : {self.editor_mode.upper()}")
        self.log_to_console(f"[DEBUG] Shared Wallet Initialized: ${funds_val:.2f}")

        # --- Clear Previous Results ---
        self.last_numeric_stats = {} 
        # ------------------------------

        # --- 1. Compilation des "Block Chains" (Seulement si mode Block) ---
        compiled_chains = []
        if self.editor_mode == "block":
            # Note: Accessing self.chains is safe as it's not modified during run, usually.
            for chain_data in self.chains:
                blocks_dict = chain_data["blocks"]
                if not blocks_dict:
                    continue 

                sorted_blocks = sorted(blocks_dict.items())
                chain_for_translator = [block_data for index, block_data in sorted_blocks]

                code_body = translator.translate_chain(chain_for_translator)
                code = "def chain_fn():\n"
                for line in code_body.splitlines():
                    code += "    " + line + "\n"
                compiled_chains.append(code)

            self.log_to_console(f"[DEBUG] Detected {len(compiled_chains)} logic chain(s)")

        # --- 2. Compilation du code Python (Seulement si mode Code) ---
        # CHANGED: "python" -> "code"
        compiled_custom = None
        if self.editor_mode == "code": 
            custom_code = custom_code_val.strip()
            if custom_code:
                compiled_custom = "def custom_fn(Action):\n"
                for line in custom_code.splitlines():
                    compiled_custom += "    " + line + "\n"
                self.log_to_console("[DEBUG] Custom strategy loaded (from main_simulation)")
        
        # --- Variables de suivi pour le Portfolio Management ---
        stop_loss_orders = {fp: [] for fp in self.file_columns}
        take_profit_orders = {fp: [] for fp in self.file_columns}
        trailing_stop_orders = {fp: [] for fp in self.file_columns}
        limit_orders = {fp: [] for fp in self.file_columns} # NEW: Pending Limit Orders
        
        # --- Settings for Fees/Slippage ---
        sim_settings = {
            "commission_val": 0.0,
            "commission_type": "$",
            "slippage": 0.0
        }

        # --- Environnement global pour le code custom (pour np, pd, etc.) ---
        ui_print_buffer = []
        def custom_print(*args, **kwargs):
            """Redirects print output to the UI buffer (Thread Safe)."""
            msg = " ".join(map(str, args))
            self.log_to_console(msg) # Direct to UI queue

        def getVariable_wrapper(variable_name, file_name=None):
            """Wrapper for getVariable (lowercase) function."""
            return self.data_store.get_variable(variable_name, file_name, current_file_path)

        def getPrevious_wrapper(lookback, variable_name, file_name=None):
            """Wrapper for getPrevious."""
            if lookback < 0:
                custom_print(f"[WARNING] getPrevious used with negative lookback ({lookback}). This is using FUTURE data (unrealistic for live trading).")
            return self.data_store.get_previous(lookback, variable_name, file_name, current_file_path)

        # --- Helper to resolve mixed inputs (Value or Variable Name) ---
        def resolve_input_val(v, file_name=None):
            """Resolves v if it is a string (variable name), otherwise returns v as is."""
            if isinstance(v, str):
                # Try to get variable from data store
                val = self.data_store.get_variable(v, file_name, current_file_path)
                if val is not None:
                    return val
                # If not found in data store, maybe it's just a string meant to be a string? 
                # But for math/logic, we usually want numbers.
                return v 
            return v

        def resolve_input_prev(v, file_name=None):
            if isinstance(v, str):
                val = self.data_store.get_previous(1, v, file_name, current_file_path)
                if val is not None:
                    return val
                return v
            return v

        # --- NEW WRAPPERS ---
        def getAverage_wrapper(lookback, variable_name, file_name=None):
            return self.data_store.get_average(lookback, variable_name, file_name, current_file_path)

        def getMax_wrapper(lookback, variable_name, file_name=None):
            return self.data_store.get_max(lookback, variable_name, file_name, current_file_path)

        def getMin_wrapper(lookback, variable_name, file_name=None):
            return self.data_store.get_min(lookback, variable_name, file_name, current_file_path)

        def getVolatility_wrapper(lookback, variable_name, file_name=None):
            return self.data_store.get_volatility(lookback, variable_name, file_name, current_file_path)

        def getCrossOver_wrapper(var1, var2, file_name=None):
            """
            Checks crossover of two values. 
            Inputs can be variable names (strings) or direct numeric values/arrays.
            """
            curr_v1 = resolve_input_val(var1, file_name)
            curr_v2 = resolve_input_val(var2, file_name)
            prev_v1 = resolve_input_prev(var1, file_name)
            prev_v2 = resolve_input_prev(var2, file_name)

            if None in (curr_v1, curr_v2, prev_v1, prev_v2):
                return False
            
            # Ensure we are comparing numbers
            try:
                return prev_v1 <= prev_v2 and curr_v1 > curr_v2
            except Exception:
                return False

        def getCrossUnder_wrapper(var1, var2, file_name=None):
            """
            Checks crossunder of two values.
            Inputs can be variable names (strings) or direct numeric values/arrays.
            """
            curr_v1 = resolve_input_val(var1, file_name)
            curr_v2 = resolve_input_val(var2, file_name)
            prev_v1 = resolve_input_prev(var1, file_name)
            prev_v2 = resolve_input_prev(var2, file_name)

            if None in (curr_v1, curr_v2, prev_v1, prev_v2):
                return False
            
            try:
                return prev_v1 >= prev_v2 and curr_v1 < curr_v2
            except Exception:
                return False

        # --- Portfolio Access Wrappers (require access to `portfolio` dict) ---
        # Note: 'portfolio' is defined below, but these functions will close over it (scope).
        def getCash_wrapper(file_name=None):
            # SHARED FUNDS: Always return global cash
            return wallet["cash"]

        def getHoldings_wrapper(file_name=None):
            target = file_name if file_name else current_file_path 
            full_path = None
            if target in portfolio: full_path = target
            else:
                for fp in portfolio.keys():
                    if os.path.basename(fp) == target:
                        full_path = fp
                        break
            if full_path:
                return portfolio[full_path]["holding"]
            return 0

        def getPortfolioValue_wrapper(file_name=None):
            # Calculate Total Value (Global Cash + SUM(Holdings * CurrentPrice for all files))
            val = wallet["cash"]
            for fp, data in portfolio.items():
                holding = data["holding"]
                if holding != 0:
                    # Get Current Price for this file
                    # We need to access the data_store for the *current* row of that file
                    # Since files might be aligned by row index, we assume row_idx consistency
                    p_col = next((c for c in self.file_columns[fp] if c.strip().lower() == "price"), None)
                    if p_col:
                        # Fetch price using the data store's current index for that file
                        curr_p = self.data_store.get_variable(p_col, current_file_path=fp)
                        if curr_p is not None:
                            val += holding * curr_p
            return val
        
        def getEntryPrice_wrapper():
            """Returns the average entry price for the current file's position."""
            if current_file_path and current_file_path in portfolio:
                return portfolio[current_file_path].get("avg_price", 0.0)
            return 0.0

        def getStopLossList_wrapper():
            if current_file_path and current_file_path in stop_loss_orders:
                # Return a copy to prevent direct modification
                return stop_loss_orders[current_file_path][:] 
            return []

        def getTakeProfitList_wrapper():
             if current_file_path and current_file_path in take_profit_orders:
                # Return a copy to prevent direct modification
                return take_profit_orders[current_file_path][:]
             return []
        
        def getTrailingStopList_wrapper():
            if current_file_path and current_file_path in trailing_stop_orders:
                return trailing_stop_orders[current_file_path][:]
            return []
        
        # --- NEW: Limit Order Wrappers ---
        def setLimitOrder_wrapper(action, price, qty="100%"):
            """Sets a pending limit order. Action: 'BUY', 'SELL', 'SHORT', 'COVER'."""
            if not current_file_path: return
            
            price_val = resolve_input_val(price)
            try:
                p_float = float(price_val)
                limit_orders[current_file_path].append({
                    "action": action.upper(),
                    "price": p_float,
                    "qty": qty
                })
                # custom_print(f"[LIMIT] Placed {action} limit at {p_float}")
            except Exception:
                custom_print(f"[ERROR] Invalid limit price: {price}")
        
        def cancelAllOrders_wrapper():
            """Cancels all pending Limit, Stop, and TP orders for current file."""
            if current_file_path:
                limit_orders[current_file_path].clear()
                stop_loss_orders[current_file_path].clear()
                take_profit_orders[current_file_path].clear()
                trailing_stop_orders[current_file_path].clear()

        def getPendingOrders_wrapper():
            if current_file_path:
                return limit_orders[current_file_path][:]
            return []
        
        def getActions_wrapper():
            """Returns the history of executed actions for this file."""
            if current_file_path and current_file_path in numeric_stats:
                return numeric_stats[current_file_path].get('actions', [])[:]
            return []

        def cancelStopLoss_wrapper(order_id):
            if current_file_path and current_file_path in stop_loss_orders:
                lst = stop_loss_orders[current_file_path]
                if 0 <= order_id < len(lst):
                    lst.pop(order_id)
                    # custom_print(f"[INFO] Cancelled StopLoss ID {order_id}")
                else:
                    custom_print(f"[ERROR] cancelStopLoss: ID {order_id} out of bounds.")

        def cancelTakeProfit_wrapper(order_id):
            if current_file_path and current_file_path in take_profit_orders:
                lst = take_profit_orders[current_file_path]
                if 0 <= order_id < len(lst):
                    lst.pop(order_id)
                    # custom_print(f"[INFO] Cancelled TakeProfit ID {order_id}")
                else:
                    custom_print(f"[ERROR] cancelTakeProfit: ID {order_id} out of bounds.")

        def cancelTrailingStop_wrapper(order_id):
            if current_file_path and current_file_path in trailing_stop_orders:
                lst = trailing_stop_orders[current_file_path]
                if 0 <= order_id < len(lst):
                    lst.pop(order_id)
                else:
                    custom_print(f"[ERROR] cancelTrailingStop: ID {order_id} out of bounds.")

        def setStopLoss_wrapper(price_input, qty="100%", order_id=None):
            # Resolve input if it's a string (variable name)
            price_val = resolve_input_val(price_input)
            
            if current_file_path:
                try:
                    price_float = float(price_val)
                    entry = {"price": price_float, "qty": qty}
                    lst = stop_loss_orders[current_file_path]
                    
                    if order_id is not None:
                        # Modify existing
                        if 0 <= order_id < len(lst):
                            lst[order_id] = entry
                            # custom_print(f"[UPDATE] Stop Loss ID {order_id} updated to {price_float} (Qty: {qty})")
                        else:
                            custom_print(f"[ERROR] setStopLoss: ID {order_id} out of bounds.")
                    else:
                        # Append new
                        lst.append(entry)
                        # custom_print(f"[ADD] Stop Loss added at {price_float} (Qty: {qty})")
                except Exception:
                    custom_print(f"[ERROR] Invalid price for Stop Loss: {price_input} (Resolved: {price_val})")

        def setTakeProfit_wrapper(price_input, qty="100%", order_id=None):
            # Resolve input if it's a string (variable name)
            price_val = resolve_input_val(price_input)

            if current_file_path:
                try:
                    price_float = float(price_val)
                    entry = {"price": price_float, "qty": qty}
                    lst = take_profit_orders[current_file_path]
                    
                    if order_id is not None:
                         # Modify existing
                        if 0 <= order_id < len(lst):
                            lst[order_id] = entry
                            # custom_print(f"[UPDATE] Take Profit ID {order_id} updated to {price_float} (Qty: {qty})")
                        else:
                             custom_print(f"[ERROR] setTakeProfit: ID {order_id} out of bounds.")
                    else:
                        # Append new
                        lst.append(entry)
                        # custom_print(f"[ADD] Take Profit added at {price_float} (Qty: {qty})")

                except Exception:
                    custom_print(f"[ERROR] Invalid price for Take Profit: {price_input} (Resolved: {price_val})")
        
        def setTrailingStop_wrapper(distance_input, qty="100%", order_id=None):
            """
            Sets a trailing stop. 
            distance_input: can be string "5%" or int/float 5 (absolute value).
            """
            if not current_file_path:
                return

            # Get current price to initialize highest_price
            price_col = next((c for c in self.file_columns[current_file_path] if c.strip().lower() == "price"), None)
            current_price = self.data_store.get_variable(price_col, current_file_path=current_file_path)
            
            if current_price is None:
                custom_print("[ERROR] setTrailingStop: Cannot determine current price.")
                return

            dist_type = "$"
            dist_amount = 0.0

            if isinstance(distance_input, str) and "%" in distance_input:
                dist_type = "%"
                try:
                    dist_amount = float(distance_input.replace("%", "").strip()) / 100.0
                except:
                    custom_print(f"[ERROR] Invalid percentage format: {distance_input}")
                    return
            else:
                try:
                    dist_amount = float(distance_input)
                except:
                    custom_print(f"[ERROR] Invalid distance format: {distance_input}")
                    return

            entry = {
                "dist_amount": dist_amount,
                "dist_type": dist_type,
                "qty": qty,
                "highest_price": current_price
            }
            
            lst = trailing_stop_orders[current_file_path]
            if order_id is not None:
                if 0 <= order_id < len(lst):
                    lst[order_id] = entry
                else:
                     custom_print(f"[ERROR] setTrailingStop: ID {order_id} out of bounds.")
            else:
                lst.append(entry)
        
        def setCommission_wrapper(val, type="$"):
            try:
                sim_settings["commission_val"] = float(val)
                sim_settings["commission_type"] = type
            except:
                 custom_print(f"[ERROR] Invalid commission value: {val}")

        def setSlippage_wrapper(val):
            try:
                sim_settings["slippage"] = float(val)
            except:
                 custom_print(f"[ERROR] Invalid slippage value: {val}")


        global_env = {
            "np": np,
            "pd": pd,
            "print": custom_print, 
            "getVariable": getVariable_wrapper,
            "getPrevious": getPrevious_wrapper,
            "getAverage": getAverage_wrapper,
            "getMax": getMax_wrapper,
            "getMin": getMin_wrapper,
            "getVolatility": getVolatility_wrapper,
            "getCrossOver": getCrossOver_wrapper,
            "getCrossUnder": getCrossUnder_wrapper,
            "getCash": getCash_wrapper,
            "getHoldings": getHoldings_wrapper,
            "getEntryPrice": getEntryPrice_wrapper,
            "getPortfolioValue": getPortfolioValue_wrapper,
            "setStopLoss": setStopLoss_wrapper,
            "setTakeProfit": setTakeProfit_wrapper,
            "setTrailingStop": setTrailingStop_wrapper,
            "getStopLossList": getStopLossList_wrapper,
            "getTakeProfitList": getTakeProfitList_wrapper,
            "getTrailingStopList": getTrailingStopList_wrapper,
            "cancelStopLoss": cancelStopLoss_wrapper,
            "cancelTakeProfit": cancelTakeProfit_wrapper,
            "cancelTrailingStop": cancelTrailingStop_wrapper,
            "setCommission": setCommission_wrapper,
            "setSlippage": setSlippage_wrapper,
            # NEW EXPORTS
            "setLimitOrder": setLimitOrder_wrapper,
            "cancelAllOrders": cancelAllOrders_wrapper,
            "getPendingOrders": getPendingOrders_wrapper,
            "getActions": getActions_wrapper
        }

        # --- SHARED WALLET INIT ---
        wallet = {"cash": funds_val} 
        # Portfolio now tracks Holdings/AvgPrice per file. Cash is global.
        portfolio = {fp: {"holding": 0.0, "avg_price": 0.0} for fp in self.file_columns}
        
        total_trades = 0
        total_profit = 0
        
        simulation_results = {}
        
        # --- INIT NUMERIC STATS WITH HISTORY ---
        numeric_stats = {fp: {
            'file_trades': 0, 'wins': 0, 'losses': 0, 'trade_profits': [], 
            'in_trade_price': None, # Price at which the current holding was acquired (simplified for stats)
            'funds_start': 0, # N/A for shared wallet per file
            'actions': [], # Log of actions
            'history': [], # NEW: Row-by-row history for Excel export
            'total_commission': 0.0, 
            'total_slippage': 0.0, 
            'total_fees': 0.0
        } for fp in self.file_columns}

        
        # --- Action Function Injection (Wrapper for Multi-Action) ---
        # NOTE: This function captures the current execution context.
        # It relies on 'current_file_path' being updated in the loop below.
        def Action(action_type, amount_spec="", file_name=None):
            """
            External function exposed to custom_fn() to execute a trade.
            It transforms the arguments into the old action string format for processing.
            """
            action_type = action_type.upper()
            
            # 1. Build the action string based on the arguments
            if not file_name:
                # Local trade: BUY / BUY-X% / BUY-X$
                action_str = f"{action_type}-{amount_spec}" if amount_spec else action_type
            else:
                # Targeted trade: BUY--File.csv or BUY-X%-File.csv
                if amount_spec:
                    action_str = f"{action_type}-{amount_spec}-{file_name}"
                else:
                    action_str = f"{action_type}--{file_name}"
            
            # 2. Execute the trade and update global totals
            nonlocal total_trades, total_profit
            
            # The current_file_path will be correctly set in the loop below
            # --- NEW: Catch return values for fees ---
            # Pass wallet and portfolio
            invested_change, realized_profit, base_action, comm, slip = self._parse_and_execute_trade(
                action_str, 
                current_file_path, 
                portfolio, 
                wallet,
                numeric_stats,
                stop_loss_orders,
                take_profit_orders,
                trailing_stop_orders,
                sim_settings
            )
            
            if "ERROR" in base_action:
                 custom_print(f"[ERROR] Action('{action_type}', '{amount_spec}', '{file_name}') failed: {base_action}")
            else:
                 # Update overall totals based on realized trades
                 total_profit += realized_profit
                 
                 # --- NEW: Log Fees to Stats ---
                 if base_action != "NONE":
                     numeric_stats[current_file_path]['total_commission'] += comm
                     numeric_stats[current_file_path]['total_slippage'] += slip
                     numeric_stats[current_file_path]['total_fees'] += (comm + slip)
                     
                     # --- NEW: Update History Entry with Action Info ---
                     # We assume 'history' has been initialized for the current row at start of loop
                     if numeric_stats[current_file_path]['history']:
                         last_hist = numeric_stats[current_file_path]['history'][-1]
                         # Concatenate action text if multiple actions occur in one row
                         if last_hist['sim_action']: 
                             last_hist['sim_action'] += f", {base_action}"
                         else: 
                             last_hist['sim_action'] = base_action
                         
                         last_hist['sim_comm'] += comm
                         last_hist['sim_slip'] += slip


        
        # --- Ajout du chemin du projet au sys.path ---
        project_path = self.current_project_root
        path_added = False
        if project_path and project_path not in sys.path:
            sys.path.insert(0, project_path)
            path_added = True
            self.log_to_console(f"[DEBUG] Added project path to sys.path: {project_path}")

        try:
            # --- 3. Run Simulation Loop (Iterate through files and rows) ---
            
            # 3.0 Calculate Total Progress Steps
            total_rows_all_files = 0
            for fp in self.file_columns.keys():
                df = self.data_store.dataframes.get(fp)
                if df is not None:
                    total_rows_all_files += len(df)
            
            current_progress_row = 0
            self.update_progress(0, total_rows_all_files)

            # 3.1. Determine max number of rows to iterate
            max_len = 0
            if self.data_store.dataframes:
                max_len = max(len(df) for df in self.data_store.dataframes.values())
            
            # Init current_file_path to safe default before loop (though loop sets it)
            current_file_path = None

            # 3.2. Iterate row by row (Index-based sync)
            for idx in range(max_len):
                
                # --- CHECK CANCELLATION ---
                if self.cancellation_requested:
                    self.log_to_console("[INFO] Simulation cancelled by user.")
                    break

                # Update row index for ALL files in the data store for cross-file correlation
                for fp in self.dataframes_keys_safe(): # Use helper to avoid modification during iteration issues? No, dict keys are fine.
                     self.data_store.update_row_index(fp, idx)
                
                # Execute logic for each file
                for fp, cols in self.file_columns.items():
                    df = self.data_store.dataframes.get(fp)
                    if df is None or idx >= len(df):
                        continue # Skip if file has fewer rows
                    
                    # --- PROGRESS UPDATE ---
                    current_progress_row += 1
                    if current_progress_row % 50 == 0: # Update every 50 rows to reduce lag
                        self.update_progress(current_progress_row, total_rows_all_files)
                    
                    current_file_path = fp # Set the current file path for getVariable/Action scope
                    row = df.iloc[idx]
                    
                    # --- NEW: Initialize History Entry for this row ---
                    # We record the state (Opening of this step? or Closing?)
                    # Let's record the state relative to this timestamp. 
                    # Note: Action() modifies portfolio in-place, so initially these are values *before* action.
                    # We will update them at the end of the loop iteration to reflect closing values.
                    
                    price_col = next((c for c in cols if c.strip().lower() == "price"), None)
                    curr_price = row[price_col] if price_col else 0
                    
                    # NOTE: With shared funds, 'sim_cash' is Global Cash
                    # 'sim_value' should represent something useful per file? 
                    # Or global equity? 
                    # Let's store Global Cash and Per-File Holding Value to avoid confusion.
                    # Actually, for the Excel export, 'sim_value' is often Total Equity.
                    # Let's calculate Total Global Equity here.
                    
                    current_global_equity = getPortfolioValue_wrapper() # Expensive call? Iterates dict. Should be fine.
                    
                    hist_entry = {
                        'row_idx': idx, 
                        'sim_cash': wallet["cash"], # Global Cash
                        'sim_holdings': portfolio[fp]['holding'],
                        'sim_value': current_global_equity, # GLOBAL EQUITY
                        'sim_action': "",
                        'sim_comm': 0.0,
                        'sim_slip': 0.0,
                        'price': curr_price # Add this
                    }
                    numeric_stats[fp]['history'].append(hist_entry)
                    # --------------------------------------------------
                    
                    # --- Automatic Order Check (Stop Loss / Take Profit / Trailing Stop) ---
                    # Logic: Check price before running strategy logic
                    
                    current_price = row[price_col] if price_col else 0
                    
                    if current_price > 0:
                        
                        # A. Holding Dependent Orders
                        if portfolio[fp]["holding"] > 0:
                            # 1. Trailing Stops
                            for order in trailing_stop_orders[fp][:]:
                                if current_price > order['highest_price']: order['highest_price'] = current_price
                                stop_price = order['highest_price'] * (1.0 - order['dist_amount']) if order['dist_type'] == '%' else order['highest_price'] - order['dist_amount']
                                if current_price <= stop_price:
                                    custom_print(f"[TRAILING STOP] Triggered at {current_price} (Stop: {stop_price:.2f})")
                                    Action("SELL", order['qty'])
                                    if order in trailing_stop_orders[fp]: trailing_stop_orders[fp].remove(order)

                            # 2. Stop Loss
                            for order in stop_loss_orders[fp][:]:
                                if current_price <= order['price']:
                                    custom_print(f"[STOP LOSS] Triggered at {current_price} (Target: {order['price']})")
                                    Action("SELL", order['qty'])
                                    if order in stop_loss_orders[fp]: stop_loss_orders[fp].remove(order)
                            
                            # 3. Take Profit
                            for order in take_profit_orders[fp][:]:
                                if current_price >= order['price']:
                                    custom_print(f"[TAKE PROFIT] Triggered at {current_price} (Target: {order['price']})")
                                    Action("SELL", order['qty'])
                                    if order in take_profit_orders[fp]: take_profit_orders[fp].remove(order)
                        
                        # B. Pending Limit Orders (Trigger -> Action)
                        for order in limit_orders[fp][:]:
                            limit_price = order['price']
                            act = order['action']
                            qty = order['qty']
                            
                            triggered = False
                            if act == "BUY" and current_price <= limit_price: triggered = True
                            elif act == "SELL" and current_price >= limit_price: triggered = True
                            elif act == "SHORT" and current_price >= limit_price: triggered = True
                            elif act == "COVER" and current_price <= limit_price: triggered = True
                            
                            if triggered:
                                custom_print(f"[LIMIT ORDER] Executing {act} at {current_price} (Limit: {limit_price})")
                                Action(act, qty)
                                if order in limit_orders[fp]: limit_orders[fp].remove(order)

                    # -----------------------------------------------------

                    normalized_vars = {}
                    
                    # --- AUTOMATIC VARIABLE LOADING ---
                    for col_name in df.columns:
                        val = row[col_name]
                        clean_name = str(col_name).strip().replace(" ", "_").upper()
                        normalized_vars[clean_name] = val
                        self.var_store.set_variable(clean_name, val)

                    if df.index.name:
                        clean_name = str(df.index.name).strip().replace(" ", "_").upper()
                        val = idx if isinstance(df.index, pd.RangeIndex) else row.name
                        normalized_vars[clean_name] = val
                        self.var_store.set_variable(clean_name, val)
                    
                    # --- INJECT ON_START ---
                    is_on_start = (idx == 0)
                    normalized_vars["ON_START"] = is_on_start
                    global_env["ON_START"] = is_on_start 
                    # ----------------------------------

                    # --- 3.3. Execute Block Chains (Always runs first) ---
                    # CHANGED: Now iterates through ALL chains and executes them sequentially
                    if self.editor_mode == "block":
                        for chain_code in compiled_chains:
                            chain_env = dict(normalized_vars) 
                            
                            # Inject ALL wrappers
                            chain_env['getVariable'] = getVariable_wrapper
                            chain_env['getPrevious'] = getPrevious_wrapper
                            chain_env['getAverage'] = getAverage_wrapper
                            chain_env['getMax'] = getMax_wrapper
                            chain_env['getMin'] = getMin_wrapper
                            chain_env['getVolatility'] = getVolatility_wrapper
                            chain_env['getCrossOver'] = getCrossOver_wrapper
                            chain_env['getCrossUnder'] = getCrossUnder_wrapper
                            chain_env['getCash'] = getCash_wrapper
                            chain_env['getHoldings'] = getHoldings_wrapper
                            chain_env['getPortfolioValue'] = getPortfolioValue_wrapper
                            chain_env['getEntryPrice'] = getEntryPrice_wrapper
                            chain_env['setStopLoss'] = setStopLoss_wrapper
                            chain_env['setTakeProfit'] = setTakeProfit_wrapper
                            chain_env['setTrailingStop'] = setTrailingStop_wrapper
                            chain_env['getStopLossList'] = getStopLossList_wrapper
                            chain_env['getTakeProfitList'] = getTakeProfitList_wrapper
                            chain_env['getTrailingStopList'] = getTrailingStopList_wrapper
                            chain_env['cancelStopLoss'] = cancelStopLoss_wrapper
                            chain_env['cancelTakeProfit'] = cancelTakeProfit_wrapper
                            chain_env['cancelTrailingStop'] = cancelTrailingStop_wrapper
                            chain_env['setCommission'] = setCommission_wrapper
                            chain_env['setSlippage'] = setSlippage_wrapper
                            
                            try:
                                exec(chain_code, chain_env)
                                result = chain_env.get("chain_fn", lambda: None)()
                            except Exception as e:
                                custom_print(f"[ERROR] Block chain failed for {os.path.basename(fp)} at row {idx}: {e}")
                                continue
                            
                            if isinstance(result, str) and result.strip():
                                block_action = result.strip()
                                # Execute immediately instead of breaking
                                if block_action.upper() not in ("NONE", "NULL"):
                                    parts = block_action.split('-')
                                    base = parts[0]
                                    arg = block_action[block_action.find('-')+1:] if '-' in block_action else ""
                                    Action(base, arg, None) 
                                # Removed break here to allow multiple chains to execute
                    
                    # --- 3.4. Execute Python "main_simulation" ---
                    if compiled_custom:
                        custom_env = dict(normalized_vars) 
                        try:
                            exec(compiled_custom, global_env, custom_env)
                            custom_env.get("custom_fn", lambda a: None)(Action) 
                        except Exception as e:
                            custom_print(f"[ERROR] Custom script failed for {os.path.basename(fp)} at row {idx}: {e}")
                            
                    # --- NEW: Update Final State of History Entry (Closing Values) ---
                    # Reflect the state AFTER all actions for this row
                    # Recalculate global equity
                    current_global_equity = getPortfolioValue_wrapper()
                    
                    hist_entry['sim_cash'] = wallet["cash"]
                    hist_entry['sim_holdings'] = portfolio[fp]['holding']
                    hist_entry['sim_value'] = current_global_equity # Updated Global Equity


        except Exception as e:
            self.log_to_console(f"\n[CRITICAL ERROR] Simulation execution failed: {e}")
        
        finally:
            if path_added and project_path in sys.path:
                sys.path.remove(project_path)
                self.log_to_console(f"[DEBUG] Removed project path from sys.path")

        # --- 4. Display Print Output ---
        # Note: ui_print_buffer is NOT used here anymore because custom_print() writes directly to UI queue

        # --- 5. Final Calculation and Output ---
        
        # Calculate final stats for each file (Still needed for DataStore & Excel Export)
        for fp, stats_dict in numeric_stats.items():
            
            df = self.data_store.dataframes.get(fp)
            if df is None or not self.file_columns.get(fp):
                continue
                
            cols = self.file_columns[fp]
            price_col = next((c for c in cols if c.strip().lower() == "price"), None)
            
            final_portfolio = portfolio[fp]
            
            if price_col and len(df) > 0:
                final_price = df.iloc[-1][price_col]
                if final_portfolio["holding"] < 0:
                     final_holding_value = final_portfolio["holding"] * final_price # This is negative (liability)
                else:
                     final_holding_value = final_portfolio["holding"] * final_price
            else:
                final_price = 0
                final_holding_value = 0
                
            trade_profits = stats_dict['trade_profits']
            sum_gains = sum(p for p in trade_profits if p > 0)
            sum_losses = abs(sum(p for p in trade_profits if p < 0))
            
            realized_pl = sum(trade_profits)
            
            # Unrealized: (Holding * Price) - (Holding * AvgPrice)
            holding_qty = final_portfolio["holding"]
            avg_price = final_portfolio["avg_price"]
            unrealized_pl = (holding_qty * final_price) - (holding_qty * avg_price)
            
            # Total Contribution (Profit/Loss for this file)
            profit_loss = realized_pl + unrealized_pl - stats_dict['total_fees']

            file_trades = stats_dict['file_trades']
            wins = stats_dict['wins']
            losses = stats_dict['losses']

            profit_factor = (sum_gains / sum_losses) if sum_losses > 0 else (0.00 if sum_gains == 0 else float('inf'))
            annual_return = 0 
            
            win_rate = (wins / file_trades * 100) if file_trades > 0 else 0
            avg_win = np.mean([p for p in trade_profits if p > 0]) if wins > 0 else 0
            avg_loss = np.mean([p for p in trade_profits if p < 0]) if losses > 0 else 0
            avg_duration = len(df) / max(file_trades, 1) if len(df) > 0 else 0

            # --- STORE COMPUTED VALUES FOR EXPORT ---
            stats_dict['profit_loss'] = profit_loss # Contribution
            stats_dict['profit_factor'] = profit_factor
            stats_dict['annual_return'] = annual_return
            stats_dict['final_value'] = 0 # Not applicable per file in shared mode
            stats_dict['funds_start'] = 0 # Not applicable per file
            stats_dict['sum_gains'] = sum_gains
            stats_dict['final_holding_value'] = final_holding_value
            stats_dict['win_rate'] = win_rate
            stats_dict['avg_win'] = avg_win
            stats_dict['avg_loss'] = avg_loss
            stats_dict['avg_duration'] = avg_duration
            # ----------------------------------------

        # --- Print Standardized Results (AGGREGATED) ---
        # We now calculate global stats instead of printing per-file stats
        
        final_global_equity = getPortfolioValue_wrapper()
        global_pnl = final_global_equity - funds_val
        global_ret = (global_pnl / funds_val) * 100 if funds_val > 0 else 0

        # Aggregators
        g_fees = 0.0
        g_comm = 0.0
        g_slip = 0.0
        g_sum_gains = 0.0 # Realized Gain ($ Sold)
        g_gross_loss = 0.0 # For PF calc
        g_holdings_val = 0.0
        g_trades = 0
        g_wins = 0
        g_losses = 0
        
        # For Averages
        g_total_win_amt = 0.0
        g_total_loss_amt = 0.0
        weighted_duration_sum = 0.0

        for fp, stats in numeric_stats.items():
            g_fees += stats.get('total_fees', 0)
            g_comm += stats.get('total_commission', 0)
            g_slip += stats.get('total_slippage', 0)
            g_sum_gains += stats.get('sum_gains', 0)
            g_holdings_val += stats.get('final_holding_value', 0)
            
            f_trades = stats.get('file_trades', 0)
            g_trades += f_trades
            g_wins += stats.get('wins', 0)
            g_losses += stats.get('losses', 0)
            
            # Reconstruct totals for averages
            g_total_win_amt += (stats.get('avg_win', 0) * stats.get('wins', 0))
            g_total_loss_amt += (stats.get('avg_loss', 0) * stats.get('losses', 0))
            
            # Weighted average duration
            weighted_duration_sum += (stats.get('avg_duration', 0) * f_trades)
            
            # Recalculate Gross Loss for Global PF (Sum Gains / Abs(Gross Loss))
            # We can approximate Gross Loss from (avg_loss * losses)
            # Or iterate trade_profits if we want precision, but avg_loss * losses is good enough if accurate
            # Actually, sum_losses was calculated locally above. Let's trust avg_loss * losses = sum_losses
            g_gross_loss += abs(stats.get('avg_loss', 0) * stats.get('losses', 0))

        # Derived Globals
        g_pf = (g_sum_gains / g_gross_loss) if g_gross_loss > 0 else (0.00 if g_sum_gains == 0 else float('inf'))
        g_win_rate = (g_wins / g_trades * 100) if g_trades > 0 else 0.0
        g_avg_win = (g_total_win_amt / g_wins) if g_wins > 0 else 0.0
        g_avg_loss = (g_total_loss_amt / g_losses) if g_losses > 0 else 0.0
        g_avg_duration = (weighted_duration_sum / g_trades) if g_trades > 0 else 0.0

        self.log_to_console("\n=== Global Simulation Report ===")
        self.log_to_console(f"Profit/Loss: {global_pnl:.2f} (Fees Paid: {g_fees:.2f})")
        self.log_to_console(f" Commission: {g_comm:.2f}, Slippage: {g_slip:.2f}")
        
        pf_str = f"{g_pf:.2f}" if g_pf < 900 else "Inf"
        self.log_to_console(f" Profit Factor: {pf_str}")
        self.log_to_console(f" Annual Return: {global_ret:.2f}%")
        self.log_to_console(f" Starting Funds: {funds_val:.2f}")
        self.log_to_console(f" Final Value: {final_global_equity:.2f}")
        self.log_to_console(f" $ Sold (Realized Gain): {g_sum_gains:.2f}")
        self.log_to_console(f" Holdings Value: {g_holdings_val:.2f}")
        self.log_to_console(f" Trades Executed (Realized): {g_trades}")
        self.log_to_console(f" Win Rate: {g_win_rate:.2f}%")
        self.log_to_console(f" Wins: {g_wins}")
        self.log_to_console(f" Avg Win: {g_avg_win:.2f}")
        self.log_to_console(f" Losses: {g_losses}")
        self.log_to_console(f" Avg Loss: {g_avg_loss:.2f}")
        self.log_to_console(f" Avg Trade Duration: {g_avg_duration:.2f}")
        self.log_to_console(f"Total Money Made: {global_pnl:.2f}$")
        self.log_to_console(f"Overall Profit: {global_ret:.2f}%")
        
        # --- FIX: Populate self.last_numeric_stats at end of run ---
        self.last_numeric_stats = numeric_stats 
        # -----------------------------------------------------------

    def _print_formatted_results(self, stats_map):
        """Helper to print standardized results."""
        # Note: This is now mostly handled in the main function for Shared Wallet formatting,
        # but kept for C++ fallback if needed (though C++ output parsing differs).
        pass

    def dataframes_keys_safe(self):
        """Helper to get keys of dataframes safely."""
        return list(self.data_store.dataframes.keys())

    # ----------------- Save/Export -----------------
    def save_simulation_result(self):
        # FIX: Check last_numeric_stats instead of last_results
        if not hasattr(self, "last_numeric_stats") or not self.last_numeric_stats:
            messagebox.showwarning("No Results", "Run a simulation first before saving results.")
            return

        popup = ctk.CTkToplevel(self.root)
        popup.title("Choose Save Format")
        popup.geometry("320x170")
        popup.resizable(False, False)
        popup.grab_set()

        popup.update_idletasks()
        x = (popup.winfo_screenwidth() // 2) - (320 // 2)
        y = (popup.winfo_screenheight() // 2) - (170 // 2)
        popup.geometry(f"+{x}+{y}")

        ctk.CTkLabel(popup, text="Choose file format:", font=("Arial", 11, "bold")).pack(pady=10)

        def save_excel():
            popup.destroy()
            self.export_to_excel()

        def save_rsist():
            popup.destroy()
            base_dir = os.path.dirname(os.path.abspath(__file__))
            sim_dir = os.path.join(os.path.dirname(base_dir), "my_simulations")
            os.makedirs(sim_dir, exist_ok=True)

            file_path = filedialog.asksaveasfilename(
                initialdir=sim_dir,
                defaultextension=".rsist",
                filetypes=[("Resist Files", "*.rsist"), ("All Files", "*.*")],
                title="Save Simulation Result"
            )
            if not file_path:
                return

            try:
                # --- RSIST EXPORT LOGIC ---
                with open(file_path, "w", encoding="utf-8") as f:
                    for fp, stats in self.last_numeric_stats.items():
                        fname = os.path.basename(fp)
                        
                        # 1. Header Block
                        f.write(f"{fname}\n-----\n")
                        
                        # 2. Stats (14 lines standard)
                        f.write(f"{stats.get('profit_loss', 0):.2f}\n")
                        # --- ADD FEES TO RSIST ---
                        f.write(f"{stats.get('total_fees', 0):.2f}\n") # Fees Total
                        f.write(f"{stats.get('total_commission', 0):.2f}\n") # Comm
                        f.write(f"{stats.get('total_slippage', 0):.2f}\n") # Slip
                        # -------------------------
                        f.write(f"{stats.get('profit_factor', 0):.2f}\n")
                        f.write(f"{stats.get('annual_return', 0):.2f}\n")
                        f.write(f"{stats.get('funds_start', 0):.2f}\n")
                        f.write(f"{stats.get('final_value', 0):.2f}\n")
                        f.write(f"{stats.get('sum_gains', 0):.2f}\n") # $ Sold
                        f.write(f"{stats.get('final_holding_value', 0):.2f}\n")
                        f.write(f"{stats.get('file_trades', 0)}\n") # Trades Executed
                        f.write(f"{stats.get('win_rate', 0):.2f}\n")
                        f.write(f"{stats.get('wins', 0)}\n")
                        f.write(f"{stats.get('avg_win', 0):.2f}\n") # Avg Win seems to use 4 decimals in sample
                        f.write(f"{stats.get('losses', 0)}\n")
                        f.write(f"{stats.get('avg_loss', 0):.2f}\n") # Avg Loss
                        f.write(f"{stats.get('avg_duration', 0):.2f}\n")
                        
                        f.write("-----\n")
                        
                        # 3. Action Logs (Updated to full history with NONE)
                        # We use 'history' instead of 'actions' so we can record every row.
                        history = stats.get('history', [])
                        if not history:
                             # Fallback to actions if history missing (shouldn't happen with new logic)
                             for action in stats.get('actions', []):
                                p = action.get('price', 0)
                                t = action.get('type', 'UNKNOWN')
                                f.write(f"{p}, {t}\n")
                        else:
                             for h in history:
                                 p = h.get('price', 0)
                                 act = h.get('sim_action', '')
                                 if not act:
                                     act = "NONE"
                                 f.write(f"{p}, {act}\n")
                            
                        f.write("&&&&&\n")
                        
                messagebox.showinfo("Success", f"Simulation result saved to {file_path}")
            except Exception as e:
                messagebox.showerror("Save Error", f"Could not save file:\n{e}")

        btn_frame = ctk.CTkFrame(popup)
        btn_frame.pack(pady=10, padx=20, fill="x")

        ctk.CTkButton(btn_frame, text="Save as Excel (.xlsx)", command=save_excel).pack(pady=6, fill="x")
        ctk.CTkButton(btn_frame, text="Save as Resist (.rsist)", command=save_rsist).pack(pady=6, fill="x")
        ctk.CTkButton(popup, text="Cancel", command=popup.destroy).pack(pady=4)

    def export_to_excel(self):
        # FIX: Check last_numeric_stats instead of last_results
        if not self.last_numeric_stats:
            messagebox.showwarning("No Results", "Run a simulation first before exporting to Excel.")
            return

        base_dir = os.path.dirname(os.path.abspath(__file__))
        sim_dir = os.path.join(os.path.dirname(base_dir), "my_simulations")
        os.makedirs(sim_dir, exist_ok=True)

        file_path = filedialog.asksaveasfilename(
            initialdir=sim_dir,
            defaultextension=".xlsx",
            filetypes=[("Excel Files", "*.xlsx")],
            title="Export Simulation to Excel"
        )
        if not file_path:
            return
            
        # --- USE THE NEW EXPORTER FUNCTION ---
        success, msg = export_simulation_to_excel(file_path, self.last_numeric_stats, self.data_store)
        
        if success:
             messagebox.showinfo("Success", f"Excel exported to {file_path}")
        else:
             messagebox.showerror("Export Error", f"Could not save Excel file:\n{msg}")

    def _show_error(self, title, message):
        err = ctk.CTkToplevel(self.root)
        err.title(title)
        err.geometry("+{}+{}".format(
            self.root.winfo_screenwidth() // 2 - 150,
            self.root.winfo_screenheight() // 2 - 50
        ))
        err.grab_set()
        ctk.CTkLabel(err, text=message, wraplength=420, justify="left").pack(padx=15, pady=(15, 10))
        ctk.CTkButton(err, text="OK", command=err.destroy, width=80).pack(pady=(0, 10))