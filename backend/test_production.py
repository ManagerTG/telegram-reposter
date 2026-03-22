#!/usr/bin/env python3
"""
Production Readiness Test Suite

This script tests the system for 24/7 operation readiness by verifying:
- Background worker functionality
- Rate limiting and FloodWait handling
- Error handling and recovery
- Resource cleanup
- Logging system
- Database operations
"""

import asyncio
import logging
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path

# Add project root to path
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from backend.config import Config
from backend.models.base import init_db, SessionLocal, Bot, SourceChannel, DestinationChannel, Message, QueueItem
from backend.modules.worker import BackgroundWorker, GlobalRateLimiter, WorkerState
from backend.modules.queue_manager import QueueManager, QueueState
from backend.modules.scraper import MessageScraper
from backend.utils.logging_config import setup_logging, performance_logger, error_tracker, get_logger


class ProductionTestSuite:
    """Test suite for production readiness"""
    
    def __init__(self):
        self.logger = get_logger('production_test')
        self.passed = 0
        self.failed = 0
        self.results = []
    
    def log_result(self, test_name: str, passed: bool, message: str = ""):
        """Log test result"""
        status = "[PASS]" if passed else "[FAIL]"
        self.logger.info(f"{status}: {test_name} - {message}")
        
        if passed:
            self.passed += 1
        else:
            self.failed += 1
        
        self.results.append({
            'test': test_name,
            'passed': passed,
            'message': message
        })
    
    async def test_rate_limiter(self):
        """Test rate limiter functionality"""
        self.logger.info("\n" + "=" * 60)
        self.logger.info("Testing Rate Limiter")
        self.logger.info("=" * 60)
        
        limiter = GlobalRateLimiter(base_delay=1.0, max_delay=10.0)
        
        # Test 1: Initial delay
        delay = await limiter.acquire()
        self.log_result(
            "Rate Limiter - Initial Delay",
            delay >= 0,
            f"Initial delay: {delay:.2f}s"
        )
        
        # Test 2: Record success
        await limiter.record_success()
        stats = limiter.get_stats()
        self.log_result(
            "Rate Limiter - Record Success",
            stats['success_count'] == 1,
            f"Success count: {stats['success_count']}"
        )
        
        # Test 3: Record FloodWait
        await limiter.record_flood_wait(30)
        stats = limiter.get_stats()
        self.log_result(
            "Rate Limiter - FloodWait Handling",
            stats['flood_wait_count'] == 1 and stats['current_delay'] > 1.0,
            f"Delay after FloodWait: {stats['current_delay']:.2f}s"
        )
        
        # Test 4: Adaptive speed reduction
        for _ in range(5):
            await limiter.record_success()
        stats = limiter.get_stats()
        self.log_result(
            "Rate Limiter - Adaptive Speed",
            stats['current_delay'] < 10.0,
            f"Delay after 5 successes: {stats['current_delay']:.2f}s"
        )
        
        # Test 5: Reset
        await limiter.reset()
        stats = limiter.get_stats()
        self.log_result(
            "Rate Limiter - Reset",
            stats['current_delay'] == 1.0 and stats['total_posts'] == 0,
            f"Reset successful"
        )
    
    async def test_worker_lifecycle(self):
        """Test worker lifecycle management"""
        self.logger.info("\n" + "=" * 60)
        self.logger.info("Testing Worker Lifecycle")
        self.logger.info("=" * 60)
        
        worker = BackgroundWorker(poll_interval=1.0, batch_size=1)
        
        # Test 1: Initial state
        self.log_result(
            "Worker - Initial State",
            worker.state == WorkerState.STOPPED,
            f"Initial state: {worker.state.value}"
        )
        
        # Test 2: Start worker
        await worker.start()
        self.log_result(
            "Worker - Start",
            worker.state == WorkerState.RUNNING,
            f"State after start: {worker.state.value}"
        )
        
        # Test 3: Pause worker
        await worker.pause()
        self.log_result(
            "Worker - Pause",
            worker.state == WorkerState.PAUSED,
            f"State after pause: {worker.state.value}"
        )
        
        # Test 4: Resume worker
        await worker.resume()
        self.log_result(
            "Worker - Resume",
            worker.state == WorkerState.RUNNING,
            f"State after resume: {worker.state.value}"
        )
        
        # Test 5: Stop worker
        await worker.stop()
        self.log_result(
            "Worker - Stop",
            worker.state == WorkerState.STOPPED,
            f"State after stop: {worker.state.value}"
        )
    
    async def test_error_handling(self):
        """Test error handling and recovery"""
        self.logger.info("\n" + "=" * 60)
        self.logger.info("Testing Error Handling")
        self.logger.info("=" * 60)
        
        # Test 1: Error tracker
        try:
            raise ValueError("Test error")
        except Exception as e:
            error_tracker.log_error(e, context={'test': 'value'})
        
        error_counts = error_tracker.get_error_counts()
        self.log_result(
            "Error Tracker - Log Error",
            'ValueError' in error_counts,
            f"Error counts: {error_counts}"
        )
        
        # Test 2: Multiple errors
        for i in range(3):
            try:
                raise RuntimeError(f"Test error {i}")
            except Exception as e:
                error_tracker.log_error(e)
        
        error_counts = error_tracker.get_error_counts()
        self.log_result(
            "Error Tracker - Multiple Errors",
            error_counts.get('RuntimeError', 0) == 3,
            f"RuntimeError count: {error_counts.get('RuntimeError', 0)}"
        )
    
    async def test_performance_logging(self):
        """Test performance logging"""
        self.logger.info("\n" + "=" * 60)
        self.logger.info("Testing Performance Logging")
        self.logger.info("=" * 60)
        
        # Test 1: Timing operation
        performance_logger.start_timing('test_operation')
        time.sleep(0.1)
        performance_logger.end_timing('test_operation', context={'test': 'value'})
        
        self.log_result(
            "Performance Logger - Timing",
            True,
            "Timing operation logged"
        )
        
        # Test 2: Metric logging
        performance_logger.log_metric('test_metric', 42.5, 'units', context={'test': 'value'})
        
        self.log_result(
            "Performance Logger - Metric",
            True,
            "Metric logged"
        )
    
    async def test_database_operations(self):
        """Test database operations"""
        self.logger.info("\n" + "=" * 60)
        self.logger.info("Testing Database Operations")
        self.logger.info("=" * 60)
        
        db = SessionLocal()
        
        try:
            # Clean up existing test data
            db.query(QueueItem).filter(QueueItem.message_id.like("test_%")).delete()
            db.query(Message).filter(Message.content.like("Test message%")).delete()
            db.query(DestinationChannel).filter(DestinationChannel.channel_id.like("@test_%")).delete()
            db.query(SourceChannel).filter(SourceChannel.channel_id.like("@test_%")).delete()
            db.query(Bot).filter(Bot.token.like("test_%")).delete()
            db.commit()
            
            # Test 1: Create test bot
            bot = Bot(
                token="test_token_123",
                name="Test Bot",
                is_active=True
            )
            db.add(bot)
            db.commit()
            
            self.log_result(
                "Database - Create Bot",
                bot.id is not None,
                f"Bot ID: {bot.id}"
            )
            
            # Test 2: Create test source channel
            source = SourceChannel(
                bot_id=bot.id,
                channel_id="@test_source",
                title="Test Source",
                is_active=True
            )
            db.add(source)
            db.commit()
            
            self.log_result(
                "Database - Create Source Channel",
                source.id is not None,
                f"Source Channel ID: {source.id}"
            )
            
            # Test 3: Create test destination channel
            dest = DestinationChannel(
                bot_id=bot.id,
                channel_id="@test_dest",
                title="Test Destination",
                is_enabled=True
            )
            db.add(dest)
            db.commit()
            
            self.log_result(
                "Database - Create Destination Channel",
                dest.id is not None,
                f"Destination Channel ID: {dest.id}"
            )
            
            # Test 4: Create test message
            message = Message(
                source_channel_id=source.id,
                bot_id=bot.id,
                telegram_message_id=12345,
                content="Test message content",
                content_hash="test_hash_123"
            )
            db.add(message)
            db.commit()
            
            self.log_result(
                "Database - Create Message",
                message.id is not None,
                f"Message ID: {message.id}"
            )
            
            # Test 5: Create test queue item
            queue_item = QueueItem(
                message_id=message.id,
                destination_channel_id=dest.id,
                state=QueueState.PENDING.value
            )
            db.add(queue_item)
            db.commit()
            
            self.log_result(
                "Database - Create Queue Item",
                queue_item.id is not None,
                f"Queue Item ID: {queue_item.id}"
            )
            
            # Test 6: Query operations
            bots = db.query(Bot).all()
            self.log_result(
                "Database - Query Bots",
                len(bots) >= 1,
                f"Found {len(bots)} bots"
            )
            
            # Cleanup test data
            db.query(QueueItem).filter(QueueItem.id == queue_item.id).delete()
            db.query(Message).filter(Message.id == message.id).delete()
            db.query(DestinationChannel).filter(DestinationChannel.id == dest.id).delete()
            db.query(SourceChannel).filter(SourceChannel.id == source.id).delete()
            db.query(Bot).filter(Bot.id == bot.id).delete()
            db.commit()
            
            self.log_result(
                "Database - Cleanup",
                True,
                "Test data cleaned up"
            )
        
        except Exception as e:
            self.log_result(
                "Database - Operations",
                False,
                f"Error: {str(e)}"
            )
        
        finally:
            db.close()
    
    async def test_queue_manager(self):
        """Test queue manager operations"""
        self.logger.info("\n" + "=" * 60)
        self.logger.info("Testing Queue Manager")
        self.logger.info("=" * 60)
        
        queue_manager = QueueManager()
        
        # Test 1: Get queue stats
        stats = queue_manager.get_queue_stats()
        self.log_result(
            "Queue Manager - Get Stats",
            'total_items' in stats,
            f"Total items: {stats.get('total_items', 0)}"
        )
        
        # Test 2: Get next items
        items = queue_manager.get_next_item(limit=5)
        self.log_result(
            "Queue Manager - Get Next Items",
            isinstance(items, list),
            f"Retrieved {len(items)} items"
        )
    
    async def test_resource_cleanup(self):
        """Test resource cleanup"""
        self.logger.info("\n" + "=" * 60)
        self.logger.info("Testing Resource Cleanup")
        self.logger.info("=" * 60)
        
        # Test 1: Worker shutdown hooks
        worker = BackgroundWorker()
        hook_called = False
        
        async def test_hook():
            nonlocal hook_called
            hook_called = True
        
        worker.add_shutdown_hook(test_hook)
        await worker._run_shutdown_hooks()
        
        self.log_result(
            "Resource Cleanup - Shutdown Hooks",
            hook_called,
            "Shutdown hook executed"
        )
        
        # Test 2: Scraper cleanup
        scraper = MessageScraper()
        await scraper.close()
        
        self.log_result(
            "Resource Cleanup - Scraper",
            True,
            "Scraper closed successfully"
        )
    
    async def test_worker_stress(self):
        """Stress test the worker with rapid state changes"""
        self.logger.info("\n" + "=" * 60)
        self.logger.info("Testing Worker Stress")
        self.logger.info("=" * 60)
        
        worker = BackgroundWorker(poll_interval=0.1, batch_size=1)
        
        # Test rapid start/stop cycles
        for i in range(5):
            await worker.start()
            await asyncio.sleep(0.2)
            await worker.stop()
            await asyncio.sleep(0.1)
        
        self.log_result(
            "Worker Stress - Start/Stop Cycles",
            worker.state == WorkerState.STOPPED,
            "Completed 5 start/stop cycles"
        )
    
    async def run_all_tests(self):
        """Run all production readiness tests"""
        self.logger.info("\n" + "=" * 60)
        self.logger.info("PRODUCTION READINESS TEST SUITE")
        self.logger.info("=" * 60)
        self.logger.info(f"Started at: {datetime.utcnow().isoformat()}")
        
        # Initialize database
        init_db()
        
        # Run tests
        await self.test_rate_limiter()
        await self.test_worker_lifecycle()
        await self.test_error_handling()
        await self.test_performance_logging()
        await self.test_database_operations()
        await self.test_queue_manager()
        await self.test_resource_cleanup()
        await self.test_worker_stress()
        
        # Print summary
        self.logger.info("\n" + "=" * 60)
        self.logger.info("TEST SUMMARY")
        self.logger.info("=" * 60)
        self.logger.info(f"Total Tests: {self.passed + self.failed}")
        self.logger.info(f"Passed: {self.passed}")
        self.logger.info(f"Failed: {self.failed}")
        self.logger.info(f"Success Rate: {(self.passed / (self.passed + self.failed) * 100):.1f}%")
        
        if self.failed == 0:
            self.logger.info("\n[SUCCESS] ALL TESTS PASSED - System is production ready!")
        else:
            self.logger.info("\n[WARNING] SOME TESTS FAILED - Review failures before production deployment")
            self.logger.info("\nFailed Tests:")
            for result in self.results:
                if not result['passed']:
                    self.logger.info(f"  - {result['test']}: {result['message']}")
        
        self.logger.info(f"\nCompleted at: {datetime.utcnow().isoformat()}")
        self.logger.info("=" * 60)
        
        return self.failed == 0


async def main():
    """Main entry point"""
    # Setup logging
    setup_logging()
    
    # Run tests
    suite = ProductionTestSuite()
    success = await suite.run_all_tests()
    
    # Exit with appropriate code
    sys.exit(0 if success else 1)


if __name__ == '__main__':
    asyncio.run(main())
