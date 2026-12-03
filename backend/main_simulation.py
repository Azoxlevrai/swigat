import numpy as np
import pandas as pd

# This file is recommanded to be executed for every row of data in every loaded CSV file during the simulation.
# Use getVariable("COLUMN_NAME") or getVariable("COLUMN_NAME", file_name="FILE.csv") to access data.
# Use Action("BUY" or "SELL","X%" or "X$" (optional) , "filename.csv" (optional) ) to buy and sell. with X an int.
# Use getPrevious(X,"Variable","Filename" (optional) ) to acces previous variable of previous rows. With X an int.
if ON_START:
    setCommission(1)

def custom_fn():
    # Variables for the currently processed row of the current file
    current_price = getVariable("Price") 
    #Variables for the previous currently processed row of the current file
    #last_price = getPrevious(1,"Price") 
    # Example cross-file variable (Note: using Apple.csv for demonstration)
    # Be careful with the file name (e.g., Aaple.csv vs 'Apple.csv')
    try:
        apple_price = getVariable("Price", file_name="Apple.csv")
    except KeyError:
        # If Apple.csv isn t loaded, this prevents errors
        apple_price = None

    # --- Example Custom Logic --- 
    #Action("SHORT", "50%")
    #Action("COVER", "100%")
    getPrevious(5,"Price")
    getCash()
    getHoldings()
    getPortfolioValue()
    getAverage(1,"Price")
    getVolatility(5,"Price")
    getCrossOver("Price", getPrevious(5,"Price"))
    setTakeProfit(getVariable("Price")+5, "50%")
    #setTakeProfit(getVariable("Price")+10, "100%", 0)
    # 1. SELL Logic (Priorité)
    if current_price > 115:
        Action("SELL") 

    # 2. BUY LOGIC
    elif current_price < 95:
        # Acheter 100% du fichier en cours
        Action("BUY") 
        
    # Example of Targeted Trade (buying another file when current file's price is low)
    elif current_price < 90 and apple_price is not None and apple_price < 120:
        # Uses 50% of the funds to buy Apple.csv
        Action("BUY","50%","Apple.csv") 
    


custom_fn() #run the function (making a function is not mandatory, this file is always runned when running the simulation)
