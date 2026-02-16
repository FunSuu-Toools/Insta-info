from sqlalchemy import Column, Integer, String, DateTime
from datetime import datetime
from database import Base

class Search(Base):
    __tablename__ = "searches"

    id = Column(Integer, primary_key=True, index=True)
    searched_username = Column(String, index=True)
    requester_ip = Column(String)
    timestamp = Column(DateTime, default=datetime.utcnow)
