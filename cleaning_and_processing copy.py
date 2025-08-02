import re
import os
from collections import defaultdict
import pandas as pd # type: ignore


class InventoryManagement:

    def __init__(self, sku_msku_path, combo_path, sales_paths, inventory_path):

        self.sku_msku_path = sku_msku_path
        self.combo_path = combo_path
        self.sales_paths = sales_paths if isinstance(sales_paths, list) else [sales_paths]
        self.inventory_path = inventory_path

        self.sku_to_msku = {}
        self.combo_to_sku = {}
        self.inventory_map = {}
        self.inventory_df = None
        self.reduction_log = defaultdict(int)
        self.missing_mapping = []

        self.load_data()

    def read_file(self, filepath):
        ext = os.path.splitext(filepath)[1].lower()
        if ext in ['.xls', '.xlsx']:
            return pd.read_excel(filepath)
        elif ext == '.csv':
            return pd.read_csv(filepath, encoding="utf-8-sig")
        else:
            raise ValueError(f"Unsupported file extension: {ext}")
        
    def load_data(self):
        # Load SKU to MSKU map
        sku_msku_df = self.read_file(self.sku_msku_path) 
        sku_msku_df.columns = sku_msku_df.columns.str.strip().str.lower()
        self.sku_to_msku = dict(zip(sku_msku_df['sku'].astype(str), sku_msku_df['msku'].astype(str)))

        # Load combo data
        combo_df = self.read_file(self.combo_path)
        combo_df.columns = combo_df.columns.str.strip().str.lower()
        for _, row in combo_df.iterrows():
            combo = str(row["combo"])
            skus = [str(value) for col, value in row.items() if col != 'combo' and pd.notna(value) and str(value).strip() != '']
            self.combo_to_sku[combo] = skus

        # ✅ Assign inventory_df to self.inventory_df here
        self.inventory_df = self.read_file(self.inventory_path)
        self.inventory_df.columns = self.inventory_df.columns.str.strip().str.lower()

        self.inventory_df['msku'] = self.inventory_df['msku'].astype(str)
        self.inventory_df['opening stock'] = pd.to_numeric(self.inventory_df['opening stock'], errors='coerce').fillna(0).astype(int)
        
        self.inventory_map = dict(zip(self.inventory_df['msku'], self.inventory_df["opening stock"]))


    
    def process_sales(self):
        # load the sales data into the dataframe
        for sales_path in self.sales_paths:
            sales_df = self.read_file(sales_path)
            sales_df.columns = sales_df.columns.str.strip().str.lower()

            for _, row in sales_df.iterrows():
                sku = str(row.get('sku') or row.get('msku') or row.get('title') or '')
                qty = int(re.sub(r'\D', '', str(row['quantity'])) or 0)


                # case 1: SKU maps to MSKUs

                if sku in self.sku_to_msku:
                    self.reduce_inventory(self.sku_to_msku[sku], qty)

                elif sku in self.combo_to_sku:
                    for sub_sku in self.combo_to_sku[sku]:
                        if sub_sku in self.sku_to_msku:
                            self.reduce_inventory(self.sku_to_msku[sub_sku], qty)
                        else:
                            print(f"[WARN] Sub SKU {sub_sku} not found in MSKU mapping")
                else:

                    print(f"[WARN] SKU {sku} not found in any mapping")
    

    def reduce_inventory(self, msku, qty):
        if msku in self.inventory_map:
            self.inventory_map[msku] -= qty
            self.reduction_log[msku] += qty
        else:
            self.missing_mapping.append(msku)
            print(f"[WARN] MSKU {msku} not found in inventory")
    

    def save_output(self):
        # Update inventory_df with new stock values
        self.inventory_df["opening stock"] = self.inventory_df["msku"].map(self.inventory_map).fillna(self.inventory_df["opening stock"])
    
        # Choose appropriate product name column
        product_name_col = next((col for col in self.inventory_df.columns if col in ['product name', 'product', 'name']), None)
        if product_name_col:
            self.inventory_df.rename(columns={product_name_col: 'product name'}, inplace=True)
        else:
            self.inventory_df['product name'] = "N/A"

            
        # Calculate quantity sold from reduction log
        self.inventory_df["quantity sold"] = self.inventory_df["msku"].map(self.reduction_log).fillna(0).astype(int)
        self.inventory_df["percentage sold"] = (
            self.inventory_df["quantity sold"] / self.inventory_df["opening stock"].replace(0, 1) * 100
        ).round(2)
        self.inventory_df["low stock"] = self.inventory_df["opening stock"] < 10
        self.inventory_df["stpc"] = self.inventory_df["opening stock"] - self.inventory_df["quantity sold"]
    
        # Final selected columns for export
        selected_cols = ["product name", "msku", "opening stock", "quantity sold", "percentage sold", "low stock", "stpc"]
        self.inventory_df[selected_cols].to_csv("updated_inventory.csv", index=False)
    
        # Save reduction log
        reduction_df = pd.DataFrame(list(self.reduction_log.items()), columns=["msku", "quantity sold"])
        reduction_df.to_csv("reduction_log.csv", index=False)
    
        # Save missing mappings
        if self.missing_mapping:
            missing_df = pd.DataFrame(self.missing_mapping, columns=["missing_msku"])
            missing_df.to_csv("missing_msku_log.csv", index=False)
    
        print("✅ updated_inventory.csv created")
        print("📄 reduction_log.csv created")
        if self.missing_mapping:
            print("⚠️ missing_msku_log.csv created with unmapped MSKUs")

folder_path = 'sales-csv'


if __name__ == "__main__":
    
    manager = InventoryManagement(
        sku_msku_path="./sources/msku_to_sku.csv",
        combo_path="./sources/combo_skus.csv",
        sales_paths=[os.path.join(folder_path, f) for f in os.listdir(folder_path)
             if f.endswith(".csv") and os.path.isfile(os.path.join(folder_path, f))],
        inventory_path="./sources/main_inventory.csv"
    )
    manager.process_sales()
    manager.save_output()
