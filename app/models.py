from pydantic import BaseModel
from typing import Optional, List
from datetime import datetime

class ProcessingRequest(BaseModel):
    msku_sku_file: str
    combo_file: Optional[str] = None
    sales_files: List[dict]  # [{"filename": str, "source_name": str}]
    main_inventory_file: str

class ProcessingResponse(BaseModel):
    process_id: str
    status: str
    message: str
    created_at: datetime

class ProcessingStatus(BaseModel):
    process_id: str
    status: str
    created_at: datetime
    updated_at: datetime
    files_processed: int
    results: Optional[dict] = None