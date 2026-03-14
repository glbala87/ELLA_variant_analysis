from sqlalchemy import Boolean, Column, Integer, String, Text, DateTime, ForeignKey, Sequence
from sqlalchemy.orm import relationship
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.sql import func

from vardb.datamodel import Base


class SavedFilter(Base):
    """
    Represents a saved filter / search preset.

    Users can save their filter configurations and optionally share them
    with other users.
    """

    __tablename__ = "savedfilter"

    id = Column(Integer, Sequence("savedfilter_id_seq"), primary_key=True)
    name = Column(String(255), nullable=False)
    description = Column(Text, nullable=True)
    user_id = Column(Integer, ForeignKey("user.id"), nullable=False)
    shared = Column(Boolean, default=False, nullable=False)  # Visible to all users?
    filter_config = Column(JSONB, nullable=False)  # The actual filter parameters
    category = Column(String(100), nullable=True)  # e.g., "interpretation", "overview", "search"
    date_created = Column(DateTime(timezone=True), nullable=False, server_default=func.now())
    date_updated = Column(DateTime(timezone=True), nullable=True)

    user = relationship("User", uselist=False)

    def __repr__(self):
        return "<SavedFilter('{}', '{}', user={})>".format(
            str(self.id), self.name, self.user_id
        )
