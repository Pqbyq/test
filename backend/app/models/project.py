from sqlalchemy import Column, Integer, String, Text, ForeignKey
from sqlalchemy.orm import relationship

from app.models.base import BaseModel

class Project(BaseModel):
    __tablename__ = "projects"
    
    name = Column(String(255), nullable=False)
    description = Column(Text)
    status = Column(String(50), default="stopped")
    path = Column(String(500))
    main_file = Column(String(255), default="main.py")
    port = Column(Integer)
    
    # Relationships
    owner_id = Column(Integer, ForeignKey("user.id"))
    owner = relationship("User", back_populates="projects")
    containers = relationship("Container", back_populates="project")