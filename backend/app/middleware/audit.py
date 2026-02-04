from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response
from datetime import datetime
from typing import Callable
import time
import uuid

from app.database import SessionLocal
from app.models.audit_log import AuditLog


class AuditMiddleware(BaseHTTPMiddleware):
    """
    Middleware to automatically log API requests for audit trail.
    
    Captures request metadata including IP, user agent, endpoint, and timing.
    Integrates with existing AuditLog model for HIPAA compliance tracking.
    """
    
    # Endpoints to exclude from audit logging
    EXCLUDE_PATHS = {
        "/api/health",
        "/api/docs",
        "/api/redoc",
        "/api/openapi.json",
        "/",
        "/uploads",
    }
    
    # Sensitive endpoints that need extra logging detail
    SENSITIVE_PATHS = {
        "/api/auth/login": "login",
        "/api/auth/logout": "logout",
        "/api/exports": "export",
        "/api/report-builder": "report_access",
        "/api/analytics": "analytics_access",
    }
    
    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        # Skip excluded paths
        if self._should_skip(request.url.path):
            return await call_next(request)
        
        start_time = time.time()
        request_id = str(uuid.uuid4())
        
        # Add request ID to state for tracing
        request.state.request_id = request_id
        
        # Extract client info
        client_ip = self._get_client_ip(request)
        user_agent = request.headers.get("user-agent", "")
        
        # Process request
        response = await call_next(request)
        
        # Calculate processing time
        process_time = time.time() - start_time
        
        # Log to database asynchronously for non-blocking
        if self._should_log(request, response):
            self._create_audit_log(
                request=request,
                response=response,
                client_ip=client_ip,
                user_agent=user_agent,
                process_time=process_time,
                request_id=request_id
            )
        
        # Add timing header
        response.headers["X-Process-Time"] = str(round(process_time, 4))
        response.headers["X-Request-ID"] = request_id
        
        return response
    
    def _should_skip(self, path: str) -> bool:
        """Check if path should be excluded from logging."""
        for exclude in self.EXCLUDE_PATHS:
            if path.startswith(exclude):
                return True
        return False
    
    def _should_log(self, request: Request, response: Response) -> bool:
        """Determine if request should be logged based on method and status."""
        # Always log mutations
        if request.method in ["POST", "PUT", "PATCH", "DELETE"]:
            return True
        
        # Log GET requests to sensitive endpoints
        for path_prefix in self.SENSITIVE_PATHS:
            if request.url.path.startswith(path_prefix):
                return True
        
        # Log errors
        if response.status_code >= 400:
            return True
        
        return False
    
    def _get_client_ip(self, request: Request) -> str:
        """Extract client IP from headers or connection."""
        forwarded = request.headers.get("x-forwarded-for")
        if forwarded:
            return forwarded.split(",")[0].strip()
        
        real_ip = request.headers.get("x-real-ip")
        if real_ip:
            return real_ip
        
        if request.client:
            return request.client.host
        
        return "unknown"
    
    def _get_action_type(self, request: Request) -> str:
        """Determine action type from HTTP method and path."""
        method = request.method
        path = request.url.path
        
        # Check sensitive paths first
        for path_prefix, action in self.SENSITIVE_PATHS.items():
            if path.startswith(path_prefix):
                return action
        
        # Default mapping by HTTP method
        method_actions = {
            "GET": "view",
            "POST": "create",
            "PUT": "update",
            "PATCH": "update",
            "DELETE": "delete"
        }
        
        return method_actions.get(method, "unknown")
    
    def _extract_resource_info(self, request: Request) -> tuple:
        """Extract resource type and ID from path."""
        path_parts = request.url.path.strip("/").split("/")
        
        resource_type = None
        resource_id = None
        
        # Parse path like /api/measurements/123 or /api/patients/P001
        if len(path_parts) >= 2:
            resource_type = path_parts[1]  # measurements, alerts, etc.
        
        if len(path_parts) >= 3:
            potential_id = path_parts[2]
            # Check if it looks like an ID (UUID or custom ID)
            if len(potential_id) > 0 and not potential_id.startswith(("charts", "pdf", "distribution")):
                resource_id = potential_id
        
        return resource_type, resource_id
    
    def _create_audit_log(
        self,
        request: Request,
        response: Response,
        client_ip: str,
        user_agent: str,
        process_time: float,
        request_id: str
    ):
        """Create audit log entry in database."""
        try:
            db = SessionLocal()
            
            # Try to get user_id from request state (set by auth dependency)
            user_id = getattr(request.state, "user_id", None)
            
            action = self._get_action_type(request)
            resource_type, resource_id = self._extract_resource_info(request)
            
            details = {
                "method": request.method,
                "path": str(request.url.path),
                "query_params": dict(request.query_params),
                "status_code": response.status_code,
                "process_time_ms": round(process_time * 1000, 2),
                "request_id": request_id
            }
            
            # Add error info if request failed
            if response.status_code >= 400:
                details["error"] = True
            
            log = AuditLog(
                user_id=user_id,
                action=action,
                resource_type=resource_type,
                resource_id=resource_id,
                details=details,
                ip_address=client_ip,
                user_agent=user_agent[:500] if user_agent else None,
                session_id=getattr(request.state, "session_id", None)
            )
            
            db.add(log)
            db.commit()
            
        except Exception as e:
            # Don't let audit logging break the request
            print(f"Audit log error: {e}")
        finally:
            db.close()


class RequestContextMiddleware(BaseHTTPMiddleware):
    """
    Middleware to set up request context for downstream use.
    
    Extracts and stores user info, session ID, and other context
    that can be used by audit logging and other services.
    """
    
    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        # Initialize request state
        request.state.request_id = str(uuid.uuid4())
        request.state.timestamp = datetime.utcnow()
        
        # Extract session ID from auth header if present
        auth_header = request.headers.get("authorization", "")
        if auth_header.startswith("Bearer "):
            # Extract token and create session identifier
            token = auth_header[7:]
            if len(token) > 10:
                request.state.session_id = token[:16]
        
        return await call_next(request)
