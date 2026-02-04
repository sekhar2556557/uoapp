from fastapi import APIRouter, Depends, Query
from fastapi.responses import StreamingResponse
from decimal import Decimal
from typing import List
import io

from app.models.user import User
from app.schemas.measurement import CreatinineCalculatorRequest, CreatinineCalculatorResponse
from app.utils.deps import get_current_user
from app.services.creatinine_calc import calculate_egfr
from app.services.aruco_detector import generate_aruco_pdf

router = APIRouter(prefix="/api/utils", tags=["Utilities"])


@router.post("/creatinine", response_model=CreatinineCalculatorResponse)
def calculate_creatinine_clearance(
    data: CreatinineCalculatorRequest,
    current_user: User = Depends(get_current_user)
):
    """Calculate eGFR using CKD-EPI equation."""
    result = calculate_egfr(
        age=data.age,
        weight_kg=float(data.weight_kg),
        serum_creatinine=float(data.serum_creatinine),
        is_female=data.is_female,
        is_african_american=data.is_african_american
    )
    return result


@router.get("/aruco-pdf")
def generate_aruco_marker_pdf(
    marker_size_cm: float = Query(default=5.0, ge=2.0, le=10.0),
    dpi: int = Query(default=96, ge=72, le=300),
    marker_ids: str = Query(default="0,1,2,3"),
    current_user: User = Depends(get_current_user)
):
    """Generate printable ArUco marker PDF."""
    marker_id_list = [int(x.strip()) for x in marker_ids.split(",")]
    
    pdf_buffer = generate_aruco_pdf(
        marker_size_cm=marker_size_cm,
        dpi=dpi,
        marker_ids=marker_id_list
    )
    
    return StreamingResponse(
        io.BytesIO(pdf_buffer),
        media_type="application/pdf",
        headers={
            "Content-Disposition": f"attachment; filename=aruco_markers_{marker_size_cm}cm.pdf"
        }
    )


@router.get("/container-types")
def get_container_types():
    """Get list of supported container types."""
    return {
        "container_types": [
            {"id": "measuring_cup", "name": "Measuring Cup", "typical_volume_ml": 500},
            {"id": "urinal", "name": "Urinal", "typical_volume_ml": 1000},
            {"id": "bedpan", "name": "Bedpan", "typical_volume_ml": 1500},
            {"id": "catheter_bag", "name": "Catheter Bag", "typical_volume_ml": 2000},
            {"id": "graduated_cylinder", "name": "Graduated Cylinder", "typical_volume_ml": 250},
            {"id": "specimen_cup", "name": "Specimen Cup", "typical_volume_ml": 100}
        ]
    }


@router.get("/color-codes")
def get_color_codes():
    """Get list of urine color codes with descriptions."""
    return {
        "color_codes": [
            {
                "id": "pale_straw",
                "name": "Pale Straw",
                "hex": "#f0f5e6",
                "hydration": "Well hydrated",
                "description": "Very light, almost clear"
            },
            {
                "id": "transparent_yellow",
                "name": "Transparent Yellow",
                "hex": "#f5f5c6",
                "hydration": "Optimal hydration",
                "description": "Light yellow, transparent"
            },
            {
                "id": "dark_yellow",
                "name": "Dark Yellow",
                "hex": "#e6c35c",
                "hydration": "Mild dehydration",
                "description": "Darker yellow color"
            },
            {
                "id": "amber",
                "name": "Amber",
                "hex": "#d4a84b",
                "hydration": "Dehydrated",
                "description": "Amber/honey color"
            },
            {
                "id": "orange",
                "name": "Orange",
                "hex": "#cc7a00",
                "hydration": "Severely dehydrated",
                "description": "Orange tint, may indicate liver issues"
            },
            {
                "id": "brown",
                "name": "Brown",
                "hex": "#8b4513",
                "hydration": "Seek medical attention",
                "description": "Dark brown, may indicate serious condition"
            }
        ]
    }
