// Test Strategy for Stop Loss, Take Profit and Trailing Stop
// 1. Buy on Row 2
// 2. Set Stop Loss at Entry - 5% and TP at Entry + 10%
// 3. Verify triggered orders via console output

if (ON_START) {
    print("--- STARTING ORDER TEST ---");
    setCommission(1.0, "$");
}

double price = getVariable("Price");
double cash = getCash();
double holdings = getHoldings();

// Row 2: Buy
if (row_index == 2) {
    print("--- BUY SIGNAL (Row 2) at " + std::to_string(price) + " ---");
    Action("BUY", "100%"); 
    
    // Set Protection Orders immediately after buy
    double entry = getEntryPrice();
    double sl_price = entry * 0.95; // 5% SL
    double tp_price = entry * 1.10; // 10% TP
    
    setStopLoss(sl_price, "100%");
    setTakeProfit(tp_price, "50%"); // Partial TP
    
    print("Set SL at " + std::to_string(sl_price) + " and TP (50%) at " + std::to_string(tp_price));
}

// Row 10: Add Trailing Stop (Assuming price went up)
if (row_index == 10 && holdings > 0) {
    print("--- ADDING TRAILING STOP (Row 10) ---");
    setTrailingStop("2%", "100%"); // 2% Trailing Stop on remaining holdings
    print("Trailing Stop set at 2% distance.");
}

// Debug print to see if orders are active
if (row_index % 10 == 0 && holdings > 0) {
    std::vector<int> sl_list = getStopLossList();
    std::vector<int> tp_list = getTakeProfitList();
    print("Active Orders - SL: " + std::to_string(sl_list.size()) + ", TP: " + std::to_string(tp_list.size()));
}