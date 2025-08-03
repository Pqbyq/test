from sqlalchemy import Column, String, Integer, ForeignKey, JSON
from sqlalchemy.orm import relationship

from app.models.base import BaseModel

class Container(BaseModel):
    __tablename__ = "containers"
    
    container_id = Column(String(255), unique=True)
    name = Column(String(255), nullable=False)
    image = Column(String(255))
    status = Column(String(50))
    ports = Column(JSON)
    environment = Column(JSON)
    
    # Relationships
    project_id = Column(Integer, ForeignKey("projects.id"))
    project = relationship("Project", back_populates="containers")