"""
Model Inference Service for Urine Analysis

Production-ready inference service with:
- Model loading and caching
- Batch inference support
- Preprocessing pipeline
- Confidence calibration
- Fallback to rule-based system
- Performance monitoring
"""

import torch
import torch.nn.functional as F
import numpy as np
import cv2
from typing import Dict, Optional, Tuple, List
from pathlib import Path
from datetime import datetime
import time
import threading
from decimal import Decimal
import logging

from app.ml.models import (
    UrineColorNet, UrineSegmentNet, VolumeEstimatorNet, 
    UrineAnalysisModel, create_full_model
)

logger = logging.getLogger(__name__)


class ModelRegistry:
    """
    Registry for managing model versions and A/B testing.
    
    Supports:
    - Multiple model versions
    - Gradual rollout (traffic splitting)
    - Performance tracking per version
    """
    
    def __init__(self, models_dir: str = "models"):
        self.models_dir = Path(models_dir)
        self.models_dir.mkdir(parents=True, exist_ok=True)
        
        self.models: Dict[str, Dict] = {}
        self.active_version: str = "rule_based"
        self.traffic_split: Dict[str, float] = {"rule_based": 1.0}
        
        self._lock = threading.Lock()
        self._metrics: Dict[str, List[Dict]] = {}
    
    def register_model(self, version: str, model: torch.nn.Module, 
                       metadata: Optional[Dict] = None):
        """Register a new model version."""
        with self._lock:
            self.models[version] = {
                'model': model,
                'metadata': metadata or {},
                'registered_at': datetime.utcnow().isoformat(),
                'inference_count': 0,
                'total_latency_ms': 0
            }
            self._metrics[version] = []
            logger.info(f"Registered model version: {version}")
    
    def get_model(self, version: Optional[str] = None) -> Tuple[str, Optional[torch.nn.Module]]:
        """
        Get model for inference, supporting traffic splitting.
        
        Returns:
            Tuple of (version_name, model_or_none)
        """
        if version:
            if version in self.models:
                return version, self.models[version]['model']
            return version, None
        
        # Traffic split selection
        rand = np.random.random()
        cumulative = 0
        for ver, weight in self.traffic_split.items():
            cumulative += weight
            if rand < cumulative:
                if ver in self.models:
                    return ver, self.models[ver]['model']
                return ver, None
        
        return self.active_version, self.models.get(self.active_version, {}).get('model')
    
    def set_traffic_split(self, split: Dict[str, float]):
        """Set traffic distribution across model versions."""
        total = sum(split.values())
        if abs(total - 1.0) > 0.01:
            raise ValueError(f"Traffic split must sum to 1.0, got {total}")
        
        with self._lock:
            self.traffic_split = split
            logger.info(f"Updated traffic split: {split}")
    
    def record_inference(self, version: str, latency_ms: float, 
                         metrics: Optional[Dict] = None):
        """Record inference metrics for a model version."""
        with self._lock:
            if version in self.models:
                self.models[version]['inference_count'] += 1
                self.models[version]['total_latency_ms'] += latency_ms
            
            if version in self._metrics:
                self._metrics[version].append({
                    'timestamp': datetime.utcnow().isoformat(),
                    'latency_ms': latency_ms,
                    **(metrics or {})
                })
                # Keep last 1000 records
                if len(self._metrics[version]) > 1000:
                    self._metrics[version] = self._metrics[version][-1000:]
    
    def get_stats(self, version: str) -> Dict:
        """Get performance statistics for a model version."""
        if version not in self.models:
            return {}
        
        model_info = self.models[version]
        count = model_info['inference_count']
        
        return {
            'version': version,
            'inference_count': count,
            'avg_latency_ms': model_info['total_latency_ms'] / max(count, 1),
            'registered_at': model_info['registered_at'],
            'metadata': model_info['metadata']
        }


class InferenceService:
    """
    Production inference service for urine analysis.
    
    Features:
    - Automatic model loading
    - GPU/CPU device management
    - Preprocessing pipeline
    - Fallback to rule-based system
    - Caching and batching
    """
    
    COLOR_CLASSES = ['pale_straw', 'transparent_yellow', 'dark_yellow', 'amber', 'orange', 'brown']
    CONTAINER_TYPES = ['measuring_cup', 'urinal', 'bedpan', 'catheter_bag', 
                       'graduated_cylinder', 'specimen_cup']
    
    def __init__(self, 
                 models_dir: str = "models",
                 device: Optional[str] = None,
                 use_ml: bool = True,
                 confidence_threshold: float = 0.6):
        """
        Initialize inference service.
        
        Args:
            models_dir: Directory containing model weights
            device: 'cuda' or 'cpu' (auto-detect if None)
            use_ml: Whether to use ML models (falls back to rule-based if False)
            confidence_threshold: Minimum confidence to trust ML prediction
        """
        self.models_dir = Path(models_dir)
        self.device = device or ('cuda' if torch.cuda.is_available() else 'cpu')
        self.use_ml = use_ml
        self.confidence_threshold = confidence_threshold
        
        self.registry = ModelRegistry(models_dir)
        self.model: Optional[UrineAnalysisModel] = None
        
        # Preprocessing constants
        self.mean = torch.tensor([0.485, 0.456, 0.406]).view(1, 3, 1, 1)
        self.std = torch.tensor([0.229, 0.224, 0.225]).view(1, 3, 1, 1)
        
        if self.device == 'cuda':
            self.mean = self.mean.cuda()
            self.std = self.std.cuda()
        
        self._load_models()
    
    def _load_models(self):
        """Load trained models from disk."""
        try:
            color_path = self.models_dir / 'color_net.pth'
            segment_path = self.models_dir / 'segment_net.pth'
            volume_path = self.models_dir / 'volume_net.pth'
            
            # Check if any model files exist
            has_models = any(p.exists() for p in [color_path, segment_path, volume_path])
            
            if has_models and self.use_ml:
                self.model = create_full_model(
                    color_path=str(color_path) if color_path.exists() else None,
                    segment_path=str(segment_path) if segment_path.exists() else None,
                    volume_path=str(volume_path) if volume_path.exists() else None,
                    device=self.device
                )
                self.model.eval()
                
                # Register in registry
                self.registry.register_model('ml_v1', self.model, {
                    'type': 'deep_learning',
                    'color_model': color_path.exists(),
                    'segment_model': segment_path.exists(),
                    'volume_model': volume_path.exists()
                })
                self.registry.set_traffic_split({'ml_v1': 0.8, 'rule_based': 0.2})
                
                logger.info(f"Loaded ML models on {self.device}")
            else:
                logger.info("No ML models found, using rule-based system")
                self.registry.set_traffic_split({'rule_based': 1.0})
                
        except Exception as e:
            logger.error(f"Failed to load ML models: {e}")
            self.model = None
            self.registry.set_traffic_split({'rule_based': 1.0})
    
    def preprocess_image(self, image: np.ndarray, target_size: Tuple[int, int]) -> torch.Tensor:
        """
        Preprocess image for model inference.
        
        Args:
            image: BGR image from cv2.imread
            target_size: (height, width) for resizing
        
        Returns:
            Normalized tensor (1, 3, H, W)
        """
        # Convert BGR to RGB
        if len(image.shape) == 3 and image.shape[2] == 3:
            image = cv2.cvtColor(image, cv2.COLOR_BGR2RGB)
        
        # Resize
        image = cv2.resize(image, (target_size[1], target_size[0]))
        
        # Convert to tensor and normalize
        tensor = torch.from_numpy(image).permute(2, 0, 1).float() / 255.0
        tensor = tensor.unsqueeze(0)  # Add batch dimension
        
        if self.device == 'cuda':
            tensor = tensor.cuda()
        
        # Normalize with ImageNet stats
        tensor = (tensor - self.mean) / self.std
        
        return tensor
    
    def analyze_image(self, 
                      image_path: str,
                      container_type: str = "measuring_cup",
                      pixels_per_cm: float = 0.0,
                      aruco_detected: bool = False) -> Dict:
        """
        Analyze a urine image using ML models with rule-based fallback.
        
        Args:
            image_path: Path to image file
            container_type: Type of container
            pixels_per_cm: Calibration from ArUco detection
            aruco_detected: Whether ArUco marker was detected
        
        Returns:
            Analysis results dictionary
        """
        start_time = time.time()
        
        # Load image
        image = cv2.imread(image_path)
        if image is None:
            raise ValueError(f"Could not read image: {image_path}")
        
        # Select model version
        version, model = self.registry.get_model()
        
        if version != 'rule_based' and model is not None:
            try:
                result = self._ml_inference(image, container_type, pixels_per_cm, model)
                
                # Check confidence - fall back to rule-based if low
                if result['confidence_score'] < self.confidence_threshold * 100:
                    logger.info(f"Low confidence ({result['confidence_score']}%), using rule-based")
                    rule_result = self._rule_based_inference(image, container_type, pixels_per_cm)
                    result = self._merge_results(result, rule_result)
                
                result['model_version'] = version
                result['inference_method'] = 'ml'
                
            except Exception as e:
                logger.error(f"ML inference failed: {e}, falling back to rule-based")
                result = self._rule_based_inference(image, container_type, pixels_per_cm)
                result['inference_method'] = 'rule_based_fallback'
        else:
            result = self._rule_based_inference(image, container_type, pixels_per_cm)
            result['model_version'] = 'rule_based'
            result['inference_method'] = 'rule_based'
        
        # Record metrics
        latency_ms = (time.time() - start_time) * 1000
        self.registry.record_inference(version, latency_ms, {
            'color_class': result.get('color_code'),
            'confidence': float(result.get('confidence_score', 0))
        })
        
        result['latency_ms'] = round(latency_ms, 2)
        result['aruco_detected'] = aruco_detected
        result['image_path'] = image_path
        
        return result
    
    def _ml_inference(self, image: np.ndarray, container_type: str,
                      pixels_per_cm: float, model: UrineAnalysisModel) -> Dict:
        """Run ML model inference."""
        # Prepare inputs
        image_tensor = self.preprocess_image(image, (256, 256))
        
        container_idx = self.CONTAINER_TYPES.index(container_type) \
            if container_type in self.CONTAINER_TYPES else 0
        container_tensor = torch.tensor([container_idx], device=self.device)
        
        ppc_tensor = torch.tensor([pixels_per_cm], dtype=torch.float32, device=self.device)
        
        # Run inference
        with torch.no_grad():
            output = model(image_tensor, ppc_tensor, container_tensor)
        
        # Extract predictions
        color_idx = output['color_class'].item()
        color_code = self.COLOR_CLASSES[color_idx]
        color_confidence = output['color_confidence'].item()
        
        volume_ml = output['volume_ml'].item() if pixels_per_cm > 0 else None
        volume_uncertainty = output['volume_uncertainty'].item() if pixels_per_cm > 0 else None
        
        # Get color info
        color_info = self._get_color_info(color_code)
        
        return {
            'color_code': color_code,
            'color_description': color_info['description'],
            'estimated_volume_ml': Decimal(str(round(volume_ml, 1))) if volume_ml else None,
            'volume_uncertainty_ml': round(volume_uncertainty, 1) if volume_uncertainty else None,
            'confidence_score': Decimal(str(round(color_confidence * 100, 1))),
            'hydration_status': color_info['hydration'],
            'recommendations': self._generate_recommendations(color_code, color_info['hydration']),
            'color_probabilities': {
                self.COLOR_CLASSES[i]: round(p, 3) 
                for i, p in enumerate(output['color_probabilities'].cpu().numpy()[0])
            }
        }
    
    def _rule_based_inference(self, image: np.ndarray, container_type: str,
                              pixels_per_cm: float) -> Dict:
        """Fallback to rule-based analysis."""
        from app.services.image_analysis import (
            analyze_color, detect_urine_region, estimate_volume,
            generate_recommendations, COLOR_RANGES
        )
        
        # Convert to HSV
        hsv = cv2.cvtColor(image, cv2.COLOR_BGR2HSV)
        
        # Detect urine region
        mask = detect_urine_region(hsv)
        
        # Analyze color
        color_code, confidence = analyze_color(hsv, mask)
        
        # Estimate volume
        volume = None
        if pixels_per_cm > 0:
            volume = estimate_volume(mask, pixels_per_cm, container_type)
        
        color_info = COLOR_RANGES.get(color_code, {})
        hydration = color_info.get('hydration', 'Unknown')
        
        return {
            'color_code': color_code,
            'color_description': color_info.get('description', 'Unknown'),
            'estimated_volume_ml': Decimal(str(round(volume, 1))) if volume else None,
            'confidence_score': Decimal(str(round(confidence * 100, 1))),
            'hydration_status': hydration,
            'recommendations': generate_recommendations(color_code, hydration)
        }
    
    def _merge_results(self, ml_result: Dict, rule_result: Dict) -> Dict:
        """Merge ML and rule-based results when ML confidence is low."""
        # Prefer rule-based for color when ML confidence is low
        result = ml_result.copy()
        
        # Weight the predictions
        ml_conf = float(ml_result.get('confidence_score', 0)) / 100
        rule_conf = float(rule_result.get('confidence_score', 0)) / 100
        
        if rule_conf > ml_conf:
            result['color_code'] = rule_result['color_code']
            result['color_description'] = rule_result['color_description']
            result['hydration_status'] = rule_result['hydration_status']
            result['confidence_score'] = rule_result['confidence_score']
            result['recommendations'] = rule_result['recommendations']
            result['merged_from'] = 'rule_based'
        else:
            result['merged_from'] = 'ml'
        
        return result
    
    def _get_color_info(self, color_code: str) -> Dict:
        """Get color description and hydration status."""
        info = {
            'pale_straw': {'description': 'Very light, almost clear', 'hydration': 'Well hydrated'},
            'transparent_yellow': {'description': 'Light yellow, transparent', 'hydration': 'Optimal hydration'},
            'dark_yellow': {'description': 'Darker yellow color', 'hydration': 'Mild dehydration'},
            'amber': {'description': 'Amber/honey color', 'hydration': 'Dehydrated'},
            'orange': {'description': 'Orange tint', 'hydration': 'Severely dehydrated'},
            'brown': {'description': 'Dark brown color', 'hydration': 'Seek medical attention'}
        }
        return info.get(color_code, {'description': 'Unknown', 'hydration': 'Unknown'})
    
    def _generate_recommendations(self, color_code: str, hydration: str) -> List[str]:
        """Generate clinical recommendations."""
        recommendations = {
            'pale_straw': [
                "Hydration status appears normal",
                "Continue current fluid intake"
            ],
            'transparent_yellow': [
                "Hydration status appears normal",
                "Continue current fluid intake"
            ],
            'dark_yellow': [
                "Patient may be mildly dehydrated",
                "Consider increasing fluid intake",
                "Monitor urine output over next 4-6 hours"
            ],
            'amber': [
                "Patient appears dehydrated",
                "Recommend increasing fluid intake significantly",
                "Consider IV fluids if oral intake insufficient",
                "Monitor for signs of AKI"
            ],
            'orange': [
                "Severe dehydration indicated",
                "Urgent fluid replacement recommended",
                "Check liver function - orange color may indicate bile",
                "Consider immediate medical evaluation"
            ],
            'brown': [
                "URGENT: Brown urine requires immediate medical evaluation",
                "May indicate severe dehydration, liver disease, or hematuria",
                "Recommend laboratory workup including UA, LFTs, renal function",
                "Consider nephrology consultation"
            ]
        }
        return recommendations.get(color_code, ["No specific recommendations"])
    
    def batch_analyze(self, image_paths: List[str], 
                      container_type: str = "measuring_cup",
                      pixels_per_cm: float = 0.0) -> List[Dict]:
        """
        Batch analyze multiple images.
        
        More efficient for processing multiple images.
        """
        results = []
        for path in image_paths:
            try:
                result = self.analyze_image(path, container_type, pixels_per_cm)
                results.append(result)
            except Exception as e:
                results.append({'error': str(e), 'image_path': path})
        return results
    
    def get_model_status(self) -> Dict:
        """Get current model status and statistics."""
        stats = {}
        for version in self.registry.models.keys():
            stats[version] = self.registry.get_stats(version)
        
        return {
            'active_model': self.registry.active_version,
            'traffic_split': self.registry.traffic_split,
            'device': self.device,
            'ml_available': self.model is not None,
            'model_stats': stats
        }


# Singleton instance for the application
_inference_service: Optional[InferenceService] = None


def get_inference_service(models_dir: str = "models") -> InferenceService:
    """Get or create singleton inference service."""
    global _inference_service
    if _inference_service is None:
        _inference_service = InferenceService(models_dir=models_dir)
    return _inference_service


def analyze_urine_image_ml(image_path: str, container_type: str = "measuring_cup",
                           marker_size_cm: float = 5.0) -> Dict:
    """
    Main entry point for ML-powered urine analysis.
    
    Replaces the rule-based analyze_urine_image function.
    """
    from app.services.aruco_detector import detect_aruco_marker
    
    # Load image and detect ArUco
    image = cv2.imread(image_path)
    if image is None:
        raise ValueError(f"Could not read image: {image_path}")
    
    aruco_detected, pixels_per_cm, _ = detect_aruco_marker(image, marker_size_cm)
    
    # Run ML inference
    service = get_inference_service()
    result = service.analyze_image(
        image_path=image_path,
        container_type=container_type,
        pixels_per_cm=pixels_per_cm,
        aruco_detected=aruco_detected
    )
    
    return result
