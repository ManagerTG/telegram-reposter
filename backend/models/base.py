from sqlalchemy import create_engine, Column, Integer, String, Boolean, DateTime, Text, JSON, ForeignKey, Float
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker, relationship
from datetime import datetime
import json

Base = declarative_base()

class Bot(Base):
    __tablename__ = 'bots'
    
    id = Column(Integer, primary_key=True)
    token = Column(String(255), unique=True, nullable=False)
    name = Column(String(100))
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    last_checked = Column(DateTime)
    validation_status = Column(String(50), default='pending')  # pending, valid, invalid
    validation_error = Column(Text)
    
    # Relationships
    source_channels = relationship("SourceChannel", back_populates="bot")
    destination_channels = relationship("DestinationChannel", back_populates="bot")
    messages = relationship("Message", back_populates="bot")

class SourceChannel(Base):
    __tablename__ = 'source_channels'
    
    id = Column(Integer, primary_key=True)
    bot_id = Column(Integer, ForeignKey('bots.id'), nullable=False)
    channel_id = Column(String(255), nullable=False)
    username = Column(String(255))
    title = Column(String(255))
    is_active = Column(Boolean, default=True)
    last_scraped = Column(DateTime)
    total_messages = Column(Integer, default=0)
    verification_status = Column(String(50), default='pending')
    verification_error = Column(Text)
    created_at = Column(DateTime, default=datetime.utcnow)
    
    # Relationships
    bot = relationship("Bot", back_populates="source_channels")
    messages = relationship("Message", back_populates="source_channel")

class DestinationChannel(Base):
    __tablename__ = 'destination_channels'
    
    id = Column(Integer, primary_key=True)
    bot_id = Column(Integer, ForeignKey('bots.id'), nullable=False)
    channel_id = Column(String(255), nullable=False)
    username = Column(String(255))
    title = Column(String(255))
    is_enabled = Column(Boolean, default=True)
    priority = Column(Integer, default=1)
    verification_status = Column(String(50), default='pending')
    verification_error = Column(Text)
    last_posted = Column(DateTime)
    total_posts = Column(Integer, default=0)
    failed_posts = Column(Integer, default=0)
    created_at = Column(DateTime, default=datetime.utcnow)
    
    # Relationships
    bot = relationship("Bot", back_populates="destination_channels")
    queue_items = relationship("QueueItem", back_populates="destination_channel")

class Message(Base):
    __tablename__ = 'messages'
    
    id = Column(Integer, primary_key=True)
    bot_id = Column(Integer, ForeignKey('bots.id'), nullable=False)
    source_channel_id = Column(Integer, ForeignKey('source_channels.id'), nullable=False)
    telegram_message_id = Column(Integer, nullable=False)
    message_type = Column(String(50))  # text, photo, video, document, etc.
    content = Column(Text)
    media_file_id = Column(String(255))
    media_unique_id = Column(String(255))
    caption = Column(Text)
    timestamp = Column(DateTime)
    scraped_at = Column(DateTime, default=datetime.utcnow)
    content_hash = Column(String(64))
    
    # Relationships
    bot = relationship("Bot", back_populates="messages")
    source_channel = relationship("SourceChannel", back_populates="messages")
    queue_items = relationship("QueueItem", back_populates="message")

class QueueItem(Base):
    __tablename__ = 'queue_items'
    
    id = Column(Integer, primary_key=True)
    message_id = Column(Integer, ForeignKey('messages.id'), nullable=False)
    destination_channel_id = Column(Integer, ForeignKey('destination_channels.id'), nullable=False)
    state = Column(String(50), default='pending')  # pending, processing, posted, failed, retrying, skipped
    priority = Column(Integer, default=1)
    scheduled_time = Column(DateTime)
    posted_at = Column(DateTime)
    attempts = Column(Integer, default=0)
    max_attempts = Column(Integer, default=3)
    last_error = Column(Text)
    retry_delay = Column(Integer)  # seconds
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationships
    message = relationship("Message", back_populates="queue_items")
    destination_channel = relationship("DestinationChannel", back_populates="queue_items")

class LogEntry(Base):
    __tablename__ = 'log_entries'
    
    id = Column(Integer, primary_key=True)
    level = Column(String(20))  # info, warning, error, debug
    component = Column(String(50))  # scraper, scheduler, api, etc.
    message = Column(Text)
    details = Column(JSON)
    timestamp = Column(DateTime, default=datetime.utcnow)

class Setting(Base):
    __tablename__ = 'settings'
    
    id = Column(Integer, primary_key=True)
    key = Column(String(100), unique=True, nullable=False)
    value = Column(Text)
    value_type = Column(String(20), default='string')  # string, integer, boolean, json
    
    @property
    def typed_value(self):
        if self.value_type == 'integer':
            return int(self.value)
        elif self.value_type == 'boolean':
            return self.value.lower() == 'true'
        elif self.value_type == 'json':
            return json.loads(self.value)
        else:
            return self.value

# Database engine and session
from backend.config import Config

# Create engine with PostgreSQL-compatible settings
# For Railway PostgreSQL, the DATABASE_URL will be provided automatically
engine = create_engine(
    Config.DATABASE_URL,
    pool_pre_ping=True,  # Verify connections before using
    pool_recycle=3600,   # Recycle connections after 1 hour
    echo=False           # Set to True for SQL query logging in development
)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

def init_db():
    """Initialize database tables"""
    Base.metadata.create_all(bind=engine)