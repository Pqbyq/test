from typing import TypeVar, Generic, Type, List, Optional, Any, Dict
from sqlalchemy.orm import Session
from sqlalchemy.ext.declarative import DeclarativeMeta
from pydantic import BaseModel

from app.core.database import Base

ModelType = TypeVar("ModelType", bound=Base)
CreateSchemaType = TypeVar("CreateSchemaType", bound=BaseModel)
UpdateSchemaType = TypeVar("UpdateSchemaType", bound=BaseModel)


class BaseService(Generic[ModelType, CreateSchemaType, UpdateSchemaType]):
    def __init__(self, model: Type[ModelType], db: Session):
        """
        Base service with default CRUD operations
        
        **Parameters**
        * `model`: A SQLAlchemy model class
        * `db`: A database session
        """
        self.model = model
        self.db = db

    def get(self, id: Any) -> Optional[ModelType]:
        """Get a single record by ID"""
        return self.db.query(self.model).filter(self.model.id == id).first()

    def get_multi(
        self, 
        *, 
        skip: int = 0, 
        limit: int = 100,
        filters: Optional[Dict[str, Any]] = None
    ) -> List[ModelType]:
        """Get multiple records with pagination and filtering"""
        query = self.db.query(self.model)
        
        # Apply filters
        if filters:
            for field, value in filters.items():
                if hasattr(self.model, field):
                    query = query.filter(getattr(self.model, field) == value)
        
        return query.offset(skip).limit(limit).all()

    def get_by_field(self, field: str, value: Any) -> Optional[ModelType]:
        """Get a single record by field value"""
        if hasattr(self.model, field):
            return self.db.query(self.model).filter(getattr(self.model, field) == value).first()
        return None

    def create(self, *, obj_in: CreateSchemaType) -> ModelType:
        """Create a new record"""
        obj_in_data = obj_in.dict()
        db_obj = self.model(**obj_in_data)
        self.db.add(db_obj)
        self.db.commit()
        self.db.refresh(db_obj)
        return db_obj

    def update(
        self,
        *,
        db_obj: ModelType,
        obj_in: UpdateSchemaType
    ) -> ModelType:
        """Update an existing record"""
        obj_data = db_obj.__dict__
        update_data = obj_in.dict(exclude_unset=True)
        
        for field in obj_data:
            if field in update_data:
                setattr(db_obj, field, update_data[field])
        
        self.db.add(db_obj)
        self.db.commit()
        self.db.refresh(db_obj)
        return db_obj

    def delete(self, *, id: int) -> Optional[ModelType]:
        """Delete a record (hard delete)"""
        obj = self.db.query(self.model).get(id)
        if obj:
            self.db.delete(obj)
            self.db.commit()
        return obj

    def soft_delete(self, *, id: int) -> Optional[ModelType]:
        """Soft delete a record (set is_active = False)"""
        obj = self.db.query(self.model).get(id)
        if obj and hasattr(obj, 'is_active'):
            obj.is_active = False
            self.db.add(obj)
            self.db.commit()
            self.db.refresh(obj)
        return obj

    def count(self, filters: Optional[Dict[str, Any]] = None) -> int:
        """Count records with optional filtering"""
        query = self.db.query(self.model)
        
        if filters:
            for field, value in filters.items():
                if hasattr(self.model, field):
                    query = query.filter(getattr(self.model, field) == value)
        
        return query.count()

    def exists(self, id: Any) -> bool:
        """Check if record exists by ID"""
        return self.db.query(self.model).filter(self.model.id == id).first() is not None

    def get_active(self, id: Any) -> Optional[ModelType]:
        """Get active record by ID"""
        return self.db.query(self.model).filter(
            self.model.id == id,
            self.model.is_active == True
        ).first()

    def get_active_multi(
        self,
        *,
        skip: int = 0,
        limit: int = 100,
        filters: Optional[Dict[str, Any]] = None
    ) -> List[ModelType]:
        """Get multiple active records"""
        query = self.db.query(self.model).filter(self.model.is_active == True)
        
        if filters:
            for field, value in filters.items():
                if hasattr(self.model, field):
                    query = query.filter(getattr(self.model, field) == value)
        
        return query.offset(skip).limit(limit).all()

    def search(
        self,
        search_term: str,
        search_fields: List[str],
        *,
        skip: int = 0,
        limit: int = 100
    ) -> List[ModelType]:
        """Search records by multiple fields"""
        query = self.db.query(self.model)
        
        # Build search conditions
        conditions = []
        for field in search_fields:
            if hasattr(self.model, field):
                field_attr = getattr(self.model, field)
                conditions.append(field_attr.ilike(f"%{search_term}%"))
        
        if conditions:
            from sqlalchemy import or_
            query = query.filter(or_(*conditions))
        
        return query.offset(skip).limit(limit).all()

    def bulk_create(self, *, obj_in_list: List[CreateSchemaType]) -> List[ModelType]:
        """Create multiple records in bulk"""
        db_objs = []
        for obj_in in obj_in_list:
            obj_in_data = obj_in.dict()
            db_obj = self.model(**obj_in_data)
            db_objs.append(db_obj)
        
        self.db.add_all(db_objs)
        self.db.commit()
        
        for db_obj in db_objs:
            self.db.refresh(db_obj)
        
        return db_objs

    def bulk_update(
        self,
        *,
        updates: List[Dict[str, Any]]
    ) -> List[ModelType]:
        """Update multiple records in bulk"""
        updated_objs = []
        
        for update_data in updates:
            if 'id' not in update_data:
                continue
            
            obj_id = update_data.pop('id')
            db_obj = self.get(obj_id)
            
            if db_obj:
                for field, value in update_data.items():
                    if hasattr(db_obj, field):
                        setattr(db_obj, field, value)
                
                updated_objs.append(db_obj)
        
        if updated_objs:
            self.db.add_all(updated_objs)
            self.db.commit()
            
            for db_obj in updated_objs:
                self.db.refresh(db_obj)
        
        return updated_objs