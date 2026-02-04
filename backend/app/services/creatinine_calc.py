from decimal import Decimal
from typing import List


def calculate_egfr(
    age: int,
    weight_kg: float,
    serum_creatinine: float,
    is_female: bool = False,
    is_african_american: bool = False
) -> dict:
    """
    Calculate eGFR using CKD-EPI equation (2021 version without race coefficient).
    
    Args:
        age: Patient age in years
        weight_kg: Patient weight in kg
        serum_creatinine: Serum creatinine in mg/dL
        is_female: True if patient is female
        is_african_american: Kept for backwards compatibility, not used in 2021 equation
    
    Returns:
        Dictionary with eGFR value, stage, and recommendations
    """
    # CKD-EPI 2021 equation (race-free)
    # eGFR = 142 × min(Scr/κ, 1)^α × max(Scr/κ, 1)^-1.200 × 0.9938^Age × (1.012 if female)
    
    if is_female:
        kappa = 0.7
        alpha = -0.241
        sex_factor = 1.012
    else:
        kappa = 0.9
        alpha = -0.302
        sex_factor = 1.0
    
    scr_kappa = serum_creatinine / kappa
    
    min_term = min(scr_kappa, 1) ** alpha
    max_term = max(scr_kappa, 1) ** -1.200
    age_term = 0.9938 ** age
    
    egfr = 142 * min_term * max_term * age_term * sex_factor
    
    # Determine CKD stage
    stage, interpretation = get_ckd_stage(egfr)
    
    # Generate recommendations
    recommendations = get_recommendations(egfr, stage)
    
    return {
        "egfr": Decimal(str(round(egfr, 1))),
        "egfr_stage": stage,
        "interpretation": interpretation,
        "recommendations": recommendations
    }


def get_ckd_stage(egfr: float) -> tuple:
    """Determine CKD stage based on eGFR."""
    if egfr >= 90:
        return "G1", "Normal or high kidney function"
    elif egfr >= 60:
        return "G2", "Mildly decreased kidney function"
    elif egfr >= 45:
        return "G3a", "Mild to moderately decreased kidney function"
    elif egfr >= 30:
        return "G3b", "Moderately to severely decreased kidney function"
    elif egfr >= 15:
        return "G4", "Severely decreased kidney function"
    else:
        return "G5", "Kidney failure"


def get_recommendations(egfr: float, stage: str) -> List[str]:
    """Generate clinical recommendations based on eGFR."""
    recommendations = []
    
    if stage == "G1":
        recommendations.append("Kidney function appears normal")
        recommendations.append("Continue routine monitoring if risk factors present")
        recommendations.append("Maintain healthy lifestyle and blood pressure control")
    
    elif stage == "G2":
        recommendations.append("Mild decrease in kidney function detected")
        recommendations.append("Monitor eGFR annually")
        recommendations.append("Optimize blood pressure and glucose control")
        recommendations.append("Review medications for nephrotoxic agents")
    
    elif stage == "G3a":
        recommendations.append("Moderate kidney function decrease - increased cardiovascular risk")
        recommendations.append("Monitor eGFR every 6 months")
        recommendations.append("Check for albuminuria")
        recommendations.append("Adjust medication doses as needed")
        recommendations.append("Consider referral to nephrology")
    
    elif stage == "G3b":
        recommendations.append("Significant kidney function decrease")
        recommendations.append("Monitor eGFR every 3-6 months")
        recommendations.append("Nephrology referral recommended")
        recommendations.append("Monitor for anemia, bone disease, electrolyte abnormalities")
        recommendations.append("Avoid NSAIDs and nephrotoxic medications")
    
    elif stage == "G4":
        recommendations.append("Severe kidney function decrease - high risk of progression")
        recommendations.append("Active nephrology management required")
        recommendations.append("Discuss renal replacement therapy options")
        recommendations.append("Monitor electrolytes, hemoglobin, PTH frequently")
        recommendations.append("Dietary modifications may be needed")
    
    else:  # G5
        recommendations.append("CRITICAL: Kidney failure")
        recommendations.append("Urgent nephrology consultation required")
        recommendations.append("Evaluate for dialysis or transplant")
        recommendations.append("Close monitoring of fluid status and electrolytes")
        recommendations.append("May require immediate intervention")
    
    return recommendations
