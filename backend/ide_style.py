import tkinter as tk
import re

class SyntaxHighlighter:
    """
    A simple syntax highlighter for a CustomTkinter Text widget.
    It applies highlighting on demand based on regex patterns.
    """
    
    def __init__(self, text_widget):
        """
        Initializes the highlighter.
        
        Args:
            text_widget: The ctk.CTkTextbox widget to apply highlighting to.
        """
        self.text_widget = text_widget
        
        # --- THIS IS THE FIX ---
        # 1. Define keywords FIRST, but *without* the \b boundaries
        self.keyword_list_group = r'(if|else|elif|for|while|in|def|class|return|import|from|True|False|None|self|with|as|try|except|finally|pass|break|continue|lambda|yield|global|nonlocal|is|not|and|or)'
        # --- END FIX ---

        # 2. Define Regex Patterns for different syntax categories
        self.categories = {
            'comment': r'#.*',
            'string': r'([fFrR]?)(\""".*?"""|\'\'\'.*?\'\'\'|".*?"|\'.*?\')',
            'function_def': r'\bdef\s+(\w+)\s*\(', # Captures 'func_name'
            
            # FIX: Use the new group. The \b...(\w+)\s*\( handles the boundaries.
            'function_call': rf'\b(?!{self.keyword_list_group}\b)(\w+)\s*\(',
            
            # FIX: Apply the \b boundaries here
            'keyword': rf'\b{self.keyword_list_group}\b', 
            
            'number': r'\b\d+([\.]\d+)?\b',
            'parens': r'[(){}\[\]]',
        }
        
        # 3. Define the color scheme
        self.colors = {
            'keyword': '#C586C0',     # Purple (for keywords like if, def, self)
            'function_def': '#9CDCFE', # Blue (for function definition names)
            'function_call': '#9CDCFE', # Blue (for function calls)
            'parens': '#FFD700',      # Yellow (for all parentheses)
            'number': '#CE9178',      # Orange (for numbers)
            'string': '#CE9178',      # Orange/Brown (for strings)
            'comment': '#6A9955',      # Green (for comments)
            'default': self.text_widget.cget('text_color') # Default text color
        }
        
        # 4. Configure the tags in the text widget
        self._configure_tags()

    def _configure_tags(self):
        """Sets up the color tags in the text widget."""
        for category, color in self.colors.items():
            if category != 'default':
                self.text_widget.tag_config(category, foreground=color)

    def clear_highlighting(self):
        """Removes all syntax highlighting tags from the text."""
        for category in self.colors:
            if category != 'default':
                self.text_widget.tag_remove(category, '1.0', tk.END)

    def highlight_text(self):
        """
        Applies all highlighting rules to the entire text widget.
        This is done in a specific order to ensure strings and comments
        are handled first, preventing keywords inside them from being colored.
        
        NOTE: This method assumes the widget state is handled by the caller.
        """
        self.clear_highlighting()
        
        text = self.text_widget.get('1.0', tk.END)
        if not text:
            return

        # Priority order: Apply container tags first (comments/strings)
        # function_def must come before function_call
        priority_order = ['comment', 'string', 'function_def', 'function_call', 'keyword', 'number', 'parens']
        
        for category in priority_order:
            pattern = self.categories[category]
            
            # --- THIS IS THE FIX ---
            # Set the regex flags: only use DOTALL for strings, as
            # it was causing the comment regex (r'#.*') to match the entire file.
            flags = re.DOTALL if category == 'string' else 0
            # --- END FIX ---
            
            # Use the 'flags' variable here
            for match in re.finditer(pattern, text, flags):
                start = -1
                end = -1
                
                # Special cases for capturing groups
                if category == 'string':
                    if match.lastindex and match.lastindex >= 2:
                        # Group 2 is the string content, Group 1 is the f/r prefix
                        start, end = match.span(2)
                    else:
                        continue # Should not happen
                
                elif category == 'function_def':
                    if match.lastindex and match.lastindex >= 1:
                        # Group 1 is the function name
                        start, end = match.span(1)
                    else:
                        continue
                        
                elif category == 'function_call':
                    if match.lastindex and match.lastindex >= 1:
                        # Group 1 is the function name
                        start, end = match.span(1)
                    else:
                        continue
                
                else:
                    # Normal case for all other tokens (full match)
                    start, end = match.span()

                
                if start >= 0 and end >= 0:
                    # Apply the tag
                    start_index = f'1.0 + {start}c'
                    end_index = f'1.0 + {end}c'
                    self.text_widget.tag_add(category, start_index, end_index)