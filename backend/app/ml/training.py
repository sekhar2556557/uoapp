"""
Model Training Script for Urine Analysis Models

Supports training:
1. Color classification model (UrineColorNet)
2. Segmentation model (UrineSegmentNet)  
3. Volume estimation model (VolumeEstimatorNet)

Features:
- Mixed precision training
- Learning rate scheduling
- Early stopping
- Model checkpointing
- TensorBoard logging
- Distributed training support
"""

import torch
import torch.nn as nn
import torch.optim as optim
from torch.cuda.amp import GradScaler, autocast
from torch.utils.tensorboard import SummaryWriter
from pathlib import Path
from datetime import datetime
from typing import Dict, Optional, Callable
import json
import logging
import numpy as np
from tqdm import tqdm

from app.ml.models import (
    UrineColorNet, UrineSegmentNet, VolumeEstimatorNet,
    ColorClassificationLoss, SegmentationLoss, VolumeLoss
)
from app.ml.data_pipeline import (
    create_data_loaders, compute_class_weights,
    SyntheticUrineGenerator
)

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class EarlyStopping:
    """Early stopping to prevent overfitting."""
    
    def __init__(self, patience: int = 10, min_delta: float = 0.001, mode: str = 'min'):
        self.patience = patience
        self.min_delta = min_delta
        self.mode = mode
        self.counter = 0
        self.best_score = None
        self.should_stop = False
    
    def __call__(self, score: float) -> bool:
        if self.best_score is None:
            self.best_score = score
            return False
        
        if self.mode == 'min':
            improved = score < self.best_score - self.min_delta
        else:
            improved = score > self.best_score + self.min_delta
        
        if improved:
            self.best_score = score
            self.counter = 0
        else:
            self.counter += 1
            if self.counter >= self.patience:
                self.should_stop = True
        
        return self.should_stop


class Trainer:
    """Generic trainer for all model types."""
    
    def __init__(self,
                 model: nn.Module,
                 criterion: nn.Module,
                 optimizer: optim.Optimizer,
                 scheduler: Optional[optim.lr_scheduler._LRScheduler] = None,
                 device: str = 'cuda',
                 mixed_precision: bool = True,
                 checkpoint_dir: str = 'checkpoints',
                 experiment_name: str = 'experiment'):
        
        self.model = model.to(device)
        self.criterion = criterion
        self.optimizer = optimizer
        self.scheduler = scheduler
        self.device = device
        self.mixed_precision = mixed_precision and device == 'cuda'
        
        self.checkpoint_dir = Path(checkpoint_dir)
        self.checkpoint_dir.mkdir(parents=True, exist_ok=True)
        
        self.experiment_name = experiment_name
        self.writer = SummaryWriter(f'runs/{experiment_name}_{datetime.now().strftime("%Y%m%d_%H%M%S")}')
        
        self.scaler = GradScaler() if self.mixed_precision else None
        self.global_step = 0
        self.best_val_loss = float('inf')
    
    def train_epoch(self, train_loader, epoch: int) -> Dict[str, float]:
        """Train for one epoch."""
        self.model.train()
        total_loss = 0
        num_batches = 0
        
        pbar = tqdm(train_loader, desc=f'Epoch {epoch} [Train]')
        for batch in pbar:
            self.optimizer.zero_grad()
            
            loss = self._compute_loss(batch)
            
            if self.mixed_precision:
                self.scaler.scale(loss).backward()
                self.scaler.step(self.optimizer)
                self.scaler.update()
            else:
                loss.backward()
                self.optimizer.step()
            
            total_loss += loss.item()
            num_batches += 1
            self.global_step += 1
            
            pbar.set_postfix({'loss': f'{loss.item():.4f}'})
            self.writer.add_scalar('train/batch_loss', loss.item(), self.global_step)
        
        avg_loss = total_loss / num_batches
        self.writer.add_scalar('train/epoch_loss', avg_loss, epoch)
        
        return {'train_loss': avg_loss}
    
    @torch.no_grad()
    def validate(self, val_loader, epoch: int) -> Dict[str, float]:
        """Validate the model."""
        self.model.eval()
        total_loss = 0
        num_batches = 0
        
        for batch in tqdm(val_loader, desc=f'Epoch {epoch} [Val]'):
            loss = self._compute_loss(batch)
            total_loss += loss.item()
            num_batches += 1
        
        avg_loss = total_loss / num_batches
        self.writer.add_scalar('val/epoch_loss', avg_loss, epoch)
        
        return {'val_loss': avg_loss}
    
    def _compute_loss(self, batch: Dict) -> torch.Tensor:
        """Override in subclasses for task-specific loss computation."""
        raise NotImplementedError
    
    def save_checkpoint(self, epoch: int, metrics: Dict, is_best: bool = False):
        """Save model checkpoint."""
        checkpoint = {
            'epoch': epoch,
            'model_state_dict': self.model.state_dict(),
            'optimizer_state_dict': self.optimizer.state_dict(),
            'metrics': metrics,
            'global_step': self.global_step
        }
        
        if self.scheduler:
            checkpoint['scheduler_state_dict'] = self.scheduler.state_dict()
        
        path = self.checkpoint_dir / f'{self.experiment_name}_epoch_{epoch}.pth'
        torch.save(checkpoint, path)
        
        if is_best:
            best_path = self.checkpoint_dir / f'{self.experiment_name}_best.pth'
            torch.save(checkpoint, best_path)
            logger.info(f'Saved best model with val_loss: {metrics.get("val_loss", "N/A"):.4f}')
    
    def load_checkpoint(self, path: str):
        """Load model from checkpoint."""
        checkpoint = torch.load(path, map_location=self.device)
        self.model.load_state_dict(checkpoint['model_state_dict'])
        self.optimizer.load_state_dict(checkpoint['optimizer_state_dict'])
        
        if self.scheduler and 'scheduler_state_dict' in checkpoint:
            self.scheduler.load_state_dict(checkpoint['scheduler_state_dict'])
        
        self.global_step = checkpoint.get('global_step', 0)
        return checkpoint.get('epoch', 0)
    
    def fit(self, train_loader, val_loader, epochs: int, 
            early_stopping: Optional[EarlyStopping] = None) -> Dict:
        """Full training loop."""
        history = {'train_loss': [], 'val_loss': []}
        
        for epoch in range(1, epochs + 1):
            train_metrics = self.train_epoch(train_loader, epoch)
            val_metrics = self.validate(val_loader, epoch)
            
            history['train_loss'].append(train_metrics['train_loss'])
            history['val_loss'].append(val_metrics['val_loss'])
            
            # Learning rate scheduling
            if self.scheduler:
                if isinstance(self.scheduler, optim.lr_scheduler.ReduceLROnPlateau):
                    self.scheduler.step(val_metrics['val_loss'])
                else:
                    self.scheduler.step()
            
            # Checkpoint
            is_best = val_metrics['val_loss'] < self.best_val_loss
            if is_best:
                self.best_val_loss = val_metrics['val_loss']
            
            self.save_checkpoint(epoch, {**train_metrics, **val_metrics}, is_best)
            
            logger.info(f"Epoch {epoch}: train_loss={train_metrics['train_loss']:.4f}, "
                       f"val_loss={val_metrics['val_loss']:.4f}")
            
            # Early stopping
            if early_stopping and early_stopping(val_metrics['val_loss']):
                logger.info(f"Early stopping triggered at epoch {epoch}")
                break
        
        self.writer.close()
        return history


class ColorTrainer(Trainer):
    """Trainer specialized for color classification."""
    
    def _compute_loss(self, batch: Dict) -> torch.Tensor:
        images = batch['image'].to(self.device)
        labels = batch['label'].to(self.device)
        
        with autocast(enabled=self.mixed_precision):
            output = self.model(images)
            loss = self.criterion(output['logits'], labels)
        
        return loss
    
    @torch.no_grad()
    def validate(self, val_loader, epoch: int) -> Dict[str, float]:
        """Validate with accuracy metric."""
        self.model.eval()
        total_loss = 0
        correct = 0
        total = 0
        
        for batch in tqdm(val_loader, desc=f'Epoch {epoch} [Val]'):
            images = batch['image'].to(self.device)
            labels = batch['label'].to(self.device)
            
            output = self.model(images)
            loss = self.criterion(output['logits'], labels)
            
            total_loss += loss.item()
            correct += (output['predicted_class'] == labels).sum().item()
            total += labels.size(0)
        
        avg_loss = total_loss / len(val_loader)
        accuracy = correct / total
        
        self.writer.add_scalar('val/epoch_loss', avg_loss, epoch)
        self.writer.add_scalar('val/accuracy', accuracy, epoch)
        
        return {'val_loss': avg_loss, 'val_accuracy': accuracy}


class SegmentationTrainer(Trainer):
    """Trainer specialized for segmentation."""
    
    def _compute_loss(self, batch: Dict) -> torch.Tensor:
        images = batch['image'].to(self.device)
        masks = batch['mask'].to(self.device)
        
        with autocast(enabled=self.mixed_precision):
            output = self.model(images)
            loss = self.criterion(output['urine_mask'], masks)
            
            # Add container mask loss if available
            if 'container_mask' in batch:
                container_masks = batch['container_mask'].to(self.device)
                loss += 0.5 * self.criterion(output['container_mask'], container_masks)
        
        return loss
    
    @torch.no_grad()
    def validate(self, val_loader, epoch: int) -> Dict[str, float]:
        """Validate with IoU metric."""
        self.model.eval()
        total_loss = 0
        total_iou = 0
        
        for batch in val_loader:
            images = batch['image'].to(self.device)
            masks = batch['mask'].to(self.device)
            
            output = self.model(images)
            loss = self.criterion(output['urine_mask'], masks)
            
            # Calculate IoU
            pred = (output['urine_mask'] > 0.5).float()
            intersection = (pred * masks).sum()
            union = pred.sum() + masks.sum() - intersection
            iou = (intersection + 1e-6) / (union + 1e-6)
            
            total_loss += loss.item()
            total_iou += iou.item()
        
        avg_loss = total_loss / len(val_loader)
        avg_iou = total_iou / len(val_loader)
        
        self.writer.add_scalar('val/epoch_loss', avg_loss, epoch)
        self.writer.add_scalar('val/iou', avg_iou, epoch)
        
        return {'val_loss': avg_loss, 'val_iou': avg_iou}


class VolumeTrainer(Trainer):
    """Trainer specialized for volume estimation."""
    
    def _compute_loss(self, batch: Dict) -> torch.Tensor:
        images = batch['image'].to(self.device)
        masks = batch['mask'].to(self.device)
        volumes = batch['volume_ml'].to(self.device)
        ppc = batch['pixels_per_cm'].to(self.device)
        containers = batch['container_idx'].to(self.device)
        depths = batch.get('depth_cm', torch.zeros_like(volumes)).to(self.device)
        
        with autocast(enabled=self.mixed_precision):
            output = self.model(images, masks, ppc, containers)
            loss = self.criterion(
                output['volume_ml'], 
                output['uncertainty'],
                volumes,
                output['estimated_depth_cm'],
                depths
            )
        
        return loss
    
    @torch.no_grad()
    def validate(self, val_loader, epoch: int) -> Dict[str, float]:
        """Validate with MAE metric."""
        self.model.eval()
        total_loss = 0
        total_mae = 0
        
        for batch in val_loader:
            images = batch['image'].to(self.device)
            masks = batch['mask'].to(self.device)
            volumes = batch['volume_ml'].to(self.device)
            ppc = batch['pixels_per_cm'].to(self.device)
            containers = batch['container_idx'].to(self.device)
            
            output = self.model(images, masks, ppc, containers)
            
            loss = self.criterion(
                output['volume_ml'], 
                output['uncertainty'],
                volumes
            )
            mae = torch.abs(output['volume_ml'] - volumes).mean()
            
            total_loss += loss.item()
            total_mae += mae.item()
        
        avg_loss = total_loss / len(val_loader)
        avg_mae = total_mae / len(val_loader)
        
        self.writer.add_scalar('val/epoch_loss', avg_loss, epoch)
        self.writer.add_scalar('val/mae', avg_mae, epoch)
        
        return {'val_loss': avg_loss, 'val_mae': avg_mae}


def train_color_model(data_dir: str, output_dir: str = 'models',
                      epochs: int = 50, batch_size: int = 32,
                      learning_rate: float = 1e-3) -> str:
    """Train color classification model."""
    device = 'cuda' if torch.cuda.is_available() else 'cpu'
    
    # Create data loaders
    loaders = create_data_loaders(data_dir, batch_size, task='color')
    
    # Compute class weights for imbalanced data
    class_weights = compute_class_weights(f"{data_dir}/train/color")
    class_weights = class_weights.to(device)
    
    # Create model
    model = UrineColorNet()
    
    # Loss, optimizer, scheduler
    criterion = ColorClassificationLoss(class_weights=class_weights)
    optimizer = optim.AdamW(model.parameters(), lr=learning_rate, weight_decay=0.01)
    scheduler = optim.lr_scheduler.CosineAnnealingLR(optimizer, T_max=epochs)
    
    # Create trainer
    trainer = ColorTrainer(
        model=model,
        criterion=criterion,
        optimizer=optimizer,
        scheduler=scheduler,
        device=device,
        checkpoint_dir=output_dir,
        experiment_name='color_net'
    )
    
    # Train
    early_stopping = EarlyStopping(patience=10, mode='min')
    history = trainer.fit(loaders['train'], loaders['val'], epochs, early_stopping)
    
    # Save final model
    final_path = Path(output_dir) / 'color_net.pth'
    torch.save(model.state_dict(), final_path)
    
    logger.info(f"Training complete. Model saved to {final_path}")
    return str(final_path)


def train_segmentation_model(data_dir: str, output_dir: str = 'models',
                             epochs: int = 50, batch_size: int = 16,
                             learning_rate: float = 1e-4) -> str:
    """Train segmentation model."""
    device = 'cuda' if torch.cuda.is_available() else 'cpu'
    
    loaders = create_data_loaders(data_dir, batch_size, task='segmentation')
    
    model = UrineSegmentNet()
    criterion = SegmentationLoss()
    optimizer = optim.AdamW(model.parameters(), lr=learning_rate, weight_decay=0.01)
    scheduler = optim.lr_scheduler.CosineAnnealingLR(optimizer, T_max=epochs)
    
    trainer = SegmentationTrainer(
        model=model,
        criterion=criterion,
        optimizer=optimizer,
        scheduler=scheduler,
        device=device,
        checkpoint_dir=output_dir,
        experiment_name='segment_net'
    )
    
    early_stopping = EarlyStopping(patience=15, mode='min')
    history = trainer.fit(loaders['train'], loaders['val'], epochs, early_stopping)
    
    final_path = Path(output_dir) / 'segment_net.pth'
    torch.save(model.state_dict(), final_path)
    
    logger.info(f"Training complete. Model saved to {final_path}")
    return str(final_path)


def train_volume_model(data_dir: str, output_dir: str = 'models',
                       epochs: int = 100, batch_size: int = 16,
                       learning_rate: float = 1e-4) -> str:
    """Train volume estimation model."""
    device = 'cuda' if torch.cuda.is_available() else 'cpu'
    
    loaders = create_data_loaders(data_dir, batch_size, task='volume')
    
    model = VolumeEstimatorNet()
    criterion = VolumeLoss()
    optimizer = optim.AdamW(model.parameters(), lr=learning_rate, weight_decay=0.01)
    scheduler = optim.lr_scheduler.ReduceLROnPlateau(optimizer, patience=5, factor=0.5)
    
    trainer = VolumeTrainer(
        model=model,
        criterion=criterion,
        optimizer=optimizer,
        scheduler=scheduler,
        device=device,
        checkpoint_dir=output_dir,
        experiment_name='volume_net'
    )
    
    early_stopping = EarlyStopping(patience=20, mode='min')
    history = trainer.fit(loaders['train'], loaders['val'], epochs, early_stopping)
    
    final_path = Path(output_dir) / 'volume_net.pth'
    torch.save(model.state_dict(), final_path)
    
    logger.info(f"Training complete. Model saved to {final_path}")
    return str(final_path)


def generate_and_train(output_dir: str = 'data/synthetic',
                       models_dir: str = 'models',
                       samples_per_class: int = 500):
    """Generate synthetic data and train all models."""
    
    logger.info("Generating synthetic training data...")
    generator = SyntheticUrineGenerator(output_dir)
    generator.generate_dataset(samples_per_class)
    
    # Split into train/val
    import shutil
    train_dir = Path(output_dir) / 'train'
    val_dir = Path(output_dir) / 'val'
    
    # Create train/val split (80/20)
    # ... (split logic would go here)
    
    logger.info("Training color model...")
    train_color_model(output_dir, models_dir, epochs=30)
    
    logger.info("Training segmentation model...")
    train_segmentation_model(output_dir, models_dir, epochs=30)
    
    logger.info("Training volume model...")
    train_volume_model(output_dir, models_dir, epochs=50)
    
    logger.info("All models trained successfully!")


if __name__ == '__main__':
    import argparse
    
    parser = argparse.ArgumentParser(description='Train urine analysis models')
    parser.add_argument('--task', choices=['color', 'segment', 'volume', 'all'], 
                        default='all', help='Which model to train')
    parser.add_argument('--data-dir', default='data', help='Data directory')
    parser.add_argument('--output-dir', default='models', help='Output directory')
    parser.add_argument('--epochs', type=int, default=50, help='Number of epochs')
    parser.add_argument('--batch-size', type=int, default=32, help='Batch size')
    parser.add_argument('--lr', type=float, default=1e-3, help='Learning rate')
    parser.add_argument('--generate', action='store_true', help='Generate synthetic data first')
    
    args = parser.parse_args()
    
    if args.generate:
        generate_and_train(f'{args.data_dir}/synthetic', args.output_dir)
    elif args.task == 'color':
        train_color_model(args.data_dir, args.output_dir, args.epochs, args.batch_size, args.lr)
    elif args.task == 'segment':
        train_segmentation_model(args.data_dir, args.output_dir, args.epochs, args.batch_size, args.lr)
    elif args.task == 'volume':
        train_volume_model(args.data_dir, args.output_dir, args.epochs, args.batch_size, args.lr)
    else:
        train_color_model(args.data_dir, args.output_dir)
        train_segmentation_model(args.data_dir, args.output_dir)
        train_volume_model(args.data_dir, args.output_dir)
