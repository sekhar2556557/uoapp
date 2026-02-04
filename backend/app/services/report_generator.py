import os
from datetime import datetime, date
from typing import Dict, Any, List
from sqlalchemy.orm import Session
from sqlalchemy import func

from app.config import settings
from app.models import Measurement, ClinicalAlert, FluidBalance
from app.services.pdf_generator import generate_clinical_report as generate_pdf


def generate_report_file(
    db: Session,
    template_config: Dict[str, Any],
    parameters: Dict[str, Any],
    export_format: str
) -> Dict[str, Any]:
    """Generate report file based on template config."""
    
    report_type = template_config.get("report_type", "custom")
    
    if report_type == "patient_summary" and export_format == "pdf":
        return generate_patient_summary_pdf(db, parameters)
    
    # For custom reports, build query based on config
    data = execute_report_query(db, template_config, parameters)
    
    if export_format == "pdf":
        return generate_custom_pdf(db, template_config, data, parameters)
    elif export_format == "excel":
        from app.services.export_service import generate_excel_export
        return generate_excel_export(db, {**parameters, "type": "all"})
    elif export_format == "csv":
        from app.services.export_service import generate_csv_export
        return generate_csv_export(db, {**parameters, "type": "measurements"})
    else:
        raise ValueError(f"Unsupported export format: {export_format}")


def execute_report_query(
    db: Session,
    template_config: Dict[str, Any],
    parameters: Dict[str, Any]
) -> List[Dict]:
    """Execute report query based on template configuration."""
    
    columns = template_config.get("columns", [])
    filters = template_config.get("filters", [])
    groupings = template_config.get("groupings", [])
    
    # Base query on measurements
    query = db.query(Measurement)
    
    # Apply filters
    if parameters.get("patient_id"):
        query = query.filter(Measurement.patient_id == parameters["patient_id"])
    
    if parameters.get("start_date"):
        start = datetime.strptime(parameters["start_date"], "%Y-%m-%d")
        query = query.filter(Measurement.measured_at >= start)
    
    if parameters.get("end_date"):
        end = datetime.strptime(parameters["end_date"], "%Y-%m-%d")
        query = query.filter(Measurement.measured_at <= end)
    
    # Apply template filters
    for f in filters:
        field = f.get("field")
        operator = f.get("operator")
        value = f.get("value")
        
        if field == "measurement_type" and operator == "equals":
            query = query.filter(Measurement.measurement_type == value)
        elif field == "color_code" and operator == "in":
            query = query.filter(Measurement.color_code.in_(value))
    
    # Execute and format results
    results = query.order_by(Measurement.measured_at.desc()).limit(10000).all()
    
    return [
        {
            "measured_at": r.measured_at.isoformat(),
            "patient_id": r.patient_id,
            "measurement_type": r.measurement_type,
            "volume_ml": float(r.volume_ml),
            "color_code": r.color_code,
            "container_type": r.container_type,
            "confidence_score": float(r.confidence_score) if r.confidence_score else None
        }
        for r in results
    ]


def generate_patient_summary_pdf(db: Session, parameters: Dict) -> Dict[str, Any]:
    """Generate patient summary PDF."""
    patient_id = parameters.get("patient_id")
    start_date_str = parameters.get("start_date")
    end_date_str = parameters.get("end_date")
    
    start_date = datetime.strptime(start_date_str, "%Y-%m-%d").date() if start_date_str else (date.today() - datetime.timedelta(days=7))
    end_date = datetime.strptime(end_date_str, "%Y-%m-%d").date() if end_date_str else date.today()
    
    # Get data
    measurements = db.query(Measurement).filter(
        Measurement.patient_id == patient_id,
        Measurement.measured_at >= datetime.combine(start_date, datetime.min.time()),
        Measurement.measured_at <= datetime.combine(end_date, datetime.max.time())
    ).order_by(Measurement.measured_at).all()
    
    fluid_balances = db.query(FluidBalance).filter(
        FluidBalance.patient_id == patient_id,
        FluidBalance.date >= start_date,
        FluidBalance.date <= end_date
    ).order_by(FluidBalance.date).all()
    
    alerts = db.query(ClinicalAlert).filter(
        ClinicalAlert.patient_id == patient_id,
        ClinicalAlert.created_at >= datetime.combine(start_date, datetime.min.time()),
        ClinicalAlert.created_at <= datetime.combine(end_date, datetime.max.time())
    ).order_by(ClinicalAlert.created_at).all()
    
    # Use existing PDF generator
    from app.models import User
    system_user = db.query(User).first()  # Use first user as generator
    
    pdf_buffer = generate_pdf(
        patient_id=patient_id,
        start_date=start_date,
        end_date=end_date,
        measurements=measurements,
        fluid_balances=fluid_balances,
        alerts=alerts,
        user=system_user
    )
    
    # Save file
    filename = f"patient_summary_{patient_id}_{datetime.utcnow().strftime('%Y%m%d_%H%M%S')}.pdf"
    filepath = os.path.join(settings.REPORTS_DIR, filename)
    
    with open(filepath, 'wb') as f:
        f.write(pdf_buffer)
    
    file_size = os.path.getsize(filepath)
    
    return {
        "file_path": filepath,
        "file_size": f"{file_size / 1024:.1f} KB",
        "row_count": len(measurements)
    }


def generate_custom_pdf(
    db: Session,
    template_config: Dict,
    data: List[Dict],
    parameters: Dict
) -> Dict[str, Any]:
    """Generate custom PDF from template config and data."""
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.units import cm
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.lib import colors
    from io import BytesIO
    
    buffer = BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4, leftMargin=2*cm, rightMargin=2*cm, topMargin=2*cm, bottomMargin=2*cm)
    
    styles = getSampleStyleSheet()
    story = []
    
    # Title
    title = template_config.get("name", "Custom Report")
    story.append(Paragraph(title, styles['Heading1']))
    story.append(Spacer(1, 20))
    
    # Period
    story.append(Paragraph(
        f"Period: {parameters.get('start_date', 'N/A')} to {parameters.get('end_date', 'N/A')}",
        styles['Normal']
    ))
    story.append(Spacer(1, 20))
    
    # Data table
    if data:
        columns = template_config.get("columns", list(data[0].keys()))
        
        table_data = [columns]  # Header
        for row in data[:100]:  # Limit to 100 rows
            table_data.append([str(row.get(col, "")) for col in columns])
        
        table = Table(table_data)
        table.setStyle(TableStyle([
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#1890ff')),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
            ('GRID', (0, 0), (-1, -1), 0.5, colors.grey),
            ('FONTSIZE', (0, 0), (-1, -1), 8),
        ]))
        story.append(table)
    
    doc.build(story)
    
    # Save file
    filename = f"custom_report_{datetime.utcnow().strftime('%Y%m%d_%H%M%S')}.pdf"
    filepath = os.path.join(settings.REPORTS_DIR, filename)
    
    with open(filepath, 'wb') as f:
        f.write(buffer.getvalue())
    
    file_size = os.path.getsize(filepath)
    
    return {
        "file_path": filepath,
        "file_size": f"{file_size / 1024:.1f} KB",
        "row_count": len(data)
    }
