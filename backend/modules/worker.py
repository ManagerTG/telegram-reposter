"""
Background Worker System for Telegram Reposter

This module provides a continuous background worker that processes queue items
independently from the Flask API. It includes:
- Continuous queue processing loop
- Global rate limiting with adaptive speed control
- FloodWait error handling
- Comprehensive exception handling
- Resource cleanup for 24/7 operation
"""

import asyncio
import logging
import signal
import sys
from datetime import datetime, timedelta
from typing import Dict, Optional
from enum import Enum

from telethon.errors import FloodWaitError

from backend.config import Config
from backend.models.base import SessionLocal, QueueItem, Bot, DestinationChannel
from backend.modules.telegram_client import TelegramClient
from backend.modules.queue_manager import QueueManager, QueueState
from backend.utils.logging_config import performance_logger, error_tracker

logger = logging.getLogger(__name__)


class WorkerState(Enum):
    """Worker states"""
    STOPPED = "stopped"
    STARTING = "starting"
    RUNNING = "running"
    PAUSED = "paused"
    STOPPING = "stopping"
    ERROR = "error"


class GlobalRateLimiter:
    """
    Global rate limiter with adaptive speed control and FloodWait handling.
    
    This limiter manages posting rates across all bots and channels to prevent
    hitting Telegram's rate limits. It adapts based on FloodWait errors.
    """
    
    def __init__(self, base_delay: float = 3.0, max_delay: float = 60.0):
        """
        Initialize the global rate limiter.
        
        Args:
            base_delay: Base delay between posts in seconds (default: 3.0)
            max_delay: Maximum delay between posts in seconds (default: 60.0)
        """
        self.base_delay = base_delay
        self.max_delay = max_delay
        self.current_delay = base_delay
        self.last_post_time: Optional[datetime] = None
        self.flood_wait_count = 0
        self.success_count = 0
        self.total_posts = 0
        self._lock = asyncio.Lock()
        
    async def acquire(self) -> float:
        """
        Acquire permission to post, waiting if necessary.
        
        Returns:
            The delay that was applied
        """
        async with self._lock:
            now = datetime.utcnow()
            
            # Calculate time since last post
            if self.last_post_time:
                elapsed = (now - self.last_post_time).total_seconds()
                wait_time = max(0, self.current_delay - elapsed)
            else:
                wait_time = 0
            
            # Wait if needed
            if wait_time > 0:
                logger.debug(f"Rate limiter: waiting {wait_time:.2f}s before posting")
                await asyncio.sleep(wait_time)
            
            self.last_post_time = datetime.utcnow()
            return wait_time
    
    async def record_success(self):
        """Record a successful post"""
        async with self._lock:
            self.success_count += 1
            self.total_posts += 1
            
            # Gradually reduce delay after successful posts
            if self.current_delay > self.base_delay and self.success_count >= 5:
                self.current_delay = max(
                    self.base_delay,
                    self.current_delay * 0.9  # Reduce by 10%
                )
                logger.info(f"Rate limiter: reduced delay to {self.current_delay:.2f}s")
                self.success_count = 0
    
    async def record_flood_wait(self, wait_seconds: int):
        """
        Record a FloodWait error and adjust delay.
        
        Args:
            wait_seconds: The wait time from Telegram's FloodWait error
        """
        async with self._lock:
            self.flood_wait_count += 1
            
            # Set delay to at least the FloodWait time + buffer
            new_delay = min(
                self.max_delay,
                max(self.current_delay * 1.5, wait_seconds * 1.2)
            )
            
            logger.warning(
                f"Rate limiter: FloodWait detected ({wait_seconds}s), "
                f"increasing delay from {self.current_delay:.2f}s to {new_delay:.2f}s"
            )
            
            self.current_delay = new_delay
            self.success_count = 0
    
    def get_stats(self) -> Dict:
        """Get rate limiter statistics"""
        return {
            'current_delay': self.current_delay,
            'base_delay': self.base_delay,
            'max_delay': self.max_delay,
            'total_posts': self.total_posts,
            'flood_wait_count': self.flood_wait_count,
            'success_count': self.success_count
        }
    
    async def reset(self):
        """Reset the rate limiter to initial state"""
        async with self._lock:
            self.current_delay = self.base_delay
            self.last_post_time = None
            self.flood_wait_count = 0
            self.success_count = 0
            self.total_posts = 0
            logger.info("Rate limiter reset")


class BackgroundWorker:
    """
    Background worker that continuously processes queue items.
    
    This worker runs independently from the Flask API and processes queue items
    with proper rate limiting, error handling, and resource cleanup.
    """
    
    def __init__(self, poll_interval: float = 5.0, batch_size: int = 10):
        """
        Initialize the background worker.
        
        Args:
            poll_interval: Time between queue polls in seconds (default: 5.0)
            batch_size: Maximum number of items to process per batch (default: 10)
        """
        self.state = WorkerState.STOPPED
        self.poll_interval = poll_interval
        self.batch_size = batch_size
        self.rate_limiter = GlobalRateLimiter(
            base_delay=Config.WORKER_BASE_DELAY,
            max_delay=Config.WORKER_MAX_DELAY
        )
        self.queue_manager = QueueManager()
        self._task: Optional[asyncio.Task] = None
        self._stop_event = asyncio.Event()
        self._pause_event = asyncio.Event()
        self._pause_event.set()  # Start unpaused
        self._shutdown_hooks = []
        
        # Statistics
        self.stats = {
            'processed': 0,
            'succeeded': 0,
            'failed': 0,
            'skipped': 0,
            'start_time': None,
            'last_activity': None
        }
        
        # Register signal handlers for graceful shutdown
        self._setup_signal_handlers()
    
    def _setup_signal_handlers(self):
        """Setup signal handlers for graceful shutdown"""
        try:
            for sig in (signal.SIGTERM, signal.SIGINT):
                signal.signal(sig, self._signal_handler)
        except ValueError:
            # Signal handlers may not work in all environments
            logger.warning("Could not setup signal handlers")
    
    def _signal_handler(self, signum, frame):
        """Handle shutdown signals"""
        logger.info(f"Received signal {signum}, initiating graceful shutdown...")
        asyncio.create_task(self.stop())
    
    async def start(self):
        """Start the background worker"""
        if self.state != WorkerState.STOPPED:
            logger.warning(f"Worker already in state: {self.state.value}")
            return
        
        logger.info("Starting background worker...")
        self.state = WorkerState.STARTING
        self._stop_event.clear()
        self._pause_event.set()
        self.stats['start_time'] = datetime.utcnow()
        
        # Start the worker task
        self._task = asyncio.create_task(self._worker_loop())
        self.state = WorkerState.RUNNING
        logger.info("Background worker started")
    
    async def stop(self):
        """Stop the background worker gracefully"""
        if self.state == WorkerState.STOPPED:
            return
        
        logger.info("Stopping background worker...")
        self.state = WorkerState.STOPPING
        self._stop_event.set()
        
        # Wait for the worker task to complete
        if self._task and not self._task.done():
            try:
                await asyncio.wait_for(self._task, timeout=30.0)
            except asyncio.TimeoutError:
                logger.warning("Worker task did not stop gracefully, cancelling...")
                self._task.cancel()
                try:
                    await self._task
                except asyncio.CancelledError:
                    pass
        
        # Run shutdown hooks
        await self._run_shutdown_hooks()
        
        self.state = WorkerState.STOPPED
        logger.info("Background worker stopped")
    
    async def pause(self):
        """Pause the background worker"""
        if self.state != WorkerState.RUNNING:
            logger.warning(f"Cannot pause worker in state: {self.state.value}")
            return
        
        logger.info("Pausing background worker...")
        self._pause_event.clear()
        self.state = WorkerState.PAUSED
        logger.info("Background worker paused")
    
    async def resume(self):
        """Resume the background worker"""
        if self.state != WorkerState.PAUSED:
            logger.warning(f"Cannot resume worker in state: {self.state.value}")
            return
        
        logger.info("Resuming background worker...")
        self._pause_event.set()
        self.state = WorkerState.RUNNING
        logger.info("Background worker resumed")
    
    def add_shutdown_hook(self, hook):
        """
        Add a shutdown hook to be called when the worker stops.
        
        Args:
            hook: An async callable that will be called during shutdown
        """
        self._shutdown_hooks.append(hook)
    
    async def _run_shutdown_hooks(self):
        """Run all registered shutdown hooks"""
        for hook in self._shutdown_hooks:
            try:
                if asyncio.iscoroutinefunction(hook):
                    await hook()
                else:
                    hook()
            except Exception as e:
                logger.error(f"Error in shutdown hook: {e}")
    
    async def _worker_loop(self):
        """Main worker loop"""
        logger.info("Worker loop started")
        
        try:
            while not self._stop_event.is_set():
                try:
                    # Wait for pause to be cleared
                    await self._pause_event.wait()
                    
                    # Check if we should stop
                    if self._stop_event.is_set():
                        break
                    
                    # Process a batch of queue items
                    await self._process_batch()
                    
                    # Wait before next poll
                    try:
                        await asyncio.wait_for(
                            self._stop_event.wait(),
                            timeout=self.poll_interval
                        )
                        break  # Stop event was set
                    except asyncio.TimeoutError:
                        pass  # Continue to next iteration
                    
                except asyncio.CancelledError:
                    logger.info("Worker loop cancelled")
                    break
                except Exception as e:
                    logger.error(f"Error in worker loop: {e}", exc_info=True)
                    self.state = WorkerState.ERROR
                    
                    # Wait before retrying
                    await asyncio.sleep(min(60, self.poll_interval * 6))
                    
                    # Reset state if not stopping
                    if not self._stop_event.is_set():
                        self.state = WorkerState.RUNNING
        
        finally:
            logger.info("Worker loop ended")
    
    async def _process_batch(self):
        """Process a batch of queue items"""
        # Get next items from queue
        items = self.queue_manager.get_next_item(limit=self.batch_size)
        
        if not items:
            return
        
        logger.info(f"Processing batch of {len(items)} items")
        
        for item in items:
            # Check if we should stop
            if self._stop_event.is_set():
                break
            
            # Check if paused
            if not self._pause_event.is_set():
                break
            
            try:
                await self._process_item(item)
            except Exception as e:
                logger.error(f"Error processing item {item['id']}: {e}", exc_info=True)
                self.stats['failed'] += 1
    
    async def _process_item(self, item: Dict):
        """
        Process a single queue item.
        
        Args:
            item: Queue item dictionary
        """
        item_id = item['id']
        logger.debug(f"Processing queue item {item_id}")
        
        # Start performance timing
        performance_logger.start_timing('process_queue_item')
        
        # Mark as processing
        if not self.queue_manager.mark_processing(item_id):
            logger.warning(f"Could not mark item {item_id} as processing")
            return
        
        # Acquire rate limiter
        await self.rate_limiter.acquire()
        
        # Get database objects
        db = SessionLocal()
        try:
            queue_item = db.query(QueueItem).filter(QueueItem.id == item_id).first()
            if not queue_item:
                logger.warning(f"Queue item {item_id} not found")
                return
            
            # Get bot and destination channel
            bot = db.query(Bot).filter(Bot.id == queue_item.bot_id).first()
            if not bot or not bot.active:
                logger.warning(f"Bot {queue_item.bot_id} not found or inactive")
                self.queue_manager.mark_skipped(item_id, "Bot not found or inactive")
                self.stats['skipped'] += 1
                return
            
            dest_channel = db.query(DestinationChannel).filter(
                DestinationChannel.id == queue_item.destination_channel_id
            ).first()
            if not dest_channel or not dest_channel.enabled:
                logger.warning(f"Destination channel {queue_item.destination_channel_id} not found or disabled")
                self.queue_manager.mark_skipped(item_id, "Destination channel not found or disabled")
                self.stats['skipped'] += 1
                return
            
            # Post the message
            result = await self._post_message(
                bot.token,
                queue_item,
                dest_channel.channel_id
            )
            
            if result['success']:
                self.queue_manager.mark_posted(item_id, result.get('message_id'))
                await self.rate_limiter.record_success()
                self.stats['succeeded'] += 1
                logger.info(f"Successfully posted item {item_id}")
                
                # Log performance metric
                performance_logger.end_timing('process_queue_item', context={
                    'item_id': item_id,
                    'bot_id': bot.id,
                    'destination_channel_id': dest_channel.id
                })
            else:
                self.queue_manager.mark_failed(item_id, result['error'], retry=True)
                self.stats['failed'] += 1
                logger.error(f"Failed to post item {item_id}: {result['error']}")
            
            self.stats['processed'] += 1
            self.stats['last_activity'] = datetime.utcnow()
        
        except FloodWaitError as e:
            # Handle FloodWait error
            wait_seconds = e.seconds
            logger.warning(f"FloodWait error for item {item_id}: wait {wait_seconds}s")
            await self.rate_limiter.record_flood_wait(wait_seconds)
            self.queue_manager.mark_failed(item_id, f"FloodWait: {wait_seconds}s", retry=True)
            self.stats['failed'] += 1
            
            # Track FloodWait errors
            error_tracker.log_error(e, context={
                'item_id': item_id,
                'wait_seconds': wait_seconds
            })
        
        except Exception as e:
            logger.error(f"Unexpected error processing item {item_id}: {e}", exc_info=True)
            self.queue_manager.mark_failed(item_id, str(e), retry=True)
            self.stats['failed'] += 1
            
            # Track unexpected errors
            error_tracker.log_error(e, context={
                'item_id': item_id,
                'queue_item': item
            })
        
        finally:
            db.close()
    
    async def _post_message(self, bot_token: str, queue_item: QueueItem, 
                           destination_channel_id: str) -> Dict:
        """
        Post a message to a destination channel.
        
        Args:
            bot_token: Telegram bot token
            queue_item: QueueItem database object
            destination_channel_id: Destination channel ID
            
        Returns:
            Dictionary with success status and message_id or error
        """
        async with TelegramClient(bot_token) as client:
            try:
                # Forward the message
                success, result = await client.forward_message(
                    from_chat_id=queue_item.source_channel.channel_id,
                    message_id=queue_item.message.telegram_message_id,
                    to_chat_id=destination_channel_id
                )
                
                if success:
                    return {
                        'success': True,
                        'message_id': result.get('result', {}).get('message_id')
                    }
                else:
                    return {
                        'success': False,
                        'error': result.get('description', 'Unknown error')
                    }
            
            except FloodWaitError as e:
                # Re-raise FloodWait to be handled by the caller
                raise
            
            except Exception as e:
                return {
                    'success': False,
                    'error': str(e)
                }
    
    def get_status(self) -> Dict:
        """Get worker status and statistics"""
        uptime = None
        if self.stats['start_time']:
            uptime = (datetime.utcnow() - self.stats['start_time']).total_seconds()
        
        return {
            'state': self.state.value,
            'stats': self.stats.copy(),
            'uptime_seconds': uptime,
            'rate_limiter': self.rate_limiter.get_stats(),
            'config': {
                'poll_interval': self.poll_interval,
                'batch_size': self.batch_size
            }
        }
    
    async def update_config(self, config: Dict):
        """
        Update worker configuration.
        
        Args:
            config: Dictionary with configuration options
        """
        if 'poll_interval' in config:
            self.poll_interval = float(config['poll_interval'])
            logger.info(f"Updated poll_interval to {self.poll_interval}s")
        
        if 'batch_size' in config:
            self.batch_size = int(config['batch_size'])
            logger.info(f"Updated batch_size to {self.batch_size}")
        
        if 'base_delay' in config:
            self.rate_limiter.base_delay = float(config['base_delay'])
            logger.info(f"Updated base_delay to {self.rate_limiter.base_delay}s")
        
        if 'max_delay' in config:
            self.rate_limiter.max_delay = float(config['max_delay'])
            logger.info(f"Updated max_delay to {self.rate_limiter.max_delay}s")


# Global worker instance
_worker_instance: Optional[BackgroundWorker] = None


def get_worker() -> BackgroundWorker:
    """Get the global worker instance"""
    global _worker_instance
    if _worker_instance is None:
        _worker_instance = BackgroundWorker()
    return _worker_instance


async def start_worker():
    """Start the global worker instance"""
    worker = get_worker()
    await worker.start()


async def stop_worker():
    """Stop the global worker instance"""
    global _worker_instance
    if _worker_instance:
        await _worker_instance.stop()
        _worker_instance = None


async def main():
    """Main entry point for running the worker as a standalone process"""
    # Setup logging
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    )
    
    logger.info("Starting Telegram Reposter Background Worker")
    
    # Create and start worker
    worker = BackgroundWorker()
    
    # Add shutdown hook to close Telethon client
    from backend.modules.scraper import MessageScraper
    scraper = MessageScraper()
    worker.add_shutdown_hook(scraper.close)
    
    await worker.start()
    
    # Keep running until interrupted
    try:
        while worker.state != WorkerState.STOPPED:
            await asyncio.sleep(1)
    except KeyboardInterrupt:
        logger.info("Keyboard interrupt received")
    finally:
        await worker.stop()
    
    logger.info("Worker shutdown complete")


if __name__ == '__main__':
    asyncio.run(main())
