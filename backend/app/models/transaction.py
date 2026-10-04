from sqlalchemy import Column, Integer, String, Float, Date, ForeignKey
from sqlalchemy.orm import relationship

from app.database.base import Base


class Transaction(Base):
    __tablename__ = "transactions"

    id = Column(Integer, primary_key=True, index=True)

    date = Column(Date, nullable=False)

    description = Column(String, nullable=False)

    amount = Column(Float, nullable=False)

    transaction_type = Column(String, nullable=False)

    category = Column(String, nullable=True)

    source = Column(String, default="Manual")

    # NEW
    user_id = Column(
        Integer,
        ForeignKey("users.id"),
        nullable=False
    )

    # Relationship
    user = relationship(
        "User",
        back_populates="transactions"
    )