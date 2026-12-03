# Swigat

Swigat is a desktop application for downloading market data, visualising it, and backtesting trading strategies written in a custom C-like scripting language (`.rsist` files).

## Warnings

> **WARNING:** This project might be broken because of poor management.

> **WARNING:** This is one of my first projects, so it's pretty bad.

## Features

- **Download Data** — fetch OHLCV market data from Yahoo Finance (`yfinance`), with optional technical indicators (RSI, MACD, Stochastic, ADX, P/E) saved as CSV.
- **Analyse** — plot CSV data files and view `.rsist` simulation results with Matplotlib charts.
- **Simulation** — write trading strategies in a C-like scripting language (buy/sell, short/cover, limit orders, stop loss, take profit, trailing stop, commission, slippage...) and run them through a C++ simulation engine. Results can be exported to Excel.

## Project structure

```
Main.py                  # App entry point (CustomTkinter GUI)
ui/                      # GUI tabs and widgets
backend/                 # Data downloading, indicators, simulation logic, graphing
backend/Compiler/        # MSYS2 toolchain used to build the C++ engine (not tracked by git)
backend/simulation_engine.exe  # Compiled C++ simulation engine
my_data/                 # Downloaded market data (CSV)
my_simulations/          # Simulation results (.rsist / .xlsx)
Test/                    # Example / test strategy scripts
Info/                    # Notes and scripting API reference
```

## Requirements

- Python 3.10+
- Windows (the simulation engine is a Windows executable)

Python dependencies:

- customtkinter
- matplotlib
- pandas
- numpy
- yfinance
- openpyxl
- Pillow

Install them with:

```bash
pip install customtkinter matplotlib pandas numpy yfinance openpyxl Pillow
```

## Running

```bash
python Main.py
```

---

For any questions, bugs, or issues related to the app, contact me at azoxlevrai@gmail.com
