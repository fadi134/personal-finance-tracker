from sqlalchemy import Boolean, Column, DateTime, Index, Integer, Numeric, String, func

from app.database.base import Base


class CategoryCorrection(Base):
    """Every time the user set a category: what the system had guessed and what the user chose.
    transaction_id is only a reference (no foreign key): the record must survive a reset or a
    deleted transaction, because it is training data."""
    __tablename__ = "category_corrections"
    __table_args__ = (Index("ix_corr_user", "user_id", "created_at"),)

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, nullable=False)
    transaction_id = Column(Integer, nullable=True)
    payee_key = Column(String, nullable=True)
    description = Column(String, nullable=False)
    amount = Column(Numeric(12, 2), nullable=False)
    direction = Column(String, nullable=False)
    old_category = Column(String, nullable=True)
    old_source = Column(String, nullable=True)
    predicted_category = Column(String, nullable=True)
    predicted_source = Column(String, nullable=True)
    predicted_confidence = Column(Numeric(4, 3), nullable=True)
    new_category = Column(String, nullable=False)
    changed = Column(Boolean, nullable=False, default=False)
    via = Column(String, nullable=False, default="edit")
    created_at = Column(DateTime, server_default=func.now())
