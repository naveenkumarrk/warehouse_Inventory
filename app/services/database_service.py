from typing import Dict, List, Any, Optional
from datetime import datetime
import json
import os

class DatabaseService:
    def __init__(self):
        self.storage_file = "processing_records.json"
        self.records = self._load_records()
    
    def _load_records(self) -> List[Dict[str, Any]]:
        """Load records from JSON file"""
        if os.path.exists(self.storage_file):
            try:
                with open(self.storage_file, 'r') as f:
                    return json.load(f)
            except:
                return []
        return []
    
    def _save_records(self):
        """Save records to JSON file"""
        with open(self.storage_file, 'w') as f:
            json.dump(self.records, f, indent=2, default=str)
    
    def create_processing_record(self, process_id: str, files_info: Dict[str, Any]) -> Dict[str, Any]:
        """Create a new processing record"""
        data = {
            "process_id": process_id,
            "status": "processing",
            "files_info": files_info,
            "created_at": datetime.utcnow().isoformat(),
            "updated_at": datetime.utcnow().isoformat()
        }
        
        self.records.append(data)
        self._save_records()
        return data
    
    def update_processing_status(self, process_id: str, status: str, results: Optional[Dict[str, Any]] = None):
        """Update processing status"""
        for record in self.records:
            if record["process_id"] == process_id:
                record["status"] = status
                record["updated_at"] = datetime.utcnow().isoformat()
                if results:
                    record["results"] = results
                self._save_records()
                break
    
    def get_processing_record(self, process_id: str) -> Optional[Dict[str, Any]]:
        """Get processing record by ID"""
        for record in self.records:
            if record["process_id"] == process_id:
                return record
        return None
    
    def get_all_processing_records(self) -> List[Dict[str, Any]]:
        """Get all processing records"""
        return sorted(self.records, key=lambda x: x["created_at"], reverse=True)