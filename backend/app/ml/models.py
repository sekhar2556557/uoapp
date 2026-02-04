"""
Deep Learning Models for Urine Analysis

Models:
1. UrineColorNet - CNN classifier for urine color (6 classes)
2. UrineSegmentNet - U-Net for urine region segmentation
3. VolumeEstimatorNet - CNN regression for volume estimation

Architecture designed for mobile deployment (lightweight) and server inference.
"""

import torch
import torch.nn as nn
import torch.nn.functional as F
from typing import Dict, Tuple, Optional
import numpy as np


# ============================================================================
# URINE COLOR CLASSIFICATION MODEL
# ============================================================================

class ConvBlock(nn.Module):
    """Convolutional block with BatchNorm and ReLU."""
    
    def __init__(self, in_channels: int, out_channels: int, kernel_size: int = 3, 
                 stride: int = 1, padding: int = 1):
        super().__init__()
        self.conv = nn.Conv2d(in_channels, out_channels, kernel_size, stride, padding, bias=False)
        self.bn = nn.BatchNorm2d(out_channels)
        self.relu = nn.ReLU(inplace=True)
    
    def forward(self, x):
        return self.relu(self.bn(self.conv(x)))


class SEBlock(nn.Module):
    """Squeeze-and-Excitation block for channel attention."""
    
    def __init__(self, channels: int, reduction: int = 16):
        super().__init__()
        self.fc1 = nn.Linear(channels, channels // reduction)
        self.fc2 = nn.Linear(channels // reduction, channels)
    
    def forward(self, x):
        b, c, _, _ = x.size()
        y = F.adaptive_avg_pool2d(x, 1).view(b, c)
        y = F.relu(self.fc1(y))
        y = torch.sigmoid(self.fc2(y)).view(b, c, 1, 1)
        return x * y


class UrineColorNet(nn.Module):
    """
    CNN classifier for urine color classification.
    
    Input: RGB image (224x224x3)
    Output: 6 classes (pale_straw, transparent_yellow, dark_yellow, amber, orange, brown)
    
    Architecture: MobileNet-inspired with SE blocks for better color feature extraction.
    """
    
    COLOR_CLASSES = ['pale_straw', 'transparent_yellow', 'dark_yellow', 'amber', 'orange', 'brown']
    
    def __init__(self, num_classes: int = 6, dropout: float = 0.3):
        super().__init__()
        
        # Feature extraction backbone
        self.features = nn.Sequential(
            # Stage 1: 224 -> 112
            ConvBlock(3, 32, stride=2),
            SEBlock(32),
            
            # Stage 2: 112 -> 56
            ConvBlock(32, 64, stride=2),
            ConvBlock(64, 64),
            SEBlock(64),
            
            # Stage 3: 56 -> 28
            ConvBlock(64, 128, stride=2),
            ConvBlock(128, 128),
            SEBlock(128),
            
            # Stage 4: 28 -> 14
            ConvBlock(128, 256, stride=2),
            ConvBlock(256, 256),
            SEBlock(256),
            
            # Stage 5: 14 -> 7
            ConvBlock(256, 512, stride=2),
            SEBlock(512),
        )
        
        # Color-specific attention (learns to focus on urine region)
        self.color_attention = nn.Sequential(
            nn.Conv2d(512, 128, 1),
            nn.ReLU(inplace=True),
            nn.Conv2d(128, 1, 1),
            nn.Sigmoid()
        )
        
        # Classification head
        self.classifier = nn.Sequential(
            nn.AdaptiveAvgPool2d(1),
            nn.Flatten(),
            nn.Dropout(dropout),
            nn.Linear(512, 256),
            nn.ReLU(inplace=True),
            nn.Dropout(dropout),
            nn.Linear(256, num_classes)
        )
        
        # Confidence calibration layer
        self.temperature = nn.Parameter(torch.ones(1) * 1.5)
        
        self._init_weights()
    
    def _init_weights(self):
        for m in self.modules():
            if isinstance(m, nn.Conv2d):
                nn.init.kaiming_normal_(m.weight, mode='fan_out', nonlinearity='relu')
            elif isinstance(m, nn.BatchNorm2d):
                nn.init.constant_(m.weight, 1)
                nn.init.constant_(m.bias, 0)
            elif isinstance(m, nn.Linear):
                nn.init.normal_(m.weight, 0, 0.01)
                nn.init.constant_(m.bias, 0)
    
    def forward(self, x: torch.Tensor, return_attention: bool = False) -> Dict[str, torch.Tensor]:
        # Extract features
        features = self.features(x)
        
        # Apply color attention
        attention = self.color_attention(features)
        attended_features = features * attention
        
        # Classify
        logits = self.classifier(attended_features)
        
        # Temperature-scaled softmax for calibrated confidence
        probs = F.softmax(logits / self.temperature, dim=-1)
        
        result = {
            'logits': logits,
            'probabilities': probs,
            'predicted_class': torch.argmax(probs, dim=-1),
            'confidence': torch.max(probs, dim=-1)[0]
        }
        
        if return_attention:
            result['attention_map'] = attention
        
        return result
    
    def predict(self, x: torch.Tensor) -> Tuple[str, float]:
        """Single image prediction with class name."""
        self.eval()
        with torch.no_grad():
            output = self.forward(x)
            class_idx = output['predicted_class'].item()
            confidence = output['confidence'].item()
            return self.COLOR_CLASSES[class_idx], confidence


# ============================================================================
# URINE SEGMENTATION MODEL (U-Net)
# ============================================================================

class DoubleConv(nn.Module):
    """Double convolution block for U-Net."""
    
    def __init__(self, in_channels: int, out_channels: int):
        super().__init__()
        self.double_conv = nn.Sequential(
            nn.Conv2d(in_channels, out_channels, 3, padding=1, bias=False),
            nn.BatchNorm2d(out_channels),
            nn.ReLU(inplace=True),
            nn.Conv2d(out_channels, out_channels, 3, padding=1, bias=False),
            nn.BatchNorm2d(out_channels),
            nn.ReLU(inplace=True)
        )
    
    def forward(self, x):
        return self.double_conv(x)


class UrineSegmentNet(nn.Module):
    """
    U-Net architecture for urine region segmentation.
    
    Input: RGB image (256x256x3)
    Output: Binary mask (256x256x1) indicating urine region
    
    Also outputs auxiliary predictions for container boundary.
    """
    
    def __init__(self, in_channels: int = 3, out_channels: int = 1):
        super().__init__()
        
        # Encoder (downsampling)
        self.enc1 = DoubleConv(in_channels, 64)
        self.enc2 = DoubleConv(64, 128)
        self.enc3 = DoubleConv(128, 256)
        self.enc4 = DoubleConv(256, 512)
        
        # Bottleneck
        self.bottleneck = DoubleConv(512, 1024)
        
        # Decoder (upsampling)
        self.up4 = nn.ConvTranspose2d(1024, 512, 2, stride=2)
        self.dec4 = DoubleConv(1024, 512)
        
        self.up3 = nn.ConvTranspose2d(512, 256, 2, stride=2)
        self.dec3 = DoubleConv(512, 256)
        
        self.up2 = nn.ConvTranspose2d(256, 128, 2, stride=2)
        self.dec2 = DoubleConv(256, 128)
        
        self.up1 = nn.ConvTranspose2d(128, 64, 2, stride=2)
        self.dec1 = DoubleConv(128, 64)
        
        # Output heads
        self.urine_mask = nn.Conv2d(64, out_channels, 1)
        self.container_mask = nn.Conv2d(64, out_channels, 1)  # Auxiliary task
        
        self.pool = nn.MaxPool2d(2)
    
    def forward(self, x: torch.Tensor) -> Dict[str, torch.Tensor]:
        # Encoder
        e1 = self.enc1(x)
        e2 = self.enc2(self.pool(e1))
        e3 = self.enc3(self.pool(e2))
        e4 = self.enc4(self.pool(e3))
        
        # Bottleneck
        b = self.bottleneck(self.pool(e4))
        
        # Decoder with skip connections
        d4 = self.dec4(torch.cat([self.up4(b), e4], dim=1))
        d3 = self.dec3(torch.cat([self.up3(d4), e3], dim=1))
        d2 = self.dec2(torch.cat([self.up2(d3), e2], dim=1))
        d1 = self.dec1(torch.cat([self.up1(d2), e1], dim=1))
        
        # Output masks
        urine = torch.sigmoid(self.urine_mask(d1))
        container = torch.sigmoid(self.container_mask(d1))
        
        return {
            'urine_mask': urine,
            'container_mask': container,
            'features': d1
        }
    
    def predict_mask(self, x: torch.Tensor, threshold: float = 0.5) -> np.ndarray:
        """Get binary mask prediction."""
        self.eval()
        with torch.no_grad():
            output = self.forward(x)
            mask = (output['urine_mask'] > threshold).squeeze().cpu().numpy()
            return mask.astype(np.uint8) * 255


# ============================================================================
# VOLUME ESTIMATION MODEL
# ============================================================================

class VolumeEstimatorNet(nn.Module):
    """
    CNN regression model for volume estimation.
    
    Input: 
        - Urine mask (from UrineSegmentNet)
        - Original image (for context)
        - ArUco calibration factor (pixels_per_cm)
        - Container type embedding
    
    Output: Estimated volume in ml
    
    Uses multi-task learning with auxiliary depth estimation.
    """
    
    CONTAINER_TYPES = ['measuring_cup', 'urinal', 'bedpan', 'catheter_bag', 
                       'graduated_cylinder', 'specimen_cup']
    
    def __init__(self, num_containers: int = 6):
        super().__init__()
        
        # Image encoder (takes concatenated image + mask)
        self.image_encoder = nn.Sequential(
            ConvBlock(4, 32, stride=2),  # 4 channels: RGB + mask
            ConvBlock(32, 64, stride=2),
            ConvBlock(64, 128, stride=2),
            ConvBlock(128, 256, stride=2),
            nn.AdaptiveAvgPool2d(4)
        )
        
        # Container type embedding
        self.container_embedding = nn.Embedding(num_containers, 32)
        
        # Regression head
        self.regressor = nn.Sequential(
            nn.Linear(256 * 16 + 32 + 1, 512),  # +1 for pixels_per_cm
            nn.ReLU(inplace=True),
            nn.Dropout(0.3),
            nn.Linear(512, 256),
            nn.ReLU(inplace=True),
            nn.Dropout(0.2),
            nn.Linear(256, 64),
            nn.ReLU(inplace=True),
        )
        
        # Multi-head output
        self.volume_head = nn.Linear(64, 1)  # Main output
        self.depth_head = nn.Linear(64, 1)   # Auxiliary: estimated depth
        self.area_head = nn.Linear(64, 1)    # Auxiliary: estimated area
        
        # Uncertainty estimation
        self.uncertainty_head = nn.Linear(64, 1)
    
    def forward(self, image: torch.Tensor, mask: torch.Tensor, 
                pixels_per_cm: torch.Tensor, container_idx: torch.Tensor) -> Dict[str, torch.Tensor]:
        # Concatenate image and mask
        x = torch.cat([image, mask], dim=1)
        
        # Extract image features
        img_features = self.image_encoder(x)
        img_features = img_features.view(img_features.size(0), -1)
        
        # Get container embedding
        container_emb = self.container_embedding(container_idx)
        
        # Concatenate all features
        features = torch.cat([img_features, container_emb, pixels_per_cm.unsqueeze(1)], dim=1)
        
        # Regress
        hidden = self.regressor(features)
        
        # Outputs
        volume = F.relu(self.volume_head(hidden))  # Volume must be positive
        depth = F.relu(self.depth_head(hidden))
        area = F.relu(self.area_head(hidden))
        uncertainty = F.softplus(self.uncertainty_head(hidden))  # Positive uncertainty
        
        return {
            'volume_ml': volume.squeeze(-1),
            'estimated_depth_cm': depth.squeeze(-1),
            'estimated_area_cm2': area.squeeze(-1),
            'uncertainty': uncertainty.squeeze(-1)
        }


# ============================================================================
# COMBINED INFERENCE MODEL
# ============================================================================

class UrineAnalysisModel(nn.Module):
    """
    Combined model for end-to-end urine analysis.
    
    Combines:
    1. UrineColorNet for color classification
    2. UrineSegmentNet for region segmentation
    3. VolumeEstimatorNet for volume estimation
    
    Supports model versioning and A/B testing.
    """
    
    def __init__(self, 
                 color_model: Optional[UrineColorNet] = None,
                 segment_model: Optional[UrineSegmentNet] = None,
                 volume_model: Optional[VolumeEstimatorNet] = None):
        super().__init__()
        
        self.color_net = color_model or UrineColorNet()
        self.segment_net = segment_model or UrineSegmentNet()
        self.volume_net = volume_model or VolumeEstimatorNet()
        
        self.model_version = "1.0.0"
    
    def forward(self, image: torch.Tensor, pixels_per_cm: torch.Tensor,
                container_idx: torch.Tensor) -> Dict[str, torch.Tensor]:
        """
        Full inference pipeline.
        
        Args:
            image: Input image tensor (B, 3, H, W), normalized [0, 1]
            pixels_per_cm: Calibration factor from ArUco detection
            container_idx: Container type index
        
        Returns:
            Dictionary with all predictions
        """
        # Resize for color net (224x224)
        color_input = F.interpolate(image, size=(224, 224), mode='bilinear', align_corners=False)
        color_output = self.color_net(color_input, return_attention=True)
        
        # Resize for segmentation (256x256)
        segment_input = F.interpolate(image, size=(256, 256), mode='bilinear', align_corners=False)
        segment_output = self.segment_net(segment_input)
        
        # Volume estimation
        volume_output = self.volume_net(
            segment_input, 
            segment_output['urine_mask'],
            pixels_per_cm,
            container_idx
        )
        
        return {
            # Color predictions
            'color_class': color_output['predicted_class'],
            'color_probabilities': color_output['probabilities'],
            'color_confidence': color_output['confidence'],
            'color_attention': color_output['attention_map'],
            
            # Segmentation predictions
            'urine_mask': segment_output['urine_mask'],
            'container_mask': segment_output['container_mask'],
            
            # Volume predictions
            'volume_ml': volume_output['volume_ml'],
            'volume_uncertainty': volume_output['uncertainty'],
            'estimated_depth_cm': volume_output['estimated_depth_cm'],
            'estimated_area_cm2': volume_output['estimated_area_cm2'],
            
            # Metadata
            'model_version': self.model_version
        }
    
    def get_model_info(self) -> Dict:
        """Get model architecture information."""
        return {
            'version': self.model_version,
            'color_net_params': sum(p.numel() for p in self.color_net.parameters()),
            'segment_net_params': sum(p.numel() for p in self.segment_net.parameters()),
            'volume_net_params': sum(p.numel() for p in self.volume_net.parameters()),
            'total_params': sum(p.numel() for p in self.parameters()),
            'color_classes': UrineColorNet.COLOR_CLASSES,
            'container_types': VolumeEstimatorNet.CONTAINER_TYPES
        }


# ============================================================================
# LOSS FUNCTIONS
# ============================================================================

class ColorClassificationLoss(nn.Module):
    """Weighted cross-entropy with label smoothing for color classification."""
    
    def __init__(self, num_classes: int = 6, smoothing: float = 0.1, 
                 class_weights: Optional[torch.Tensor] = None):
        super().__init__()
        self.smoothing = smoothing
        self.num_classes = num_classes
        self.class_weights = class_weights
    
    def forward(self, pred: torch.Tensor, target: torch.Tensor) -> torch.Tensor:
        # Label smoothing
        with torch.no_grad():
            smooth_target = torch.zeros_like(pred)
            smooth_target.fill_(self.smoothing / (self.num_classes - 1))
            smooth_target.scatter_(1, target.unsqueeze(1), 1 - self.smoothing)
        
        # Cross entropy
        log_probs = F.log_softmax(pred, dim=-1)
        loss = -(smooth_target * log_probs).sum(dim=-1)
        
        if self.class_weights is not None:
            weights = self.class_weights[target]
            loss = loss * weights
        
        return loss.mean()


class SegmentationLoss(nn.Module):
    """Combined Dice + BCE loss for segmentation."""
    
    def __init__(self, dice_weight: float = 0.5, bce_weight: float = 0.5):
        super().__init__()
        self.dice_weight = dice_weight
        self.bce_weight = bce_weight
    
    def dice_loss(self, pred: torch.Tensor, target: torch.Tensor) -> torch.Tensor:
        smooth = 1e-6
        pred_flat = pred.view(-1)
        target_flat = target.view(-1)
        intersection = (pred_flat * target_flat).sum()
        return 1 - (2 * intersection + smooth) / (pred_flat.sum() + target_flat.sum() + smooth)
    
    def forward(self, pred: torch.Tensor, target: torch.Tensor) -> torch.Tensor:
        bce = F.binary_cross_entropy(pred, target, reduction='mean')
        dice = self.dice_loss(pred, target)
        return self.bce_weight * bce + self.dice_weight * dice


class VolumeLoss(nn.Module):
    """Gaussian negative log-likelihood loss with uncertainty."""
    
    def __init__(self, aux_weight: float = 0.2):
        super().__init__()
        self.aux_weight = aux_weight
        self.mse = nn.MSELoss()
    
    def forward(self, pred_volume: torch.Tensor, pred_uncertainty: torch.Tensor,
                target_volume: torch.Tensor, pred_depth: Optional[torch.Tensor] = None,
                target_depth: Optional[torch.Tensor] = None) -> torch.Tensor:
        # Gaussian NLL with learned uncertainty
        diff = (pred_volume - target_volume) ** 2
        nll = 0.5 * (diff / (pred_uncertainty ** 2 + 1e-6) + torch.log(pred_uncertainty ** 2 + 1e-6))
        main_loss = nll.mean()
        
        # Auxiliary depth loss
        aux_loss = 0
        if pred_depth is not None and target_depth is not None:
            aux_loss = self.mse(pred_depth, target_depth)
        
        return main_loss + self.aux_weight * aux_loss


# ============================================================================
# MODEL FACTORY
# ============================================================================

def create_color_model(pretrained_path: Optional[str] = None, 
                       device: str = 'cpu') -> UrineColorNet:
    """Factory function to create color classification model."""
    model = UrineColorNet()
    if pretrained_path:
        state_dict = torch.load(pretrained_path, map_location=device)
        model.load_state_dict(state_dict)
    return model.to(device)


def create_segment_model(pretrained_path: Optional[str] = None,
                         device: str = 'cpu') -> UrineSegmentNet:
    """Factory function to create segmentation model."""
    model = UrineSegmentNet()
    if pretrained_path:
        state_dict = torch.load(pretrained_path, map_location=device)
        model.load_state_dict(state_dict)
    return model.to(device)


def create_volume_model(pretrained_path: Optional[str] = None,
                        device: str = 'cpu') -> VolumeEstimatorNet:
    """Factory function to create volume estimation model."""
    model = VolumeEstimatorNet()
    if pretrained_path:
        state_dict = torch.load(pretrained_path, map_location=device)
        model.load_state_dict(state_dict)
    return model.to(device)


def create_full_model(color_path: Optional[str] = None,
                      segment_path: Optional[str] = None,
                      volume_path: Optional[str] = None,
                      device: str = 'cpu') -> UrineAnalysisModel:
    """Factory function to create full analysis model."""
    color_model = create_color_model(color_path, device) if color_path else UrineColorNet()
    segment_model = create_segment_model(segment_path, device) if segment_path else UrineSegmentNet()
    volume_model = create_volume_model(volume_path, device) if volume_path else VolumeEstimatorNet()
    
    model = UrineAnalysisModel(color_model, segment_model, volume_model)
    return model.to(device)
