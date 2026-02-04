from datetime import datetime
from typing import Optional, Dict, Any
from fastapi import Request
from sqlalchemy.orm import Session

from app.models import AuditLog


class AuditService:
    def __init__(self, db: Session):
        self.db = db
    
    def log(
        self,
        user_id: Optional[str],
        action: str,
        resource_type: str,
        resource_id: Optional[str] = None,
        details: Optional[Dict[str, Any]] = None,
        ip_address: Optional[str] = None,
        user_agent: Optional[str] = None,
        session_id: Optional[str] = None
    ) -> AuditLog:
        """Create an audit log entry."""
        audit_log = AuditLog(
            user_id=user_id,
            action=action,
            resource_type=resource_type,
            resource_id=resource_id,
            details=details or {},
            ip_address=ip_address,
            user_agent=user_agent,
            session_id=session_id
        )
        
        self.db.add(audit_log)
        self.db.commit()
        self.db.refresh(audit_log)
        
        return audit_log
    
    def log_from_request(
        self,
        request: Request,
        user_id: Optional[str],
        action: str,
        resource_type: str,
        resource_id: Optional[str] = None,
        details: Optional[Dict[str, Any]] = None
    ) -> AuditLog:
        """Create audit log with request context."""
        return self.log(
            user_id=user_id,
            action=action,
            resource_type=resource_type,
            resource_id=resource_id,
            details=details,
            ip_address=self._get_client_ip(request),
            user_agent=request.headers.get("user-agent"),
            session_id=request.headers.get("x-session-id")
        )
    
    def _get_client_ip(self, request: Request) -> str:
        """Extract client IP from request."""
        forwarded = request.headers.get("x-forwarded-for")
        if forwarded:
            return forwarded.split(",")[0].strip()
        return request.client.host if request.client else "unknown"
    
    # Convenience methods for common actions
    def log_view(self, user_id: str, resource_type: str, resource_id: str, request: Request = None):
        """Log a view action."""
        if request:
            return self.log_from_request(request, user_id, "view", resource_type, resource_id)
        return self.log(user_id, "view", resource_type, resource_id)
    
    def log_create(self, user_id: str, resource_type: str, resource_id: str, details: Dict = None, request: Request = None):
        """Log a create action."""
        if request:
            return self.log_from_request(request, user_id, "create", resource_type, resource_id, details)
        return self.log(user_id, "create", resource_type, resource_id, details)
    
    def log_update(self, user_id: str, resource_type: str, resource_id: str, changes: Dict = None, request: Request = None):
        """Log an update action."""
        details = {"changes": changes} if changes else None
        if request:
            return self.log_from_request(request, user_id, "update", resource_type, resource_id, details)
        return self.log(user_id, "update", resource_type, resource_id, details)
    
    def log_delete(self, user_id: str, resource_type: str, resource_id: str, request: Request = None):
        """Log a delete action."""
        if request:
            return self.log_from_request(request, user_id, "delete", resource_type, resource_id)
        return self.log(user_id, "delete", resource_type, resource_id)
    
    def log_export(self, user_id: str, export_type: str, parameters: Dict = None, request: Request = None):
        """Log an export action."""
        details = {"export_type": export_type, "parameters": parameters}
        if request:
            return self.log_from_request(request, user_id, "export", "data_export", None, details)
        return self.log(user_id, "export", "data_export", None, details)
    
    def log_login(self, user_id: str, success: bool, request: Request = None):
        """Log a login attempt."""
        details = {"success": success}
        if request:
            return self.log_from_request(request, user_id, "login", "authentication", None, details)
        return self.log(user_id, "login", "authentication", None, details)
    
    def log_logout(self, user_id: str, request: Request = None):
        """Log a logout action."""
        if request:
            return self.log_from_request(request, user_id, "logout", "authentication")
        return self.log(user_id, "logout", "authentication")


def get_audit_service(db: Session) -> AuditService:
    """Factory function to get AuditService instance."""
    return AuditService(db)
