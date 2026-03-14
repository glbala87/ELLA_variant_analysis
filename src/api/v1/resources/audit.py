import csv
import io
import logging
from datetime import datetime

from flask import make_response, request
from sqlalchemy.orm import Session

from api.util.util import authenticate, logger
from api.v1.resource import Resource
from vardb.datamodel.audit import AuditLog

log = logging.getLogger(__name__)


class AuditLogListResource(Resource):
    @authenticate()
    @logger(exclude=True)
    def get(self, session: Session, **kwargs):
        """
        Returns audit log entries with optional filtering and pagination.

        Supports filters via query parameters:
          - user_id: Filter by user ID
          - action: Filter by action type (e.g., "classification.created")
          - resource_type: Filter by resource type (e.g., "AlleleAssessment")
          - date_from: Filter entries from this date (ISO 8601)
          - date_to: Filter entries up to this date (ISO 8601)
          - limit: Maximum number of entries to return (default 100, max 1000)
          - offset: Number of entries to skip (default 0)

        ---
        summary: List audit log entries
        tags:
            - Audit
        """
        query = session.query(AuditLog)

        # Apply filters from query parameters
        user_id = request.args.get("user_id")
        if user_id is not None:
            query = query.filter(AuditLog.user_id == int(user_id))

        action = request.args.get("action")
        if action is not None:
            query = query.filter(AuditLog.action == action)

        resource_type = request.args.get("resource_type")
        if resource_type is not None:
            query = query.filter(AuditLog.resource_type == resource_type)

        date_from = request.args.get("date_from")
        if date_from is not None:
            try:
                dt_from = datetime.fromisoformat(date_from)
                query = query.filter(AuditLog.timestamp >= dt_from)
            except ValueError:
                return {"error": "Invalid date_from format. Use ISO 8601."}, 400

        date_to = request.args.get("date_to")
        if date_to is not None:
            try:
                dt_to = datetime.fromisoformat(date_to)
                query = query.filter(AuditLog.timestamp <= dt_to)
            except ValueError:
                return {"error": "Invalid date_to format. Use ISO 8601."}, 400

        # Pagination
        limit = min(int(request.args.get("limit", 100)), 1000)
        offset = int(request.args.get("offset", 0))

        total = query.count()
        entries = (
            query.order_by(AuditLog.timestamp.desc())
            .limit(limit)
            .offset(offset)
            .all()
        )

        result = []
        for entry in entries:
            result.append(
                {
                    "id": entry.id,
                    "timestamp": entry.timestamp.isoformat() if entry.timestamp else None,
                    "user_id": entry.user_id,
                    "action": entry.action,
                    "resource_type": entry.resource_type,
                    "resource_id": entry.resource_id,
                    "details": entry.details,
                    "ip_address": entry.ip_address,
                    "session_id": entry.session_id,
                }
            )

        return {"entries": result, "total": total, "limit": limit, "offset": offset}


class AuditLogExportResource(Resource):
    @authenticate()
    @logger(exclude=True)
    def get(self, session: Session, **kwargs):
        """
        Exports audit log entries as CSV for compliance reporting.

        Supports the same query parameter filters as AuditLogListResource,
        except limit defaults to 10000 (max 50000) for bulk export.

        ---
        summary: Export audit log as CSV
        tags:
            - Audit
        """
        query = session.query(AuditLog)

        # Apply filters (same as list endpoint)
        user_id = request.args.get("user_id")
        if user_id is not None:
            query = query.filter(AuditLog.user_id == int(user_id))

        action = request.args.get("action")
        if action is not None:
            query = query.filter(AuditLog.action == action)

        resource_type = request.args.get("resource_type")
        if resource_type is not None:
            query = query.filter(AuditLog.resource_type == resource_type)

        date_from = request.args.get("date_from")
        if date_from is not None:
            try:
                dt_from = datetime.fromisoformat(date_from)
                query = query.filter(AuditLog.timestamp >= dt_from)
            except ValueError:
                return {"error": "Invalid date_from format. Use ISO 8601."}, 400

        date_to = request.args.get("date_to")
        if date_to is not None:
            try:
                dt_to = datetime.fromisoformat(date_to)
                query = query.filter(AuditLog.timestamp <= dt_to)
            except ValueError:
                return {"error": "Invalid date_to format. Use ISO 8601."}, 400

        limit = min(int(request.args.get("limit", 10000)), 50000)
        offset = int(request.args.get("offset", 0))

        entries = (
            query.order_by(AuditLog.timestamp.desc())
            .limit(limit)
            .offset(offset)
            .all()
        )

        # Build CSV
        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow(
            [
                "id",
                "timestamp",
                "user_id",
                "action",
                "resource_type",
                "resource_id",
                "details",
                "ip_address",
                "session_id",
            ]
        )
        for entry in entries:
            writer.writerow(
                [
                    entry.id,
                    entry.timestamp.isoformat() if entry.timestamp else "",
                    entry.user_id or "",
                    entry.action,
                    entry.resource_type,
                    entry.resource_id or "",
                    str(entry.details) if entry.details else "",
                    entry.ip_address or "",
                    entry.session_id or "",
                ]
            )

        response = make_response(output.getvalue())
        response.headers["Content-Type"] = "text/csv; charset=utf-8"
        response.headers["Content-Disposition"] = "attachment; filename=audit_log_export.csv"
        return response
