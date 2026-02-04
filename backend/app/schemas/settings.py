from pydantic import BaseModel, Field
from typing import Optional, Dict, Any
from datetime import datetime
from uuid import UUID


class AlertPreferences(BaseModel):
    email_notifications: bool = True
    push_notifications: bool = True
    alert_sound: bool = True
    amber_alerts: bool = True
    red_alerts: bool = True


class DisplayPreferences(BaseModel):
    theme: str = "light"
    language: str = "en"
    units: str = "metric"
    date_format: str = "DD/MM/YYYY"
    dashboard_layout: str = "default"


class UserSettingsCreate(BaseModel):
    default_container_type: str = Field(default="measuring_cup", max_length=50)
    alert_preferences: Optional[Dict[str, Any]] = None
    display_preferences: Optional[Dict[str, Any]] = None


class UserSettingsUpdate(BaseModel):
    default_container_type: Optional[str] = Field(None, max_length=50)
    alert_preferences: Optional[Dict[str, Any]] = None
    display_preferences: Optional[Dict[str, Any]] = None


class UserSettingsResponse(BaseModel):
    id: UUID
    user_id: UUID
    default_container_type: str
    alert_preferences: Dict[str, Any]
    display_preferences: Dict[str, Any]
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True
