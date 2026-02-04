import cv2
import numpy as np
from typing import List, Tuple, Optional
from io import BytesIO
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import cm
from reportlab.pdfgen import canvas


def detect_aruco_marker(
    image: np.ndarray,
    marker_size_cm: float = 5.0
) -> Tuple[bool, float, List[int]]:
    """
    Detect ArUco markers in an image.
    
    Args:
        image: Input image (BGR format)
        marker_size_cm: Expected marker size in cm
    
    Returns:
        Tuple of (detected, pixels_per_cm, detected_ids)
    """
    try:
        aruco_dict = cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_4X4_50)
        parameters = cv2.aruco.DetectorParameters()
        detector = cv2.aruco.ArucoDetector(aruco_dict, parameters)
        
        corners, ids, rejected = detector.detectMarkers(image)
        
        if ids is not None and len(ids) > 0:
            detected_ids = ids.flatten().tolist()
            
            # Calculate pixels per cm from first marker
            marker_corners = corners[0][0]
            side_lengths = []
            for i in range(4):
                p1 = marker_corners[i]
                p2 = marker_corners[(i + 1) % 4]
                side_lengths.append(np.linalg.norm(p2 - p1))
            
            avg_side_pixels = np.mean(side_lengths)
            pixels_per_cm = avg_side_pixels / marker_size_cm
            
            return True, pixels_per_cm, detected_ids
    except Exception as e:
        print(f"ArUco detection error: {e}")
    
    return False, 0.0, []


def generate_aruco_marker(
    marker_id: int,
    size_pixels: int = 200,
    border_bits: int = 1
) -> np.ndarray:
    """Generate a single ArUco marker image."""
    aruco_dict = cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_4X4_50)
    marker_image = cv2.aruco.generateImageMarker(aruco_dict, marker_id, size_pixels)
    return marker_image


def generate_aruco_pdf(
    marker_size_cm: float = 5.0,
    dpi: int = 96,
    marker_ids: List[int] = [0, 1, 2, 3]
) -> bytes:
    """
    Generate a PDF with printable ArUco markers.
    
    Args:
        marker_size_cm: Size of each marker in cm
        dpi: DPI setting for the target printer/display
        marker_ids: List of marker IDs to generate
    
    Returns:
        PDF file as bytes
    """
    buffer = BytesIO()
    c = canvas.Canvas(buffer, pagesize=A4)
    
    page_width, page_height = A4
    margin = 2 * cm
    
    # Calculate marker size in points (1 point = 1/72 inch)
    marker_size_pt = marker_size_cm * cm
    
    # Calculate marker size in pixels for generation
    marker_size_pixels = int(marker_size_cm * dpi / 2.54)
    
    # Calculate grid layout
    usable_width = page_width - 2 * margin
    usable_height = page_height - 2 * margin - 3 * cm  # Leave space for header
    
    markers_per_row = int(usable_width / (marker_size_pt + 1 * cm))
    markers_per_col = int(usable_height / (marker_size_pt + 1.5 * cm))
    
    # Header
    c.setFont("Helvetica-Bold", 16)
    c.drawString(margin, page_height - margin, "MaternaKARE ArUco Calibration Markers")
    
    c.setFont("Helvetica", 10)
    c.drawString(margin, page_height - margin - 0.6 * cm, 
                 f"Marker Size: {marker_size_cm} cm | DPI: {dpi}")
    c.drawString(margin, page_height - margin - 1.2 * cm,
                 "Print at 100% scale. Do not resize. Use these markers for accurate measurements.")
    
    # Draw markers
    y_start = page_height - margin - 3 * cm
    
    for idx, marker_id in enumerate(marker_ids):
        row = idx // markers_per_row
        col = idx % markers_per_row
        
        if row >= markers_per_col:
            # Start new page
            c.showPage()
            c.setFont("Helvetica-Bold", 16)
            c.drawString(margin, page_height - margin, "MaternaKARE ArUco Calibration Markers (cont.)")
            y_start = page_height - margin - 2 * cm
            row = 0
            col = idx % markers_per_row
        
        x = margin + col * (marker_size_pt + 1 * cm)
        y = y_start - row * (marker_size_pt + 1.5 * cm)
        
        # Generate marker image
        marker_img = generate_aruco_marker(marker_id, marker_size_pixels)
        
        # Save marker as temporary image and add to PDF
        from PIL import Image
        import tempfile
        import os
        
        # Convert to PIL Image
        pil_img = Image.fromarray(marker_img)
        
        # Save temporarily
        with tempfile.NamedTemporaryFile(suffix='.png', delete=False) as tmp:
            pil_img.save(tmp.name)
            tmp_path = tmp.name
        
        # Draw on PDF
        c.drawImage(tmp_path, x, y - marker_size_pt, 
                    width=marker_size_pt, height=marker_size_pt)
        
        # Add label
        c.setFont("Helvetica", 8)
        c.drawString(x, y - marker_size_pt - 0.4 * cm, f"ID: {marker_id}")
        c.drawString(x, y - marker_size_pt - 0.8 * cm, f"{marker_size_cm} x {marker_size_cm} cm")
        
        # Clean up temp file
        os.unlink(tmp_path)
    
    # Instructions at bottom
    c.setFont("Helvetica", 9)
    instructions = [
        "Instructions:",
        "1. Print this page at 100% scale (no scaling/fit to page)",
        "2. Verify size with a ruler - marker should measure exactly " + f"{marker_size_cm} cm",
        "3. Place marker flat next to urine container when taking photo",
        "4. Ensure marker is fully visible and not obstructed",
        "5. Good lighting improves detection accuracy"
    ]
    
    y_pos = margin + 2.5 * cm
    for line in instructions:
        c.drawString(margin, y_pos, line)
        y_pos -= 0.4 * cm
    
    c.save()
    
    return buffer.getvalue()
