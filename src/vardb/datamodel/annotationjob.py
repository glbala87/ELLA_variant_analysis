import datetime
import pytz
from sqlalchemy import Boolean, Column, Integer, String, DateTime, Enum, ForeignKeyConstraint
from sqlalchemy import ForeignKey
from sqlalchemy.schema import CheckConstraint
from sqlalchemy.orm import relationship
from sqlalchemy.dialects.postgresql import JSONB

from vardb.datamodel import Base
from vardb.util.mutjson import JSONMutableDict


class AnnotationJob(Base):
    """
    Represents an annotation job submitted for annotation.

    This will be picked up by the annotation service polling thread, and sent to the annotation server.
    The feedback from the annotation server will be used to update the status and message-fields
    in the table.

    """

    __tablename__ = "annotationjob"

    id = Column(Integer, primary_key=True)
    task_id = Column(String, default="")

    status = Column(
        Enum(
            "SUBMITTED",
            "RUNNING",
            "ANNOTATED",
            "CANCELLED",
            "DONE",
            "FAILED (SUBMISSION)",
            "FAILED (ANNOTATION)",
            "FAILED (DEPOSIT)",
            "FAILED (PROCESSING)",
            name="job_status",
        ),
        default="SUBMITTED",
        nullable=False,
    )
    status_history = Column(JSONMutableDict.as_mutable(JSONB), default={})
    mode = Column(Enum("Analysis", "Variants", "Single variant", name="mode"))
    sample_id = Column(String)
    data = Column(String)
    message = Column(String, default="")
    user_id = Column(Integer, ForeignKey("user.id"))
    user = relationship("User", uselist=False)
    date_submitted = Column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.datetime.now(pytz.utc)
    )
    date_last_update = Column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.datetime.now(pytz.utc)
    )
    genepanel_name = Column(String)
    genepanel_version = Column(String)
    genepanel = relationship("Genepanel", uselist=False)

    batch_id = Column(String, ForeignKey("annotationbatch.batch_id"), nullable=True, index=True)
    batch = relationship("AnnotationBatch", uselist=False, foreign_keys=[batch_id])

    retry_count = Column(Integer, default=0, nullable=False, server_default="0")
    max_retries = Column(Integer, default=3, nullable=False, server_default="3")
    dead_letter = Column(Boolean, default=False, nullable=False, server_default="false")

    properties = Column(JSONMutableDict.as_mutable(JSONB))

    variant_hash = Column(String(64), nullable=True, index=True)

    __table_args__ = (
        ForeignKeyConstraint(
            [genepanel_name, genepanel_version], ["genepanel.name", "genepanel.version"]
        ),
        CheckConstraint("NOT(data IS NULL AND sample_id IS NULL)"),
        CheckConstraint("data IS NULL OR sample_id IS NULL"),
    )

    def __repr__(self):
        return "<AnnotationJob('{}', '{}', '{}')".format(str(self.id), self.task_id, self.status)
