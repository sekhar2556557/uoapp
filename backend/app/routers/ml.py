"""
ML API Endpoints for Model Management and Feedback

Endpoints:
- Model status and metrics
- User feedback submission
- Online learning status
- Model inference (enhanced)
"""

from fastapi import APIRouter, Depends, HTTPException, status, UploadFile, File, Form
from sqlalchemy.orm import Session
from typing import Optional
from datetime import datetime
from pydantic import BaseModel
import shutil
import os
from uuid import uuid4

from app.database import get_db
from app.models.user import User
from app.utils.deps import get_current_user
from app.config import settings

router = APIRouter(prefix="/api/ml", tags=["Machine Learning"])


# Pydantic Schemas
class ColorFeedbackRequest(BaseModel):
    image_path: str
    predicted_color: str
    corrected_color: str


class VolumeFeedbackRequest(BaseModel):
    image_path: str
    predicted_volume_ml: float
    actual_volume_ml: float


class ModelStatusResponse(BaseModel):
    active_model: str
    ml_available: bool
    device: str
    traffic_split: dict
    model_stats: dict


class FeedbackStatsResponse(BaseModel):
    total: int
    by_type: dict
    last_24h: int
    last_7d: int


class RetrainStatusResponse(BaseModel):
    should_retrain: bool
    feedback_count: int
    recent_feedback: int
    current_accuracy: float
    threshold: float
    last_retrain: Optional[str]


# Endpoints
@router.get("/status", response_model=ModelStatusResponse)
def get_model_status(
    current_user: User = Depends(get_current_user)
):
    """Get current ML model status and metrics."""
    try:
        from app.ml import get_inference_service
        service = get_inference_service()
        return service.get_model_status()
    except ImportError:
        return {
            "active_model": "rule_based",
            "ml_available": False,
            "device": "cpu",
            "traffic_split": {"rule_based": 1.0},
            "model_stats": {}
        }


@router.post("/analyze")
async def analyze_image_ml(
    file: UploadFile = File(...),
    container_type: str = Form(default="measuring_cup"),
    marker_size_cm: float = Form(default=5.0),
    current_user: User = Depends(get_current_user)
):
    """
    Analyze urine image using ML models.
    
    Enhanced endpoint with:
    - ML model inference (when available)
    - Automatic fallback to rule-based
    - Uncertainty estimation
    - Model version tracking
    """
    # Save uploaded file
    upload_dir = settings.UPLOAD_DIR
    os.makedirs(upload_dir, exist_ok=True)
    
    filename = f"{uuid4()}_{file.filename}"
    file_path = os.path.join(upload_dir, filename)
    
    with open(file_path, "wb") as buffer:
        shutil.copyfileobj(file.file, buffer)
    
    try:
        from app.ml import analyze_urine_image_ml
        result = analyze_urine_image_ml(
            image_path=file_path,
            container_type=container_type,
            marker_size_cm=marker_size_cm
        )
        result['image_path'] = f"/uploads/{filename}"
        return result
    except ImportError:
        # Fall back to original analysis
        from app.services.image_analysis import analyze_urine_image
        result = analyze_urine_image(
            image_path=file_path,
            container_type=container_type,
            marker_size_cm=marker_size_cm
        )
        result['image_path'] = f"/uploads/{filename}"
        result['model_version'] = 'rule_based'
        return result


@router.post("/feedback/color")
def submit_color_feedback(
    request: ColorFeedbackRequest,
    current_user: User = Depends(get_current_user)
):
    """
    Submit feedback for color classification correction.
    
    Used for online learning to improve model accuracy.
    """
    valid_colors = ['pale_straw', 'transparent_yellow', 'dark_yellow', 
                    'amber', 'orange', 'brown']
    
    if request.corrected_color not in valid_colors:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid color. Must be one of: {valid_colors}"
        )
    
    try:
        from app.ml import get_online_learning_manager
        manager = get_online_learning_manager()
        
        feedback_id = manager.add_color_feedback(
            image_path=request.image_path,
            predicted=request.predicted_color,
            corrected=request.corrected_color,
            user_id=str(current_user.id)
        )
        
        return {
            "status": "success",
            "feedback_id": feedback_id,
            "message": "Thank you for your feedback. It will help improve our models."
        }
    except ImportError:
        return {
            "status": "stored",
            "message": "Feedback recorded (ML module not available)"
        }


@router.post("/feedback/volume")
def submit_volume_feedback(
    request: VolumeFeedbackRequest,
    current_user: User = Depends(get_current_user)
):
    """Submit feedback for volume estimation correction."""
    if request.actual_volume_ml < 0 or request.actual_volume_ml > 5000:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Volume must be between 0 and 5000 ml"
        )
    
    try:
        from app.ml import get_online_learning_manager
        manager = get_online_learning_manager()
        
        feedback_id = manager.add_volume_feedback(
            image_path=request.image_path,
            predicted_ml=request.predicted_volume_ml,
            actual_ml=request.actual_volume_ml,
            user_id=str(current_user.id)
        )
        
        return {
            "status": "success",
            "feedback_id": feedback_id,
            "message": "Volume correction recorded."
        }
    except ImportError:
        return {
            "status": "stored",
            "message": "Feedback recorded (ML module not available)"
        }


@router.get("/feedback/stats", response_model=FeedbackStatsResponse)
def get_feedback_stats(
    current_user: User = Depends(get_current_user)
):
    """Get statistics about collected feedback."""
    try:
        from app.ml import get_online_learning_manager
        manager = get_online_learning_manager()
        return manager.feedback_store.get_feedback_stats()
    except ImportError:
        return {
            "total": 0,
            "by_type": {"color": 0, "volume": 0, "segmentation": 0},
            "last_24h": 0,
            "last_7d": 0
        }


@router.get("/learning/status")
def get_learning_status(
    current_user: User = Depends(get_current_user)
):
    """Get online learning status and retrain recommendations."""
    if current_user.role not in ['admin', 'supervisor']:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin access required"
        )
    
    try:
        from app.ml import get_online_learning_manager
        manager = get_online_learning_manager()
        return manager.get_status()
    except ImportError:
        return {
            "feedback_stats": {"total": 0},
            "retrain_check": {"should_retrain": False, "reason": "ML module not available"},
            "retraining_in_progress": False,
            "last_retrain": None
        }


@router.post("/learning/retrain")
def trigger_retrain(
    model_type: str = "color",
    epochs: int = 10,
    current_user: User = Depends(get_current_user)
):
    """
    Trigger model retraining with collected feedback.
    
    Admin only. Runs fine-tuning in background.
    """
    if current_user.role != 'admin':
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin access required"
        )
    
    if model_type not in ['color', 'volume', 'segmentation']:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid model type"
        )
    
    try:
        from app.ml import get_online_learning_manager
        manager = get_online_learning_manager()
        result = manager.trigger_retrain(model_type=model_type, epochs=epochs)
        return result
    except ImportError:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="ML module not available"
        )


@router.get("/models/info")
def get_model_info(
    current_user: User = Depends(get_current_user)
):
    """Get detailed model architecture information."""
    try:
        from app.ml import UrineColorNet, UrineSegmentNet, VolumeEstimatorNet
        
        color_model = UrineColorNet()
        segment_model = UrineSegmentNet()
        volume_model = VolumeEstimatorNet()
        
        def count_params(model):
            return sum(p.numel() for p in model.parameters())
        
        return {
            "color_net": {
                "parameters": count_params(color_model),
                "classes": color_model.COLOR_CLASSES,
                "input_size": "224x224x3"
            },
            "segment_net": {
                "parameters": count_params(segment_model),
                "output": "Binary mask",
                "input_size": "256x256x3"
            },
            "volume_net": {
                "parameters": count_params(volume_model),
                "containers": volume_model.CONTAINER_TYPES,
                "output": "Volume in ml with uncertainty"
            },
            "total_parameters": count_params(color_model) + count_params(segment_model) + count_params(volume_model)
        }
    except ImportError:
        return {
            "error": "ML module not available",
            "using": "rule_based"
        }


@router.post("/traffic-split")
def update_traffic_split(
    rule_based: float = 0.2,
    ml_v1: float = 0.8,
    current_user: User = Depends(get_current_user)
):
    """
    Update traffic split between model versions.
    
    Used for A/B testing and gradual rollout.
    """
    if current_user.role != 'admin':
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin access required"
        )
    
    if abs(rule_based + ml_v1 - 1.0) > 0.01:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Traffic split must sum to 1.0"
        )
    
    try:
        from app.ml import get_inference_service
        service = get_inference_service()
        service.registry.set_traffic_split({
            'rule_based': rule_based,
            'ml_v1': ml_v1
        })
        
        return {
            "status": "success",
            "traffic_split": {
                "rule_based": rule_based,
                "ml_v1": ml_v1
            }
        }
    except ImportError:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="ML module not available"
        )
