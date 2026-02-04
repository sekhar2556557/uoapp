import uuid
from datetime import datetime
from sqlalchemy import Column, String, DateTime, ForeignKey
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.orm import relationship
from app.database import Base


class UserSettings(Base):
    __tablename__ = "user_settings"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False)
    default_container_type = Column(String(50), default="measuring_cup")
    alert_preferences = Column(JSONB, default=lambda: {
        "email_notifications": True,
        "push_notifications": True,
        "alert_sound": True,
        "amber_alerts": True,
        "red_alerts": True
    })
    display_preferences = Column(JSONB, default=lambda: {
        "theme": "light",
        "language": "en",
        "units": "metric",
        "date_format": "DD/MM/YYYY",
        "dashboard_layout": "default"
    })
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationships
    user = relationship("User", back_populates="settings")
    
    def __repr__(self):
        return f"<UserSettings {self.user_id}>"
