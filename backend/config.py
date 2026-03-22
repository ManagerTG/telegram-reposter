import os
from dotenv import load_dotenv

load_dotenv()

class Config:
    # Flask
    SECRET_KEY = os.getenv("SECRET_KEY", "dev-secret-key-change-in-production")
    API_KEY = os.getenv("API_KEY", "default-api-key")
    
    # Database
    DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///data.db")
    
    # Telegram Bot API
    TELEGRAM_API_ID = os.getenv("TELEGRAM_API_ID")
    TELEGRAM_API_HASH = os.getenv("TELEGRAM_API_HASH")
    
    # Telethon (MTProto) for scraping
    TELETHON_API_ID = os.getenv("TELETHON_API_ID")
    TELETHON_API_HASH = os.getenv("TELETHON_API_HASH")
    TELETHON_PHONE = os.getenv("TELETHON_PHONE")
    TELETHON_SESSION_STRING = os.getenv("TELETHON_SESSION_STRING")  # StringSession for production
    TELETHON_SESSION_NAME = os.getenv("TELETHON_SESSION_NAME", "telegram_scraper")  # Fallback to file session
    
    # Rate limiting
    DEFAULT_POSTS_PER_HOUR = 20
    MIN_DELAY_SECONDS = 60  # 1 minute
    MAX_DELAY_SECONDS = 300  # 5 minutes
    JITTER_PERCENT = 0.2  # ±20%
    
    # Retry settings
    MAX_RETRIES = 3
    RETRY_BACKOFF_FACTOR = 2
    
    # Quiet hours (UTC)
    QUIET_HOURS_START = 0  # 12 AM UTC
    QUIET_HOURS_END = 7    # 7 AM UTC
    
    # Logging
    LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO")
    LOG_FILE = os.getenv("LOG_FILE", "logs/app.log")
    LOG_JSON = os.getenv("LOG_JSON", "false").lower() == "true"  # Use JSON format for logs
    
    # Storage
    DATA_DIR = os.getenv("DATA_DIR", "./data")
    
    # Frontend
    FRONTEND_URL = os.getenv("FRONTEND_URL", "http://localhost:3000")
    
    # Background Worker
    WORKER_BASE_DELAY = float(os.getenv("WORKER_BASE_DELAY", "3.0"))  # Base delay between posts in seconds
    WORKER_MAX_DELAY = float(os.getenv("WORKER_MAX_DELAY", "60.0"))  # Maximum delay between posts in seconds
    WORKER_POLL_INTERVAL = float(os.getenv("WORKER_POLL_INTERVAL", "5.0"))  # Time between queue polls in seconds
    WORKER_BATCH_SIZE = int(os.getenv("WORKER_BATCH_SIZE", "10"))  # Maximum items to process per batch
    
    # Security
    ADMIN_TELEGRAM_IDS = list(map(int, os.getenv("ADMIN_TELEGRAM_IDS", "").split(","))) if os.getenv("ADMIN_TELEGRAM_IDS") else []