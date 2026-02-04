from pydantic import BaseModel, Field
from typing import Optional, List
from datetime import datetime, date
from uuid import UUID
from decimal import Decimal


class MeasurementCreate(BaseModel):
    patient_id: str = Field(..., min_length=1, max_length=50)
    measurement_type: str = Field(..., pattern="^(urine_output|fluid_input)$")
    volume_ml: Decimal = Field(..., ge=0, le=10000)
    color_code: Optional[str] = Field(None, pattern="^(pale_straw|transparent_yellow|dark_yellow|amber|orange|brown)$")
    container_type: Optional[str] = Field(None, max_length=50)
    image_path: Optional[str] = None
    confidence_score: Optional[Decimal] = Field(None, ge=0, le=100)
    aruco_calibrated: bool = False
    notes: Optional[str] = None
    measured_at: Optional[datetime] = None


class MeasurementUpdate(BaseModel):
    volume_ml: Optional[Decimal] = Field(None, ge=0, le=10000)
    color_code: Optional[str] = Field(None, pattern="^(pale_straw|transparent_yellow|dark_yellow|amber|orange|brown)$")
    container_type: Optional[str] = Field(None, max_length=50)
    notes: Optional[str] = None


class MeasurementResponse(BaseModel):
    id: UUID
    user_id: UUID
    patient_id: str
    measurement_type: str
    volume_ml: Decimal
    color_code: Optional[str]
    container_type: Optional[str]
    image_path: Optional[str]
    confidence_score: Optional[Decimal]
    aruco_calibrated: bool
    notes: Optional[str]
    measured_at: datetime
    created_at: datetime

    class Config:
        from_attributes = True


class MeasurementListResponse(BaseModel):
    items: List[MeasurementResponse]
    total: int
    page: int
    page_size: int
    pages: int


class FluidBalanceCreate(BaseModel):
    patient_id: str = Field(..., min_length=1, max_length=50)
    date: date
    total_input_ml: Decimal = Field(default=0, ge=0)
    total_output_ml: Decimal = Field(default=0, ge=0)


class FluidBalanceResponse(BaseModel):
    id: UUID
    user_id: UUID
    patient_id: str
    date: date
    total_input_ml: Decimal
    total_output_ml: Decimal
    balance_ml: Decimal
    created_at: datetime

    class Config:
        from_attributes = True


class ImageAnalysisResponse(BaseModel):
    color_code: str
    color_description: str
    estimated_volume_ml: Optional[Decimal]
    confidence_score: Decimal
    aruco_detected: bool
    hydration_status: str
    recommendations: List[str]
    image_path: Optional[str]


class CreatinineCalculatorRequest(BaseModel):
    age: int = Field(..., ge=18, le=120)
    weight_kg: Decimal = Field(..., ge=30, le=300)
    serum_creatinine: Decimal = Field(..., ge=0.1, le=30)
    is_female: bool = False
    is_african_american: bool = False


class CreatinineCalculatorResponse(BaseModel):
    egfr: Decimal
    egfr_stage: str
    interpretation: str
    recommendations: List[str]
