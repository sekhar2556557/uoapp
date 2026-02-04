import os
import json
from datetime import datetime
from typing import Dict, Any, List
from sqlalchemy.orm import Session

from app.config import settings
from app.models import Measurement, ClinicalAlert, FluidBalance, Patient, User


def generate_fhir_bundle(db: Session, config: Dict[str, Any]) -> Dict[str, Any]:
    """Generate FHIR R4 Bundle export."""
    patient_id = config.get("patient_id")
    start_date = config.get("start_date")
    end_date = config.get("end_date")
    resource_types = config.get("resource_types", ["Patient", "Observation"])
    
    bundle = {
        "resourceType": "Bundle",
        "id": f"maternakare-export-{datetime.utcnow().strftime('%Y%m%d%H%M%S')}",
        "type": "collection",
        "timestamp": datetime.utcnow().isoformat() + "Z",
        "entry": []
    }
    
    resource_count = 0
    
    # Export Patient resources
    if "Patient" in resource_types:
        if patient_id:
            patient = db.query(Patient).filter(Patient.patient_id == patient_id).first()
            if patient:
                fhir_patient = convert_patient_to_fhir(patient)
                bundle["entry"].append({"resource": fhir_patient})
                resource_count += 1
        else:
            patients = db.query(Patient).limit(1000).all()
            for patient in patients:
                fhir_patient = convert_patient_to_fhir(patient)
                bundle["entry"].append({"resource": fhir_patient})
                resource_count += 1
    
    # Export Observation resources (measurements)
    if "Observation" in resource_types:
        query = db.query(Measurement)
        if patient_id:
            query = query.filter(Measurement.patient_id == patient_id)
        if start_date:
            query = query.filter(Measurement.measured_at >= start_date)
        if end_date:
            query = query.filter(Measurement.measured_at <= end_date)
        
        measurements = query.order_by(Measurement.measured_at.desc()).limit(10000).all()
        
        for m in measurements:
            fhir_obs = convert_measurement_to_fhir(m)
            bundle["entry"].append({"resource": fhir_obs})
            resource_count += 1
    
    # Export Flag resources (alerts)
    if "Flag" in resource_types:
        query = db.query(ClinicalAlert)
        if patient_id:
            query = query.filter(ClinicalAlert.patient_id == patient_id)
        if start_date:
            query = query.filter(ClinicalAlert.created_at >= start_date)
        if end_date:
            query = query.filter(ClinicalAlert.created_at <= end_date)
        
        alerts = query.limit(5000).all()
        
        for a in alerts:
            fhir_flag = convert_alert_to_fhir(a)
            bundle["entry"].append({"resource": fhir_flag})
            resource_count += 1
    
    bundle["total"] = resource_count
    
    # Save to file
    filename = f"fhir_bundle_{datetime.utcnow().strftime('%Y%m%d_%H%M%S')}.json"
    filepath = os.path.join(settings.REPORTS_DIR, filename)
    
    with open(filepath, 'w', encoding='utf-8') as f:
        json.dump(bundle, f, indent=2)
    
    file_size = os.path.getsize(filepath)
    
    return {
        "file_path": filepath,
        "file_size": f"{file_size / 1024:.1f} KB",
        "resource_count": resource_count
    }


def convert_patient_to_fhir(patient: Patient) -> Dict:
    """Convert Patient model to FHIR Patient resource."""
    fhir_patient = {
        "resourceType": "Patient",
        "id": patient.patient_id,
        "identifier": [{
            "system": "http://maternakare.com/patient-id",
            "value": patient.patient_id
        }],
        "active": True
    }
    
    if patient.first_name or patient.last_name:
        fhir_patient["name"] = [{
            "use": "official",
            "family": patient.last_name or "",
            "given": [patient.first_name] if patient.first_name else []
        }]
    
    if patient.gender:
        gender_map = {"male": "male", "female": "female", "other": "other"}
        fhir_patient["gender"] = gender_map.get(patient.gender.lower(), "unknown")
    
    if patient.date_of_birth:
        fhir_patient["birthDate"] = patient.date_of_birth.isoformat()
    
    return fhir_patient


def convert_measurement_to_fhir(measurement: Measurement) -> Dict:
    """Convert Measurement to FHIR Observation resource."""
    # LOINC codes for urine and fluid measurements
    if measurement.measurement_type == "urine_output":
        loinc_code = "9187-6"
        loinc_display = "Urine output 24 hour"
    else:
        loinc_code = "9104-2"
        loinc_display = "Fluid intake 24 hour"
    
    fhir_obs = {
        "resourceType": "Observation",
        "id": str(measurement.id),
        "status": "final",
        "category": [{
            "coding": [{
                "system": "http://terminology.hl7.org/CodeSystem/observation-category",
                "code": "vital-signs",
                "display": "Vital Signs"
            }]
        }],
        "code": {
            "coding": [{
                "system": "http://loinc.org",
                "code": loinc_code,
                "display": loinc_display
            }],
            "text": measurement.measurement_type.replace("_", " ").title()
        },
        "subject": {
            "reference": f"Patient/{measurement.patient_id}"
        },
        "effectiveDateTime": measurement.measured_at.isoformat() + "Z",
        "valueQuantity": {
            "value": float(measurement.volume_ml),
            "unit": "mL",
            "system": "http://unitsofmeasure.org",
            "code": "mL"
        }
    }
    
    # Add components for additional data
    components = []
    
    if measurement.color_code:
        components.append({
            "code": {
                "coding": [{
                    "system": "http://maternakare.com/codes",
                    "code": "urine-color",
                    "display": "Urine Color"
                }]
            },
            "valueString": measurement.color_code
        })
    
    if measurement.confidence_score:
        components.append({
            "code": {
                "coding": [{
                    "system": "http://maternakare.com/codes",
                    "code": "analysis-confidence",
                    "display": "Analysis Confidence Score"
                }]
            },
            "valueQuantity": {
                "value": float(measurement.confidence_score),
                "unit": "%",
                "system": "http://unitsofmeasure.org",
                "code": "%"
            }
        })
    
    if components:
        fhir_obs["component"] = components
    
    return fhir_obs


def convert_alert_to_fhir(alert: ClinicalAlert) -> Dict:
    """Convert ClinicalAlert to FHIR Flag resource."""
    # Map severity to FHIR flag status
    status_map = {
        "green": "inactive",
        "amber": "active",
        "red": "active"
    }
    
    # Map to FHIR flag category
    category_map = {
        "aki_risk": "clinical",
        "low_output": "clinical",
        "negative_balance": "clinical",
        "urine_color": "clinical"
    }
    
    fhir_flag = {
        "resourceType": "Flag",
        "id": str(alert.id),
        "status": "inactive" if alert.acknowledged else status_map.get(alert.severity, "active"),
        "category": [{
            "coding": [{
                "system": "http://terminology.hl7.org/CodeSystem/flag-category",
                "code": category_map.get(alert.alert_type, "clinical"),
                "display": "Clinical"
            }]
        }],
        "code": {
            "coding": [{
                "system": "http://maternakare.com/alert-types",
                "code": alert.alert_type,
                "display": alert.alert_type.replace("_", " ").title()
            }],
            "text": alert.message
        },
        "subject": {
            "reference": f"Patient/{alert.patient_id}"
        },
        "period": {
            "start": alert.created_at.isoformat() + "Z"
        }
    }
    
    if alert.acknowledged and alert.acknowledged_at:
        fhir_flag["period"]["end"] = alert.acknowledged_at.isoformat() + "Z"
    
    # Add extension for severity
    fhir_flag["extension"] = [{
        "url": "http://maternakare.com/extensions/alert-severity",
        "valueCode": alert.severity
    }]
    
    return fhir_flag


def get_fhir_patient(db: Session, patient_id: str) -> Dict:
    """Get single patient as FHIR resource."""
    patient = db.query(Patient).filter(Patient.patient_id == patient_id).first()
    if patient:
        return convert_patient_to_fhir(patient)
    
    # If no patient record, create minimal FHIR resource
    return {
        "resourceType": "Patient",
        "id": patient_id,
        "identifier": [{
            "system": "http://maternakare.com/patient-id",
            "value": patient_id
        }]
    }


def get_fhir_observations(db: Session, patient_id: str, count: int = 100) -> List[Dict]:
    """Get observations for patient as FHIR resources."""
    measurements = db.query(Measurement).filter(
        Measurement.patient_id == patient_id
    ).order_by(Measurement.measured_at.desc()).limit(count).all()
    
    return [convert_measurement_to_fhir(m) for m in measurements]
