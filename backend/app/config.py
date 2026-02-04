from pydantic_settings import BaseSettings
from typing import List
import os


class Settings(BaseSettings):
    # Database
    DATABASE_URL: str = "postgresql://postgres:postgres@localhost:5432/maternakare"
    
    # JWT Settings
    SECRET_KEY: str = "your-super-secret-key-change-in-production"
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7
    
    # CORS
    CORS_ORIGINS: str = "http://localhost:3000,http://localhost:5173"
    
    # File Upload
    UPLOAD_DIR: str = "uploads"
    REPORTS_DIR: str = "reports"
    MAX_UPLOAD_SIZE: int = 10 * 1024 * 1024  # 10MB
    
    # Redis
    REDIS_URL: str = "redis://localhost:6379/0"
    CACHE_TTL: int = 300  # 5 minutes default cache
    
    # Celery
    CELERY_BROKER_URL: str = "redis://localhost:6379/0"
    CELERY_RESULT_BACKEND: str = "redis://localhost:6379/0"
    
    # Email Settings
    SMTP_HOST: str = "smtp.gmail.com"
    SMTP_PORT: int = 587
    SMTP_USER: str = ""
    SMTP_PASSWORD: str = ""
    SMTP_FROM_EMAIL: str = "noreply@maternakare.com"
    SMTP_FROM_NAME: str = "MaternaKARE"
    
    # Clinical Alert Thresholds
    URINE_OUTPUT_AMBER_THRESHOLD: float = 0.5  # ml/kg/hr
    URINE_OUTPUT_RED_THRESHOLD: float = 0.3
    CREATININE_AMBER_THRESHOLD: float = 26.5  # umol/L in 48h
    CREATININE_RED_THRESHOLD: float = 53.0
    FLUID_BALANCE_AMBER_THRESHOLD: float = -500  # ml/day
    FLUID_BALANCE_RED_THRESHOLD: float = -1000
    
    # Analytics Settings
    ANALYTICS_CACHE_TTL: int = 600  # 10 minutes for analytics queries
    PREDICTION_CACHE_TTL: int = 3600  # 1 hour for predictions
    MAX_EXPORT_ROWS: int = 100000
    
    @property
    def cors_origins_list(self) -> List[str]:
        return [origin.strip() for origin in self.CORS_ORIGINS.split(",")]
    
    class Config:
        env_file = ".env"
        case_sensitive = True


settings = Settings()

# Ensure directories exist
os.makedirs(settings.UPLOAD_DIR, exist_ok=True)
os.makedirs(settings.REPORTS_DIR, exist_ok=True)
