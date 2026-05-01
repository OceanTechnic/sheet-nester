from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse

from .database import init_db
from .models import HealthResponse, NestJobCreate, NestJobResponse, PartResponse, PartUpdate, SheetCreate, SheetResponse
from .services import (
    ResourceInUseError,
    create_nesting_job,
    create_sheet_record,
    delete_part_record,
    delete_sheet_record,
    get_job_response,
    get_jobs_response,
    get_part_response,
    get_parts_response,
    get_sheet_response,
    get_sheets_response,
    import_legacy_yaml_if_needed,
    replace_part_file,
    store_uploaded_part,
    update_part_metadata,
    update_sheet_record,
)


app = FastAPI(title="Sheet Metal Nesting API", version="1.0.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
def on_startup() -> None:
    init_db()
    import_legacy_yaml_if_needed()


@app.get("/api/health", response_model=HealthResponse)
def health() -> HealthResponse:
    return HealthResponse(status="ok")


@app.get("/api/parts", response_model=list[PartResponse])
def list_parts_endpoint() -> list[PartResponse]:
    return [PartResponse.model_validate(item) for item in get_parts_response()]


@app.post("/api/parts", response_model=PartResponse)
async def create_part_endpoint(
    name: str = Form(...),
    material: str = Form(...),
    thickness: float = Form(...),
    quantity: int = Form(1),
    description: str = Form(""),
    dxf_file: UploadFile = File(...),
) -> PartResponse:
    try:
        result = store_uploaded_part(name, material, thickness, description, quantity, dxf_file)
        return PartResponse.model_validate(result)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/api/parts/{part_id}", response_model=PartResponse)
def get_part_endpoint(part_id: str) -> PartResponse:
    result = get_part_response(part_id)
    if not result:
        raise HTTPException(status_code=404, detail="Part not found.")
    return PartResponse.model_validate(result)


@app.patch("/api/parts/{part_id}", response_model=PartResponse)
def update_part_endpoint(part_id: str, payload: PartUpdate) -> PartResponse:
    result = update_part_metadata(part_id, payload.model_dump(exclude_none=True))
    if not result:
        raise HTTPException(status_code=404, detail="Part not found.")
    return PartResponse.model_validate(result)


@app.put("/api/parts/{part_id}/file", response_model=PartResponse)
async def replace_part_file_endpoint(part_id: str, dxf_file: UploadFile = File(...)) -> PartResponse:
    try:
        result = replace_part_file(part_id, dxf_file)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if not result:
        raise HTTPException(status_code=404, detail="Part not found.")
    return PartResponse.model_validate(result)


@app.delete("/api/parts/{part_id}", status_code=204)
def delete_part_endpoint(part_id: str) -> None:
    try:
        deleted = delete_part_record(part_id)
    except ResourceInUseError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    if not deleted:
        raise HTTPException(status_code=404, detail="Part not found.")


@app.get("/api/sheets", response_model=list[SheetResponse])
def list_sheets_endpoint() -> list[SheetResponse]:
    return [SheetResponse.model_validate(item) for item in get_sheets_response()]


@app.post("/api/sheets", response_model=SheetResponse)
def create_sheet_endpoint(payload: SheetCreate) -> SheetResponse:
    return SheetResponse.model_validate(create_sheet_record(payload.model_dump()))


@app.get("/api/sheets/{sheet_id}", response_model=SheetResponse)
def get_sheet_endpoint(sheet_id: str) -> SheetResponse:
    result = get_sheet_response(sheet_id)
    if not result:
        raise HTTPException(status_code=404, detail="Sheet not found.")
    return SheetResponse.model_validate(result)


@app.patch("/api/sheets/{sheet_id}", response_model=SheetResponse)
def update_sheet_endpoint(sheet_id: str, payload: SheetCreate) -> SheetResponse:
    result = update_sheet_record(sheet_id, payload.model_dump())
    if not result:
        raise HTTPException(status_code=404, detail="Sheet not found.")
    return SheetResponse.model_validate(result)


@app.delete("/api/sheets/{sheet_id}", status_code=204)
def delete_sheet_endpoint(sheet_id: str) -> None:
    try:
        deleted = delete_sheet_record(sheet_id)
    except ResourceInUseError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    if not deleted:
        raise HTTPException(status_code=404, detail="Sheet not found.")


@app.get("/api/jobs", response_model=list[NestJobResponse])
def list_jobs_endpoint() -> list[NestJobResponse]:
    return [NestJobResponse.model_validate(item) for item in get_jobs_response()]


@app.post("/api/jobs/nest", response_model=NestJobResponse)
def create_job_endpoint(payload: NestJobCreate) -> NestJobResponse:
    try:
        return NestJobResponse.model_validate(create_nesting_job(payload.sheet_id, [item.model_dump() for item in payload.items]))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/api/jobs/{job_id}", response_model=NestJobResponse)
def get_job_endpoint(job_id: str) -> NestJobResponse:
    result = get_job_response(job_id)
    if not result:
        raise HTTPException(status_code=404, detail="Job not found.")
    return NestJobResponse.model_validate(result)


@app.get("/files/{file_path:path}")
def get_file(file_path: str) -> FileResponse:
    base_dir = Path(__file__).resolve().parent.parent
    absolute = (base_dir / file_path).resolve()
    if base_dir not in absolute.parents and absolute != base_dir:
        raise HTTPException(status_code=400, detail="Invalid file path.")
    if not absolute.exists():
        raise HTTPException(status_code=404, detail="File not found.")
    return FileResponse(absolute)
