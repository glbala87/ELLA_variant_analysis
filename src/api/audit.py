import logging

from flask import g, request
from vardb.datamodel.audit import AuditLog

log = logging.getLogger(__name__)


def record_audit(session, action, resource_type, resource_id=None, details=None):
    """
    Record an immutable audit log entry.

    This function creates an AuditLog entry capturing the current user,
    IP address, session, and details of the action performed. The entry
    is added to the session but not committed, allowing the caller's
    transaction to handle the commit.

    :param session: SQLAlchemy database session
    :param action: Action identifier (use ACTIONS constants)
    :param resource_type: Type of resource affected (e.g., "AlleleAssessment")
    :param resource_id: Optional integer ID of the affected resource
    :param details: Optional dict with additional context (old/new values, metadata)
    :returns: The created AuditLog entry
    """
    user_id = None
    ip_address = None
    session_id = None

    try:
        if hasattr(g, "user") and g.user is not None:
            if isinstance(g.user, dict):
                user_id = g.user.get("id")
            else:
                user_id = getattr(g.user, "id", None)
    except RuntimeError:
        # Outside of request context
        pass

    try:
        if request:
            ip_address = request.remote_addr
    except RuntimeError:
        pass

    try:
        session_id = getattr(g, "usersession_id", None)
    except RuntimeError:
        pass

    entry = AuditLog(
        user_id=user_id,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        details=details or {},
        ip_address=ip_address,
        session_id=session_id,
    )
    session.add(entry)
    log.info(
        "Audit: action=%s resource_type=%s resource_id=%s user_id=%s",
        action,
        resource_type,
        resource_id,
        user_id,
    )
    return entry


# Action constants for use throughout the application
ACTIONS = {
    "CLASSIFICATION_CREATED": "classification.created",
    "CLASSIFICATION_UPDATED": "classification.updated",
    "ASSESSMENT_CREATED": "assessment.created",
    "ASSESSMENT_UPDATED": "assessment.updated",
    "WORKFLOW_STARTED": "workflow.started",
    "WORKFLOW_FINALIZED": "workflow.finalized",
    "WORKFLOW_REOPENED": "workflow.reopened",
    "REPORT_CREATED": "report.created",
    "USER_LOGIN": "user.login",
    "USER_LOGOUT": "user.logout",
    "USER_CREATED": "user.created",
    "USER_MODIFIED": "user.modified",
    "DATA_IMPORTED": "data.imported",
    "DATA_EXPORTED": "data.exported",
    "CONFIG_CHANGED": "config.changed",
}
