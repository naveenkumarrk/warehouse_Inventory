import uuid
from typing import List, Optional
from datetime import datetime
from fastapi import FastAPI, UploadFile, File, Form, HTTPException, BackgroundTasks
from fastapi.responses import JSONResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from pathlib import Path
from app.models import ProcessingResponse, ProcessingStatus
from app.services.file_handler import FileHandler
from app.services.inventory_processor import InventoryProcessor
from app.services.database_service import DatabaseService

app = FastAPI(title="Inventory Management API", version="1.0.0")

# Add CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # In production, specify your frontend domain
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Mount static files
app.mount("/static", StaticFiles(directory="uploads"), name="static")

# Initialize services
file_handler = FileHandler()
db_service = DatabaseService()

async def process_inventory_background(
    process_id: str,
    msku_sku_path: str,
    combo_path: Optional[str],
    sales_files: List[dict],
    main_inventory_path: str
):
    """Background task to process inventory"""
    try:
        processor = InventoryProcessor(file_handler)
        
        # Load mappings and inventory
        processor.load_mappings(msku_sku_path, combo_path)
        processor.load_inventory(main_inventory_path)
        
        # Process each sales file
        sales_sources = []
        for sales_file_info in sales_files:
            processor.process_sales_file(sales_file_info["path"], sales_file_info["source_name"])
            sales_sources.append(sales_file_info["source_name"])
        
        # Generate results
        results = processor.generate_results(process_id, sales_sources)
        
        # Update database
        db_service.update_processing_status(process_id, "completed", results)
        
    except Exception as e:
        db_service.update_processing_status(process_id, "failed", {"error": str(e)})

@app.post("/process-inventory", response_model=ProcessingResponse)
async def process_inventory(
    background_tasks: BackgroundTasks,
    msku_sku_file: UploadFile = File(...),
    main_inventory_file: UploadFile = File(...),
    combo_file: Optional[UploadFile] = File(None),
    sales_files: List[UploadFile] = File(...),
    sales_sources: str = Form(...),  # Comma-separated source names
):
    """Process inventory with uploaded files"""
    process_id = str(uuid.uuid4())
    
    try:
        # Parse sales sources
        source_names = [s.strip() for s in sales_sources.split(",")]
        if len(source_names) != len(sales_files):
            raise HTTPException(
                status_code=400, 
                detail="Number of sales sources must match number of sales files"
            )
        
        # Save uploaded files
        msku_sku_path = await file_handler.save_file(msku_sku_file, process_id)
        main_inventory_path = await file_handler.save_file(main_inventory_file, process_id)
        
        combo_path = None
        if combo_file:
            combo_path = await file_handler.save_file(combo_file, process_id)
        
        sales_file_info = []
        for i, sales_file in enumerate(sales_files):
            sales_path = await file_handler.save_file(sales_file, process_id)
            sales_file_info.append({
                "path": sales_path,
                "source_name": source_names[i],
                "filename": sales_file.filename
            })
        
        # Create database record
        files_info = {
            "msku_sku_file": msku_sku_file.filename,
            "main_inventory_file": main_inventory_file.filename,
            "combo_file": combo_file.filename if combo_file else None,
            "sales_files": [{"filename": sf["filename"], "source": sf["source_name"]} for sf in sales_file_info],
            "files_processed": len(sales_files)
        }
        
        db_service.create_processing_record(process_id, files_info)
        
        # Start background processing
        background_tasks.add_task(
            process_inventory_background,
            process_id,
            msku_sku_path,
            combo_path,
            sales_file_info,
            main_inventory_path
        )
        
        return ProcessingResponse(
            process_id=process_id,
            status="processing",
            message="Inventory processing started successfully",
            created_at=datetime.utcnow()
        )
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error processing inventory: {str(e)}")

@app.get("/status/{process_id}", response_model=ProcessingStatus)
async def get_processing_status(process_id: str):
    """Get processing status by ID"""
    record = db_service.get_processing_record(process_id)
    if not record:
        raise HTTPException(status_code=404, detail="Process not found")
    
    return ProcessingStatus(
        process_id=record["process_id"],
        status=record["status"],
        created_at=record["created_at"],
        updated_at=record["updated_at"],
        files_processed=record["files_info"].get("files_processed", 0),
        results=record.get("results")
    )

@app.get("/history")
async def get_processing_history():
    """Get all processing records"""
    records = db_service.get_all_processing_records()
    return {"records": records}

@app.get("/")
async def root():
    """Serve the main HTML page"""
    html_file = Path("index.html")
    if html_file.exists():
        with open(html_file, "r", encoding="utf-8") as f:
            content = f.read()
        return HTMLResponse(content=content)
    else:
        return {"message": "Inventory Management API is running", "note": "index.html not found"}

@app.get("/api")
async def api_info():
    """API information endpoint"""
    return {"message": "Inventory Management API is running"}

@app.get("/test")
async def test_endpoint():
    """Test endpoint to verify API is working"""
    return {"status": "success", "message": "API is working correctly"}

@app.post("/test-upload")
async def test_upload(
    test_file: UploadFile = File(...),
    test_text: str = Form(...)
):
    """Test file upload endpoint"""
    return {
        "status": "success", 
        "filename": test_file.filename,
        "text": test_text,
        "message": "File upload test successful"
    }

@app.get("/download/{process_id}/{filename}")
async def download_file(process_id: str, filename: str):
    """Download processed files"""
    import os
    from fastapi.responses import FileResponse
    
    file_path = os.path.join("uploads", process_id, filename)
    if os.path.exists(file_path):
        return FileResponse(file_path, filename=filename)
    else:
        raise HTTPException(status_code=404, detail="File not found")

@app.post("/visualize-data")
async def visualize_data(data: dict):
    """Generate visualization data from processed data"""
    try:
        # Extract data from request
        csv_data = data.get("data", [])
        headers = data.get("headers", [])
        title = data.get("title", "Data Analysis")
        
        # Generate visualization statistics
        stats = {
            "total_records": len(csv_data),
            "columns": len(headers),
            "column_names": headers,
            "data_sample": csv_data[:10] if csv_data else [],
            "summary_stats": {}
        }
        
        # Calculate basic statistics for numeric columns
        if csv_data and headers:
            for header in headers:
                try:
                    # Try to extract numeric values
                    numeric_values = []
                    for row in csv_data:
                        if row.get(header):
                            try:
                                value = float(str(row[header]).replace(',', ''))
                                numeric_values.append(value)
                            except:
                                pass
                    
                    if numeric_values:
                        stats["summary_stats"][header] = {
                            "count": len(numeric_values),
                            "min": min(numeric_values),
                            "max": max(numeric_values),
                            "avg": sum(numeric_values) / len(numeric_values),
                            "sum": sum(numeric_values)
                        }
                except:
                    pass
        
        # Generate enhanced chart data
        chart_data = {
            "distribution": {
                "labels": headers[:5],
                "datasets": [{
                    "label": "Data Distribution",
                    "data": [len(csv_data)] * min(5, len(headers)),
                    "backgroundColor": "rgba(54, 162, 235, 0.2)",
                    "borderColor": "rgba(54, 162, 235, 1)"
                }]
            },
            "pie": {
                "labels": headers[:5],
                "datasets": [{
                    "label": "Column Distribution",
                    "data": [len(csv_data) // (i + 1) for i in range(min(5, len(headers)))],
                    "backgroundColor": ["#FF6384", "#36A2EB", "#FFCE56", "#4BC0C0", "#9966FF"]
                }]
            },
            "scatter": {
                "labels": headers[:5],
                "datasets": [{
                    "label": "Data Points",
                    "data": [{"x": i, "y": len(csv_data) - i} for i in range(min(20, len(csv_data)))],
                    "backgroundColor": "rgba(255, 99, 132, 0.6)"
                }]
            },
            "area": {
                "labels": headers[:5],
                "datasets": [{
                    "label": "Cumulative Data",
                    "data": [len(csv_data) - i for i in range(min(10, len(csv_data)))],
                    "backgroundColor": "rgba(75, 192, 192, 0.3)",
                    "borderColor": "rgba(75, 192, 192, 1)"
                }]
            },
            "radar": {
                "labels": headers[:5],
                "datasets": [{
                    "label": "Data Metrics",
                    "data": [len(csv_data) / (i + 1) for i in range(min(6, len(headers)))],
                    "backgroundColor": "rgba(255, 99, 132, 0.2)",
                    "borderColor": "rgba(255, 99, 132, 1)"
                }]
            }
        }
        
        return {
            "status": "success",
            "title": title,
            "statistics": stats,
            "chart_data": chart_data
        }
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error generating visualizations: {str(e)}")

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)