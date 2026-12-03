import os
import pandas as pd
from openpyxl import Workbook
from openpyxl.utils.dataframe import dataframe_to_rows
from openpyxl.styles import Font

def export_simulation_to_excel(file_path, numeric_stats, data_store):
    """
    Exports simulation results to an Excel file with:
    1. Summary Sheet: 
       - Top: General Stats table.
       - Bottom: Detailed Timeline (Date, Funds, Holdings, Actions, etc) for all files combined.
    2. Per-File Sheets: Full original data + simulation state columns.
    """
    try:
        wb = Workbook()
        ws_summary = wb.active
        ws_summary.title = "Summary"
        
        # --- SECTION 1: GLOBAL STATISTICS (SUMMARY SHEET) ---
        ws_summary.append(["SIMULATION STATISTICS"])
        ws_summary["A1"].font = Font(bold=True, size=14)
        
        summary_data = []
        for fp, stats in numeric_stats.items():
            row = {
                "File": os.path.basename(fp),
                "Profit/Loss": stats.get('profit_loss', 0),
                "Profit Factor": stats.get('profit_factor', 0),
                "Annual Return %": stats.get('annual_return', 0),
                "Total Fees": stats.get('total_fees', 0),
                "Total Commission": stats.get('total_commission', 0),
                "Total Slippage": stats.get('total_slippage', 0),
                "Starting Funds": stats.get('funds_start', 0),
                "Final Funds": stats.get('final_value', 0),
                "Win Rate %": stats.get('win_rate', 0),
                "Trades": stats.get('file_trades', 0),
                "Wins": stats.get('wins', 0),
                "Losses": stats.get('losses', 0)
            }
            summary_data.append(row)
            
        df_summary = pd.DataFrame(summary_data)
        
        # Write stats table
        for r in dataframe_to_rows(df_summary, index=False, header=True):
            ws_summary.append(r)
            
        ws_summary.append([]) # Spacer
        ws_summary.append([]) # Spacer

        # --- SECTION 2: DETAILED TIMELINE IN SUMMARY (Funds, Date, Holdings, etc.) ---
        ws_summary.append(["DETAILED HISTORY"])
        history_title_row = ws_summary.max_row
        ws_summary[f"A{history_title_row}"].font = Font(bold=True, size=14)

        all_history_frames = []

        # Iterate to build both the per-file sheets and the consolidated summary history
        for fp, stats in numeric_stats.items():
            original_df = data_store.dataframes.get(fp)
            history = stats.get('history', [])
            
            if original_df is None:
                continue
                
            # --- Prepare Data for this File ---
            if history:
                df_history = pd.DataFrame(history)
                # Ensure index alignment if row_idx exists
                if 'row_idx' in df_history.columns:
                    df_history.set_index('row_idx', inplace=True)
                
                # Map simulation columns
                df_history.rename(columns={
                    'sim_cash': 'Funds', 
                    'sim_holdings': 'Holdings',
                    'sim_value': 'Total Value',
                    'sim_action': 'Action',
                    'sim_comm': 'Commission',
                    'sim_slip': 'Slippage'
                }, inplace=True)
            else:
                df_history = pd.DataFrame()

            # Combine: Original Data + Simulation Columns
            combined_df = original_df.copy()
            # Join on index (assuming aligned indices from simulation loop)
            combined_df = combined_df.join(df_history, how='left')
            
            # --- 1. PREPARE FOR SUMMARY AGGREGATION ---
            # Identify Date Column for Summary
            date_col = next((c for c in combined_df.columns if str(c).strip().lower() in ['date', 'time', 'timestamp', 'datetime', 'day']), None)
            
            # Select specific columns for the Summary Sheet
            summary_cols = []
            if date_col: summary_cols.append(date_col)
            summary_cols.extend(['Funds', 'Holdings', 'Action', 'Commission', 'Slippage'])
            
            # Filter available columns
            summary_cols = [c for c in summary_cols if c in combined_df.columns]
            
            summary_df_part = combined_df[summary_cols].copy()
            # Add 'File' identifier
            summary_df_part.insert(0, 'File', os.path.basename(fp))
            all_history_frames.append(summary_df_part)

            # --- 2. CREATE INDIVIDUAL SHEET FOR FILE (FULL DATA) ---
            
            # Clean up NaNs for the individual sheet
            combined_df['Action'] = combined_df['Action'].fillna('')
            combined_df['Commission'] = combined_df['Commission'].fillna(0)
            combined_df['Slippage'] = combined_df['Slippage'].fillna(0)
            if 'Funds' in combined_df.columns:
                combined_df['Funds'] = combined_df['Funds'].fillna(stats.get('funds_start', 0))

            base_name = os.path.basename(fp)
            sheet_title = base_name[:30] # Excel limit
            
            if sheet_title in wb.sheetnames:
                count = 1
                while f"{sheet_title[:28]}_{count}" in wb.sheetnames:
                    count += 1
                sheet_title = f"{sheet_title[:28]}_{count}"
                
            ws_detail = wb.create_sheet(title=sheet_title)
            
            for r in dataframe_to_rows(combined_df, index=False, header=True):
                ws_detail.append(r)

        # --- WRITE AGGREGATED HISTORY TO SUMMARY ---
        if all_history_frames:
            full_history_df = pd.concat(all_history_frames)
            
            # Clean up NaNs
            if 'Action' in full_history_df.columns:
                full_history_df['Action'] = full_history_df['Action'].fillna('')
            full_history_df.fillna(0, inplace=True)
            
            for r in dataframe_to_rows(full_history_df, index=False, header=True):
                ws_summary.append(r)
        else:
            ws_summary.append(["No detailed history data available."])

        # Auto-adjust column widths for Summary
        for column_cells in ws_summary.columns:
            length = max(len(str(cell.value)) if cell.value else 0 for cell in column_cells)
            ws_summary.column_dimensions[column_cells[0].column_letter].width = min(length + 2, 50)

        wb.save(file_path)
        return True, "Export successful"
    except Exception as e:
        return False, str(e)