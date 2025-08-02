import os
import uuid
import pandas as pd
from typing import Optional, List, Dict, Any
from fastapi import UploadFile, HTTPException

class FileHandler:
    def __init__(self, upload_dir: str = "uploads"):
        self.upload_dir = upload_dir
        os.makedirs(upload_dir, exist_ok=True)
    
    async def save_file(self, file: UploadFile, process_id: str) -> str:
        """Save uploaded file and return the file path"""
        if not file.filename:
            raise HTTPException(status_code=400, detail="No filename provided")
        
        # Create process-specific directory
        process_dir = os.path.join(self.upload_dir, process_id)
        os.makedirs(process_dir, exist_ok=True)
        
        file_path = os.path.join(process_dir, file.filename)
        
        with open(file_path, "wb") as buffer:
            content = await file.read()
            buffer.write(content)
        
        return file_path
    
    def read_file(self, filepath: str) -> pd.DataFrame:
        """Read CSV or Excel file into DataFrame"""
        ext = os.path.splitext(filepath)[1].lower()
        try:
            if ext in ['.xls', '.xlsx']:
                return pd.read_excel(filepath)
            elif ext == '.csv':
                return pd.read_csv(filepath, encoding="utf-8-sig")
            else:
                raise ValueError(f"Unsupported file extension: {ext}")
        except Exception as e:
            raise HTTPException(status_code=400, detail=f"Error reading file {filepath}: {str(e)}")
    
    def save_result_file(self, df: pd.DataFrame, filepath: str) -> str:
        """Save DataFrame to CSV file"""
        df.to_csv(filepath, index=False)
        return filepath
    
    def get_process_files_dir(self, process_id: str) -> str:
        """Get the directory path for a specific process"""
        return os.path.join(self.upload_dir, process_id)