import asyncio
import logging
import time
import random
from typing import Dict, List, Optional
from datetime import datetime, timedelta
from enum import Enum
import threading

from backend.models.base import SessionLocal, QueueItem, DestinationChannel, Bot
from backend.modules.queue_manager import QueueManager, QueueState
from backend.modules.telegram_client import TelegramClient
from backend.config import Config

logger = logging.getLogger(__name__)

class SchedulerState(Enum):
    STOPPED = 'stopped'
    RUNNING = 'running'
    PAUSED = 'paused'
    ERROR = 'error'

class RateLimiter:
    """Implements rate limiting with adaptive backoff"""
    
    def __init__(self, max_per_hour: int = 20):
        self.max_per_hour = max_per_hour
        self.post_times = []
        self.error_count = 0
        self.last_flood_error = None
        self.current_delay = Config.MIN_DELAY_SECONDS
        
    def can_post(self) -> bool:
        """Check if posting is allowed based on rate limits"""
        now = time.time()
        
        # Remove old entries (older than 1 hour)
        self.post_times = [t for t in self.post_times if now - t < 3600]
        
        # Check if we've exceeded hourly limit
        if len(self.post_times) >= self.max_per_hour:
            return False
        
        # Check flood error cooldown
        if self.last_flood_error and (now - self.last_flood_error < 300):  # 5 minute cooldown
            return False
        
        return True
    
    def record_post(self):
        """Record a successful post"""
        self.post_times.append(time.time())
        self.error_count = 0
        
        # Gradually decrease delay if no errors
        if self.current_delay > Config.MIN_DELAY_SECONDS:
            self.current_delay = max(
                Config.MIN_DELAY_SECONDS,
                self.current_delay * 0.9  # Reduce delay by 10%
            )
    
    def record_flood_error(self):
        """Record a flood error and increase delay"""
        self.last_flood_error = time.time()
        self.error_count += 1
        
        # Increase delay exponentially
        self.current_delay = min(
            Config.MAX_DELAY_SECONDS,
            self.current_delay * (1.5 ** self.error_count)  # Exponential backoff
        )
        
        logger.warning(f"Flood error recorded. New delay: {self.current_delay}s, Error count: {self.error_count}")
    
    def get_delay(self) -> float:
        """Get current delay with jitter"""
        jitter = random.uniform(-Config.JITTER_PERCENT, Config.JITTER_PERCENT)
        return self.current_delay * (1 + jitter)
    
    def get_stats(self) -> Dict:
        """Get rate limiter statistics"""
        now = time.time()
        posts_last_hour = len([t for t in self.post_times if now - t < 3600])
        
        return {
            'max_per_hour': self.max_per_hour,
            'posts_last_hour': posts_last_hour,
            'remaining_posts': max(0, self.max_per_hour - posts_last_hour),
            'current_delay': self.current_delay,
            'error_count': self.error_count,
            'last_flood_error': (
                datetime.fromtimestamp(self.last_flood_error).isoformat()
                if self.last_flood_error else None
            ),
            'can_post': self.can_post()
        }

class AdvancedScheduler:
    """Advanced scheduler with rate limiting and intelligent posting"""
    
    def __init__(self):
        self.state = SchedulerState.STOPPED
        self.queue_manager = QueueManager()
        self.rate_limiter = RateLimiter(Config.DEFAULT_POSTS_PER_HOUR)
        self.active_tasks = {}
        self.lock = threading.Lock()
        self.quiet_hours_enabled = True
        
    async def start(self):
        """Start the scheduler"""
        with self.lock:
            if self.state == SchedulerState.RUNNING:
                logger.warning("Scheduler already running")
                return
            
            self.state = SchedulerState.RUNNING
            logger.info("Scheduler started")
        
        # Start the main scheduling loop
        asyncio.create_task(self._scheduling_loop())
    
    async def stop(self):
        """Stop the scheduler"""
        with self.lock:
            self.state = SchedulerState.STOPPED
            logger.info("Scheduler stopped")
        
        # Cancel all active tasks
        for task_id, task in self.active_tasks.items():
            task.cancel()
        self.active_tasks.clear()
    
    async def pause(self):
        """Pause the scheduler"""
        with self.lock:
            if self.state == SchedulerState.RUNNING:
                self.state = SchedulerState.PAUSED
                logger.info("Scheduler paused")
    
    async def resume(self):
        """Resume the scheduler"""
        with self.lock:
            if self.state == SchedulerState.PAUSED:
                self.state = SchedulerState.RUNNING
                logger.info("Scheduler resumed")
    
    def is_quiet_hours(self) -> bool:
        """Check if current time is within quiet hours"""
        if not self.quiet_hours_enabled:
            return False
        
        now_utc = datetime.utcnow()
        current_hour = now_utc.hour
        
        if Config.QUIET_HOURS_START <= Config.QUIET_HOURS_END:
            # Normal range (e.g., 0-7)
            return Config.QUIET_HOURS_START <= current_hour < Config.QUIET_HOURS_END
        else:
            # Wrapping range (e.g., 22-5)
            return current_hour >= Config.QUIET_HOURS_START or current_hour < Config.QUIET_HOURS_END
    
    async def _scheduling_loop(self):
        """Main scheduling loop"""
        while self.state == SchedulerState.RUNNING:
            try:
                # Check if we should pause for quiet hours
                if self.is_quiet_hours():
                    logger.debug("Quiet hours - pausing posting")
                    await asyncio.sleep(300)  # Check again in 5 minutes
                    continue
                
                # Check rate limits
                if not self.rate_limiter.can_post():
                    wait_time = 60  # Wait 1 minute if rate limited
                    logger.debug(f"Rate limited, waiting {wait_time}s")
                    await asyncio.sleep(wait_time)
                    continue
                
                # Get next item from queue
                next_items = self.queue_manager.get_next_item(limit=5)
                if not next_items:
                    # No items to process, wait a bit
                    await asyncio.sleep(10)
                    continue
                
                # Process each item
                for item in next_items:
                    if self.state != SchedulerState.RUNNING:
                        break
                    
                    # Mark as processing
                    self.queue_manager.mark_processing(item['id'])
                    
                    # Process the item
                    task = asyncio.create_task(self._process_queue_item(item))
                    self.active_tasks[item['id']] = task
                    
                    # Add delay between processing items
                    delay = self.rate_limiter.get_delay()
                    logger.debug(f"Waiting {delay:.1f}s before next item")
                    await asyncio.sleep(delay)
                
                # Clean up completed tasks
                self._cleanup_completed_tasks()
                
            except Exception as e:
                logger.error(f"Error in scheduling loop: {e}")
                await asyncio.sleep(10)
    
    def _cleanup_completed_tasks(self):
        """Remove completed tasks from active tasks dict"""
        completed = []
        for task_id, task in self.active_tasks.items():
            if task.done():
                completed.append(task_id)
        
        for task_id in completed:
            del self.active_tasks[task_id]
    
    async def _process_queue_item(self, item: Dict):
        """Process a single queue item"""
        # Get database objects
        db = SessionLocal()
        try:
            queue_item = db.query(QueueItem).filter(QueueItem.id == item['id']).first()
            
            if not queue_item:
                logger.error(f"Queue item {item['id']} not found")
                return
            
            message = queue_item.message
            destination_channel = queue_item.destination_channel
            bot = destination_channel.bot if destination_channel else None
            
            if not all([message, destination_channel, bot]):
                logger.error(f"Incomplete data for queue item {item['id']}")
                self.queue_manager.mark_failed(item['id'], "Incomplete data")
                return
            
            # Check if bot is still valid
            if not bot.is_active or bot.validation_status != 'valid':
                logger.warning(f"Bot {bot.id} is not active or valid")
                self.queue_manager.mark_failed(item['id'], "Bot not active")
                return
            
            # Check if destination channel is still valid
            if not destination_channel.is_enabled or destination_channel.verification_status != 'valid':
                logger.warning(f"Destination channel {destination_channel.id} is not enabled or valid")
                self.queue_manager.mark_failed(item['id'], "Channel not enabled")
                return
            
            # Post the message
            success, result = await self._post_message(
                bot.token,
                message,
                destination_channel.channel_id
            )
            
            if success:
                # Record successful post
                self.rate_limiter.record_post()
                self.queue_manager.mark_posted(item['id'], result.get('message_id'))
                logger.info(f"Successfully posted message {message.id} to channel {destination_channel.channel_id}")
            else:
                error_msg = result.get('error', 'Unknown error')
                
                # Check for flood errors
                if 'flood' in error_msg.lower() or '429' in error_msg:
                    self.rate_limiter.record_flood_error()
                    logger.warning(f"Flood error detected: {error_msg}")
                
                # Mark as failed (will retry if configured)
                self.queue_manager.mark_failed(item['id'], error_msg, retry=True)
                logger.error(f"Failed to post message {message.id}: {error_msg}")
            
        except Exception as e:
            logger.error(f"Error processing queue item {item['id']}: {e}")
            self.queue_manager.mark_failed(item['id'], str(e), retry=True)
        finally:
            db.close()
    
    async def _post_message(self, bot_token: str, message, destination_channel_id: str):
        """Post a message to a destination channel"""
        async with TelegramClient(bot_token) as client:
            try:
                # For now, use copyMessage API
                # In a real implementation, you'd handle different message types
                caption = message.caption or ""
                
                # Apply content transformation if needed
                transformed_caption = self._transform_content(caption)
                
                success, result = await client.copy_message(
                    from_chat_id=message.source_channel.channel_id,
                    message_id=message.telegram_message_id,
                    to_chat_id=destination_channel_id,
                    caption=transformed_caption if transformed_caption != caption else None
                )
                
                return success, result
                
            except Exception as e:
                return False, {'error': str(e)}
    
    def _transform_content(self, content: str) -> str:
        """Apply content transformation rules"""
        # This is a placeholder - actual transformation would be more complex
        # and configurable via settings
        if not content:
            return content
        
        # Example transformations
        transformed = content
        
        # Remove mentions
        import re
        transformed = re.sub(r'@\w+', '', transformed)
        
        # Add footer if configured
        footer = "Posted via Telegram Reposter"
        if footer and not transformed.endswith(footer):
            transformed = f"{transformed}\n\n{footer}"
        
        return transformed.strip()
    
    def get_status(self) -> Dict:
        """Get scheduler status"""
        with self.lock:
            state = self.state.value
        
        queue_stats = self.queue_manager.get_queue_stats()
        rate_stats = self.rate_limiter.get_stats()
        
        return {
            'state': state,
            'quiet_hours_enabled': self.quiet_hours_enabled,
            'is_quiet_hours': self.is_quiet_hours(),
            'active_tasks': len(self.active_tasks),
            'queue_stats': queue_stats,
            'rate_limiter_stats': rate_stats,
            'quiet_hours': {
                'start': Config.QUIET_HOURS_START,
                'end': Config.QUIET_HOURS_END
            },
            'timestamp': datetime.utcnow().isoformat()
        }
    
    def update_settings(self, settings: Dict) -> Dict:
        """Update scheduler settings"""
        with self.lock:
            if 'max_posts_per_hour' in settings:
                self.rate_limiter.max_per_hour = settings['max_posts_per_hour']
            
            if 'quiet_hours_enabled' in settings:
                self.quiet_hours_enabled = settings['quiet_hours_enabled']
            
            if 'min_delay' in settings:
                # Update config
                pass
            
            logger.info(f"Scheduler settings updated: {settings}")
        
        return {
            'success': True,
            'message': 'Settings updated',
            'current_settings': {
                'max_posts_per_hour': self.rate_limiter.max_per_hour,
                'quiet_hours_enabled': self.quiet_hours_enabled
            }
        }
    
    async def process_single_item(self, queue_item_id: int) -> Dict:
        """Process a single queue item immediately (manual override)"""
        item = self.queue_manager.get_next_item(limit=100)
        target_item = None
        for i in item:
            if i['id'] == queue_item_id:
                target_item = i
                break
        
        if not target_item:
            return {'success': False, 'error': 'Queue item not found or not ready'}
        
        # Process immediately
        await self._process_queue_item(target_item)
        
        # Check result
        db = SessionLocal()
        try:
            updated_item = db.query(QueueItem).filter(QueueItem.id == queue_item_id).first()
            
            if updated_item:
                return {
                    'success': True,
                    'state': updated_item.state,
                    'error': updated_item.last_error,
                    'attempts': updated_item.attempts
                }
            else:
                return {'success': False, 'error': 'Item not found after processing'}
        finally:
            db.close()


class SchedulerManager:
    """Manages multiple schedulers for different bots/channels"""
    
    def __init__(self):
        self.schedulers = {}
        self.default_scheduler = AdvancedScheduler()
    
    async def start_all(self):
        """Start all schedulers"""
        await self.default_scheduler.start()
        logger.info("All schedulers started")
    
    async def stop_all(self):
        """Stop all schedulers"""
        await self.default_scheduler.stop()
        for scheduler in self.schedulers.values():
            await scheduler.stop()
        logger.info("All schedulers stopped")
    
    def get_overall_status(self) -> Dict:
        """Get status of all schedulers"""
        default_status = self.default_scheduler.get_status()
        
        scheduler_statuses = {}
        for key, scheduler in self.schedulers.items():
            scheduler_statuses[key] = scheduler.get_status()
        
        return {
            'default_scheduler': default_status,
            'additional_schedulers': scheduler_statuses,
            'total_schedulers': 1 + len(self.schedulers)
        }