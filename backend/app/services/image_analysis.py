import cv2
import numpy as np
from typing import Dict, List, Optional, Tuple
from decimal import Decimal


# Color ranges in HSV for urine classification
COLOR_RANGES = {
    "pale_straw": {
        "lower": np.array([20, 20, 180]),
        "upper": np.array([40, 80, 255]),
        "description": "Very light, almost clear",
        "hydration": "Well hydrated"
    },
    "transparent_yellow": {
        "lower": np.array([20, 80, 150]),
        "upper": np.array([40, 150, 255]),
        "description": "Light yellow, transparent",
        "hydration": "Optimal hydration"
    },
    "dark_yellow": {
        "lower": np.array([15, 150, 100]),
        "upper": np.array([35, 255, 200]),
        "description": "Darker yellow color",
        "hydration": "Mild dehydration"
    },
    "amber": {
        "lower": np.array([10, 150, 80]),
        "upper": np.array([25, 255, 180]),
        "description": "Amber/honey color",
        "hydration": "Dehydrated"
    },
    "orange": {
        "lower": np.array([5, 150, 100]),
        "upper": np.array([20, 255, 200]),
        "description": "Orange tint",
        "hydration": "Severely dehydrated"
    },
    "brown": {
        "lower": np.array([0, 100, 50]),
        "upper": np.array([20, 200, 150]),
        "description": "Dark brown color",
        "hydration": "Seek medical attention"
    }
}

# Container volume estimation (approximate based on typical fill levels)
CONTAINER_CONFIGS = {
    "measuring_cup": {"max_volume": 500, "shape": "cylindrical"},
    "urinal": {"max_volume": 1000, "shape": "irregular"},
    "bedpan": {"max_volume": 1500, "shape": "irregular"},
    "catheter_bag": {"max_volume": 2000, "shape": "rectangular"},
    "graduated_cylinder": {"max_volume": 250, "shape": "cylindrical"},
    "specimen_cup": {"max_volume": 100, "shape": "cylindrical"}
}


def analyze_urine_image(
    image_path: str,
    container_type: str = "measuring_cup",
    marker_size_cm: float = 5.0
) -> Dict:
    """
    Analyze a urine image to detect color and estimate volume.
    
    Args:
        image_path: Path to the image file
        container_type: Type of container used
        marker_size_cm: Size of ArUco marker in cm (for calibration)
    
    Returns:
        Dictionary with analysis results
    """
    # Read image
    image = cv2.imread(image_path)
    if image is None:
        raise ValueError("Could not read image file")
    
    # Detect ArUco marker for calibration
    aruco_detected, pixels_per_cm = detect_aruco_in_image(image, marker_size_cm)
    
    # Convert to HSV for color analysis
    hsv = cv2.cvtColor(image, cv2.COLOR_BGR2HSV)
    
    # Detect urine region (assuming it's the dominant colored region)
    urine_mask = detect_urine_region(hsv)
    
    # Analyze color
    color_code, color_confidence = analyze_color(hsv, urine_mask)
    
    # Estimate volume if ArUco marker detected
    estimated_volume = None
    if aruco_detected and pixels_per_cm > 0:
        estimated_volume = estimate_volume(
            urine_mask, pixels_per_cm, container_type
        )
    
    # Get color info
    color_info = COLOR_RANGES.get(color_code, {})
    
    # Generate recommendations based on hydration status
    recommendations = generate_recommendations(color_code, color_info.get("hydration", ""))
    
    return {
        "color_code": color_code,
        "color_description": color_info.get("description", "Unknown"),
        "estimated_volume_ml": Decimal(str(round(estimated_volume, 1))) if estimated_volume else None,
        "confidence_score": Decimal(str(round(color_confidence * 100, 1))),
        "aruco_detected": aruco_detected,
        "hydration_status": color_info.get("hydration", "Unknown"),
        "recommendations": recommendations,
        "image_path": None  # Will be set by caller
    }


def detect_aruco_in_image(image: np.ndarray, marker_size_cm: float) -> Tuple[bool, float]:
    """Detect ArUco marker and calculate pixels per cm."""
    try:
        # Use ArUco dictionary
        aruco_dict = cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_4X4_50)
        parameters = cv2.aruco.DetectorParameters()
        detector = cv2.aruco.ArucoDetector(aruco_dict, parameters)
        
        # Detect markers
        corners, ids, rejected = detector.detectMarkers(image)
        
        if ids is not None and len(ids) > 0:
            # Calculate pixels per cm from first detected marker
            marker_corners = corners[0][0]
            
            # Calculate marker size in pixels (average of all sides)
            side_lengths = []
            for i in range(4):
                p1 = marker_corners[i]
                p2 = marker_corners[(i + 1) % 4]
                side_lengths.append(np.linalg.norm(p2 - p1))
            
            avg_side_pixels = np.mean(side_lengths)
            pixels_per_cm = avg_side_pixels / marker_size_cm
            
            return True, pixels_per_cm
    except Exception:
        pass
    
    return False, 0.0


def detect_urine_region(hsv: np.ndarray) -> np.ndarray:
    """Detect the urine region in the image using color thresholding."""
    # Create a combined mask for all yellow/amber tones
    combined_mask = np.zeros(hsv.shape[:2], dtype=np.uint8)
    
    # Yellow/amber range (broader range to capture urine colors)
    lower_yellow = np.array([5, 30, 100])
    upper_yellow = np.array([45, 255, 255])
    
    mask = cv2.inRange(hsv, lower_yellow, upper_yellow)
    combined_mask = cv2.bitwise_or(combined_mask, mask)
    
    # Apply morphological operations to clean up
    kernel = np.ones((5, 5), np.uint8)
    combined_mask = cv2.morphologyEx(combined_mask, cv2.MORPH_CLOSE, kernel)
    combined_mask = cv2.morphologyEx(combined_mask, cv2.MORPH_OPEN, kernel)
    
    return combined_mask


def analyze_color(hsv: np.ndarray, mask: np.ndarray) -> Tuple[str, float]:
    """Analyze the color of the detected urine region."""
    if np.sum(mask) == 0:
        return "transparent_yellow", 0.5  # Default
    
    # Get mean HSV values in the masked region
    masked_hsv = cv2.bitwise_and(hsv, hsv, mask=mask)
    
    # Calculate mean values only for non-zero pixels
    non_zero_pixels = masked_hsv[mask > 0]
    if len(non_zero_pixels) == 0:
        return "transparent_yellow", 0.5
    
    mean_hsv = np.mean(non_zero_pixels, axis=0)
    
    # Match against color ranges
    best_match = "transparent_yellow"
    best_confidence = 0.0
    
    for color_name, color_data in COLOR_RANGES.items():
        lower = color_data["lower"]
        upper = color_data["upper"]
        
        # Check if mean falls within range
        in_range = np.all(mean_hsv >= lower) and np.all(mean_hsv <= upper)
        
        if in_range:
            # Calculate confidence based on how centered the value is
            range_center = (lower + upper) / 2
            range_size = upper - lower
            distance = np.abs(mean_hsv - range_center) / (range_size / 2 + 1e-6)
            confidence = 1.0 - np.mean(np.clip(distance, 0, 1))
            
            if confidence > best_confidence:
                best_confidence = confidence
                best_match = color_name
    
    # If no match found, find closest
    if best_confidence == 0:
        min_distance = float('inf')
        for color_name, color_data in COLOR_RANGES.items():
            center = (color_data["lower"] + color_data["upper"]) / 2
            distance = np.linalg.norm(mean_hsv - center)
            if distance < min_distance:
                min_distance = distance
                best_match = color_name
        best_confidence = max(0.3, 1.0 - min_distance / 255)
    
    return best_match, best_confidence


def estimate_volume(
    mask: np.ndarray,
    pixels_per_cm: float,
    container_type: str
) -> Optional[float]:
    """Estimate volume based on detected urine area and container type."""
    if pixels_per_cm <= 0:
        return None
    
    # Calculate area in pixels
    area_pixels = np.sum(mask > 0)
    
    # Convert to cm²
    area_cm2 = area_pixels / (pixels_per_cm ** 2)
    
    # Get container config
    container = CONTAINER_CONFIGS.get(container_type, CONTAINER_CONFIGS["measuring_cup"])
    
    # Estimate volume based on container shape
    # This is a simplified estimation - real implementation would need
    # more sophisticated 3D reconstruction
    
    if container["shape"] == "cylindrical":
        # Assume circular cross-section, estimate height from area
        # Approximate: volume = area * estimated_depth
        estimated_depth = np.sqrt(area_cm2 / np.pi) * 0.5  # rough estimate
        volume_cm3 = area_cm2 * estimated_depth
    else:
        # For irregular shapes, use a simple approximation
        volume_cm3 = area_cm2 * 2  # rough depth estimate
    
    # Convert to ml (1 cm³ = 1 ml)
    volume_ml = volume_cm3
    
    # Cap at container max volume
    volume_ml = min(volume_ml, container["max_volume"])
    
    return max(10, volume_ml)  # Minimum 10ml


def generate_recommendations(color_code: str, hydration_status: str) -> List[str]:
    """Generate clinical recommendations based on urine analysis."""
    recommendations = []
    
    if color_code in ["pale_straw", "transparent_yellow"]:
        recommendations.append("Hydration status appears normal")
        recommendations.append("Continue current fluid intake")
    
    elif color_code == "dark_yellow":
        recommendations.append("Patient may be mildly dehydrated")
        recommendations.append("Consider increasing fluid intake")
        recommendations.append("Monitor urine output over next 4-6 hours")
    
    elif color_code == "amber":
        recommendations.append("Patient appears dehydrated")
        recommendations.append("Recommend increasing fluid intake significantly")
        recommendations.append("Consider IV fluids if oral intake insufficient")
        recommendations.append("Monitor for signs of AKI")
    
    elif color_code == "orange":
        recommendations.append("Severe dehydration indicated")
        recommendations.append("Urgent fluid replacement recommended")
        recommendations.append("Check liver function - orange color may indicate bile")
        recommendations.append("Consider immediate medical evaluation")
    
    elif color_code == "brown":
        recommendations.append("URGENT: Brown urine requires immediate medical evaluation")
        recommendations.append("May indicate severe dehydration, liver disease, or hematuria")
        recommendations.append("Recommend laboratory workup including UA, LFTs, renal function")
        recommendations.append("Consider nephrology consultation")
    
    return recommendations
