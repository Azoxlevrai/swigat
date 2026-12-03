import os
import shutil
import subprocess
import sys
import tkinter as tk
from tkinter import Menu, messagebox, ttk, filedialog
import customtkinter as ctk

# Try importing send2trash for recycling bin support (safer delete)
try:
    from send2trash import send2trash
except ImportError:
    send2trash = None

class FileTree(ctk.CTkFrame):
    def __init__(self, master, root_path=None, on_file_open=None, on_run_simulation=None):
        super().__init__(master)
        
        self.root_path = root_path
        self.on_file_open = on_file_open
        self.on_run_simulation = on_run_simulation
        
        # Clipboard state
        # { 
        #   'action': 'cut' | 'copy', 
        #   'source_path': str, 
        #   'node_info': { 'id': item_id, 'parent': parent_id, 'index': index } (only for cut restoration)
        # }
        self.clipboard = None 
        
        # Grid layout
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(0, weight=1)

        # Configure Style to match dark theme
        self.style = ttk.Style()
        self.style.theme_use("default")
        
        # Colors adjusted for a dark IDE look
        bg_color = "#2b2b2b"
        fg_color = "#e0e0e0"
        sel_bg = "#1f6aa5"
        sel_fg = "#ffffff"

        self.style.configure("Treeview", 
                             background=bg_color, 
                             foreground=fg_color, 
                             fieldbackground=bg_color, 
                             borderwidth=0,
                             rowheight=25,
                             font=("Arial", 11))
                             
        self.style.map("Treeview", 
                       background=[("selected", sel_bg)],
                       foreground=[("selected", sel_fg)])
        
        self.style.layout("Treeview", [('Treeview.treearea', {'sticky': 'nswe'})]) 

        # Treeview Widget
        self.tree = ttk.Treeview(self, show="tree", selectmode="browse", style="Treeview")
        self.tree.grid(row=0, column=0, sticky="nsew")
        
        # Scrollbar
        self.scrollbar = ctk.CTkScrollbar(self, command=self.tree.yview)
        self.scrollbar.grid(row=0, column=1, sticky="ns")
        self.tree.configure(yscrollcommand=self.scrollbar.set)
        
        # Bindings
        self.tree.bind("<Double-1>", self._on_double_click)
        self.tree.bind("<Button-3>", self._on_right_click) # Windows/Linux Right Click
        if sys.platform == "darwin":
            self.tree.bind("<Button-2>", self._on_right_click) # MacOS Right Click

        # Initial Population
        if self.root_path:
            self.populate_tree(self.root_path)

    def populate_tree(self, folder_path):
        """Clears and repopulates the file tree from the given folder path."""
        self.root_path = folder_path
        
        # Clear existing items
        for item in self.tree.get_children():
            self.tree.delete(item)
            
        if not folder_path or not os.path.exists(folder_path):
            return

        root_name = os.path.basename(folder_path)
        # Insert root node
        root_node = self.tree.insert("", "end", text=root_name, open=True, values=[folder_path])
        self._populate_recursive(root_node, folder_path)

    def _populate_recursive(self, parent_node, path):
        try:
            # Sort: Directories first, then files, alphabetical
            items = sorted(os.listdir(path), key=lambda x: (not os.path.isdir(os.path.join(path, x)), x.lower()))
            
            for item in items:
                full_path = os.path.join(path, item)
                
                # Skip hidden/system files
                if item.startswith('.') or item in ("__pycache__", "venv", ".git", ".idea", ".DS_Store"):
                    continue
                    
                is_dir = os.path.isdir(full_path)
                
                # Values[0] stores the full file path
                oid = self.tree.insert(parent_node, "end", text=item, open=False, values=[full_path])
                
                if is_dir:
                    self._populate_recursive(oid, full_path)
                    
        except PermissionError:
            pass # Skip folders we can't access

    def refresh_tree(self):
        """Refreshes the tree structure."""
        if self.root_path:
            self.populate_tree(self.root_path)

    # --- Event Handlers ---

    def _on_double_click(self, event):
        item_id = self.tree.identify_row(event.y)
        if not item_id:
            return
        
        file_path = self.tree.item(item_id, "values")[0]
        if os.path.isfile(file_path):
            if self.on_file_open:
                self.on_file_open(file_path)

    def _on_right_click(self, event):
        item_id = self.tree.identify_row(event.y)
        if not item_id:
            return
            
        self.tree.selection_set(item_id)
        file_path = self.tree.item(item_id, "values")[0]
        is_dir = os.path.isdir(file_path)
        
        # Create Context Menu
        menu = Menu(self, tearoff=0, bg="#2b2b2b", fg="white", activebackground="#1f6aa5", activeforeground="white")
        
        if not is_dir:
            # --- FILES ---
            menu.add_command(label="Run simulation with this file", command=lambda: self.on_run_simulation(file_path) if self.on_run_simulation else None)
            menu.add_separator()
            menu.add_command(label="Cut", command=lambda: self._cut_item(item_id, file_path))
            menu.add_command(label="Copy", command=lambda: self._copy_item(file_path))
            # Replaced "Open with..." with "Open folder location"
            menu.add_command(label="Open in file explorer", command=lambda: self._open_folder_location(file_path))
            menu.add_separator()
            menu.add_command(label="Rename", command=lambda: self._rename_item(item_id, file_path))
            menu.add_command(label="Delete", command=lambda: self._delete_item(item_id, file_path))
            
        else:
            # --- FOLDERS ---
            menu.add_command(label="New File", command=lambda: self._new_file(file_path))
            menu.add_command(label="New Folder", command=lambda: self._new_folder(file_path))
            menu.add_separator()
            menu.add_command(label="Open in file explorer", command=lambda: self._open_in_explorer(file_path))
            menu.add_separator()
            menu.add_command(label="Cut", command=lambda: self._cut_item(item_id, file_path))
            menu.add_command(label="Copy", command=lambda: self._copy_item(file_path))
            
            # Paste is only available if we have something in clipboard
            if self.clipboard:
                action_name = "Paste"
                if self.clipboard['action'] == 'cut':
                    action_name = "Paste (Move)"
                elif self.clipboard['action'] == 'copy':
                    action_name = "Paste (Copy)"
                menu.add_command(label=action_name, command=lambda: self._paste_item(file_path))
            else:
                menu.add_command(label="Paste", state="disabled")

            menu.add_separator()
            menu.add_command(label="Rename", command=lambda: self._rename_item(item_id, file_path))
            menu.add_command(label="Delete", command=lambda: self._delete_item(item_id, file_path))
        
        menu.tk_popup(event.x_root, event.y_root)

    # --- Actions Logic ---

    def _restore_cut_item(self):
        """Restores a previously cut item to the tree view if it wasn't moved."""
        if self.clipboard and self.clipboard['action'] == 'cut' and self.clipboard.get('node_info'):
            info = self.clipboard['node_info']
            try:
                # Re-attach the node to its parent at the original index
                if self.tree.exists(info['id']) and self.tree.exists(info['parent']):
                     self.tree.move(info['id'], info['parent'], info['index'])
            except tk.TclError:
                pass 

    def _cut_item(self, item_id, path):
        self._restore_cut_item()
        
        parent_id = self.tree.parent(item_id)
        index = self.tree.index(item_id)
        
        self.clipboard = {
            'action': 'cut', 
            'source_path': path,
            'node_info': {'id': item_id, 'parent': parent_id, 'index': index}
        }
        self.tree.detach(item_id)

    def _copy_item(self, path):
        self._restore_cut_item()
        self.clipboard = None

        self.clipboard = {
            'action': 'copy',
            'source_path': path,
            'node_info': None
        }

    def _paste_item(self, dest_folder):
        if not self.clipboard:
            return
            
        src = self.clipboard['source_path']
        fname = os.path.basename(src)
        dst = os.path.join(dest_folder, fname)
        
        try:
            if os.path.isdir(src):
                if os.path.commonpath([dest_folder, src]) == os.path.abspath(src):
                    messagebox.showerror("Error", "Cannot paste a folder into itself.")
                    self._restore_cut_item()
                    self.clipboard = None
                    return

            if os.path.exists(dst):
                if not messagebox.askyesno("Overwrite?", f"'{fname}' already exists in this folder.\nOverwrite?"):
                    if self.clipboard['action'] == 'cut':
                        self._restore_cut_item()
                        self.clipboard = None
                    return
                if os.path.isdir(dst):
                    shutil.rmtree(dst)
                else:
                    os.remove(dst)

            if self.clipboard['action'] == 'cut':
                shutil.move(src, dst)
                self.clipboard = None 
            else:
                if os.path.isdir(src):
                    shutil.copytree(src, dst)
                else:
                    shutil.copy2(src, dst)
            
            self.refresh_tree()
            
        except Exception as e:
            messagebox.showerror("Paste Error", f"Failed to paste:\n{e}")
            self._restore_cut_item()
            self.clipboard = None

    def _open_folder_location(self, path):
        """Opens the file explorer with the file selected (Windows/Mac) or opens parent folder (Linux)."""
        try:
            if sys.platform == "win32":
                # explorer /select, <path>
                path = os.path.normpath(os.path.abspath(path))
                subprocess.Popen(f'explorer /select,"{path}"')
            elif sys.platform == "darwin":
                # open -R <path>
                subprocess.Popen(["open", "-R", path])
            else:
                # Linux fallback: open parent directory
                parent_dir = os.path.dirname(path)
                subprocess.Popen(["xdg-open", parent_dir])
        except Exception as e:
            messagebox.showerror("Error", f"Could not open folder location:\n{e}")

    def _rename_item(self, item_id, path):
        base_name = os.path.basename(path)
        new_name = ctk.CTkInputDialog(text=f"Rename '{base_name}' to:", title="Rename").get_input()
        
        if not new_name or new_name == base_name:
            return
            
        dir_name = os.path.dirname(path)
        new_path = os.path.join(dir_name, new_name)
        
        try:
            os.rename(path, new_path)
            self.tree.item(item_id, text=new_name, values=[new_path])
        except Exception as e:
            messagebox.showerror("Rename Error", f"Failed to rename:\n{e}")

    def _delete_item(self, item_id, path):
        msg = f"Are you sure you want to delete '{os.path.basename(path)}'?"
        if not send2trash:
             msg += "\n\nWARNING: This will be PERMANENT (Recycle bin not available)."
        else:
             msg += "\n(Item will be moved to Bin)"

        if not messagebox.askyesno("Confirm Delete", msg):
            return

        try:
            if send2trash:
                send2trash(path)
            else:
                if os.path.isdir(path):
                    shutil.rmtree(path)
                else:
                    os.remove(path)
            
            self.tree.delete(item_id)
        except Exception as e:
            messagebox.showerror("Delete Error", f"Failed to delete:\n{e}")

    def _new_file(self, parent_folder):
        name = ctk.CTkInputDialog(text="Enter new file name (e.g., script.py):", title="New File").get_input()
        if not name: return
        
        path = os.path.join(parent_folder, name)
        try:
            with open(path, 'w') as f:
                pass 
            self.refresh_tree()
        except Exception as e:
            messagebox.showerror("Error", str(e))

    def _new_folder(self, parent_folder):
        name = ctk.CTkInputDialog(text="Enter new folder name:", title="New Folder").get_input()
        if not name: return
        
        path = os.path.join(parent_folder, name)
        try:
            os.makedirs(path, exist_ok=True)
            self.refresh_tree()
        except Exception as e:
            messagebox.showerror("Error", str(e))

    def _open_in_explorer(self, path):
        """Opens the OS file explorer at the specified folder."""
        try:
            if sys.platform == "win32":
                os.startfile(path)
            elif sys.platform == "darwin":
                subprocess.Popen(["open", path])
            else:
                subprocess.Popen(["xdg-open", path])
        except Exception as e:
             messagebox.showerror("Error", f"Could not open file explorer:\n{e}")