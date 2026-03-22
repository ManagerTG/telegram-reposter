import asyncio
import logging
import hashlib
import os
from typing import List, Dict, Any, Optional
from datetime import datetime
from sqlalchemy import func
from telethon import TelegramClient, errors
from telethon.sessions import StringSession
from telethon.tl.types import (
    MessageMediaPhoto, MessageMediaDocument, MessageMediaWebPage,
    MessageMediaGeo, MessageMediaContact, MessageMediaPoll,
    MessageMediaDice, MessageMediaGame, MessageMediaInvoice,
    MessageMediaVenue, MessageMediaUnsupported
)

from backend.models.base import SessionLocal, Bot, SourceChannel, Message
from backend.config import Config

logger = logging.getLogger(__name__)


class MessageScraper:
    """Scrapes messages from source channels using Telethon (MTProto)"""
    
    def __init__(self):
        # Don't create a persistent session - create per operation
        self.active_scrapers = {}
        self._telethon_client = None
        self._client_lock = asyncio.Lock()
    
    def _get_db(self):
        """Get a new database session"""
        return SessionLocal()
    
    async def _get_telethon_client(self) -> TelegramClient:
        """Get or create Telethon client with StringSession support"""
        async with self._client_lock:
            if self._telethon_client is not None:
                # Check if client is still connected
                if self._telethon_client.is_connected():
                    return self._telethon_client
                else:
                    # Clean up disconnected client
                    try:
                        await self._telethon_client.disconnect()
                    except Exception:
                        pass
                    self._telethon_client = None
            
            api_id = Config.TELETHON_API_ID
            api_hash = Config.TELETHON_API_HASH
            session_string = Config.TELETHON_SESSION_STRING
            session_name = Config.TELETHON_SESSION_NAME
            
            if not api_id or not api_hash:
                raise ValueError(
                    "TELETHON_API_ID and TELETHON_API_HASH must be set in config. "
                    "Get them from https://my.telegram.org"
                )
            
            # Use StringSession if available (production), otherwise use file session
            if session_string:
                logger.info("Using StringSession for Telethon client")
                session = StringSession(session_string)
            else:
                # Create session directory if it doesn't exist
                session_dir = os.path.join(Config.DATA_DIR, "sessions")
                os.makedirs(session_dir, exist_ok=True)
                session_path = os.path.join(session_dir, session_name)
                logger.info(f"Using file session: {session_path}")
                session = session_path
            
            self._telethon_client = TelegramClient(
                session,
                api_id=int(api_id),
                api_hash=api_hash
            )
            
            # Connect to Telegram
            await self._telethon_client.connect()
            
            # Check authorization
            if not await self._telethon_client.is_user_authorized():
                raise ValueError(
                    "Telethon client not authorized. Please run the authorization script first."
                )
            
            logger.info("Telethon client connected and authorized")
            return self._telethon_client
    
    async def get_session_string(self) -> str:
        """Get the current session as a string for storage"""
        client = await self._get_telethon_client()
        return client.session.save()
    
    async def scrape_channel(self, channel_id: int, limit: int = 1000, resume: bool = True) -> Dict:
        """
        Scrape messages from a source channel using Telethon (MTProto).
        
        Args:
            channel_id: Database ID of the source channel
            limit: Maximum number of messages to scrape
            resume: If True, resume from last scraped message
        
        Returns:
            Dict with scraping results
        """
        db = self._get_db()
        try:
            channel = db.query(SourceChannel).filter(SourceChannel.id == channel_id).first()
            if not channel:
                return {'success': False, 'error': 'Channel not found'}
            
            if not channel.is_active:
                return {'success': False, 'error': 'Channel is not active'}
            
            if channel.verification_status != 'valid':
                return {'success': False, 'error': 'Channel is not verified'}
            
            bot = db.query(Bot).filter(Bot.id == channel.bot_id).first()
            if not bot or not bot.is_active:
                return {'success': False, 'error': 'Bot is not active'}
            
            logger.info(f"Starting scrape for channel {channel_id} ({channel.channel_id})")
            
            # Get Telethon client
            client = await self._get_telethon_client()
            
            # Get the Telegram entity for the channel
            try:
                entity = await client.get_entity(channel.channel_id)
            except errors.FloodWaitError as e:
                logger.warning(f"FloodWait error when accessing channel: {e.seconds}s")
                return {
                    'success': False,
                    'error': f'FloodWait: Need to wait {e.seconds} seconds',
                    'channel_id': channel_id,
                    'retry_after': e.seconds
                }
            except Exception as e:
                logger.error(f"Failed to get channel entity: {e}")
                return {
                    'success': False,
                    'error': f'Failed to access channel: {str(e)}',
                    'channel_id': channel_id
                }
            
            # Determine starting point for resume
            min_id = 0
            if resume:
                # Get the last scraped message ID
                last_message = db.query(Message).filter(
                    Message.source_channel_id == channel_id
                ).order_by(Message.telegram_message_id.desc()).first()
                
                if last_message:
                    min_id = last_message.telegram_message_id
                    logger.info(f"Resuming from message ID {min_id}")
            
            # Scrape messages from oldest to newest
            scraped_count = 0
            duplicate_count = 0
            error_count = 0
            
            # Iterate through messages
            # We use iter_messages with reverse=True to get oldest first
            # and min_id to resume from last scraped message
            try:
                async for message in client.iter_messages(
                    entity,
                    limit=limit,
                    min_id=min_id,
                    reverse=True  # Get oldest messages first
                ):
                    try:
                        # Process the message
                        success = await self._process_telethon_message(
                            message, channel_id, bot.id
                        )
                        
                        if success:
                            scraped_count += 1
                            logger.debug(f"Scraped message {message.id}")
                        else:
                            duplicate_count += 1
                            logger.debug(f"Duplicate message {message.id}")
                        
                        # Small delay to avoid rate limiting
                        await asyncio.sleep(0.1)
                        
                    except Exception as e:
                        error_count += 1
                        logger.error(f"Error processing message {message.id}: {e}")
                        continue
                        
            except errors.FloodWaitError as e:
                logger.warning(f"FloodWait error during scraping: {e.seconds}s")
                return {
                    'success': False,
                    'error': f'FloodWait: Need to wait {e.seconds} seconds',
                    'channel_id': channel_id,
                    'scraped_count': scraped_count,
                    'duplicate_count': duplicate_count,
                    'error_count': error_count,
                    'retry_after': e.seconds
                }
            except Exception as e:
                logger.error(f"Error during message iteration: {e}")
                return {
                    'success': False,
                    'error': f'Error during scraping: {str(e)}',
                    'channel_id': channel_id,
                    'scraped_count': scraped_count,
                    'duplicate_count': duplicate_count,
                    'error_count': error_count
                }
            
            # Update channel's last scraped timestamp
            channel.last_scraped = datetime.utcnow()
            db.commit()
            
            logger.info(
                f"Scraping complete for channel {channel_id}: "
                f"{scraped_count} new, {duplicate_count} duplicates, {error_count} errors"
            )
            
            return {
                'success': True,
                'channel_id': channel_id,
                'scraped_count': scraped_count,
                'duplicate_count': duplicate_count,
                'error_count': error_count,
                'last_scraped': channel.last_scraped.isoformat()
            }
                
        except Exception as e:
            logger.error(f"Scraping failed for channel {channel_id}: {e}")
            return {
                'success': False,
                'error': str(e),
                'channel_id': channel_id
            }
        finally:
            db.close()
    
    async def _process_telethon_message(self, message, channel_id: int, bot_id: int) -> bool:
        """
        Process a single Telethon message and store it in database.
        
        Args:
            message: Telethon Message object
            channel_id: Database ID of the source channel
            bot_id: Database ID of the bot
        
        Returns:
            True if message was stored, False if duplicate
        """
        db = self._get_db()
        try:
            # Check for duplicate by telegram_message_id
            existing = db.query(Message).filter(
                Message.source_channel_id == channel_id,
                Message.telegram_message_id == message.id
            ).first()
            
            if existing:
                return False
            
            # Determine message type and extract media info
            message_type = 'text'
            media_file_id = None
            media_unique_id = None
            caption = None
            
            if message.media:
                if isinstance(message.media, MessageMediaPhoto):
                    message_type = 'photo'
                    # For photos, we use the photo ID as unique identifier
                    if hasattr(message.media, 'photo'):
                        media_file_id = str(message.media.photo.id)
                        media_unique_id = str(message.media.photo.id)
                elif isinstance(message.media, MessageMediaDocument):
                    message_type = 'document'
                    if hasattr(message.media, 'document'):
                        media_file_id = str(message.media.document.id)
                        media_unique_id = str(message.media.document.id)
                elif isinstance(message.media, MessageMediaWebPage):
                    message_type = 'webpage'
                elif isinstance(message.media, MessageMediaGeo):
                    message_type = 'geo'
                elif isinstance(message.media, MessageMediaContact):
                    message_type = 'contact'
                elif isinstance(message.media, MessageMediaPoll):
                    message_type = 'poll'
                elif isinstance(message.media, MessageMediaDice):
                    message_type = 'dice'
                elif isinstance(message.media, MessageMediaGame):
                    message_type = 'game'
                elif isinstance(message.media, MessageMediaInvoice):
                    message_type = 'invoice'
                elif isinstance(message.media, MessageMediaVenue):
                    message_type = 'venue'
                elif isinstance(message.media, MessageMediaUnsupported):
                    message_type = 'unsupported'
                
                # Extract caption if available
                caption = message.message if message.message else None
            
            # Extract content (text or caption)
            content = message.message if message.message else ''
            
            # Generate content hash for duplicate detection
            content_hash = self._generate_content_hash(
                content, media_file_id, media_unique_id
            )
            
            # Parse timestamp
            timestamp = message.date
            
            # Create message record
            message_record = Message(
                bot_id=bot_id,
                source_channel_id=channel_id,
                telegram_message_id=message.id,
                message_type=message_type,
                content=content,
                media_file_id=media_file_id,
                media_unique_id=media_unique_id,
                caption=caption,
                timestamp=timestamp,
                content_hash=content_hash,
                scraped_at=datetime.utcnow()
            )
            
            db.add(message_record)
            db.commit()
            
            return True
        except Exception as e:
            db.rollback()
            logger.error(f"Error processing message: {e}")
            return False
        finally:
            db.close()
    
    def _generate_content_hash(self, content: str, media_file_id: str, media_unique_id: str) -> str:
        """Generate a hash for duplicate detection"""
        hash_input = f"{content}|{media_file_id}|{media_unique_id}"
        return hashlib.sha256(hash_input.encode()).hexdigest()
    
    def get_channel_stats(self, channel_id: int) -> Dict:
        """Get scraping statistics for a channel"""
        db = self._get_db()
        try:
            channel = db.query(SourceChannel).filter(SourceChannel.id == channel_id).first()
            if not channel:
                return {'error': 'Channel not found'}
            
            total_messages = db.query(Message).filter(
                Message.source_channel_id == channel_id
            ).count()
            
            message_types = db.query(
                Message.message_type,
                func.count(Message.id).label('count')
            ).filter(
                Message.source_channel_id == channel_id
            ).group_by(Message.message_type).all()
            
            return {
                'channel_id': channel_id,
                'channel_name': channel.title or channel.channel_id,
                'total_messages': total_messages,
                'last_scraped': channel.last_scraped.isoformat() if channel.last_scraped else None,
                'message_types': {mt[0]: mt[1] for mt in message_types},
                'is_active': channel.is_active,
                'verification_status': channel.verification_status
            }
        finally:
            db.close()
    
    async def scrape_all_active_channels(self, limit_per_channel: int = 500) -> Dict:
        """Scrape all active source channels"""
        db = self._get_db()
        try:
            active_channels = db.query(SourceChannel).filter(
                SourceChannel.is_active == True,
                SourceChannel.verification_status == 'valid'
            ).all()
        finally:
            db.close()
        
        results = []
        total_scraped = 0
        total_duplicates = 0
        total_errors = 0
        
        for channel in active_channels:
            result = await self.scrape_channel(channel.id, limit=limit_per_channel)
            results.append({
                'channel_id': channel.id,
                'channel_name': channel.title or channel.channel_id,
                'success': result.get('success', False),
                'scraped_count': result.get('scraped_count', 0),
                'duplicate_count': result.get('duplicate_count', 0),
                'error_count': result.get('error_count', 0)
            })
            
            if result.get('success'):
                total_scraped += result.get('scraped_count', 0)
                total_duplicates += result.get('duplicate_count', 0)
                total_errors += result.get('error_count', 0)
            
            # Small delay between channels
            await asyncio.sleep(1)
        
        return {
            'success': True,
            'total_channels': len(active_channels),
            'total_scraped': total_scraped,
            'total_duplicates': total_duplicates,
            'total_errors': total_errors,
            'results': results
        }
    
    def get_unsent_messages(self, channel_id: int, limit: int = 100) -> List[Dict]:
        """Get messages that haven't been queued for posting yet"""
        db = self._get_db()
        try:
            # This is a simplified version - in a real implementation,
            # you'd join with the queue table to find messages not in queue
            messages = db.query(Message).filter(
                Message.source_channel_id == channel_id
            ).order_by(Message.timestamp.asc()).limit(limit).all()
            
            return [self._message_to_dict(msg) for msg in messages]
        finally:
            db.close()
    
    def _message_to_dict(self, message: Message) -> Dict:
        """Convert Message model to dictionary"""
        return {
            'id': message.id,
            'telegram_message_id': message.telegram_message_id,
            'message_type': message.message_type,
            'content_preview': (message.content or message.caption or '')[:100] + '...',
            'timestamp': message.timestamp.isoformat() if message.timestamp else None,
            'has_media': bool(message.media_file_id),
            'content_hash': message.content_hash
        }
    
    async def close(self):
        """Close the Telethon client"""
        async with self._client_lock:
            if self._telethon_client:
                try:
                    await self._telethon_client.disconnect()
                    logger.info("Telethon client disconnected")
                except Exception as e:
                    logger.error(f"Error disconnecting Telethon client: {e}")
                finally:
                    self._telethon_client = None


class ScraperScheduler:
    """Schedules periodic scraping of channels"""
    
    def __init__(self, scraper: MessageScraper):
        self.scraper = scraper
        self.scheduled_tasks = {}
        
    async def schedule_channel(self, channel_id: int, interval_hours: int = 24):
        """Schedule periodic scraping for a channel"""
        if channel_id in self.scheduled_tasks:
            self.cancel_channel(channel_id)
        
        async def scrape_task():
            while True:
                try:
                    await self.scraper.scrape_channel(channel_id, limit=100)
                except Exception as e:
                    logger.error(f"Scheduled scraping failed for channel {channel_id}: {e}")
                
                await asyncio.sleep(interval_hours * 3600)
        
        task = asyncio.create_task(scrape_task())
        self.scheduled_tasks[channel_id] = task
        
        logger.info(f"Scheduled scraping for channel {channel_id} every {interval_hours} hours")
    
    def cancel_channel(self, channel_id: int):
        """Cancel scheduled scraping for a channel"""
        if channel_id in self.scheduled_tasks:
            self.scheduled_tasks[channel_id].cancel()
            del self.scheduled_tasks[channel_id]
            logger.info(f"Cancelled scraping for channel {channel_id}")
    
    def cancel_all(self):
        """Cancel all scheduled scraping tasks"""
        for channel_id, task in self.scheduled_tasks.items():
            task.cancel()
        self.scheduled_tasks.clear()
        logger.info("Cancelled all scraping tasks")
