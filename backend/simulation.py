# FILE FOR C++ SIMULATION
import pandas as pd
import os
import subprocess
import sys

# Store simulation state
selected_files = []
allocation_mode = "per_file"  # "per_file" or "for_all"
initial_funds = 0
allocations = {}  # file_path -> percentage (if for_all)


def add_file(file_path):
    """Register a new file for simulation use."""
    if file_path not in selected_files:
        selected_files.append(file_path)


def remove_file(file_path):
    """Remove a file from simulation use."""
    if file_path in selected_files:
        selected_files.remove(file_path)
        allocations.pop(file_path, None)


def set_initial_funds(amount):
    global initial_funds
    initial_funds = amount


def set_allocation_mode(mode):
    global allocation_mode
    allocation_mode = mode


def set_allocation(file_path, percentage):
    allocations[file_path] = percentage


def get_files():
    return selected_files.copy()


def run_simulation():
    """Run the profit calculation simulation (Python/Pandas Logic)."""
    if not selected_files:
        return "No files selected."
    return "Please run from UI."


# ==========================================
# C++ SIMULATION RUNNER
# ==========================================

class CPPSimulationRunner:
    """
    Handles the injection of user strategy into C++ template,
    compilation using g++, and execution of the binary with robust statistics.
    """

    CPP_TEMPLATE = r"""
#include <iostream>
#include <fstream>
#include <sstream>
#include <vector>
#include <map>
#include <string>
#include <algorithm>
#include <iomanip>
#include <cmath>
#include <limits>

// ==========================================
// DATA STRUCTURES
// ==========================================

struct RowHistory {
    int row;
    double cash;
    double holdings;
    double total_val;
    std::string action;
    double comm;
    double slip;
    double price;
};

struct FileData {
    std::string path;
    std::string filename;
    std::vector<std::string> headers;
    std::map<std::string, std::vector<double>> columns;
    int rows = 0;
    std::string price_col_name = "";
    
    // Portfolio State for this file
    double holdings = 0.0;
    double avg_price = 0.0;
    
    // History & Logs
    std::vector<RowHistory> history;
    std::string current_action_log = "";
    double current_comm_log = 0.0;
    double current_slip_log = 0.0;
    
    // Stats
    int trades = 0;
    int wins = 0;
    int losses = 0;
    double sum_gains = 0.0;
    double sum_losses = 0.0;
    double gross_pl = 0.0;
    double total_commission = 0.0;
    double total_slippage = 0.0;
    std::vector<double> trade_profits;
};

struct Order {
    int id;
    double price; 
    std::string qty_str;
    double trailing_dist;
    std::string trailing_type;
    double highest_price;
    bool is_trailing;
};

// ==========================================
// GLOBAL STATE
// ==========================================

std::vector<FileData> files;
std::map<std::string, int> filename_map; // Filename -> Index in 'files'
double global_cash = 10000.0;
double initial_funds = 10000.0;

// Current Context
int current_file_idx = -1;
int row_index = 0;

// Settings
double commission_val = 0.0;
std::string commission_type = "$"; 
double slippage_val = 0.0; 

// Orders (Per File)
std::map<int, std::vector<Order>> stop_loss_orders; // Key: file_idx
std::map<int, std::vector<Order>> take_profit_orders;
std::map<int, std::vector<Order>> trailing_stop_orders;
int order_id_counter = 0;

// ==========================================
// HELPERS
// ==========================================

std::string to_lower(const std::string& s) {
    std::string data = s;
    std::transform(data.begin(), data.end(), data.begin(),
        [](unsigned char c){ return std::tolower(c); });
    return data;
}

void detect_price_col(FileData& fd) {
    std::vector<std::string> candidates = {"close price", "close", "price", "low price", "high price", "open price"};
    for (const auto& cand : candidates) {
        for (const auto& h : fd.headers) {
            if (to_lower(h) == cand) {
                fd.price_col_name = h;
                return;
            }
        }
    }
}

// Get value from CURRENT file
double resolve_val_at(std::string name, int idx) {
    if (current_file_idx < 0 || current_file_idx >= files.size()) return 0.0;
    FileData& fd = files[current_file_idx];
    
    if (idx < 0) idx = 0;
    if (fd.columns.count(name)) {
        if (idx < fd.columns[name].size()) return fd.columns[name][idx];
        return 0.0;
    }
    try { return std::stod(name); } catch(...) { return 0.0; }
}

// Get value from SPECIFIC file
double resolve_val_at_file(std::string name, int idx, int file_idx) {
    if (file_idx < 0 || file_idx >= files.size()) return 0.0;
    FileData& fd = files[file_idx];
    
    if (idx < 0) idx = 0;
    if (fd.columns.count(name)) {
        if (idx < fd.columns[name].size()) return fd.columns[name][idx];
        return 0.0;
    }
    try { return std::stod(name); } catch(...) { return 0.0; }
}

double get_current_price(int file_idx) {
    if (file_idx < 0 || file_idx >= files.size()) return 0.0;
    FileData& fd = files[file_idx];
    if (!fd.price_col_name.empty() && fd.columns.count(fd.price_col_name)) {
        if (row_index < fd.columns[fd.price_col_name].size()) return fd.columns[fd.price_col_name][row_index];
    }
    return 0.0;
}

double get_current_price() {
    return get_current_price(current_file_idx);
}

// ==========================================
// API FUNCTIONS
// ==========================================

// Generic print
template <typename T>
void print(const T& message) {
    std::cout << "[LOG] " << message << std::endl;
}

void setCommission(double val, std::string type = "$") {
    commission_val = val;
    commission_type = type;
}

void setSlippage(double val) {
    slippage_val = val;
}

double getCash() { return global_cash; }

double getHoldings() { 
    if (current_file_idx >= 0) return files[current_file_idx].holdings;
    return 0.0;
}

double getPortfolioValue() { 
    double val = global_cash;
    for(int i=0; i<files.size(); ++i) {
        val += files[i].holdings * get_current_price(i);
    }
    return val;
}

double getEntryPrice() { 
    if (current_file_idx >= 0) return files[current_file_idx].avg_price;
    return 0.0;
}

double getVariable(std::string name, std::string filename = "") {
    int target_idx = current_file_idx;
    if (!filename.empty()) {
        if (filename_map.count(filename)) target_idx = filename_map[filename];
        else return 0.0;
    }
    if (target_idx == -1) return 0.0;
    return resolve_val_at_file(name, row_index, target_idx);
}

double getPrevious(int lookback, std::string name, std::string filename = "") {
    int target_idx = current_file_idx;
    if (!filename.empty()) {
        if (filename_map.count(filename)) target_idx = filename_map[filename];
        else return 0.0;
    }
    if (target_idx == -1) return 0.0;
    
    int target_row = row_index - lookback;
    if (target_row < 0) return 0.0; // Or handle boundary
    
    return resolve_val_at_file(name, target_row, target_idx);
}

double getAverage(int lookback, std::string name) {
    if (current_file_idx == -1) return 0.0;
    FileData& fd = files[current_file_idx];
    if (!fd.columns.count(name)) return 0.0;
    
    double sum = 0.0;
    int count = 0;
    int start = row_index - lookback + 1;
    if (start < 0) start = 0;
    
    for (int i = start; i <= row_index; i++) {
        if (i < fd.columns[name].size()) { sum += fd.columns[name][i]; count++; }
    }
    return (count > 0) ? sum / count : 0.0;
}

double getVolatility(int lookback, std::string name) {
    if (current_file_idx == -1) return 0.0;
    FileData& fd = files[current_file_idx];
    if (!fd.columns.count(name)) return 0.0;
    
    double sum = 0.0;
    int count = 0;
    int start = row_index - lookback + 1;
    if (start < 0) start = 0;
    
    for (int i = start; i <= row_index; i++) {
        if (i < fd.columns[name].size()) { sum += fd.columns[name][i]; count++; }
    }
    if (count < 2) return 0.0;
    
    double mean = sum / count;
    double sq_diff_sum = 0.0;
    for (int i = start; i <= row_index; i++) {
        if (i < fd.columns[name].size()) {
            double diff = fd.columns[name][i] - mean;
            sq_diff_sum += diff * diff;
        }
    }
    return std::sqrt(sq_diff_sum / count);
}

// Comparison Helpers
bool getCrossOver(std::string var1, std::string var2) {
    double curr1 = resolve_val_at(var1, row_index);
    double curr2 = resolve_val_at(var2, row_index);
    double prev1 = resolve_val_at(var1, row_index - 1);
    double prev2 = resolve_val_at(var2, row_index - 1);
    return (prev1 <= prev2 && curr1 > curr2);
}
bool getCrossOver(std::string var1, double val2) {
    double curr1 = resolve_val_at(var1, row_index);
    double prev1 = resolve_val_at(var1, row_index - 1);
    return (prev1 <= val2 && curr1 > val2);
}
bool getCrossOver(double val1, std::string var2) {
    double curr2 = resolve_val_at(var2, row_index);
    double prev2 = resolve_val_at(var2, row_index - 1);
    return (val1 <= prev2 && val1 > curr2);
}

bool getCrossUnder(std::string var1, std::string var2) {
    double curr1 = resolve_val_at(var1, row_index);
    double curr2 = resolve_val_at(var2, row_index);
    double prev1 = resolve_val_at(var1, row_index - 1);
    double prev2 = resolve_val_at(var2, row_index - 1);
    return (prev1 >= prev2 && curr1 < curr2);
}
bool getCrossUnder(std::string var1, double val2) {
    double curr1 = resolve_val_at(var1, row_index);
    double prev1 = resolve_val_at(var1, row_index - 1);
    return (prev1 >= val2 && curr1 < val2);
}
bool getCrossUnder(double val1, std::string var2) {
    double curr2 = resolve_val_at(var2, row_index);
    double prev2 = resolve_val_at(var2, row_index - 1);
    return (val1 >= prev2 && val1 < curr2); 
}

// ==========================================
// ORDERS & ACTION
// ==========================================

// Order Getters
std::vector<int> getStopLossList() {
    std::vector<int> ids;
    if (current_file_idx != -1 && stop_loss_orders.count(current_file_idx)) {
        for (const auto& o : stop_loss_orders[current_file_idx]) {
            ids.push_back(o.id);
        }
    }
    return ids;
}

std::vector<int> getTakeProfitList() {
    std::vector<int> ids;
    if (current_file_idx != -1 && take_profit_orders.count(current_file_idx)) {
        for (const auto& o : take_profit_orders[current_file_idx]) {
            ids.push_back(o.id);
        }
    }
    return ids;
}

std::vector<int> getTrailingStopList() {
    std::vector<int> ids;
    if (current_file_idx != -1 && trailing_stop_orders.count(current_file_idx)) {
        for (const auto& o : trailing_stop_orders[current_file_idx]) {
            ids.push_back(o.id);
        }
    }
    return ids;
}

void cancelStopLoss(int id) {
    if (current_file_idx == -1) return;
    auto& vec = stop_loss_orders[current_file_idx];
    for(auto it = vec.begin(); it != vec.end(); ) {
        if(it->id == id) it = vec.erase(it); else ++it;
    }
}
void cancelTakeProfit(int id) {
    if (current_file_idx == -1) return;
    auto& vec = take_profit_orders[current_file_idx];
    for(auto it = vec.begin(); it != vec.end(); ) {
        if(it->id == id) it = vec.erase(it); else ++it;
    }
}

void setStopLoss(double price, std::string qty = "100%", int id = -1) {
    if (current_file_idx == -1) return;
    auto& vec = stop_loss_orders[current_file_idx];
    
    if (id != -1) {
        for(auto& o : vec) { if(o.id == id) { o.price = price; o.qty_str = qty; return; } }
    }
    Order o; o.id = order_id_counter++; o.price = price; o.qty_str = qty; o.is_trailing = false;
    vec.push_back(o);
}

void setTakeProfit(double price, std::string qty = "100%", int id = -1) {
    if (current_file_idx == -1) return;
    auto& vec = take_profit_orders[current_file_idx];
    
    if (id != -1) {
        for(auto& o : vec) { if(o.id == id) { o.price = price; o.qty_str = qty; return; } }
    }
    Order o; o.id = order_id_counter++; o.price = price; o.qty_str = qty; o.is_trailing = false;
    vec.push_back(o);
}

void setTrailingStop(std::string distance, std::string qty = "100%", int id = -1) {
    if (current_file_idx == -1) return;
    auto& vec = trailing_stop_orders[current_file_idx];
    
    double dist_val = 0.0;
    std::string dist_type = "$";
    if (distance.back() == '%') {
        dist_type = "%";
        try { dist_val = std::stod(distance.substr(0, distance.size()-1)) / 100.0; } catch(...) {}
    } else {
        try { dist_val = std::stod(distance); } catch(...) {}
    }
    
    if (id != -1) {
        for(auto& o : vec) {
            if(o.id == id) { 
                o.trailing_dist = dist_val; o.trailing_type = dist_type; o.qty_str = qty; 
                o.highest_price = get_current_price(current_file_idx); return; 
            }
        }
    }
    Order o; o.id = order_id_counter++; o.trailing_dist = dist_val; o.trailing_type = dist_type;
    o.qty_str = qty; o.highest_price = get_current_price(current_file_idx); o.is_trailing = true;
    vec.push_back(o);
}

// INTERNAL ACTION
void _execute_action(std::string type, std::string amount, int file_idx) {
    if (file_idx < 0 || file_idx >= files.size()) return;
    
    FileData& fd = files[file_idx];
    double price = get_current_price(file_idx);
    if (price <= 1e-9) return;
    
    std::string T = type;
    std::transform(T.begin(), T.end(), T.begin(), ::toupper);
    
    // Log string
    if (!fd.current_action_log.empty()) fd.current_action_log += ", ";
    fd.current_action_log += T;

    if (T == "BUY") {
        double slippage_cost_per_unit = price * slippage_val;
        double exec_price = price + slippage_cost_per_unit;
        
        double funds_alloc = global_cash; 
        // Parse amount
        if (!amount.empty()) {
            if (amount.back() == '%') {
                 double p = 1.0;
                 try { p = std::stod(amount.substr(0, amount.size()-1)) / 100.0; } catch(...) {}
                 funds_alloc = global_cash * p;
            } else if (amount.back() == '$') {
                 try { funds_alloc = std::stod(amount.substr(0, amount.size()-1)); } catch(...) {}
                 if (funds_alloc > global_cash) funds_alloc = global_cash;
            } else {
                 try { funds_alloc = std::stod(amount); } catch(...) {}
                 if (funds_alloc > global_cash) funds_alloc = global_cash;
            }
        }
        
        double qty = 0.0;
        double comm_fee = 0.0;
        
        if (commission_type == "%") {
            qty = funds_alloc / (exec_price * (1.0 + commission_val));
            comm_fee = (qty * exec_price) * commission_val;
        } else {
            double net_funds = funds_alloc - commission_val;
            if (net_funds > 0) {
                qty = net_funds / exec_price;
                comm_fee = commission_val;
            }
        }
        
        if (qty > 0.000001) {
             double total_cost = (qty * exec_price) + comm_fee;
             double slippage_total = qty * slippage_cost_per_unit;
             
             fd.total_commission += comm_fee;
             fd.total_slippage += slippage_total;
             fd.current_comm_log += comm_fee;
             fd.current_slip_log += slippage_total;

             double current_total_value = fd.holdings * fd.avg_price;
             double new_total_value = current_total_value + total_cost;
             double new_total_qty = fd.holdings + qty;
             if (new_total_qty > 0) fd.avg_price = new_total_value / new_total_qty;
             
             fd.holdings += qty;
             global_cash -= total_cost;
        }

    } else if (T == "SELL") {
        double slippage_cost_per_unit = price * slippage_val;
        double exec_price = price - slippage_cost_per_unit;
        
        double qty_to_sell = fd.holdings; 
        if (!amount.empty()) {
            if (amount.back() == '%') {
                 double p = 1.0;
                 try { p = std::stod(amount.substr(0, amount.size()-1)) / 100.0; } catch(...) {}
                 qty_to_sell = fd.holdings * p;
            } else if (amount.back() == '$') {
                 double val = 0.0;
                 try { val = std::stod(amount.substr(0, amount.size()-1)); } catch(...) {}
                 qty_to_sell = val / exec_price;
            } else {
                 double val = 0.0;
                 try { val = std::stod(amount); } catch(...) {}
                 qty_to_sell = val / exec_price;
            }
        }
        if (qty_to_sell > fd.holdings) qty_to_sell = fd.holdings;

        if (qty_to_sell > 1e-9) {
             double gross_proceeds = qty_to_sell * exec_price;
             double comm_fee = 0.0;
             if (commission_type == "%") comm_fee = gross_proceeds * commission_val;
             else comm_fee = commission_val;
             
             double net_proceeds = gross_proceeds - comm_fee;
             double cost_basis = qty_to_sell * fd.avg_price;
             double profit = net_proceeds - cost_basis;
             double slippage_total = qty_to_sell * slippage_cost_per_unit;
             
             fd.total_commission += comm_fee;
             fd.total_slippage += slippage_total;
             fd.current_comm_log += comm_fee;
             fd.current_slip_log += slippage_total;

             global_cash += net_proceeds;
             fd.holdings -= qty_to_sell;
             
             if (fd.holdings < 1e-9) { 
                 fd.holdings = 0; 
                 fd.avg_price = 0; 
                 stop_loss_orders[file_idx].clear();
                 take_profit_orders[file_idx].clear();
                 trailing_stop_orders[file_idx].clear();
             }

             fd.trades++;
             fd.gross_pl += profit;
             if (profit > 0) { fd.wins++; fd.sum_gains += profit; fd.trade_profits.push_back(profit); }
             else { fd.losses++; fd.sum_losses += std::abs(profit); fd.trade_profits.push_back(profit); }
        }
    }
}

void Action(std::string type, std::string amount = "", std::string filename = "") {
    int target = current_file_idx;
    if (!filename.empty()) {
        if (filename_map.count(filename)) target = filename_map[filename];
        else return; 
    }
    if (target != -1) {
        _execute_action(type, amount, target);
    }
}

// ==========================================
// ORDER CHECK (Run for current file context)
// ==========================================
void checkOrders(int file_idx) {
    if (file_idx < 0) return;
    FileData& fd = files[file_idx];
    double current_price = get_current_price(file_idx);
    
    if (current_price <= 1e-9 || fd.holdings <= 1e-9) return;

    auto& trailing = trailing_stop_orders[file_idx];
    for (int i = 0; i < trailing.size(); ) {
        if (fd.holdings <= 1e-9) break;
        Order& o = trailing[i];
        if (current_price > o.highest_price) o.highest_price = current_price;
        
        double stop_price = 0.0;
        if (o.trailing_type == "%") stop_price = o.highest_price * (1.0 - o.trailing_dist);
        else stop_price = o.highest_price - o.trailing_dist;
        
        if (current_price <= stop_price) {
            _execute_action("SELL", o.qty_str, file_idx);
            if (fd.holdings <= 1e-9) break;
            trailing.erase(trailing.begin() + i);
        } else { i++; }
    }

    auto& stoploss = stop_loss_orders[file_idx];
    for (int i = 0; i < stoploss.size(); ) {
        if (fd.holdings <= 1e-9) break;
        Order& o = stoploss[i];
        if (current_price <= o.price) {
            _execute_action("SELL", o.qty_str, file_idx);
            if (fd.holdings <= 1e-9) break;
            stoploss.erase(stoploss.begin() + i);
        } else { i++; }
    }

    auto& takeprofit = take_profit_orders[file_idx];
    for (int i = 0; i < takeprofit.size(); ) {
        if (fd.holdings <= 1e-9) break;
        Order& o = takeprofit[i];
        if (current_price >= o.price) {
            _execute_action("SELL", o.qty_str, file_idx);
            if (fd.holdings <= 1e-9) break;
            takeprofit.erase(takeprofit.begin() + i);
        } else { i++; }
    }
}

// ==========================================
// USER STRATEGY WRAPPER
// ==========================================
void run_strategy() {
    bool ON_START = (row_index == 0);
    // __USER_STRATEGY__
}

// ==========================================
// MAIN LOOP
// ==========================================
int main(int argc, char* argv[]) {
    if (argc < 3) return 1;
    
    // 1. Initial Funds
    try { initial_funds = std::stod(argv[1]); global_cash = initial_funds; } catch(...) {}
    
    // 2. Load All Files
    for (int i = 2; i < argc; i++) {
        std::string path = argv[i];
        std::ifstream file(path);
        if (!file.is_open()) continue;
        
        FileData fd;
        fd.path = path;
        
        // Extract filename
        size_t last_slash = path.find_last_of("/\\");
        fd.filename = (last_slash != std::string::npos) ? path.substr(last_slash + 1) : path;
        
        std::string line;
        // Headers
        if (std::getline(file, line)) {
            line.erase(std::remove(line.begin(), line.end(), '\r'), line.end());
            line.erase(std::remove(line.begin(), line.end(), '\n'), line.end());
            std::stringstream ss(line);
            std::string col;
            while (std::getline(ss, col, ',')) fd.headers.push_back(col);
        }
        detect_price_col(fd);
        for(const auto& h : fd.headers) fd.columns[h] = {};
        
        // Data
        while (std::getline(file, line)) {
            if (line.empty()) continue;
            std::stringstream ss(line);
            std::string val_str;
            int col_idx = 0;
            while (std::getline(ss, val_str, ',')) {
                val_str.erase(std::remove(val_str.begin(), val_str.end(), '\r'), val_str.end());
                if (col_idx < fd.headers.size()) {
                    double val = 0.0;
                    try { val = std::stod(val_str); } catch(...) {}
                    fd.columns[fd.headers[col_idx]].push_back(val);
                }
                col_idx++;
            }
            while (col_idx < fd.headers.size()) { // Fill missing cols
                fd.columns[fd.headers[col_idx]].push_back(0.0);
                col_idx++;
            }
        }
        
        if (!fd.columns.empty()) fd.rows = fd.columns[fd.headers[0]].size();
        
        files.push_back(fd);
        filename_map[fd.filename] = files.size() - 1;
    }
    
    if (files.empty()) return 0;
    
    int max_rows = 0;
    for(const auto& f : files) if (f.rows > max_rows) max_rows = f.rows;
    
    // 3. Simulation Loop (Row Sync)
    for (row_index = 0; row_index < max_rows; row_index++) {
        // We iterate file by file for this row
        for (int i = 0; i < files.size(); i++) {
            if (row_index >= files[i].rows) {
                // Record history even if file ended? Yes, to keep sync.
                // Just repeat last state or 0 logic?
                // Let's just record state.
                FileData& fd = files[i];
                RowHistory h;
                h.row = row_index;
                h.cash = global_cash; // SHARED CASH
                h.holdings = fd.holdings;
                h.price = 0;
                h.total_val = global_cash + (fd.holdings * 0); // No price
                h.action = "";
                h.comm = 0; h.slip = 0;
                fd.history.push_back(h);
                continue;
            }
            
            // Set Context
            current_file_idx = i;
            FileData& fd = files[i];
            
            // Reset logs for this step
            fd.current_action_log = "";
            fd.current_comm_log = 0.0;
            fd.current_slip_log = 0.0;
            
            // Execute
            checkOrders(i);
            run_strategy();
            
            // Record History
            double cp = get_current_price(i);
            RowHistory h;
            h.row = row_index;
            h.cash = global_cash; // SHARED
            h.holdings = fd.holdings;
            h.price = cp;
            h.total_val = global_cash + (fd.holdings * cp); // Note: this is Partial value (Cash + FileHolding), not full portfolio
            h.action = fd.current_action_log;
            h.comm = fd.current_comm_log;
            h.slip = fd.current_slip_log;
            fd.history.push_back(h);
        }
    }
    
    // --- STANDARD HUMAN OUTPUT (PRINTED BEFORE DATA BLOCKS) ---
    // Calculate Globals
    double g_fees = 0.0;
    double g_comm = 0.0;
    double g_slip = 0.0;
    double g_sum_gains = 0.0;
    double g_sum_losses = 0.0; // Absolute value sum
    int g_trades = 0;
    int g_wins = 0;
    int g_losses = 0;
    double g_weighted_duration_sum = 0.0;
    
    double total_holdings_val = 0.0;

    for (const auto& f : files) {
        g_fees += (f.total_commission + f.total_slippage);
        g_comm += f.total_commission;
        g_slip += f.total_slippage;
        g_sum_gains += f.sum_gains;
        g_sum_losses += f.sum_losses;
        g_trades += f.trades;
        g_wins += f.wins;
        g_losses += f.losses;
        
        double current_p = 0.0;
        if (f.rows > 0 && !f.price_col_name.empty()) current_p = f.columns.at(f.price_col_name).back();
        total_holdings_val += f.holdings * current_p;
        
        // Avg Duration approximation matching Python logic
        double avg_dur = (double)f.rows / (f.trades > 0 ? f.trades : 1);
        g_weighted_duration_sum += avg_dur * f.trades;
    }
    
    double total_equity = global_cash + total_holdings_val;
    double total_pl = total_equity - initial_funds;
    double annual_ret = (initial_funds != 0) ? (total_pl / initial_funds) * 100.0 : 0.0;
    
    double pf = (g_sum_losses > 0.0001) ? g_sum_gains / g_sum_losses : (g_sum_gains > 0 ? 999999.0 : 0.0);
    double win_rate = (g_trades > 0) ? (double)g_wins / g_trades * 100.0 : 0.0;
    double avg_win = (g_wins > 0) ? g_sum_gains / g_wins : 0.0;
    double avg_loss = (g_losses > 0) ? -(g_sum_losses / g_losses) : 0.0;
    double avg_duration = (g_trades > 0) ? g_weighted_duration_sum / g_trades : 0.0;

    std::cout << std::fixed << std::setprecision(2);
    std::cout << "\n=== Global Simulation Report ===" << std::endl;
    std::cout << "Profit/Loss: " << total_pl << " (Fees Paid: " << g_fees << ")" << std::endl;
    std::cout << " Commission: " << g_comm << ", Slippage: " << g_slip << std::endl;
    
    std::cout << " Profit Factor: ";
    if (pf > 900000.0) std::cout << "Inf" << std::endl;
    else std::cout << pf << std::endl;
    
    std::cout << " Annual Return: " << annual_ret << "%" << std::endl;
    std::cout << " Starting Funds: " << initial_funds << std::endl;
    std::cout << " Final Value: " << total_equity << std::endl;
    std::cout << " $ Sold (Realized Gain): " << g_sum_gains << std::endl;
    std::cout << " Holdings Value: " << total_holdings_val << std::endl;
    std::cout << " Trades Executed (Realized): " << g_trades << std::endl;
    std::cout << " Win Rate: " << win_rate << "%" << std::endl;
    std::cout << " Wins: " << g_wins << std::endl;
    std::cout << " Avg Win: " << avg_win << std::endl;
    std::cout << " Losses: " << g_losses << std::endl;
    std::cout << " Avg Loss: " << avg_loss << std::endl;
    std::cout << " Avg Trade Duration: " << avg_duration << std::endl;
    std::cout << "Total Money Made: " << total_pl << "$" << std::endl;
    std::cout << "Overall Profit: " << annual_ret << "%" << std::endl;

    
    // 4. Output Results (DATA BLOCKS)
    for (int i = 0; i < files.size(); i++) {
        FileData& fd = files[i];
        
        double current_price = 0.0;
        if (fd.rows > 0 && !fd.price_col_name.empty()) {
             current_price = fd.columns[fd.price_col_name].back();
        }
        double holding_val = fd.holdings * current_price;
        // NOTE: With shared funds, "Profit/Loss" per file is ambiguous if we just look at final cash.
        // We use Realized P&L (Gross PL - fees) + Unrealized P&L.
        // Gross PL tracks realized trade profit. 
        // Unrealized = (Holding * CurrentPrice) - (Holding * AvgPrice)
        double unrealized = (fd.holdings * current_price) - (fd.holdings * fd.avg_price);
        double total_pl = fd.gross_pl + unrealized - fd.total_commission - fd.total_slippage;
        
        // Stats
        double pf = (fd.sum_losses > 0) ? fd.sum_gains / fd.sum_losses : 999.0;
        double win_rate = (fd.trades > 0) ? (double)fd.wins / fd.trades * 100.0 : 0.0;
        double avg_win = (fd.wins > 0) ? fd.sum_gains / fd.wins : 0.0;
        double avg_loss = (fd.losses > 0) ? fd.sum_losses / fd.losses : 0.0;
        
        // Since funds are shared, we can't easily say "Starting Funds" per file unless we split it.
        // We will report Global Initial Funds for context.
        
        std::cout << "<<<DATA_START:" << fd.filename << ">>>" << std::endl;
        std::cout << "STAT:profit_loss=" << total_pl << std::endl;
        std::cout << "STAT:profit_factor=" << pf << std::endl;
        std::cout << "STAT:annual_return=0" << std::endl; // Hard to calc without time
        std::cout << "STAT:funds_start=" << initial_funds << std::endl; // Shared
        std::cout << "STAT:final_value=" << (initial_funds + total_pl) << std::endl; // Implied contribution
        std::cout << "STAT:sum_gains=" << fd.sum_gains << std::endl;
        std::cout << "STAT:final_holding_value=" << holding_val << std::endl;
        std::cout << "STAT:file_trades=" << fd.trades << std::endl;
        std::cout << "STAT:win_rate=" << win_rate << std::endl;
        std::cout << "STAT:wins=" << fd.wins << std::endl;
        std::cout << "STAT:losses=" << fd.losses << std::endl;
        std::cout << "STAT:avg_win=" << avg_win << std::endl;
        std::cout << "STAT:avg_loss=" << avg_loss << std::endl;
        std::cout << "STAT:total_commission=" << fd.total_commission << std::endl;
        std::cout << "STAT:total_slippage=" << fd.total_slippage << std::endl;
        std::cout << "STAT:total_fees=" << (fd.total_commission + fd.total_slippage) << std::endl;
        std::cout << "STAT:avg_duration=0.0" << std::endl;
        
        for(const auto& h : fd.history) {
            std::cout << "HIST:" << h.row << "|" 
                      << h.cash << "|" 
                      << h.holdings << "|" 
                      << h.total_val << "|" 
                      << h.action << "|"
                      << h.comm << "|"
                      << h.slip << "|"
                      << h.price << std::endl;
        }
        std::cout << "<<<DATA_END>>>" << std::endl;
    }
    
    return 0;
}
"""

    def __init__(self):
        self.compiler = "g++"  # Ensure g++ is in your system PATH
        self.temp_source = "temp_strategy.cpp"
        self.output_exe = "strategy_exec"
        if os.name == 'nt':
            self.output_exe += ".exe"

    def run(self, user_code, csv_file_paths, initial_funds=10000.0):
        """
        Compiles and runs the C++ strategy against the specific CSV file.
        Returns the combined output string.
        """
        # 1. Inject User Code
        full_source = self.CPP_TEMPLATE.replace("// __USER_STRATEGY__", user_code)

        # 2. Write to Temp File
        try:
            with open(self.temp_source, "w", encoding="utf-8") as f:
                f.write(full_source)
        except Exception as e:
            return f"[System Error] Could not write temporary C++ file: {e}"

        # 3. Compile
        compile_cmd = [self.compiler, self.temp_source, "-o", self.output_exe]
        try:
            # Capture compilation errors
            result = subprocess.run(compile_cmd, capture_output=True, text=True)
            if result.returncode != 0:
                return f"[Compilation Error]\n{result.stderr}"
        except FileNotFoundError:
            return "[System Error] g++ compiler not found. Please install MinGW (Windows) or g++ (Linux/Mac)."
        except Exception as e:
            return f"[System Error] Compilation failed: {e}"

        # 4. Run Execution
        # Arguments: exe, funds, file1, file2, ...
        run_cmd = [os.path.abspath(self.output_exe), str(initial_funds)] + [os.path.abspath(f) for f in csv_file_paths]
        
        try:
            # Capture runtime output
            result = subprocess.run(run_cmd, capture_output=True, text=True)
            output = ""
            if result.stderr:
                output += f"[Runtime Error/Warnings]\n{result.stderr}\n"
            output += result.stdout
            return output
        except Exception as e:
            return f"[Execution Error] Failed to run binary: {e}"
        finally:
            # Cleanup
            if os.path.exists(self.temp_source):
                os.remove(self.temp_source)
            if os.path.exists(self.output_exe):
                os.remove(self.output_exe)