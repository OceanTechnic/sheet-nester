from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class HealthResponse(BaseModel):
    status: str


class PartBase(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    material: str = Field(min_length=1, max_length=120)
    thickness: float = Field(gt=0)
    description: str = Field(default="", max_length=1000)
    quantity: int = Field(default=1, ge=1)


class PartUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    material: str | None = Field(default=None, min_length=1, max_length=120)
    thickness: float | None = Field(default=None, gt=0)
    description: str | None = Field(default=None, max_length=1000)
    quantity: int | None = Field(default=None, ge=1)


class PartResponse(PartBase):
    id: str
    dxf_file_name: str
    dxf_download_url: str
    svg_preview_url: str | None = None
    area: float | None = None
    width: float | None = None
    height: float | None = None
    created_at: datetime
    updated_at: datetime


class SheetCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    material: str = Field(min_length=1, max_length=120)
    thickness: float = Field(gt=0)
    width: float = Field(gt=0)
    height: float = Field(gt=0)
    cost: float = Field(ge=0)


class SheetResponse(SheetCreate):
    id: str
    created_at: datetime
    updated_at: datetime


class NestJobItemCreate(BaseModel):
    part_id: str
    quantity: int = Field(ge=1)


class NestJobCreate(BaseModel):
    sheet_id: str
    items: list[NestJobItemCreate] = Field(min_length=1)


class NestPlacement(BaseModel):
    part_id: str
    part_name: str
    instance_index: int
    rotation_deg: float
    x: float
    y: float
    width: float
    height: float
    area: float
    part_cost: float


class NestMetrics(BaseModel):
    sheet_area: float
    used_area: float
    waste_area: float
    used_percent: float
    waste_percent: float
    sheet_cost: float
    used_cost: float
    waste_cost: float


class NestJobResponse(BaseModel):
    id: str
    status: Literal["queued", "running", "completed", "failed"]
    message: str | None = None
    progress_percent: float = 0
    progress_current: int = 0
    progress_total: int = 0
    sheet_id: str
    created_at: datetime
    started_at: datetime | None = None
    finished_at: datetime | None = None
    metrics: NestMetrics | None = None
    placements: list[NestPlacement] = Field(default_factory=list)
    preview_url: str | None = None
    dxf_output_url: str | None = None
    error_text: str | None = None
