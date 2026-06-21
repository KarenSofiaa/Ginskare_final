from sqlalchemy import Column, String, Float, Integer
from database import Base


class Product(Base):
    """
    products.db (conforme o diagrama):
    id, name, icon_url, price_id, price, stocks
    + sub, description, category, badge (usados pelo frontend Ginskare)
    """
    __tablename__ = "products"

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String, nullable=False)
    sub = Column(String, nullable=True)
    description = Column(String, nullable=True)
    price = Column(Float, nullable=False)
    price_id = Column(String, nullable=True)   # Stripe Price ID, se vieres a criar produtos no Stripe Dashboard
    icon_url = Column(String, nullable=True)
    category = Column(String, nullable=True)
    badge = Column(String, nullable=True)
    stock = Column(Integer, nullable=False, default=50)
