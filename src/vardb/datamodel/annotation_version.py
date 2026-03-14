from sqlalchemy import Column, Integer, String, DateTime, Sequence, ForeignKey
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.sql import func
from sqlalchemy.orm import relationship

from vardb.datamodel import Base


class AnnotationVersion(Base):
    """Tracks the versions of annotation tools and databases used for each annotation job."""

    __tablename__ = "annotationversion"

    id = Column(Integer, Sequence("annotationversion_id_seq"), primary_key=True)
    annotation_job_id = Column(Integer, ForeignKey("annotationjob.id"), nullable=True, index=True)
    vep_version = Column(String, nullable=True)
    vcfanno_version = Column(String, nullable=True)
    clinvar_version = Column(String, nullable=True)  # Date string
    gnomad_version = Column(String, nullable=True)
    reference_genome = Column(String, nullable=True)  # GRCh37, GRCh38
    tool_versions = Column(JSONB, nullable=True)  # Flexible dict for other tools
    date_created = Column(DateTime(timezone=True), nullable=False, server_default=func.now())

    annotation_job = relationship("AnnotationJob", uselist=False)

    def __repr__(self):
        return "<AnnotationVersion('{}', vep='{}', genome='{}')>".format(
            str(self.id), self.vep_version, self.reference_genome
        )
