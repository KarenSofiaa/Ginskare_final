from sqlalchemy import Column, String, DateTime
from sqlalchemy.sql import func
from database import Base
import uuid


class User(Base):
    """
    users.db (conforme o diagrama):
    id, provider, provider_id, name, email, client_id
    + avatar_url e created_at (úteis para a dashboard)
    """
    __tablename__ = "users"

    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    provider = Column(String, nullable=False, default="google")
    provider_id = Column(String, nullable=False, index=True)   # ID do utilizador no Google
    name = Column(String, nullable=True)
    email = Column(String, nullable=False, index=True)
    avatar_url = Column(String, nullable=True)
    client_id = Column(String, nullable=True)  # client_id da app OAuth usada no registo
    created_at = Column(DateTime(timezone=True), server_default=func.now())
