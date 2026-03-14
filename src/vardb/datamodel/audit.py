from sqlalchemy import Column, Integer, String, DateTime, Sequence, ForeignKey
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from sqlalchemy.dialects.postgresql import JSONB

from vardb.datamodel import Base


class AuditLog(Base):
    """
    Immutable audit log for regulatory compliance (CAP, CLIA, ISO 15189).

    Records all significant actions performed in the system, including
    classification changes, workflow state transitions, user management,
    and data import/export operations.

    Entries are append-only: no update or delete operations are permitted.
    """

    __tablename__ = "auditlog"

    id = Column(Integer, Sequence("auditlog_id_seq"), primary_key=True)
    timestamp = Column(DateTime(timezone=True), nullable=False, server_default=func.now())
    user_id = Column(Integer, ForeignKey("user.id"), nullable=True)
    action = Column(String, nullable=False)
    resource_type = Column(String, nullable=False)
    resource_id = Column(Integer, nullable=True)
    details = Column(JSONB, nullable=True)
    ip_address = Column(String, nullable=True)
    session_id = Column(String, nullable=True)

    user = relationship("User", uselist=False)

    def __repr__(self):
        return "<AuditLog('{}', '{}', '{}', '{}')>".format(
            self.id, self.action, self.resource_type, self.resource_id
        )
