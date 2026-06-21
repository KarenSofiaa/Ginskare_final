from sqlalchemy import Column, String, DateTime
from sqlalchemy.sql import func
from database import Base
import uuid


class Order(Base):
    __tablename__ = "orders"

    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    customer_id = Column(String, nullable=False)
    stripe_event_id = Column(String, nullable=True)
    stripe_session_id = Column(String, nullable=True)
    items_json = Column(String, nullable=True)   # snapshot dos itens/preços no momento da compra
    total = Column(String, nullable=True)
    status = Column(String, default="PENDING")  # PENDING | PAID | COMPLETED | FAILED
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())
