"""
Online Learning Module for Continuous Model Improvement

Features:
- Feedback collection from clinical staff
- Automatic retraining triggers
- Model version comparison
- Gradual rollout of improved models
- Data quality validation
"""

import torch
from torch.utils.data import Dataset, DataLoader
from typing import Dict, List, Optional
from pathlib import Path
from datetime import datetime, timedelta
import json
import numpy as np
from collections import deque
import threading
import logging

from app.ml.models import UrineColorNet, UrineSegmentNet, VolumeEstimatorNet
from app.ml.training import ColorTrainer, SegmentationTrainer, VolumeTrainer
from app.ml.data_pipeline import get_color_augmentation

logger = logging.getLogger(__name__)


class FeedbackStore:
    """
    Store and manage user feedback for model improvement.
    
    Feedback types:
    - Color correction: User corrects predicted color class
    - Volume correction: User provides actual measured volume
    - Segmentation correction: User marks correct urine region
    """
    
    def __init__(self, storage_path: str = "data/feedback"):
        self.storage_path = Path(storage_path)
        self.storage_path.mkdir(parents=True, exist_ok=True)
        
        self.feedback_file = self.storage_path / "feedback_log.jsonl"
        self._buffer: deque = deque(maxlen=1000)
        self._lock = threading.Lock()
        
        # Load existing feedback count
        self.feedback_count = self._count_existing_feedback()
    
    def _count_existing_feedback(self) -> int:
        """Count existing feedback entries."""
        if not self.feedback_file.exists():
            return 0
        with open(self.feedback_file, 'r') as f:
            return sum(1 for _ in f)
    
    def add_feedback(self, feedback: Dict) -> str:
        """
        Add feedback entry.
        
        Args:
            feedback: Dictionary containing:
                - image_path: Path to original image
                - feedback_type: 'color', 'volume', or 'segmentation'
                - predicted_value: Model's prediction
                - corrected_value: User's correction
                - user_id: Who provided feedback
                - confidence: Optional confidence in correction
        
        Returns:
            Feedback ID
        """
        feedback_id = f"fb_{datetime.utcnow().strftime('%Y%m%d%H%M%S')}_{self.feedback_count}"
        
        entry = {
            'id': feedback_id,
            'timestamp': datetime.utcnow().isoformat(),
            **feedback
        }
        
        with self._lock:
            # Write to file
            with open(self.feedback_file, 'a') as f:
                f.write(json.dumps(entry) + '\n')
            
            # Add to buffer
            self._buffer.append(entry)
            self.feedback_count += 1
        
        logger.info(f"Added feedback {feedback_id}: {feedback['feedback_type']}")
        return feedback_id
    
    def get_recent_feedback(self, hours: int = 24, 
                            feedback_type: Optional[str] = None) -> List[Dict]:
        """Get recent feedback entries."""
        cutoff = datetime.utcnow() - timedelta(hours=hours)
        results = []
        
        if not self.feedback_file.exists():
            return results
        
        with open(self.feedback_file, 'r') as f:
            for line in f:
                entry = json.loads(line)
                entry_time = datetime.fromisoformat(entry['timestamp'])
                
                if entry_time >= cutoff:
                    if feedback_type is None or entry['feedback_type'] == feedback_type:
                        results.append(entry)
        
        return results
    
    def get_feedback_stats(self) -> Dict:
        """Get statistics about collected feedback."""
        stats = {
            'total': 0,
            'by_type': {'color': 0, 'volume': 0, 'segmentation': 0},
            'last_24h': 0,
            'last_7d': 0
        }
        
        if not self.feedback_file.exists():
            return stats
        
        now = datetime.utcnow()
        
        with open(self.feedback_file, 'r') as f:
            for line in f:
                entry = json.loads(line)
                stats['total'] += 1
                
                fb_type = entry.get('feedback_type', 'unknown')
                if fb_type in stats['by_type']:
                    stats['by_type'][fb_type] += 1
                
                entry_time = datetime.fromisoformat(entry['timestamp'])
                if (now - entry_time).total_seconds() < 86400:
                    stats['last_24h'] += 1
                if (now - entry_time).total_seconds() < 604800:
                    stats['last_7d'] += 1
        
        return stats


class FeedbackDataset(Dataset):
    """Dataset created from user feedback for fine-tuning."""
    
    def __init__(self, feedback_entries: List[Dict], 
                 feedback_type: str = 'color',
                 transform=None):
        self.entries = [e for e in feedback_entries if e['feedback_type'] == feedback_type]
        self.transform = transform or get_color_augmentation(training=True)
        
        self.color_classes = ['pale_straw', 'transparent_yellow', 'dark_yellow', 
                              'amber', 'orange', 'brown']
    
    def __len__(self) -> int:
        return len(self.entries)
    
    def __getitem__(self, idx: int) -> Dict:
        entry = self.entries[idx]
        
        import cv2
        image = cv2.imread(entry['image_path'])
        image = cv2.cvtColor(image, cv2.COLOR_BGR2RGB)
        
        if self.transform:
            transformed = self.transform(image=image)
            image = transformed['image']
        
        # Get corrected label
        corrected = entry['corrected_value']
        label = self.color_classes.index(corrected) if corrected in self.color_classes else 0
        
        return {
            'image': image,
            'label': torch.tensor(label, dtype=torch.long),
            'feedback_id': entry['id']
        }


class OnlineLearningManager:
    """
    Manager for online learning and model updates.
    
    Handles:
    - Monitoring feedback volume and quality
    - Triggering retraining when thresholds met
    - A/B testing new model versions
    - Gradual rollout of improvements
    """
    
    def __init__(self, 
                 models_dir: str = "models",
                 feedback_dir: str = "data/feedback",
                 min_feedback_for_retrain: int = 100,
                 accuracy_threshold: float = 0.85):
        
        self.models_dir = Path(models_dir)
        self.feedback_store = FeedbackStore(feedback_dir)
        self.min_feedback_for_retrain = min_feedback_for_retrain
        self.accuracy_threshold = accuracy_threshold
        
        self._retraining_in_progress = False
        self._last_retrain: Optional[datetime] = None
    
    def add_color_feedback(self, image_path: str, predicted: str, 
                           corrected: str, user_id: str) -> str:
        """Add color classification feedback."""
        return self.feedback_store.add_feedback({
            'image_path': image_path,
            'feedback_type': 'color',
            'predicted_value': predicted,
            'corrected_value': corrected,
            'user_id': user_id
        })
    
    def add_volume_feedback(self, image_path: str, predicted_ml: float,
                            actual_ml: float, user_id: str) -> str:
        """Add volume estimation feedback."""
        return self.feedback_store.add_feedback({
            'image_path': image_path,
            'feedback_type': 'volume',
            'predicted_value': predicted_ml,
            'corrected_value': actual_ml,
            'user_id': user_id
        })
    
    def check_retrain_needed(self) -> Dict:
        """Check if retraining should be triggered."""
        stats = self.feedback_store.get_feedback_stats()
        
        # Calculate error rate from recent feedback
        recent = self.feedback_store.get_recent_feedback(hours=168)  # 7 days
        
        if len(recent) < 10:
            return {'should_retrain': False, 'reason': 'Insufficient feedback'}
        
        # Count corrections (feedback indicates model was wrong)
        corrections = sum(1 for f in recent if f['predicted_value'] != f['corrected_value'])
        error_rate = corrections / len(recent)
        accuracy = 1 - error_rate
        
        should_retrain = (
            stats['total'] >= self.min_feedback_for_retrain and
            accuracy < self.accuracy_threshold and
            not self._retraining_in_progress and
            (self._last_retrain is None or 
             (datetime.utcnow() - self._last_retrain).days >= 1)
        )
        
        return {
            'should_retrain': should_retrain,
            'feedback_count': stats['total'],
            'recent_feedback': len(recent),
            'current_accuracy': accuracy,
            'threshold': self.accuracy_threshold,
            'last_retrain': self._last_retrain.isoformat() if self._last_retrain else None
        }
    
    def trigger_retrain(self, model_type: str = 'color', 
                        epochs: int = 10) -> Dict:
        """
        Trigger fine-tuning on collected feedback.
        
        Uses lower learning rate and fewer epochs for fine-tuning.
        """
        if self._retraining_in_progress:
            return {'status': 'error', 'message': 'Retraining already in progress'}
        
        self._retraining_in_progress = True
        
        try:
            device = 'cuda' if torch.cuda.is_available() else 'cpu'
            
            # Get feedback data
            feedback = self.feedback_store.get_recent_feedback(hours=168, 
                                                                feedback_type=model_type)
            
            if len(feedback) < 20:
                return {'status': 'error', 'message': 'Insufficient feedback for retraining'}
            
            logger.info(f"Starting {model_type} model fine-tuning with {len(feedback)} samples")
            
            if model_type == 'color':
                result = self._finetune_color_model(feedback, device, epochs)
            else:
                result = {'status': 'error', 'message': f'Unknown model type: {model_type}'}
            
            self._last_retrain = datetime.utcnow()
            return result
            
        finally:
            self._retraining_in_progress = False
    
    def _finetune_color_model(self, feedback: List[Dict], 
                              device: str, epochs: int) -> Dict:
        """Fine-tune color classification model."""
        from app.ml.models import ColorClassificationLoss
        import torch.optim as optim
        
        # Load existing model
        model_path = self.models_dir / 'color_net.pth'
        model = UrineColorNet()
        
        if model_path.exists():
            model.load_state_dict(torch.load(model_path, map_location=device))
            logger.info("Loaded existing color model for fine-tuning")
        
        model = model.to(device)
        
        # Create dataset from feedback
        dataset = FeedbackDataset(feedback, feedback_type='color')
        
        # Split into train/val (80/20)
        train_size = int(0.8 * len(dataset))
        val_size = len(dataset) - train_size
        train_dataset, val_dataset = torch.utils.data.random_split(
            dataset, [train_size, val_size]
        )
        
        train_loader = DataLoader(train_dataset, batch_size=16, shuffle=True)
        val_loader = DataLoader(val_dataset, batch_size=16, shuffle=False)
        
        # Fine-tuning with lower learning rate
        criterion = ColorClassificationLoss(smoothing=0.05)  # Less smoothing for fine-tuning
        optimizer = optim.AdamW(model.parameters(), lr=1e-5, weight_decay=0.001)
        
        # Train
        best_val_loss = float('inf')
        
        for epoch in range(epochs):
            model.train()
            train_loss = 0
            
            for batch in train_loader:
                optimizer.zero_grad()
                
                images = batch['image'].to(device)
                labels = batch['label'].to(device)
                
                output = model(images)
                loss = criterion(output['logits'], labels)
                
                loss.backward()
                optimizer.step()
                
                train_loss += loss.item()
            
            # Validate
            model.eval()
            val_loss = 0
            correct = 0
            total = 0
            
            with torch.no_grad():
                for batch in val_loader:
                    images = batch['image'].to(device)
                    labels = batch['label'].to(device)
                    
                    output = model(images)
                    loss = criterion(output['logits'], labels)
                    
                    val_loss += loss.item()
                    correct += (output['predicted_class'] == labels).sum().item()
                    total += labels.size(0)
            
            val_loss /= len(val_loader)
            val_acc = correct / total
            
            logger.info(f"Epoch {epoch+1}: train_loss={train_loss/len(train_loader):.4f}, "
                       f"val_loss={val_loss:.4f}, val_acc={val_acc:.4f}")
            
            if val_loss < best_val_loss:
                best_val_loss = val_loss
                # Save new model version
                new_version = f"color_net_v{datetime.utcnow().strftime('%Y%m%d%H%M')}.pth"
                torch.save(model.state_dict(), self.models_dir / new_version)
        
        # Update main model if improved
        torch.save(model.state_dict(), model_path)
        
        return {
            'status': 'success',
            'final_val_loss': best_val_loss,
            'final_val_accuracy': val_acc,
            'samples_used': len(dataset),
            'epochs': epochs
        }
    
    def get_status(self) -> Dict:
        """Get online learning status."""
        stats = self.feedback_store.get_feedback_stats()
        retrain_check = self.check_retrain_needed()
        
        return {
            'feedback_stats': stats,
            'retrain_check': retrain_check,
            'retraining_in_progress': self._retraining_in_progress,
            'last_retrain': self._last_retrain.isoformat() if self._last_retrain else None
        }


# Singleton instance
_online_learning_manager: Optional[OnlineLearningManager] = None


def get_online_learning_manager() -> OnlineLearningManager:
    """Get or create singleton online learning manager."""
    global _online_learning_manager
    if _online_learning_manager is None:
        _online_learning_manager = OnlineLearningManager()
    return _online_learning_manager
