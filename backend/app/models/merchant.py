from sqlalchemy import Column, Integer, String

from app.database.base import Base


class Merchant(Base):
    __tablename__ = "merchant_dictionary"

    id = Column(Integer, primary_key=True, index=True)

    merchant_name = Column(String, unique=True, nullable=False)

    normalized_name = Column(String, nullable=False)

    category = Column(String, nullable=False)

    subcategory = Column(String, nullable=True)

    country = Column(String, default="India")

    state = Column(String, default="Kerala")

    aliases = Column(String)