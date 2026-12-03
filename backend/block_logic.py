#FILE FOR BLOCKCHAIN SIMULATION LOGIC

import numpy as np
import pandas as pd
import os
import re # Added regex import

class VariableStore:
    """Singleton class to store variables and their values for chain execution."""
    _instance = None

    def __init__(self):
        if VariableStore._instance is not None:
            raise RuntimeError("VariableStore is a singleton! Use get_instance().")
        self.variables = {}  # Example: { "OPEN PRICE": 118.21 }
        VariableStore._instance = self

    @classmethod
    def get_instance(cls):
        """Return the singleton instance, create it if needed."""
        if cls._instance is None:
            cls._instance = VariableStore()
        return cls._instance

    def set_variable(self, name, value):
        """Store or update a variable value."""
        self.variables[name] = value

    def get_value(self, name):
        """Get a variable value, converting NumPy scalars to Python types if needed."""
        value = self.variables.get(name)
        if isinstance(value, np.generic):
            return value.item()
        return value


class SimulationDataStore:
    """
    Stores all loaded CSV dataframes and provides lookup functions
    for the custom Python strategy to access data, including statistics.
    """
    
    def __init__(self):
        self.dataframes = {}        # { file_path: DataFrame }
        self.file_cols = {}         # { file_path: [col_names] }
        self.current_row_data = {}  # { file_path: current_row_index }
        
    def load_data(self, file_path, df, columns):
        """Registers a new dataframe and its columns."""
        self.dataframes[file_path] = df
        self.file_cols[file_path] = columns

    def update_row_index(self, file_path, index):
        """Updates the current row index being processed for a given file."""
        self.current_row_data[file_path] = index

    def _resolve_file_path(self, file_name=None, current_file_path=None):
        """Helper to resolve the target file path."""
        target_path = None
        if file_name:
            for fp in self.dataframes.keys():
                if os.path.basename(fp) == file_name:
                    target_path = fp
                    break
        elif current_file_path:
            target_path = current_file_path
        return target_path

    def _normalize_var_name(self, df, variable_name):
        """Helper to normalize variable name using DataFrame columns."""
        normalized = variable_name.strip()
        if normalized not in df.columns:
            for col in df.columns:
                if str(col).strip().upper() == normalized.upper():
                    return col
            return None # Not found
        return normalized

    def _get_series_slice(self, lookback, variable_name, file_name, current_file_path):
        """Helper to get a slice of data for the last 'lookback' rows."""
        target_path = self._resolve_file_path(file_name, current_file_path)
        if not target_path or target_path not in self.dataframes:
            return None
        
        df = self.dataframes[target_path]
        current_index = self.current_row_data.get(target_path)
        
        if current_index is None:
            return None
            
        real_var_name = self._normalize_var_name(df, variable_name)
        if not real_var_name:
            return None

        start_index = current_index - lookback + 1
        end_index = current_index + 1 # Slice is exclusive at the end
        
        if start_index < 0:
            start_index = 0 # Handle early rows by truncating
            
        if start_index >= end_index:
             return None

        return df.iloc[start_index:end_index][real_var_name]

    def get_variable(self, variable_name, file_name=None, current_file_path=None):
        """Retrieves a variable's value from the CURRENT row."""
        target_path = self._resolve_file_path(file_name, current_file_path)
        if not target_path or target_path not in self.dataframes:
            return None
        
        df = self.dataframes[target_path]
        current_index = self.current_row_data.get(target_path)
        if current_index is None:
            return None
        
        real_var_name = self._normalize_var_name(df, variable_name)
        if not real_var_name:
            return None

        try:
            if 0 <= current_index < len(df):
                value = df.iloc[current_index].get(real_var_name)
                if isinstance(value, np.generic):
                    return value.item()
                return value
        except Exception:
            return None
        return None

    def get_previous(self, lookback, variable_name, file_name=None, current_file_path=None):
        """Retrieves a variable's value from 'lookback' rows BEFORE the current row."""
        target_path = self._resolve_file_path(file_name, current_file_path)
        if not target_path or target_path not in self.dataframes:
            return None
        
        df = self.dataframes[target_path]
        current_index = self.current_row_data.get(target_path)
        
        if current_index is None:
            return None

        target_index = current_index - lookback
        
        real_var_name = self._normalize_var_name(df, variable_name)
        if not real_var_name:
            return None

        if target_index < 0 or target_index >= len(df):
            return None

        try:
            value = df.iloc[target_index].get(real_var_name)
            if isinstance(value, np.generic):
                return value.item()
            return value
        except Exception:
            return None

    def get_average(self, lookback, variable_name, file_name=None, current_file_path=None):
        """Calculates the average (SMA) of the last 'lookback' rows."""
        series = self._get_series_slice(lookback, variable_name, file_name, current_file_path)
        if series is None or series.empty:
            return 0
        return series.mean()

    def get_max(self, lookback, variable_name, file_name=None, current_file_path=None):
        """Calculates the maximum value of the last 'lookback' rows."""
        series = self._get_series_slice(lookback, variable_name, file_name, current_file_path)
        if series is None or series.empty:
            return 0
        return series.max()

    def get_min(self, lookback, variable_name, file_name=None, current_file_path=None):
        """Calculates the minimum value of the last 'lookback' rows."""
        series = self._get_series_slice(lookback, variable_name, file_name, current_file_path)
        if series is None or series.empty:
            return 0
        return series.min()
    
    def get_volatility(self, lookback, variable_name, file_name=None, current_file_path=None):
        """Calculates standard deviation of the last 'lookback' rows."""
        series = self._get_series_slice(lookback, variable_name, file_name, current_file_path)
        if series is None or series.empty:
            return 0
        return series.std()

    def get_crossover(self, var1_name, var2_name, file_name=None, current_file_path=None):
        """Returns True if var1 crossed ABOVE var2 in the current step."""
        # Current values
        curr_v1 = self.get_variable(var1_name, file_name, current_file_path)
        curr_v2 = self.get_variable(var2_name, file_name, current_file_path)
        
        # Previous values (1 step back)
        prev_v1 = self.get_previous(1, var1_name, file_name, current_file_path)
        prev_v2 = self.get_previous(1, var2_name, file_name, current_file_path)
        
        if None in (curr_v1, curr_v2, prev_v1, prev_v2):
            return False
            
        return prev_v1 <= prev_v2 and curr_v1 > curr_v2

    def get_crossunder(self, var1_name, var2_name, file_name=None, current_file_path=None):
        """Returns True if var1 crossed BELOW var2 in the current step."""
        # Current values
        curr_v1 = self.get_variable(var1_name, file_name, current_file_path)
        curr_v2 = self.get_variable(var2_name, file_name, current_file_path)
        
        # Previous values (1 step back)
        prev_v1 = self.get_previous(1, var1_name, file_name, current_file_path)
        prev_v2 = self.get_previous(1, var2_name, file_name, current_file_path)
        
        if None in (curr_v1, curr_v2, prev_v1, prev_v2):
            return False
            
        return prev_v1 >= prev_v2 and curr_v1 < curr_v2


class BlockChainBuilder:
    # ... (No changes here, keeping SNAP constants if used elsewhere)
    SNAP_X_TOLERANCE = 20   
    SNAP_Y_TOLERANCE = 25   

    def __init__(self, logic_blocks):
        self.logic_blocks = logic_blocks

    def build_chains(self):
        """Return a list of chains, each chain is a list of blocks from left to right."""
        chains = []
        visited = set()

        for block in self.logic_blocks:
            if id(block) in visited:
                continue

            left_neighbor = self._get_left_neighbor(block)
            if left_neighbor:
                continue  # skip, we’ll find this chain starting from the true leftmost block

            chain = []
            current = block
            while current and id(current) not in visited:
                visited.add(id(current))
                chain.append(current)
                current = self._get_right_neighbor(current)

            if chain:
                chains.append(chain)

        return chains

    def _get_left_neighbor(self, block):
        """
        Return the left neighbor (block immediately to the left) if one is visually close.
        """
        bx1, by1, bx2, by2 = block["coords"]
        b_mid_y = (by1 + by2) / 2

        closest_block = None
        closest_dist = float("inf")

        for other in self.logic_blocks:
            if other is block:
                continue

            ox1, oy1, ox2, oy2 = other["coords"]
            o_mid_y = (oy1 + oy2) / 2

            horizontal_gap = bx1 - ox2
            vertical_gap = abs(b_mid_y - o_mid_y)

            if (
                0 < horizontal_gap <= self.SNAP_X_TOLERANCE
                and vertical_gap <= self.SNAP_Y_TOLERANCE
            ):
                if horizontal_gap < closest_dist:
                    closest_dist = horizontal_gap
                    closest_block = other

        return closest_block

    def _get_right_neighbor(self, block):
        """
        Return the right neighbor (block immediately to the right) if one is visually close.
        """
        bx1, by1, bx2, by2 = block["coords"]
        b_mid_y = (by1 + by2) / 2

        closest_block = None
        closest_dist = float("inf")

        for other in self.logic_blocks:
            if other is block:
                continue

            ox1, oy1, ox2, oy2 = other["coords"]
            o_mid_y = (oy1 + oy2) / 2

            horizontal_gap = ox1 - bx2
            vertical_gap = abs(b_mid_y - o_mid_y)

            if (
                0 < horizontal_gap <= self.SNAP_X_TOLERANCE
                and vertical_gap <= self.SNAP_Y_TOLERANCE
            ):
                if horizontal_gap < closest_dist:
                    closest_dist = horizontal_gap
                    closest_block = other

        return closest_block



class PythonTranslator:
    """Translates a chain of blocks into valid Python code."""

    def __init__(self, variable_store):
        self.variable_store = variable_store

    def translate_chain(self, chain):
        """
        Translate a chain of blocks into valid Python code.
        
        UPDATED: Now handles PREV(...) blocks converting them to getPrevious(X, "Var").
        """
        condition_parts = []
        after_colon_parts = []
        in_condition = True

        for block in chain:
            text = block["text"]

            if text == "IF":
                condition_parts.append("if")
            elif text == "AND":
                condition_parts.append("and")
            elif text == "OR":
                condition_parts.append("or")
            elif text == "(":
                condition_parts.append("(")
            elif text == ")":
                condition_parts.append(")")
            elif text == "-->":
                in_condition = False
            
            # --- ACTION BLOCKS (Return String Logic) ---
            elif text.upper() == "BUY":
                part = 'return "BUY"'
                (after_colon_parts if not in_condition else condition_parts).append(part)
            elif text.upper() == "SELL":
                part = 'return "SELL"'
                (after_colon_parts if not in_condition else condition_parts).append(part)
            elif text.upper().startswith("BUY-") or text.upper().startswith("SELL-"):
                part = f'return "{text.upper()}"'
                (after_colon_parts if not in_condition else condition_parts).append(part)
            # -------------------------------------------

            # --- PREVIOUS VALUE BLOCK ---
            # Checks for pattern PREV(1, "Price")
            elif text.startswith("PREV("):
                # The text is already formatted like PREV(X, "Var") by the UI
                # We simply map it to getPrevious call string
                # Example input: PREV(1, "Price") -> Output: getPrevious(1, "Price")
                func_call = text.replace("PREV", "getPrevious", 1)
                (after_colon_parts if not in_condition else condition_parts).append(func_call)
            # ----------------------------

            elif text == "=":
                condition_parts.append("==" if in_condition else "==")
            # --- FIX: Handle comparison operators explicitly ---
            elif text in [">", "<", ">=", "<=", "!=", "+", "-", "*", "/"]:
                (after_colon_parts if not in_condition else condition_parts).append(text)
            # ---------------------------------------------------
            else:
                # Logic to distinguish between Numbers and Variables
                is_number = False
                try:
                    float(text)
                    is_number = True
                except ValueError:
                    pass

                if is_number:
                    # It's a raw number, append as is
                    (after_colon_parts if not in_condition else condition_parts).append(text)
                else:
                    # It's a variable name. We use getVariable() to ensure robust lookup.
                    clean_name = text.strip()
                    code_segment = f'getVariable("{clean_name}")'
                    (after_colon_parts if not in_condition else condition_parts).append(code_segment)

        # Build final code
        if condition_parts:
            code = " ".join(condition_parts) + ":"
            if after_colon_parts:
                code += "\n    " + " ".join(after_colon_parts)
        else:
            code = " ".join(after_colon_parts or condition_parts)

        return code