"""
Database models for RAGKit with message history and conversation management.
"""

from datetime import datetime
from typing import Optional, List
from sqlalchemy import create_engine, Column, Integer, String, Text, DateTime, ForeignKey, Boolean, Float
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker, relationship
from pydantic import BaseModel

Base = declarative_base()

# SQLAlchemy Models
class Conversation(Base):
    __tablename__ = "conversations"
    
    id = Column(Integer, primary_key=True, index=True)
    session_id = Column(String, unique=True, index=True)
    title = Column(String, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    is_active = Column(Boolean, default=True)
    
    messages = relationship("Message", back_populates="conversation", cascade="all, delete-orphan")

class Message(Base):
    __tablename__ = "messages"
    
    id = Column(Integer, primary_key=True, index=True)
    conversation_id = Column(Integer, ForeignKey("conversations.id"))
    role = Column(String)  # "user", "assistant", "system"
    content = Column(Text)
    timestamp = Column(DateTime, default=datetime.utcnow)
    tokens_used = Column(Integer, default=0)
    response_time_ms = Column(Float, default=0.0)
    sources_used = Column(Text, nullable=True)  # JSON string of source documents
    
    conversation = relationship("Conversation", back_populates="messages")

class Document(Base):
    __tablename__ = "documents"
    
    id = Column(Integer, primary_key=True, index=True)
    filename = Column(String, index=True)
    file_path = Column(String)
    file_size = Column(Integer)
    file_type = Column(String)
    uploaded_at = Column(DateTime, default=datetime.utcnow)
    last_processed = Column(DateTime, nullable=True)
    is_processed = Column(Boolean, default=False)
    chunk_count = Column(Integer, default=0)
    embedding_model = Column(String, nullable=True)

# Pydantic Models for API
class MessageCreate(BaseModel):
    role: str
    content: str
    conversation_id: Optional[int] = None

class MessageResponse(BaseModel):
    id: int
    role: str
    content: str
    timestamp: datetime
    tokens_used: int
    response_time_ms: float
    sources_used: Optional[str] = None

class ConversationCreate(BaseModel):
    session_id: str
    title: Optional[str] = None

class ConversationResponse(BaseModel):
    id: int
    session_id: str
    title: Optional[str]
    created_at: datetime
    updated_at: datetime
    message_count: int

class ChatRequest(BaseModel):
    message: str
    session_id: str
    conversation_id: Optional[int] = None
    use_history: bool = True
    top_k: int = 5

class ChatResponse(BaseModel):
    response: str
    conversation_id: int
    message_id: int
    sources: List[dict]
    tokens_used: int
    response_time_ms: float

# Database setup
def get_database_url():
    return "sqlite:///./ragkit.db"

def create_database():
    engine = create_engine(get_database_url())
    Base.metadata.create_all(bind=engine)
    return engine

def get_session():
    engine = create_database()
    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    return SessionLocal() 