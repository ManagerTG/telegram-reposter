import logging
import json
from typing import List, Dict, Any, Optional
from datetime import datetime, timedelta
from enum import Enum
import random

from sqlalchemy import func, and_, or_

from backend.models.base import SessionLocal, Message, DestinationChannel, QueueItem, Bot
from backend.config import Config

logger = logging.getLogger(__name__)

class QueueState(Enum):
    PENDING = 'pending'
    PROCESSING = 'processing'
    POSTED = 'posted'
    FAILED = 'failed'
    RETRYING = 'retrying'
    SKIPPED = 'skipped'

class QueueManager:
    """Manages the intelligent queue system"""
    
    def __init__(self):
        # Don't create a persistent session - create per operation
        pass
    
    def _get_db(self):
        """Get a new database session"""
        return SessionLocal()
    
    def add_to_queue(self, message_id: int, destination_channel_ids: List[int],
                    priority: int = 1) -> Dict:
        """Add a message to queue for multiple destination channels"""
        db = self._get_db()
        try:
            message = db.query(Message).filter(Message.id == message_id).first()
            if not message:
                return {'success': False, 'error': 'Message not found'}
            
            added_count = 0
            skipped_count = 0
            errors = []
            
            for channel_id in destination_channel_ids:
                channel = db.query(DestinationChannel).filter(
                    DestinationChannel.id == channel_id
                ).first()
                
                if not channel:
                    errors.append(f"Destination channel {channel_id} not found")
                    continue
                
                if not channel.is_enabled:
                    errors.append(f"Destination channel {channel_id} is disabled")
                    skipped_count += 1
                    continue
                
                if channel.verification_status != 'valid':
                    errors.append(f"Destination channel {channel_id} is not verified")
                    skipped_count += 1
                    continue
                
                # Check if already in queue
                existing = db.query(QueueItem).filter(
                    QueueItem.message_id == message_id,
                    QueueItem.destination_channel_id == channel_id
                ).first()
                
                if existing:
                    errors.append(f"Message already in queue for channel {channel_id}")
                    skipped_count += 1
                    continue
                
                # Create queue item
                queue_item = QueueItem(
                    message_id=message_id,
                    destination_channel_id=channel_id,
                    state=QueueState.PENDING.value,
                    priority=priority,
                    scheduled_time=self._calculate_scheduled_time(priority),
                    max_attempts=Config.MAX_RETRIES,
                    created_at=datetime.utcnow(),
                    updated_at=datetime.utcnow()
                )
                
                db.add(queue_item)
                added_count += 1
            
            db.commit()
            
            return {
                'success': True,
                'added_count': added_count,
                'skipped_count': skipped_count,
                'errors': errors,
                'message': f"Added {added_count} items to queue"
            }
        except Exception as e:
            db.rollback()
            logger.error(f"Error adding to queue: {e}")
            return {'success': False, 'error': str(e)}
        finally:
            db.close()
    
    def _calculate_scheduled_time(self, priority: int) -> datetime:
        """Calculate when the item should be scheduled based on priority"""
        base_delay = {
            1: timedelta(minutes=0),    # High priority - immediate
            2: timedelta(minutes=5),    # Medium priority
            3: timedelta(minutes=30),   # Low priority
        }.get(priority, timedelta(minutes=5))
        
        # Add some random jitter (±20%)
        jitter = random.uniform(-0.2, 0.2)
        jitter_delay = base_delay.total_seconds() * jitter
        
        return datetime.utcnow() + base_delay + timedelta(seconds=jitter_delay)
    
    def get_next_item(self, limit: int = 10) -> List[Dict]:
        """Get the next items ready for processing"""
        db = self._get_db()
        try:
            now = datetime.utcnow()
            
            items = db.query(QueueItem).filter(
                QueueItem.state.in_([QueueState.PENDING.value, QueueState.RETRYING.value]),
                QueueItem.scheduled_time <= now
            ).order_by(
                QueueItem.priority.asc(),
                QueueItem.scheduled_time.asc()
            ).limit(limit).all()
            
            return [self._queue_item_to_dict(item) for item in items]
        finally:
            db.close()
    
    def mark_processing(self, queue_item_id: int) -> bool:
        """Mark a queue item as being processed"""
        db = self._get_db()
        try:
            item = db.query(QueueItem).filter(QueueItem.id == queue_item_id).first()
            if not item:
                return False
            
            item.state = QueueState.PROCESSING.value
            item.updated_at = datetime.utcnow()
            db.commit()
            return True
        except Exception as e:
            db.rollback()
            logger.error(f"Error marking item as processing: {e}")
            return False
        finally:
            db.close()
    
    def mark_posted(self, queue_item_id: int, telegram_message_id: int = None) -> bool:
        """Mark a queue item as successfully posted"""
        db = self._get_db()
        try:
            item = db.query(QueueItem).filter(QueueItem.id == queue_item_id).first()
            if not item:
                return False
            
            item.state = QueueState.POSTED.value
            item.posted_at = datetime.utcnow()
            item.updated_at = datetime.utcnow()
            
            # Update destination channel stats
            channel = db.query(DestinationChannel).filter(
                DestinationChannel.id == item.destination_channel_id
            ).first()
            if channel:
                channel.last_posted = datetime.utcnow()
                channel.total_posts = (channel.total_posts or 0) + 1
            
            db.commit()
            return True
        except Exception as e:
            db.rollback()
            logger.error(f"Error marking item as posted: {e}")
            return False
        finally:
            db.close()
    
    def mark_failed(self, queue_item_id: int, error: str, retry: bool = True) -> bool:
        """Mark a queue item as failed, optionally schedule retry"""
        db = self._get_db()
        try:
            item = db.query(QueueItem).filter(QueueItem.id == queue_item_id).first()
            if not item:
                return False
            
            item.attempts += 1
            item.last_error = error
            item.updated_at = datetime.utcnow()
            
            # Update destination channel stats
            channel = db.query(DestinationChannel).filter(
                DestinationChannel.id == item.destination_channel_id
            ).first()
            if channel:
                channel.failed_posts = (channel.failed_posts or 0) + 1
            
            if retry and item.attempts < item.max_attempts:
                # Schedule retry with exponential backoff
                item.state = QueueState.RETRYING.value
                retry_delay = self._calculate_retry_delay(item.attempts)
                item.scheduled_time = datetime.utcnow() + timedelta(seconds=retry_delay)
                item.retry_delay = retry_delay
            else:
                # Max retries exceeded or retry disabled
                item.state = QueueState.FAILED.value
            
            db.commit()
            return True
        except Exception as e:
            db.rollback()
            logger.error(f"Error marking item as failed: {e}")
            return False
        finally:
            db.close()
    
    def _calculate_retry_delay(self, attempt: int) -> int:
        """Calculate exponential backoff delay for retries"""
        base_delay = 60  # 1 minute
        max_delay = 3600  # 1 hour
        delay = min(base_delay * (Config.RETRY_BACKOFF_FACTOR ** (attempt - 1)), max_delay)
        
        # Add random jitter (±20%)
        jitter = random.uniform(-0.2, 0.2)
        return int(delay * (1 + jitter))
    
    def mark_skipped(self, queue_item_id: int, reason: str = None) -> bool:
        """Mark a queue item as skipped"""
        db = self._get_db()
        try:
            item = db.query(QueueItem).filter(QueueItem.id == queue_item_id).first()
            if not item:
                return False
            
            item.state = QueueState.SKIPPED.value
            item.last_error = reason
            item.updated_at = datetime.utcnow()
            db.commit()
            return True
        except Exception as e:
            db.rollback()
            logger.error(f"Error marking item as skipped: {e}")
            return False
        finally:
            db.close()
    
    def get_queue_stats(self) -> Dict:
        """Get overall queue statistics"""
        db = self._get_db()
        try:
            stats = db.query(
                QueueItem.state,
                func.count(QueueItem.id).label('count')
            ).group_by(QueueItem.state).all()
            
            total = sum(count for _, count in stats)
            
            # Calculate processing rate (last hour)
            hour_ago = datetime.utcnow() - timedelta(hours=1)
            posted_last_hour = db.query(QueueItem).filter(
                QueueItem.state == QueueState.POSTED.value,
                QueueItem.posted_at >= hour_ago
            ).count()
            
            # Get oldest pending item
            oldest_pending = db.query(QueueItem).filter(
                QueueItem.state == QueueState.PENDING.value
            ).order_by(QueueItem.created_at.asc()).first()
            
            return {
                'total_items': total,
                'by_state': {state: count for state, count in stats},
                'processing_rate_per_hour': posted_last_hour,
                'oldest_pending_age': (
                    (datetime.utcnow() - oldest_pending.created_at).total_seconds()
                    if oldest_pending else 0
                ),
                'timestamp': datetime.utcnow().isoformat()
            }
        finally:
            db.close()
    
    def get_channel_queue_stats(self, channel_id: int) -> Dict:
        """Get queue statistics for a specific channel"""
        db = self._get_db()
        try:
            stats = db.query(
                QueueItem.state,
                func.count(QueueItem.id).label('count')
            ).filter(
                QueueItem.destination_channel_id == channel_id
            ).group_by(QueueItem.state).all()
            
            total = sum(count for _, count in stats)
            
            # Get recent activity
            day_ago = datetime.utcnow() - timedelta(days=1)
            posted_today = db.query(QueueItem).filter(
                QueueItem.destination_channel_id == channel_id,
                QueueItem.state == QueueState.POSTED.value,
                QueueItem.posted_at >= day_ago
            ).count()
            
            failed_today = db.query(QueueItem).filter(
                QueueItem.destination_channel_id == channel_id,
                QueueItem.state == QueueState.FAILED.value,
                QueueItem.updated_at >= day_ago
            ).count()
            
            return {
                'channel_id': channel_id,
                'total_items': total,
                'by_state': {state: count for state, count in stats},
                'posted_today': posted_today,
                'failed_today': failed_today,
                'success_rate': (
                    posted_today / (posted_today + failed_today) * 100
                    if (posted_today + failed_today) > 0 else 100
                )
            }
        finally:
            db.close()
    
    def cleanup_old_items(self, days: int = 30) -> Dict:
        """Clean up old queue items to prevent database bloat"""
        db = self._get_db()
        try:
            cutoff_date = datetime.utcnow() - timedelta(days=days)
            
            # Delete old posted/skipped/failed items
            deleted_count = db.query(QueueItem).filter(
                QueueItem.state.in_([
                    QueueState.POSTED.value,
                    QueueState.SKIPPED.value,
                    QueueState.FAILED.value
                ]),
                QueueItem.updated_at < cutoff_date
            ).delete()
            
            db.commit()
            
            return {
                'success': True,
                'deleted_count': deleted_count,
                'cutoff_date': cutoff_date.isoformat()
            }
        except Exception as e:
            db.rollback()
            logger.error(f"Error cleaning up old items: {e}")
            return {'success': False, 'error': str(e)}
        finally:
            db.close()
    
    def requeue_failed_items(self, max_age_hours: int = 24) -> Dict:
        """Requeue failed items that are not too old"""
        db = self._get_db()
        try:
            cutoff_date = datetime.utcnow() - timedelta(hours=max_age_hours)
            
            items = db.query(QueueItem).filter(
                QueueItem.state == QueueState.FAILED.value,
                QueueItem.updated_at >= cutoff_date
            ).all()
            
            requeued_count = 0
            for item in items:
                item.state = QueueState.PENDING.value
                item.attempts = 0
                item.last_error = None
                item.scheduled_time = datetime.utcnow()
                item.updated_at = datetime.utcnow()
                requeued_count += 1
            
            db.commit()
            
            return {
                'success': True,
                'requeued_count': requeued_count,
                'message': f"Requeued {requeued_count} failed items"
            }
        except Exception as e:
            db.rollback()
            logger.error(f"Error requeuing failed items: {e}")
            return {'success': False, 'error': str(e)}
        finally:
            db.close()
    
    def _queue_item_to_dict(self, item: QueueItem) -> Dict:
        """Convert QueueItem model to dictionary"""
        message = item.message
        channel = item.destination_channel
        
        return {
            'id': item.id,
            'message_id': item.message_id,
            'destination_channel_id': item.destination_channel_id,
            'state': item.state,
            'priority': item.priority,
            'scheduled_time': item.scheduled_time.isoformat() if item.scheduled_time else None,
            'posted_at': item.posted_at.isoformat() if item.posted_at else None,
            'attempts': item.attempts,
            'max_attempts': item.max_attempts,
            'last_error': item.last_error,
            'created_at': item.created_at.isoformat() if item.created_at else None,
            'updated_at': item.updated_at.isoformat() if item.updated_at else None,
            'message_preview': (
                (message.content or message.caption or '')[:100] + '...'
                if message else ''
            ),
            'message_type': message.message_type if message else None,
            'channel_name': channel.title or channel.channel_id if channel else None,
            'age_seconds': (
                (datetime.utcnow() - item.created_at).total_seconds()
                if item.created_at else 0
            )
        }
    
    def search_queue(self, query: str = None, state: str = None,
                    channel_id: int = None, limit: int = 100) -> List[Dict]:
        """Search queue items with filters"""
        db = self._get_db()
        try:
            q = db.query(QueueItem)
            
            if state:
                q = q.filter(QueueItem.state == state)
            
            if channel_id:
                q = q.filter(QueueItem.destination_channel_id == channel_id)
            
            if query:
                # Join with message to search content
                q = q.join(Message).filter(
                    or_(
                        Message.content.ilike(f"%{query}%"),
                        Message.caption.ilike(f"%{query}%")
                    )
                )
            
            items = q.order_by(QueueItem.created_at.desc()).limit(limit).all()
            return [self._queue_item_to_dict(item) for item in items]
        finally:
            db.close()


class QueueScheduler:
    """Manages automatic queue population from scraped messages"""
    
    def __init__(self, queue_manager: QueueManager):
        self.queue_manager = queue_manager
    
    def auto_populate_queue(self, source_channel_id: int = None) -> Dict:
        """Automatically add scraped messages to queue for enabled destination channels"""
        db = SessionLocal()
        try:
            # Get all active source channels
            query = db.query(SourceChannel).filter(SourceChannel.is_active == True)
            if source_channel_id:
                query = query.filter(SourceChannel.id == source_channel_id)
            
            source_channels = query.all()
            
            total_added = 0
            results = []
            
            for source_channel in source_channels:
                # Get bot for this source channel
                bot = db.query(Bot).filter(Bot.id == source_channel.bot_id).first()
                if not bot or not bot.is_active:
                    continue
                
                # Get enabled destination channels for this bot
                dest_channels = db.query(DestinationChannel).filter(
                    DestinationChannel.bot_id == bot.id,
                    DestinationChannel.is_enabled == True,
                    DestinationChannel.verification_status == 'valid'
                ).all()
                
                if not dest_channels:
                    continue
                
                # Get messages that haven't been queued for these channels
                # This is simplified - in production you'd need a more sophisticated query
                dest_channel_ids = [ch.id for ch in dest_channels]
                
                # For each destination channel, add some messages
                for dest_channel in dest_channels:
                    # Get recent messages from source channel
                    messages = db.query(Message).filter(
                        Message.source_channel_id == source_channel.id
                    ).order_by(Message.timestamp.asc()).limit(10).all()
                    
                    if not messages:
                        continue
                    
                    # Add to queue
                    message_ids = [msg.id for msg in messages]
                    result = self.queue_manager.add_to_queue(
                        message_ids[0],  # Just add first message for demo
                        [dest_channel.id]
                    )
                    
                    if result.get('success'):
                        added = result.get('added_count', 0)
                        total_added += added
                    
                    results.append({
                        'source_channel': source_channel.title or source_channel.channel_id,
                        'destination_channel': dest_channel.title or dest_channel.channel_id,
                        'messages_found': len(messages),
                        'added_to_queue': result.get('added_count', 0)
                    })
            
            return {
                'success': True,
                'total_added': total_added,
                'results': results,
                'message': f"Auto-populated queue with {total_added} items"
            }
        except Exception as e:
            logger.error(f"Error auto-populating queue: {e}")
            return {'success': False, 'error': str(e)}
        finally:
            db.close()