"""
MaternaKARE ML Module

Deep learning models for urine analysis:
- UrineColorNet: CNN classifier for urine color (6 classes)
- UrineSegmentNet: U-Net for urine region segmentation
- VolumeEstimatorNet: CNN regression for volume estimation

Features:
- Production inference service with fallback
- Model versioning and A/B testing
- Online learning from user feedback
- Training and fine-tuning utilities
"""

from app.ml.models import (
    UrineColorNet,
    UrineSegmentNet,
    VolumeEstimatorNet,
    UrineAnalysisModel,
    create_color_model,
    create_segment_model,
    create_volume_model,
    create_full_model
)

from app.ml.inference import (
    InferenceService,
    get_inference_service,
    analyze_urine_image_ml
)

from app.ml.online_learning import (
    OnlineLearningManager,
    FeedbackStore,
    get_online_learning_manager
)

__all__ = [
    # Models
    'UrineColorNet',
    'UrineSegmentNet', 
    'VolumeEstimatorNet',
    'UrineAnalysisModel',
    'create_color_model',
    'create_segment_model',
    'create_volume_model',
    'create_full_model',
    
    # Inference
    'InferenceService',
    'get_inference_service',
    'analyze_urine_image_ml',
    
    # Online Learning
    'OnlineLearningManager',
    'FeedbackStore',
    'get_online_learning_manager'
]
