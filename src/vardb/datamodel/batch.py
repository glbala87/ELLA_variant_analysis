"""varDB datamodel AnnotationBatch class"""
from sqlalchemy import Column, Integer, String, DateTime, Sequence
from sqlalchemy.sql import func

from vardb.datamodel import Base


class AnnotationBatch(Base):
    """
    Represents a batch of annotation jobs submitted together.

    Tracks the overall progress of a group of annotation jobs,
    including completed and failed counts. Optionally stores a
    callback URL to notify when the batch is finished.
    """

    __tablename__ = "annotationbatch"

    id = Column(Integer, Sequence("annotationbatch_id_seq"), primary_key=True)
    batch_id = Column(String, unique=True, nullable=False, index=True)  # UUID string
    total_jobs = Column(Integer, nullable=False, default=0)
    completed_jobs = Column(Integer, nullable=False, default=0)
    failed_jobs = Column(Integer, nullable=False, default=0)
    status = Column(
        String, nullable=False, default="PENDING"
    )  # PENDING, IN_PROGRESS, COMPLETED, PARTIALLY_FAILED
    callback_url = Column(String, nullable=True)
    date_created = Column(DateTime(timezone=True), server_default=func.now())
    date_completed = Column(DateTime(timezone=True), nullable=True)

    def __repr__(self):
        return "<AnnotationBatch('{}', '{}', '{}')>".format(
            self.batch_id, self.status, self.total_jobs
        )
