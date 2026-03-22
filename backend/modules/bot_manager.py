import asyncio
import logging
from typing import List, Dict, Any, Optional
from datetime import datetime

from backend.models.base import SessionLocal, Bot, SourceChannel, DestinationChannel
from backend.modules.telegram_client import TelegramValidator

logger = logging.getLogger(__name__)

class BotManager:
    """Manager for bot and channel operations"""
    
    def __init__(self):
        # Don't create a persistent session - create per operation
        pass
    
    def _get_db(self):
        """Get a new database session"""
        return SessionLocal()
    
    def add_bot(self, token: str, name: str = None) -> Dict:
        """Add a new bot token to the system"""
        db = self._get_db()
        try:
            # Check if bot already exists
            existing = db.query(Bot).filter(Bot.token == token).first()
            if existing:
                return {
                    'success': False,
                    'error': 'Bot with this token already exists',
                    'bot_id': existing.id
                }
            
            # Create bot record
            bot = Bot(
                token=token,
                name=name,
                validation_status='pending',
                created_at=datetime.utcnow()
            )
            db.add(bot)
            db.commit()
            db.refresh(bot)
            
            # Validate asynchronously
            asyncio.create_task(self._validate_bot_async(bot.id))
            
            return {
                'success': True,
                'bot_id': bot.id,
                'message': 'Bot added successfully. Validation in progress.'
            }
        except Exception as e:
            db.rollback()
            logger.error(f"Error adding bot: {e}")
            return {'success': False, 'error': str(e)}
        finally:
            db.close()
    
    async def _validate_bot_async(self, bot_id: int):
        """Async validation of bot token"""
        db = SessionLocal()
        try:
            bot = db.query(Bot).filter(Bot.id == bot_id).first()
            if not bot:
                return
            
            result = await TelegramValidator.validate_bot(bot.token)
            
            bot.last_checked = datetime.utcnow()
            if result['is_valid']:
                bot.validation_status = 'valid'
                bot.name = bot.name or result.get('username', 'Unknown Bot')
            else:
                bot.validation_status = 'invalid'
                bot.validation_error = result.get('error', 'Unknown error')
            
            db.commit()
            logger.info(f"Bot {bot_id} validation completed: {bot.validation_status}")
            
        except Exception as e:
            logger.error(f"Error validating bot {bot_id}: {e}")
            bot = db.query(Bot).filter(Bot.id == bot_id).first()
            if bot:
                bot.validation_status = 'error'
                bot.validation_error = str(e)
                db.commit()
        finally:
            db.close()
    
    def get_bots(self, active_only: bool = False) -> List[Dict]:
        """Get all bots with their status"""
        db = self._get_db()
        try:
            query = db.query(Bot)
            if active_only:
                query = query.filter(Bot.is_active == True)
            
            bots = query.all()
            return [self._bot_to_dict(bot) for bot in bots]
        finally:
            db.close()
    
    def _bot_to_dict(self, bot: Bot) -> Dict:
        """Convert Bot model to dictionary"""
        return {
            'id': bot.id,
            'token': bot.token[:10] + '...' if bot.token else '',
            'name': bot.name,
            'is_active': bot.is_active,
            'validation_status': bot.validation_status,
            'validation_error': bot.validation_error,
            'created_at': bot.created_at.isoformat() if bot.created_at else None,
            'last_checked': bot.last_checked.isoformat() if bot.last_checked else None,
            'source_channels_count': len(bot.source_channels) if bot.source_channels else 0,
            'destination_channels_count': len(bot.destination_channels) if bot.destination_channels else 0
        }
    
    def add_source_channel(self, bot_id: int, channel_id: str) -> Dict:
        """Add a source channel for a bot"""
        db = self._get_db()
        try:
            bot = db.query(Bot).filter(Bot.id == bot_id).first()
            if not bot:
                return {'success': False, 'error': 'Bot not found'}
            
            if bot.validation_status != 'valid':
                return {'success': False, 'error': 'Bot token is not valid'}
            
            # Check if channel already exists for this bot
            existing = db.query(SourceChannel).filter(
                SourceChannel.bot_id == bot_id,
                SourceChannel.channel_id == channel_id
            ).first()
            
            if existing:
                return {
                    'success': False,
                    'error': 'Source channel already exists for this bot',
                    'channel_id': existing.id
                }
            
            # Create channel record
            channel = SourceChannel(
                bot_id=bot_id,
                channel_id=channel_id,
                verification_status='pending',
                created_at=datetime.utcnow()
            )
            db.add(channel)
            db.commit()
            db.refresh(channel)
            
            # Validate asynchronously
            asyncio.create_task(self._validate_source_channel_async(channel.id))
            
            return {
                'success': True,
                'channel_id': channel.id,
                'message': 'Source channel added. Verification in progress.'
            }
        except Exception as e:
            db.rollback()
            logger.error(f"Error adding source channel: {e}")
            return {'success': False, 'error': str(e)}
        finally:
            db.close()
    
    async def _validate_source_channel_async(self, channel_id: int):
        """Async validation of source channel"""
        db = SessionLocal()
        try:
            channel = db.query(SourceChannel).filter(SourceChannel.id == channel_id).first()
            if not channel:
                return
            
            bot = db.query(Bot).filter(Bot.id == channel.bot_id).first()
            if not bot:
                return
            
            result = await TelegramValidator.validate_source_channel(bot.token, channel.channel_id)
            
            channel.verification_status = 'valid' if result['is_valid'] else 'invalid'
            channel.verification_error = result.get('error')
            
            if result.get('channel_info'):
                channel.username = result['channel_info'].get('username')
                channel.title = result['channel_info'].get('title')
            
            db.commit()
            logger.info(f"Source channel {channel_id} verification completed: {channel.verification_status}")
            
        except Exception as e:
            logger.error(f"Error validating source channel {channel_id}: {e}")
            channel = db.query(SourceChannel).filter(SourceChannel.id == channel_id).first()
            if channel:
                channel.verification_status = 'error'
                channel.verification_error = str(e)
                db.commit()
        finally:
            db.close()
    
    def add_destination_channel(self, bot_id: int, channel_id: str, priority: int = 1) -> Dict:
        """Add a destination channel for a bot"""
        bot = self.db.query(Bot).filter(Bot.id == bot_id).first()
        if not bot:
            return {'success': False, 'error': 'Bot not found'}
        
        if bot.validation_status != 'valid':
            return {'success': False, 'error': 'Bot token is not valid'}
        
        # Check if channel already exists for this bot
        existing = self.db.query(DestinationChannel).filter(
            DestinationChannel.bot_id == bot_id,
            DestinationChannel.channel_id == channel_id
        ).first()
        
        if existing:
            return {
                'success': False,
                'error': 'Destination channel already exists for this bot',
                'channel_id': existing.id
            }
        
        # Create channel record
        channel = DestinationChannel(
            bot_id=bot_id,
            channel_id=channel_id,
            priority=priority,
            verification_status='pending',
            created_at=datetime.utcnow()
        )
        self.db.add(channel)
        self.db.commit()
        self.db.refresh(channel)
        
        # Validate asynchronously
        asyncio.create_task(self._validate_destination_channel_async(channel.id))
        
        return {
            'success': True,
            'channel_id': channel.id,
            'message': 'Destination channel added. Verification in progress.'
        }
    
    async def _validate_destination_channel_async(self, channel_id: int):
        """Async validation of destination channel"""
        db = SessionLocal()
        try:
            channel = db.query(DestinationChannel).filter(DestinationChannel.id == channel_id).first()
            if not channel:
                return
            
            bot = db.query(Bot).filter(Bot.id == channel.bot_id).first()
            if not bot:
                return
            
            result = await TelegramValidator.validate_destination_channel(bot.token, channel.channel_id)
            
            channel.verification_status = 'valid' if result['is_valid'] else 'invalid'
            channel.verification_error = result.get('error')
            channel.is_enabled = result['is_valid']  # Enable if valid
            
            if result.get('channel_info'):
                channel.username = result['channel_info'].get('username')
                channel.title = result['channel_info'].get('title')
            
            db.commit()
            logger.info(f"Destination channel {channel_id} verification completed: {channel.verification_status}")
            
        except Exception as e:
            logger.error(f"Error validating destination channel {channel_id}: {e}")
            channel = db.query(DestinationChannel).filter(DestinationChannel.id == channel_id).first()
            if channel:
                channel.verification_status = 'error'
                channel.verification_error = str(e)
                db.commit()
        finally:
            db.close()
    
    def get_source_channels(self, bot_id: Optional[int] = None) -> List[Dict]:
        """Get all source channels, optionally filtered by bot"""
        db = self._get_db()
        try:
            query = db.query(SourceChannel)
            if bot_id:
                query = query.filter(SourceChannel.bot_id == bot_id)
            
            channels = query.all()
            return [self._source_channel_to_dict(ch) for ch in channels]
        finally:
            db.close()
    
    def _source_channel_to_dict(self, channel: SourceChannel) -> Dict:
        """Convert SourceChannel model to dictionary"""
        return {
            'id': channel.id,
            'bot_id': channel.bot_id,
            'channel_id': channel.channel_id,
            'username': channel.username,
            'title': channel.title,
            'is_active': channel.is_active,
            'verification_status': channel.verification_status,
            'verification_error': channel.verification_error,
            'last_scraped': channel.last_scraped.isoformat() if channel.last_scraped else None,
            'total_messages': channel.total_messages,
            'created_at': channel.created_at.isoformat() if channel.created_at else None
        }
    
    def get_destination_channels(self, bot_id: Optional[int] = None, enabled_only: bool = False) -> List[Dict]:
        """Get all destination channels, optionally filtered by bot"""
        db = self._get_db()
        try:
            query = db.query(DestinationChannel)
            if bot_id:
                query = query.filter(DestinationChannel.bot_id == bot_id)
            if enabled_only:
                query = query.filter(DestinationChannel.is_enabled == True)
            
            channels = query.all()
            return [self._destination_channel_to_dict(ch) for ch in channels]
        finally:
            db.close()
    
    def _destination_channel_to_dict(self, channel: DestinationChannel) -> Dict:
        """Convert DestinationChannel model to dictionary"""
        return {
            'id': channel.id,
            'bot_id': channel.bot_id,
            'channel_id': channel.channel_id,
            'username': channel.username,
            'title': channel.title,
            'is_enabled': channel.is_enabled,
            'priority': channel.priority,
            'verification_status': channel.verification_status,
            'verification_error': channel.verification_error,
            'last_posted': channel.last_posted.isoformat() if channel.last_posted else None,
            'total_posts': channel.total_posts,
            'failed_posts': channel.failed_posts,
            'created_at': channel.created_at.isoformat() if channel.created_at else None
        }
    
    def toggle_bot(self, bot_id: int, active: bool) -> Dict:
        """Enable or disable a bot"""
        db = self._get_db()
        try:
            bot = db.query(Bot).filter(Bot.id == bot_id).first()
            if not bot:
                return {'success': False, 'error': 'Bot not found'}
            
            bot.is_active = active
            db.commit()
            
            return {
                'success': True,
                'message': f"Bot {'enabled' if active else 'disabled'} successfully"
            }
        except Exception as e:
            db.rollback()
            logger.error(f"Error toggling bot: {e}")
            return {'success': False, 'error': str(e)}
        finally:
            db.close()
    
    def toggle_source_channel(self, channel_id: int, active: bool) -> Dict:
        """Enable or disable a source channel"""
        db = self._get_db()
        try:
            channel = db.query(SourceChannel).filter(SourceChannel.id == channel_id).first()
            if not channel:
                return {'success': False, 'error': 'Source channel not found'}
            
            channel.is_active = active
            db.commit()
            
            return {
                'success': True,
                'message': f"Source channel {'enabled' if active else 'disabled'} successfully"
            }
        except Exception as e:
            db.rollback()
            logger.error(f"Error toggling source channel: {e}")
            return {'success': False, 'error': str(e)}
        finally:
            db.close()
    
    def toggle_destination_channel(self, channel_id: int, enabled: bool) -> Dict:
        """Enable or disable a destination channel"""
        db = self._get_db()
        try:
            channel = db.query(DestinationChannel).filter(DestinationChannel.id == channel_id).first()
            if not channel:
                return {'success': False, 'error': 'Destination channel not found'}
            
            channel.is_enabled = enabled
            db.commit()
            
            return {
                'success': True,
                'message': f"Destination channel {'enabled' if enabled else 'disabled'} successfully"
            }
        except Exception as e:
            db.rollback()
            logger.error(f"Error toggling destination channel: {e}")
            return {'success': False, 'error': str(e)}
        finally:
            db.close()
    
    def delete_bot(self, bot_id: int) -> Dict:
        """Delete a bot and all associated channels"""
        db = self._get_db()
        try:
            bot = db.query(Bot).filter(Bot.id == bot_id).first()
            if not bot:
                return {'success': False, 'error': 'Bot not found'}
            
            # Delete associated channels (cascade would be better with proper foreign keys)
            db.query(SourceChannel).filter(SourceChannel.bot_id == bot_id).delete()
            db.query(DestinationChannel).filter(DestinationChannel.bot_id == bot_id).delete()
            db.delete(bot)
            db.commit()
            
            return {'success': True, 'message': 'Bot deleted successfully'}
        except Exception as e:
            db.rollback()
            logger.error(f"Error deleting bot: {e}")
            return {'success': False, 'error': str(e)}
        finally:
            db.close()
    
    def delete_source_channel(self, channel_id: int) -> Dict:
        """Delete a source channel"""
        db = self._get_db()
        try:
            channel = db.query(SourceChannel).filter(SourceChannel.id == channel_id).first()
            if not channel:
                return {'success': False, 'error': 'Source channel not found'}
            
            db.delete(channel)
            db.commit()
            
            return {'success': True, 'message': 'Source channel deleted successfully'}
        except Exception as e:
            db.rollback()
            logger.error(f"Error deleting source channel: {e}")
            return {'success': False, 'error': str(e)}
        finally:
            db.close()
    
    def delete_destination_channel(self, channel_id: int) -> Dict:
        """Delete a destination channel"""
        db = self._get_db()
        try:
            channel = db.query(DestinationChannel).filter(DestinationChannel.id == channel_id).first()
            if not channel:
                return {'success': False, 'error': 'Destination channel not found'}
            
            db.delete(channel)
            db.commit()
            
            return {'success': True, 'message': 'Destination channel deleted successfully'}
        except Exception as e:
            db.rollback()
            logger.error(f"Error deleting destination channel: {e}")
            return {'success': False, 'error': str(e)}
        finally:
            db.close()