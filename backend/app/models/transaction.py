from sqlalchemy import (Column, Integer, String, Numeric, Date, DateTime, ForeignKey, Index, UniqueConstraint, func)
from sqlalchemy.orm import relationship
from app.database.base import Base

class Transaction(Base):
    __tablename__ = "transactions"
    __table_args__ = (
        UniqueConstraint("user_id", "external_ref", name="uq_txn_user_extref"),
        Index("ix_txn_user_date", "user_id", "date"),
    )
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    date = Column(Date, nullable=False)
    description = Column(String, nullable=False)
    raw_description = Column(String, nullable=True)
    payee = Column(String, nullable=True)
    amount = Column(Numeric(12, 2), nullable=False)
    transaction_type = Column(String, nullable=False)
    balance = Column(Numeric(14, 2), nullable=True)
    category = Column(String, nullable=True)
    category_source = Column(String, nullable=True)
    confidence = Column(Numeric(4, 3), nullable=True)
    category_reason = Column(String, nullable=True)      # one sentence: why this category
    # what the system guessed at import, kept even after the user corrects the category
    predicted_category = Column(String, nullable=True)
    predicted_source = Column(String, nullable=True)
    predicted_confidence = Column(Numeric(4, 3), nullable=True)
    source = Column(String, default="Manual")
    external_ref = Column(String, nullable=True)
    notes = Column(String, nullable=True)
    created_at = Column(DateTime, server_default=func.now())
    user = relationship("User", back_populates="transactions")
