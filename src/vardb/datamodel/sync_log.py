"""vardb datamodel SyncLog class"""
import datetime
import pytz

from sqlalchemy import Column, Integer, String, DateTime, Sequence, Text

from vardb.datamodel import Base


class SyncLog(Base):
    """Represents a log entry for an external database sync operation."""

    __tablename__ = "synclog"

    id = Column(Integer, Sequence("synclog_id_seq"), primary_key=True)
    source = Column(String, nullable=False)  # "clinvar", "gnomad"
    status = Column(String, nullable=False)  # "RUNNING", "COMPLETED", "FAILED"
    variants_updated = Column(Integer, default=0)
    variants_added = Column(Integer, default=0)
    started_at = Column(DateTime(timezone=True), nullable=False)
    completed_at = Column(DateTime(timezone=True), nullable=True)
    error_message = Column(Text, nullable=True)

    def __repr__(self):
        return "<SyncLog('{}', '{}', '{}')>".format(self.id, self.source, self.status)
