from sqlalchemy import Column, Integer, Text, DateTime, ForeignKey, Sequence
from sqlalchemy.orm import relationship, backref
from sqlalchemy.sql import func

from vardb.datamodel import Base


class VariantNote(Base):
    """
    Represents a note or comment on a variant (allele).

    Supports threaded replies via the parent_id self-referential foreign key.
    """

    __tablename__ = "variantnote"

    id = Column(Integer, Sequence("variantnote_id_seq"), primary_key=True)
    allele_id = Column(Integer, ForeignKey("allele.id"), nullable=False, index=True)
    user_id = Column(Integer, ForeignKey("user.id"), nullable=False)
    content = Column(Text, nullable=False)
    date_created = Column(DateTime(timezone=True), nullable=False, server_default=func.now())
    date_updated = Column(DateTime(timezone=True), nullable=True)
    parent_id = Column(Integer, ForeignKey("variantnote.id"), nullable=True)  # For threaded replies

    allele = relationship("Allele", uselist=False)
    user = relationship("User", uselist=False)
    replies = relationship("VariantNote", backref=backref("parent", remote_side=[id]))

    def __repr__(self):
        return "<VariantNote('{}', allele={}, user={})>".format(
            str(self.id), self.allele_id, self.user_id
        )
