from sqlalchemy import Column, Integer, String, Boolean, DateTime, ForeignKey, Sequence
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func

from vardb.datamodel import Base


class ApiKey(Base):
    """Represents an API key for programmatic access."""

    __tablename__ = "apikey"

    id = Column(Integer, Sequence("apikey_id_seq"), primary_key=True)
    user_id = Column(Integer, ForeignKey("user.id"), nullable=False)
    key_hash = Column(String, nullable=False)  # SHA-256 hash of the key
    name = Column(String(255), nullable=False)
    active = Column(Boolean, default=True, nullable=False)
    rate_limit_override = Column(Integer, nullable=True)
    date_created = Column(DateTime(timezone=True), server_default=func.now())
    date_last_used = Column(DateTime(timezone=True), nullable=True)
    date_expires = Column(DateTime(timezone=True), nullable=True)
    user = relationship("User", backref="api_keys")
