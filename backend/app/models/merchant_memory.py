from sqlalchemy import (
    Column, Integer, String, DateTime, ForeignKey, UniqueConstraint, func,
)

from app.database.base import Base


class MerchantMemory(Base):
    __tablename__ = "merchant_memory"

    __table_args__ = (
        UniqueConstraint("user_id", "payee_key", "direction", name="uq_memory_user_payee_dir"),
    )

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    payee_key = Column(String, nullable=False)      # normalized payee name or VPA
    direction = Column(String, nullable=False)      # Income / Expense
    category = Column(String, nullable=False)
    times_confirmed = Column(Integer, default=1)
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now())