import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from email.mime.base import MIMEBase
from email import encoders
import os
from typing import List, Optional

from app.config import settings


def send_email(
    to_emails: List[str],
    subject: str,
    body: str,
    html_body: Optional[str] = None
) -> bool:
    """Send an email to recipients."""
    if not settings.SMTP_USER or not settings.SMTP_PASSWORD:
        print("Email not configured - skipping send")
        return False
    
    try:
        msg = MIMEMultipart('alternative')
        msg['Subject'] = subject
        msg['From'] = f"{settings.SMTP_FROM_NAME} <{settings.SMTP_FROM_EMAIL}>"
        msg['To'] = ', '.join(to_emails)
        
        # Plain text
        msg.attach(MIMEText(body, 'plain'))
        
        # HTML (if provided)
        if html_body:
            msg.attach(MIMEText(html_body, 'html'))
        
        # Connect and send
        with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT) as server:
            server.starttls()
            server.login(settings.SMTP_USER, settings.SMTP_PASSWORD)
            server.sendmail(settings.SMTP_FROM_EMAIL, to_emails, msg.as_string())
        
        return True
        
    except Exception as e:
        print(f"Email send failed: {e}")
        return False


def send_email_with_attachment(
    to_emails: List[str],
    subject: str,
    body: str,
    attachment_path: str,
    attachment_name: str,
    html_body: Optional[str] = None
) -> bool:
    """Send an email with file attachment."""
    if not settings.SMTP_USER or not settings.SMTP_PASSWORD:
        print("Email not configured - skipping send")
        return False
    
    if not os.path.exists(attachment_path):
        print(f"Attachment not found: {attachment_path}")
        return False
    
    try:
        msg = MIMEMultipart()
        msg['Subject'] = subject
        msg['From'] = f"{settings.SMTP_FROM_NAME} <{settings.SMTP_FROM_EMAIL}>"
        msg['To'] = ', '.join(to_emails)
        
        # Body
        msg.attach(MIMEText(body, 'plain'))
        
        if html_body:
            msg.attach(MIMEText(html_body, 'html'))
        
        # Attachment
        with open(attachment_path, 'rb') as f:
            part = MIMEBase('application', 'octet-stream')
            part.set_payload(f.read())
            encoders.encode_base64(part)
            part.add_header('Content-Disposition', f'attachment; filename="{attachment_name}"')
            msg.attach(part)
        
        # Connect and send
        with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT) as server:
            server.starttls()
            server.login(settings.SMTP_USER, settings.SMTP_PASSWORD)
            server.sendmail(settings.SMTP_FROM_EMAIL, to_emails, msg.as_string())
        
        return True
        
    except Exception as e:
        print(f"Email send failed: {e}")
        return False


def send_alert_notification(
    to_emails: List[str],
    patient_id: str,
    alert_type: str,
    severity: str,
    message: str
) -> bool:
    """Send clinical alert notification email."""
    severity_colors = {
        "red": "#ff4d4f",
        "amber": "#faad14",
        "green": "#52c41a"
    }
    
    subject = f"[MaternaKARE Alert] {severity.upper()}: {alert_type.replace('_', ' ').title()} - Patient {patient_id}"
    
    body = f"""
Clinical Alert Notification

Patient: {patient_id}
Severity: {severity.upper()}
Type: {alert_type.replace('_', ' ').title()}

Message: {message}

Please log in to MaternaKARE to review and acknowledge this alert.

---
MaternaKARE Clinical Decision Support System
    """
    
    html_body = f"""
    <html>
    <body style="font-family: Arial, sans-serif; padding: 20px;">
        <div style="max-width: 600px; margin: 0 auto;">
            <h2 style="color: #1890ff;">MaternaKARE Clinical Alert</h2>
            
            <div style="background-color: {severity_colors.get(severity, '#1890ff')}; color: white; padding: 15px; border-radius: 8px; margin: 20px 0;">
                <h3 style="margin: 0;">{severity.upper()} Alert</h3>
                <p style="margin: 5px 0 0 0;">{alert_type.replace('_', ' ').title()}</p>
            </div>
            
            <table style="width: 100%; border-collapse: collapse;">
                <tr>
                    <td style="padding: 10px; border-bottom: 1px solid #eee;"><strong>Patient ID:</strong></td>
                    <td style="padding: 10px; border-bottom: 1px solid #eee;">{patient_id}</td>
                </tr>
                <tr>
                    <td style="padding: 10px; border-bottom: 1px solid #eee;"><strong>Message:</strong></td>
                    <td style="padding: 10px; border-bottom: 1px solid #eee;">{message}</td>
                </tr>
            </table>
            
            <p style="margin-top: 20px;">
                <a href="#" style="background-color: #1890ff; color: white; padding: 10px 20px; text-decoration: none; border-radius: 5px;">
                    View in MaternaKARE
                </a>
            </p>
            
            <hr style="border: none; border-top: 1px solid #eee; margin: 30px 0;">
            <p style="color: #888; font-size: 12px;">
                MaternaKARE Clinical Decision Support System<br>
                This is an automated notification. Please do not reply to this email.
            </p>
        </div>
    </body>
    </html>
    """
    
    return send_email(to_emails, subject, body, html_body)
