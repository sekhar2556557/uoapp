"""
Training Data Pipeline for Urine Analysis Models

Includes:
- Dataset classes for color, segmentation, and volume tasks
- Data augmentation pipelines
- Synthetic data generation for bootstrapping
- Data loading utilities
"""

import torch
from torch.utils.data import Dataset, DataLoader
import numpy as np
import cv2
from pathlib import Path
from typing import Dict, List, Tuple, Optional, Callable
import json
import random
from PIL import Image
import albumentations as A
from albumentations.pytorch import ToTensorV2


# ============================================================================
# DATA AUGMENTATION PIPELINES
# ============================================================================

def get_color_augmentation(training: bool = True) -> A.Compose:
    """
    Augmentation pipeline for color classification.
    
    Focuses on color-preserving transformations since color is the target.
    """
    if training:
        return A.Compose([
            # Spatial transforms (color-preserving)
            A.RandomResizedCrop(224, 224, scale=(0.8, 1.0)),
            A.HorizontalFlip(p=0.5),
            A.VerticalFlip(p=0.3),
            A.Rotate(limit=15, p=0.5),
            
            # Mild color augmentation (preserve relative colors)
            A.OneOf([
                A.RandomBrightnessContrast(brightness_limit=0.1, contrast_limit=0.1, p=1),
                A.CLAHE(clip_limit=2.0, p=1),
            ], p=0.3),
            
            # Noise and blur (simulate camera quality)
            A.OneOf([
                A.GaussNoise(var_limit=(5, 20), p=1),
                A.GaussianBlur(blur_limit=3, p=1),
                A.MotionBlur(blur_limit=3, p=1),
            ], p=0.2),
            
            # Normalize and convert
            A.Normalize(mean=[0.485, 0.456, 0.406], std=[0.229, 0.224, 0.225]),
            ToTensorV2()
        ])
    else:
        return A.Compose([
            A.Resize(224, 224),
            A.Normalize(mean=[0.485, 0.456, 0.406], std=[0.229, 0.224, 0.225]),
            ToTensorV2()
        ])


def get_segmentation_augmentation(training: bool = True) -> A.Compose:
    """
    Augmentation pipeline for segmentation.
    
    Applies same transforms to image and mask.
    """
    if training:
        return A.Compose([
            A.RandomResizedCrop(256, 256, scale=(0.7, 1.0)),
            A.HorizontalFlip(p=0.5),
            A.VerticalFlip(p=0.3),
            A.Rotate(limit=20, p=0.5),
            A.ShiftScaleRotate(shift_limit=0.1, scale_limit=0.1, rotate_limit=15, p=0.5),
            
            # Color augmentation
            A.RandomBrightnessContrast(p=0.3),
            A.HueSaturationValue(hue_shift_limit=10, sat_shift_limit=20, val_shift_limit=20, p=0.3),
            
            # Blur and noise
            A.OneOf([
                A.GaussNoise(var_limit=(10, 30), p=1),
                A.GaussianBlur(blur_limit=5, p=1),
            ], p=0.3),
            
            A.Normalize(mean=[0.485, 0.456, 0.406], std=[0.229, 0.224, 0.225]),
            ToTensorV2()
        ])
    else:
        return A.Compose([
            A.Resize(256, 256),
            A.Normalize(mean=[0.485, 0.456, 0.406], std=[0.229, 0.224, 0.225]),
            ToTensorV2()
        ])


def get_volume_augmentation(training: bool = True) -> A.Compose:
    """Augmentation for volume estimation (same as segmentation)."""
    return get_segmentation_augmentation(training)


# ============================================================================
# DATASET CLASSES
# ============================================================================

class UrineColorDataset(Dataset):
    """
    Dataset for urine color classification.
    
    Expected directory structure:
    data/
      color/
        pale_straw/
          image1.jpg
          image2.jpg
        transparent_yellow/
          ...
        dark_yellow/
          ...
        amber/
          ...
        orange/
          ...
        brown/
          ...
    """
    
    COLOR_CLASSES = ['pale_straw', 'transparent_yellow', 'dark_yellow', 'amber', 'orange', 'brown']
    
    def __init__(self, data_dir: str, transform: Optional[A.Compose] = None, 
                 training: bool = True):
        self.data_dir = Path(data_dir)
        self.transform = transform or get_color_augmentation(training)
        self.samples: List[Tuple[Path, int]] = []
        
        # Load all samples
        for class_idx, class_name in enumerate(self.COLOR_CLASSES):
            class_dir = self.data_dir / class_name
            if class_dir.exists():
                for img_path in class_dir.glob('*.jpg'):
                    self.samples.append((img_path, class_idx))
                for img_path in class_dir.glob('*.png'):
                    self.samples.append((img_path, class_idx))
        
        if not self.samples:
            print(f"Warning: No samples found in {data_dir}")
    
    def __len__(self) -> int:
        return len(self.samples)
    
    def __getitem__(self, idx: int) -> Dict[str, torch.Tensor]:
        img_path, label = self.samples[idx]
        
        # Load image
        image = cv2.imread(str(img_path))
        image = cv2.cvtColor(image, cv2.COLOR_BGR2RGB)
        
        # Apply transforms
        if self.transform:
            transformed = self.transform(image=image)
            image = transformed['image']
        
        return {
            'image': image,
            'label': torch.tensor(label, dtype=torch.long),
            'path': str(img_path)
        }


class UrineSegmentationDataset(Dataset):
    """
    Dataset for urine segmentation.
    
    Expected directory structure:
    data/
      segmentation/
        images/
          image1.jpg
        masks/
          image1.png  (binary mask, 255=urine, 0=background)
        container_masks/  (optional)
          image1.png
    """
    
    def __init__(self, data_dir: str, transform: Optional[A.Compose] = None,
                 training: bool = True, include_container: bool = True):
        self.data_dir = Path(data_dir)
        self.transform = transform or get_segmentation_augmentation(training)
        self.include_container = include_container
        self.samples: List[Dict[str, Path]] = []
        
        # Find all image-mask pairs
        images_dir = self.data_dir / 'images'
        masks_dir = self.data_dir / 'masks'
        container_dir = self.data_dir / 'container_masks'
        
        if images_dir.exists() and masks_dir.exists():
            for img_path in images_dir.glob('*.jpg'):
                mask_path = masks_dir / f"{img_path.stem}.png"
                if mask_path.exists():
                    sample = {'image': img_path, 'mask': mask_path}
                    
                    if include_container:
                        container_path = container_dir / f"{img_path.stem}.png"
                        if container_path.exists():
                            sample['container'] = container_path
                    
                    self.samples.append(sample)
    
    def __len__(self) -> int:
        return len(self.samples)
    
    def __getitem__(self, idx: int) -> Dict[str, torch.Tensor]:
        sample = self.samples[idx]
        
        # Load image and mask
        image = cv2.imread(str(sample['image']))
        image = cv2.cvtColor(image, cv2.COLOR_BGR2RGB)
        
        mask = cv2.imread(str(sample['mask']), cv2.IMREAD_GRAYSCALE)
        mask = (mask > 127).astype(np.float32)
        
        container_mask = None
        if 'container' in sample:
            container_mask = cv2.imread(str(sample['container']), cv2.IMREAD_GRAYSCALE)
            container_mask = (container_mask > 127).astype(np.float32)
        
        # Apply transforms
        if self.transform:
            if container_mask is not None:
                transformed = self.transform(image=image, masks=[mask, container_mask])
                image = transformed['image']
                mask = torch.tensor(transformed['masks'][0]).unsqueeze(0)
                container_mask = torch.tensor(transformed['masks'][1]).unsqueeze(0)
            else:
                transformed = self.transform(image=image, mask=mask)
                image = transformed['image']
                mask = torch.tensor(transformed['mask']).unsqueeze(0)
        
        result = {
            'image': image,
            'mask': mask,
            'path': str(sample['image'])
        }
        
        if container_mask is not None:
            result['container_mask'] = container_mask
        
        return result


class UrineVolumeDataset(Dataset):
    """
    Dataset for volume estimation.
    
    Expected annotations file (JSON):
    [
      {
        "image_path": "images/img1.jpg",
        "mask_path": "masks/img1.png",
        "volume_ml": 150.0,
        "pixels_per_cm": 42.5,
        "container_type": "measuring_cup",
        "depth_cm": 3.5  (optional)
      },
      ...
    ]
    """
    
    CONTAINER_TYPES = ['measuring_cup', 'urinal', 'bedpan', 'catheter_bag', 
                       'graduated_cylinder', 'specimen_cup']
    
    def __init__(self, data_dir: str, annotations_file: str,
                 transform: Optional[A.Compose] = None, training: bool = True):
        self.data_dir = Path(data_dir)
        self.transform = transform or get_volume_augmentation(training)
        
        # Load annotations
        with open(annotations_file, 'r') as f:
            self.annotations = json.load(f)
    
    def __len__(self) -> int:
        return len(self.annotations)
    
    def __getitem__(self, idx: int) -> Dict[str, torch.Tensor]:
        ann = self.annotations[idx]
        
        # Load image and mask
        image = cv2.imread(str(self.data_dir / ann['image_path']))
        image = cv2.cvtColor(image, cv2.COLOR_BGR2RGB)
        
        mask = cv2.imread(str(self.data_dir / ann['mask_path']), cv2.IMREAD_GRAYSCALE)
        mask = (mask > 127).astype(np.float32)
        
        # Apply transforms
        if self.transform:
            transformed = self.transform(image=image, mask=mask)
            image = transformed['image']
            mask = torch.tensor(transformed['mask']).unsqueeze(0)
        
        # Container type index
        container_idx = self.CONTAINER_TYPES.index(ann.get('container_type', 'measuring_cup'))
        
        return {
            'image': image,
            'mask': mask,
            'volume_ml': torch.tensor(ann['volume_ml'], dtype=torch.float32),
            'pixels_per_cm': torch.tensor(ann['pixels_per_cm'], dtype=torch.float32),
            'container_idx': torch.tensor(container_idx, dtype=torch.long),
            'depth_cm': torch.tensor(ann.get('depth_cm', 0.0), dtype=torch.float32),
            'path': ann['image_path']
        }


# ============================================================================
# SYNTHETIC DATA GENERATION
# ============================================================================

class SyntheticUrineGenerator:
    """
    Generate synthetic urine images for training data bootstrapping.
    
    Creates realistic-looking urine samples with known ground truth for:
    - Color classification
    - Segmentation masks
    - Volume labels
    """
    
    # HSV color ranges for each class
    COLOR_HSV_RANGES = {
        'pale_straw': {'h': (25, 35), 's': (20, 60), 'v': (200, 255)},
        'transparent_yellow': {'h': (25, 35), 's': (60, 120), 'v': (180, 240)},
        'dark_yellow': {'h': (20, 35), 's': (120, 180), 'v': (140, 200)},
        'amber': {'h': (15, 25), 's': (150, 220), 'v': (100, 160)},
        'orange': {'h': (10, 20), 's': (180, 255), 'v': (120, 180)},
        'brown': {'h': (5, 15), 's': (100, 180), 'v': (60, 120)}
    }
    
    def __init__(self, output_dir: str, image_size: Tuple[int, int] = (512, 512)):
        self.output_dir = Path(output_dir)
        self.image_size = image_size
        self.output_dir.mkdir(parents=True, exist_ok=True)
    
    def generate_urine_color(self, color_class: str) -> np.ndarray:
        """Generate random HSV color for a given class."""
        ranges = self.COLOR_HSV_RANGES[color_class]
        h = random.randint(*ranges['h'])
        s = random.randint(*ranges['s'])
        v = random.randint(*ranges['v'])
        return np.array([h, s, v], dtype=np.uint8)
    
    def generate_container_shape(self, container_type: str, 
                                  fill_level: float = 0.5) -> Tuple[np.ndarray, np.ndarray]:
        """
        Generate container and urine region masks.
        
        Returns:
            Tuple of (container_mask, urine_mask)
        """
        h, w = self.image_size
        container_mask = np.zeros((h, w), dtype=np.uint8)
        urine_mask = np.zeros((h, w), dtype=np.uint8)
        
        if container_type in ['measuring_cup', 'graduated_cylinder', 'specimen_cup']:
            # Cylindrical container (rectangle approximation in 2D)
            margin = w // 6
            container_width = w - 2 * margin
            container_height = int(h * 0.7)
            top = h // 6
            
            # Container outline
            cv2.rectangle(container_mask, (margin, top), 
                         (w - margin, top + container_height), 255, -1)
            
            # Urine fill (from bottom)
            urine_height = int(container_height * fill_level)
            urine_top = top + container_height - urine_height
            cv2.rectangle(urine_mask, (margin + 5, urine_top), 
                         (w - margin - 5, top + container_height - 5), 255, -1)
        
        elif container_type == 'urinal':
            # Irregular curved shape
            center = (w // 2, h // 2)
            axes = (w // 3, h // 3)
            cv2.ellipse(container_mask, center, axes, 0, 0, 360, 255, -1)
            
            # Urine at bottom
            urine_axes = (int(axes[0] * 0.9), int(axes[1] * fill_level))
            urine_center = (center[0], center[1] + axes[1] - urine_axes[1])
            cv2.ellipse(urine_mask, urine_center, urine_axes, 0, 0, 180, 255, -1)
        
        elif container_type == 'catheter_bag':
            # Rectangular bag
            margin = w // 8
            cv2.rectangle(container_mask, (margin, margin), 
                         (w - margin, h - margin), 255, -1)
            
            fill_height = int((h - 2 * margin) * fill_level)
            urine_top = h - margin - fill_height
            cv2.rectangle(urine_mask, (margin + 10, urine_top), 
                         (w - margin - 10, h - margin - 10), 255, -1)
        
        else:  # bedpan
            # Wide shallow shape
            pts = np.array([
                [w // 6, h // 3],
                [w * 5 // 6, h // 3],
                [w - w // 8, h * 2 // 3],
                [w // 8, h * 2 // 3]
            ])
            cv2.fillPoly(container_mask, [pts], 255)
            
            # Scale down for urine
            scale = fill_level * 0.8 + 0.1
            center = np.mean(pts, axis=0)
            urine_pts = ((pts - center) * scale + center).astype(np.int32)
            urine_pts[:, 1] += int(h * (1 - fill_level) * 0.1)
            cv2.fillPoly(urine_mask, [urine_pts], 255)
        
        return container_mask, urine_mask
    
    def generate_synthetic_image(self, color_class: str, container_type: str,
                                  fill_level: float, add_noise: bool = True) -> Dict:
        """
        Generate a complete synthetic urine image with annotations.
        
        Returns:
            Dictionary with image, masks, and labels
        """
        h, w = self.image_size
        
        # Generate masks
        container_mask, urine_mask = self.generate_container_shape(container_type, fill_level)
        
        # Create background (light gray medical setting)
        background_color = random.randint(200, 240)
        image = np.full((h, w, 3), background_color, dtype=np.uint8)
        
        # Create container (white/clear)
        container_color = np.array([245, 245, 250], dtype=np.uint8)
        image[container_mask > 0] = container_color
        
        # Generate urine color in HSV
        urine_hsv = self.generate_urine_color(color_class)
        
        # Create urine region with gradient (simulate depth)
        urine_region = np.zeros((h, w, 3), dtype=np.uint8)
        urine_region[urine_mask > 0] = cv2.cvtColor(
            np.full((1, 1, 3), urine_hsv, dtype=np.uint8), 
            cv2.COLOR_HSV2BGR
        )[0, 0]
        
        # Blend with some transparency
        alpha = 0.85
        image = np.where(urine_mask[:, :, np.newaxis] > 0,
                        (alpha * urine_region + (1 - alpha) * image).astype(np.uint8),
                        image)
        
        # Add noise and imperfections
        if add_noise:
            noise = np.random.normal(0, 5, image.shape).astype(np.int16)
            image = np.clip(image.astype(np.int16) + noise, 0, 255).astype(np.uint8)
            
            # Slight blur
            image = cv2.GaussianBlur(image, (3, 3), 0)
        
        # Calculate approximate volume (based on fill level and container)
        container_volumes = {
            'measuring_cup': 500, 'urinal': 1000, 'bedpan': 1500,
            'catheter_bag': 2000, 'graduated_cylinder': 250, 'specimen_cup': 100
        }
        volume_ml = container_volumes[container_type] * fill_level
        
        return {
            'image': image,
            'urine_mask': urine_mask,
            'container_mask': container_mask,
            'color_class': color_class,
            'container_type': container_type,
            'fill_level': fill_level,
            'volume_ml': volume_ml,
            'color_hsv': urine_hsv.tolist()
        }
    
    def generate_dataset(self, num_samples_per_class: int = 100,
                         containers: Optional[List[str]] = None) -> str:
        """
        Generate a complete synthetic dataset.
        
        Returns:
            Path to generated dataset directory
        """
        if containers is None:
            containers = ['measuring_cup', 'graduated_cylinder', 'specimen_cup', 'urinal']
        
        color_classes = list(self.COLOR_HSV_RANGES.keys())
        
        # Create directory structure
        (self.output_dir / 'color').mkdir(exist_ok=True)
        (self.output_dir / 'segmentation' / 'images').mkdir(parents=True, exist_ok=True)
        (self.output_dir / 'segmentation' / 'masks').mkdir(exist_ok=True)
        (self.output_dir / 'segmentation' / 'container_masks').mkdir(exist_ok=True)
        
        volume_annotations = []
        
        for color_class in color_classes:
            # Create color class directory
            class_dir = self.output_dir / 'color' / color_class
            class_dir.mkdir(exist_ok=True)
            
            for i in range(num_samples_per_class):
                container = random.choice(containers)
                fill_level = random.uniform(0.2, 0.9)
                
                data = self.generate_synthetic_image(color_class, container, fill_level)
                
                # Save color classification image
                filename = f"{color_class}_{container}_{i:04d}.jpg"
                cv2.imwrite(str(class_dir / filename), 
                           cv2.cvtColor(data['image'], cv2.COLOR_RGB2BGR))
                
                # Save segmentation data
                seg_filename = f"{color_class}_{container}_{i:04d}"
                cv2.imwrite(str(self.output_dir / 'segmentation' / 'images' / f"{seg_filename}.jpg"),
                           cv2.cvtColor(data['image'], cv2.COLOR_RGB2BGR))
                cv2.imwrite(str(self.output_dir / 'segmentation' / 'masks' / f"{seg_filename}.png"),
                           data['urine_mask'])
                cv2.imwrite(str(self.output_dir / 'segmentation' / 'container_masks' / f"{seg_filename}.png"),
                           data['container_mask'])
                
                # Volume annotation
                volume_annotations.append({
                    'image_path': f"segmentation/images/{seg_filename}.jpg",
                    'mask_path': f"segmentation/masks/{seg_filename}.png",
                    'volume_ml': data['volume_ml'],
                    'pixels_per_cm': 40.0,  # Synthetic calibration
                    'container_type': container,
                    'color_class': color_class,
                    'fill_level': fill_level
                })
        
        # Save volume annotations
        with open(self.output_dir / 'volume_annotations.json', 'w') as f:
            json.dump(volume_annotations, f, indent=2)
        
        print(f"Generated {len(color_classes) * num_samples_per_class} synthetic samples")
        return str(self.output_dir)


# ============================================================================
# DATA LOADING UTILITIES
# ============================================================================

def create_data_loaders(data_dir: str, batch_size: int = 32, 
                        num_workers: int = 4, task: str = 'color') -> Dict[str, DataLoader]:
    """
    Create train/val data loaders for a specific task.
    
    Args:
        data_dir: Root data directory
        batch_size: Batch size
        num_workers: Number of data loading workers
        task: One of 'color', 'segmentation', 'volume'
    
    Returns:
        Dictionary with 'train' and 'val' DataLoaders
    """
    if task == 'color':
        train_dataset = UrineColorDataset(f"{data_dir}/train/color", training=True)
        val_dataset = UrineColorDataset(f"{data_dir}/val/color", training=False)
    
    elif task == 'segmentation':
        train_dataset = UrineSegmentationDataset(f"{data_dir}/train/segmentation", training=True)
        val_dataset = UrineSegmentationDataset(f"{data_dir}/val/segmentation", training=False)
    
    elif task == 'volume':
        train_dataset = UrineVolumeDataset(
            data_dir, f"{data_dir}/train_volume_annotations.json", training=True)
        val_dataset = UrineVolumeDataset(
            data_dir, f"{data_dir}/val_volume_annotations.json", training=False)
    
    else:
        raise ValueError(f"Unknown task: {task}")
    
    train_loader = DataLoader(
        train_dataset, batch_size=batch_size, shuffle=True,
        num_workers=num_workers, pin_memory=True, drop_last=True
    )
    
    val_loader = DataLoader(
        val_dataset, batch_size=batch_size, shuffle=False,
        num_workers=num_workers, pin_memory=True
    )
    
    return {'train': train_loader, 'val': val_loader}


def compute_class_weights(data_dir: str) -> torch.Tensor:
    """Compute class weights for imbalanced color classification."""
    dataset = UrineColorDataset(data_dir, training=False)
    
    class_counts = np.zeros(len(UrineColorDataset.COLOR_CLASSES))
    for sample in dataset.samples:
        class_counts[sample[1]] += 1
    
    # Inverse frequency weighting
    total = class_counts.sum()
    weights = total / (len(class_counts) * class_counts + 1e-6)
    
    return torch.tensor(weights, dtype=torch.float32)
