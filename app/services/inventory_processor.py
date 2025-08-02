import re
import os
from collections import defaultdict
from typing import Dict, List, Any, Optional
import pandas as pd
from app.services.file_handler import FileHandler

class InventoryProcessor:
    def __init__(self, file_handler: FileHandler):
        self.file_handler = file_handler
        self.sku_to_msku = {}
        self.combo_to_sku = {}
        self.inventory_map = {}
        self.inventory_df = None
        self.reduction_log = defaultdict(int)
        self.missing_mapping = []
        self.sales_source_data = defaultdict(lambda: defaultdict(int))  # Track sales by source
    
    def load_mappings(self, msku_sku_path: str, combo_path: Optional[str] = None):
        """Load SKU to MSKU mappings and combo mappings"""
        # Load SKU to MSKU map
        sku_msku_df = self.file_handler.read_file(msku_sku_path)
        sku_msku_df.columns = sku_msku_df.columns.str.strip().str.lower()
        self.sku_to_msku = dict(zip(sku_msku_df['sku'].astype(str), sku_msku_df['msku'].astype(str)))
        
        # Load combo data if provided
        if combo_path:
            combo_df = self.file_handler.read_file(combo_path)
            combo_df.columns = combo_df.columns.str.strip().str.lower()
            for _, row in combo_df.iterrows():
                combo = str(row["combo"])
                skus = [str(value) for col, value in row.items() 
                       if col != 'combo' and pd.notna(value) and str(value).strip() != '']
                self.combo_to_sku[combo] = skus
    
    def load_inventory(self, inventory_path: str):
        """Load main inventory data"""
        self.inventory_df = self.file_handler.read_file(inventory_path)
        self.inventory_df.columns = self.inventory_df.columns.str.strip().str.lower()
        
        self.inventory_df['msku'] = self.inventory_df['msku'].astype(str)
        self.inventory_df['opening stock'] = pd.to_numeric(
            self.inventory_df['opening stock'], errors='coerce'
        ).fillna(0).astype(int)
        
        self.inventory_map = dict(zip(self.inventory_df['msku'], self.inventory_df["opening stock"]))
    
    def process_sales_file(self, sales_path: str, source_name: str):
        """Process a single sales file"""
        sales_df = self.file_handler.read_file(sales_path)
        sales_df.columns = sales_df.columns.str.strip().str.lower()
        
        for _, row in sales_df.iterrows():
            sku = str(row.get('sku') or row.get('msku') or row.get('title') or '')
            qty = int(re.sub(r'\D', '', str(row['quantity'])) or 0)
            
            if sku in self.sku_to_msku:
                msku = self.sku_to_msku[sku]
                self.reduce_inventory(msku, qty)
                self.sales_source_data[source_name][msku] += qty
            elif sku in self.combo_to_sku:
                for sub_sku in self.combo_to_sku[sku]:
                    if sub_sku in self.sku_to_msku:
                        msku = self.sku_to_msku[sub_sku]
                        self.reduce_inventory(msku, qty)
                        self.sales_source_data[source_name][msku] += qty
                    else:
                        print(f"[WARN] Sub SKU {sub_sku} not found in MSKU mapping")
            else:
                print(f"[WARN] SKU {sku} not found in any mapping")
    
    def reduce_inventory(self, msku: str, qty: int):
        """Reduce inventory for given MSKU"""
        if msku in self.inventory_map:
            self.inventory_map[msku] -= qty
            self.reduction_log[msku] += qty
        else:
            self.missing_mapping.append(msku)
            print(f"[WARN] MSKU {msku} not found in inventory")
    
    def generate_results(self, process_id: str, sales_sources: List[str]) -> Dict[str, str]:
        """Generate and save all result files"""
        process_dir = self.file_handler.get_process_files_dir(process_id)
        
        # Update inventory_df with new stock values
        self.inventory_df["current_stock"] = self.inventory_df["msku"].map(self.inventory_map).fillna(
            self.inventory_df["opening stock"]
        )
        
        # Choose appropriate product name column
        product_name_col = next(
            (col for col in self.inventory_df.columns if col in ['product name', 'product', 'name']), 
            None
        )
        if product_name_col:
            self.inventory_df.rename(columns={product_name_col: 'product name'}, inplace=True)
        else:
            self.inventory_df['product name'] = "N/A"
        
        # Calculate total quantity sold
        self.inventory_df["quantity sold"] = self.inventory_df["msku"].map(self.reduction_log).fillna(0).astype(int)
        
        # Add source-specific columns
        for source in sales_sources:
            source_col = f"{source}_sold"
            self.inventory_df[source_col] = self.inventory_df["msku"].map(
                lambda x: self.sales_source_data[source].get(x, 0)
            ).astype(int)
        
        # Calculate metrics
        self.inventory_df["percentage sold"] = (
            self.inventory_df["quantity sold"] / self.inventory_df["opening stock"].replace(0, 1) * 100
        ).round(2)
        self.inventory_df["low stock"] = self.inventory_df["current_stock"] < 10
        
        # Prepare final columns
        base_cols = ["product name", "msku", "opening stock", "quantity sold", "percentage sold", "low stock", "current_stock"]
        source_cols = [f"{source}_sold" for source in sales_sources]
        selected_cols = base_cols + source_cols
        
        # Save results
        results = {}
        
        # Updated inventory
        updated_inventory_path = os.path.join(process_dir, "updated_inventory.csv")
        self.file_handler.save_result_file(self.inventory_df[selected_cols], updated_inventory_path)
        results["updated_inventory"] = updated_inventory_path
        
        # Reduction log
        if self.reduction_log:
            reduction_df = pd.DataFrame(
                list(self.reduction_log.items()), 
                columns=["msku", "quantity_sold"]
            )
            reduction_log_path = os.path.join(process_dir, "reduction_log.csv")
            self.file_handler.save_result_file(reduction_df, reduction_log_path)
            results["reduction_log"] = reduction_log_path
        
        # Missing mappings
        if self.missing_mapping:
            missing_df = pd.DataFrame(self.missing_mapping, columns=["missing_msku"])
            missing_path = os.path.join(process_dir, "missing_msku_log.csv")
            self.file_handler.save_result_file(missing_df, missing_path)
            results["missing_mappings"] = missing_path
        
        return results