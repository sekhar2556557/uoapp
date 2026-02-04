from pydantic import BaseModel, Field
from typing import Optional, List
from datetime import datetime
from uuid import UUID


class ClinicalAlertCreate(BaseModel):
    patient_id: str = Field(..., min_length=1, max_length=50)
    alert_type: str = Field(..., pattern="^(aki_risk|low_output|high_creatinine|negative_balance)$")
    severity: str = Field(..., pattern="^(green|amber|red)$")
    message: str = Field(..., min_length=1)
    recommendation: Optional[str] = None


class ClinicalAlertResponse(BaseModel):
    id: UUID
    user_id: UUID
    patient_id: str
    alert_type: str
    severity: str
    message: str
    recommendation: Optional[str]
    acknowledged: bool
    acknowledged_by: Optional[UUID]
    acknowledged_at: Optional[datetime]
    created_at: datetime

    class Config:
        from_attributes = True


class AlertAcknowledge(BaseModel):
    notes: Optional[str] = None


class AlertListResponse(BaseModel):
    items: List[ClinicalAlertResponse]
    total: int
    page: int
    page_size: int
    pages: int


class AlertStats(BaseModel):
    total_alerts: int
    unacknowledged: int
    green_count: int
    amber_count: int
    red_count: int
    by_type: dict
