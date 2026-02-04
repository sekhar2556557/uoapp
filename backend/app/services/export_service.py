import os
import csv
import json
from datetime import datetime
from io import BytesIO, StringIO
from typing import Dict, Any, List
from sqlalchemy.orm import Session
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter

from app.config import settings
from app.models import Measurement, ClinicalAlert, FluidBalance, Patient


def generate_excel_export(db: Session, config: Dict[str, Any]) -> Dict[str, Any]:
    """Generate Excel export with multiple sheets."""
    wb = Workbook()
    
    export_type = config.get("type", "measurements")
    patient_id = config.get("patient_id")
    start_date = config.get("start_date")
    end_date = config.get("end_date")
    
    # Style definitions
    header_fill = PatternFill(start_color="1890FF", end_color="1890FF", fill_type="solid")
    header_font = Font(bold=True, color="FFFFFF")
    border = Border(
        left=Side(style='thin'),
        right=Side(style='thin'),
        top=Side(style='thin'),
        bottom=Side(style='thin')
    )
    
    row_count = 0
    
    if export_type in ["measurements", "all"]:
        ws = wb.active
        ws.title = "Measurements"
        
        # Headers
        headers = ["Date/Time", "Patient ID", "Type", "Volume (ml)", "Color", "Container", "Calibrated", "Confidence", "Notes"]
        for col, header in enumerate(headers, 1):
            cell = ws.cell(row=1, column=col, value=header)
            cell.fill = header_fill
            cell.font = header_font
            cell.border = border
            cell.alignment = Alignment(horizontal='center')
        
        # Data query
        query = db.query(Measurement)
        if patient_id:
            query = query.filter(Measurement.patient_id == patient_id)
        if start_date:
            query = query.filter(Measurement.measured_at >= start_date)
        if end_date:
            query = query.filter(Measurement.measured_at <= end_date)
        
        measurements = query.order_by(Measurement.measured_at.desc()).limit(settings.MAX_EXPORT_ROWS).all()
        
        for row_idx, m in enumerate(measurements, 2):
            ws.cell(row=row_idx, column=1, value=m.measured_at.strftime("%Y-%m-%d %H:%M"))
            ws.cell(row=row_idx, column=2, value=m.patient_id)
            ws.cell(row=row_idx, column=3, value=m.measurement_type)
            ws.cell(row=row_idx, column=4, value=float(m.volume_ml))
            ws.cell(row=row_idx, column=5, value=m.color_code or "")
            ws.cell(row=row_idx, column=6, value=m.container_type or "")
            ws.cell(row=row_idx, column=7, value="Yes" if m.aruco_calibrated else "No")
            ws.cell(row=row_idx, column=8, value=float(m.confidence_score) if m.confidence_score else "")
            ws.cell(row=row_idx, column=9, value=m.notes or "")
            
            for col in range(1, 10):
                ws.cell(row=row_idx, column=col).border = border
        
        row_count += len(measurements)
        
        # Auto-adjust column widths
        for col in range(1, 10):
            ws.column_dimensions[get_column_letter(col)].width = 15
    
    if export_type in ["alerts", "all"]:
        ws = wb.create_sheet("Alerts") if export_type == "all" else wb.active
        if export_type != "all":
            ws.title = "Alerts"
        
        headers = ["Date/Time", "Patient ID", "Severity", "Type", "Message", "Acknowledged", "Ack Time"]
        for col, header in enumerate(headers, 1):
            cell = ws.cell(row=1, column=col, value=header)
            cell.fill = header_fill
            cell.font = header_font
        
        query = db.query(ClinicalAlert)
        if patient_id:
            query = query.filter(ClinicalAlert.patient_id == patient_id)
        if start_date:
            query = query.filter(ClinicalAlert.created_at >= start_date)
        if end_date:
            query = query.filter(ClinicalAlert.created_at <= end_date)
        
        alerts = query.order_by(ClinicalAlert.created_at.desc()).limit(settings.MAX_EXPORT_ROWS).all()
        
        for row_idx, a in enumerate(alerts, 2):
            ws.cell(row=row_idx, column=1, value=a.created_at.strftime("%Y-%m-%d %H:%M"))
            ws.cell(row=row_idx, column=2, value=a.patient_id)
            ws.cell(row=row_idx, column=3, value=a.severity.upper())
            ws.cell(row=row_idx, column=4, value=a.alert_type)
            ws.cell(row=row_idx, column=5, value=a.message[:100])
            ws.cell(row=row_idx, column=6, value="Yes" if a.acknowledged else "No")
            ws.cell(row=row_idx, column=7, value=a.acknowledged_at.strftime("%Y-%m-%d %H:%M") if a.acknowledged_at else "")
        
        row_count += len(alerts)
    
    if export_type in ["fluid_balance", "all"]:
        ws = wb.create_sheet("Fluid Balance") if export_type == "all" else wb.active
        if export_type != "all":
            ws.title = "Fluid Balance"
        
        headers = ["Date", "Patient ID", "Input (ml)", "Output (ml)", "Balance (ml)"]
        for col, header in enumerate(headers, 1):
            cell = ws.cell(row=1, column=col, value=header)
            cell.fill = header_fill
            cell.font = header_font
        
        query = db.query(FluidBalance)
        if patient_id:
            query = query.filter(FluidBalance.patient_id == patient_id)
        
        balances = query.order_by(FluidBalance.date.desc()).limit(settings.MAX_EXPORT_ROWS).all()
        
        for row_idx, b in enumerate(balances, 2):
            ws.cell(row=row_idx, column=1, value=b.date.strftime("%Y-%m-%d"))
            ws.cell(row=row_idx, column=2, value=b.patient_id)
            ws.cell(row=row_idx, column=3, value=float(b.total_input_ml))
            ws.cell(row=row_idx, column=4, value=float(b.total_output_ml))
            ws.cell(row=row_idx, column=5, value=float(b.balance_ml))
        
        row_count += len(balances)
    
    # Save file
    filename = f"export_{datetime.utcnow().strftime('%Y%m%d_%H%M%S')}.xlsx"
    filepath = os.path.join(settings.REPORTS_DIR, filename)
    wb.save(filepath)
    
    file_size = os.path.getsize(filepath)
    
    return {
        "file_path": filepath,
        "file_size": f"{file_size / 1024:.1f} KB",
        "row_count": row_count
    }


def generate_csv_export(db: Session, config: Dict[str, Any]) -> Dict[str, Any]:
    """Generate CSV export."""
    export_type = config.get("type", "measurements")
    patient_id = config.get("patient_id")
    start_date = config.get("start_date")
    end_date = config.get("end_date")
    
    filename = f"export_{datetime.utcnow().strftime('%Y%m%d_%H%M%S')}.csv"
    filepath = os.path.join(settings.REPORTS_DIR, filename)
    
    row_count = 0
    
    with open(filepath, 'w', newline='', encoding='utf-8') as f:
        writer = csv.writer(f)
        
        if export_type == "measurements":
            writer.writerow(["Date/Time", "Patient ID", "Type", "Volume (ml)", "Color", "Container", "Calibrated", "Confidence", "Notes"])
            
            query = db.query(Measurement)
            if patient_id:
                query = query.filter(Measurement.patient_id == patient_id)
            if start_date:
                query = query.filter(Measurement.measured_at >= start_date)
            if end_date:
                query = query.filter(Measurement.measured_at <= end_date)
            
            for m in query.order_by(Measurement.measured_at.desc()).limit(settings.MAX_EXPORT_ROWS):
                writer.writerow([
                    m.measured_at.strftime("%Y-%m-%d %H:%M"),
                    m.patient_id,
                    m.measurement_type,
                    float(m.volume_ml),
                    m.color_code or "",
                    m.container_type or "",
                    "Yes" if m.aruco_calibrated else "No",
                    float(m.confidence_score) if m.confidence_score else "",
                    m.notes or ""
                ])
                row_count += 1
        
        elif export_type == "alerts":
            writer.writerow(["Date/Time", "Patient ID", "Severity", "Type", "Message", "Acknowledged"])
            
            query = db.query(ClinicalAlert)
            if patient_id:
                query = query.filter(ClinicalAlert.patient_id == patient_id)
            
            for a in query.order_by(ClinicalAlert.created_at.desc()).limit(settings.MAX_EXPORT_ROWS):
                writer.writerow([
                    a.created_at.strftime("%Y-%m-%d %H:%M"),
                    a.patient_id,
                    a.severity,
                    a.alert_type,
                    a.message,
                    "Yes" if a.acknowledged else "No"
                ])
                row_count += 1
    
    file_size = os.path.getsize(filepath)
    
    return {
        "file_path": filepath,
        "file_size": f"{file_size / 1024:.1f} KB",
        "row_count": row_count
    }
