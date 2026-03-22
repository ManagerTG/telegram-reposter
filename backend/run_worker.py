#!/usr/bin/env python3
"""
Standalone Background Worker for Telegram Reposter

This script runs the background worker as a standalone process, independent
from the Flask API. It's designed for production deployment where the worker
runs continuously 24/7.

Usage:
    python run_worker.py

Environment Variables:
    See .env.example for required configuration
"""

import asyncio
import logging
import os
import sys
from pathlib import Path

# Add backend directory to path
backend_dir = Path(__file__).parent
sys.path.insert(0, str(backend_dir))

from backend.config import Config
from backend.modules.worker import BackgroundWorker
from backend.modules.scraper import MessageScraper
from backend.utils.logging_config import setup_logging, performance_logger, error_tracker, get_logger


async def main():
    """Main entry point for the worker"""
    setup_logging()
    logger = get_logger('worker')
    
    logger.info("=" * 60)
    logger.info("Telegram Reposter Background Worker")
    logger.info("=" * 60)
    logger.info(f"Log level: {Config.LOG_LEVEL}")
    logger.info(f"Poll interval: {Config.WORKER_POLL_INTERVAL}s")
    logger.info(f"Batch size: {Config.WORKER_BATCH_SIZE}")
    logger.info(f"Base delay: {Config.WORKER_BASE_DELAY}s")
    logger.info(f"Max delay: {Config.WORKER_MAX_DELAY}s")
    logger.info("=" * 60)
    
    # Create worker instance
    worker = BackgroundWorker(
        poll_interval=Config.WORKER_POLL_INTERVAL,
        batch_size=Config.WORKER_BATCH_SIZE
    )
    
    # Add shutdown hooks for resource cleanup
    scraper = MessageScraper()
    worker.add_shutdown_hook(scraper.close)
    
    # Start the worker
    logger.info("Starting worker...")
    await worker.start()
    logger.info("Worker started successfully")
    
    # Keep running until interrupted
    try:
        while worker.state.value not in ['stopped', 'stopping']:
            await asyncio.sleep(1)
            
            # Log status periodically
            status = worker.get_status()
            if status['stats']['processed'] > 0 and status['stats']['processed'] % 10 == 0:
                logger.info(
                    f"Worker status: {status['stats']['processed']} processed, "
                    f"{status['stats']['succeeded']} succeeded, "
                    f"{status['stats']['failed']} failed, "
                    f"{status['stats']['skipped']} skipped"
                )
                
                # Log performance metrics
                performance_logger.log_metric(
                    'queue_processing_rate',
                    status['stats']['processed'] / (status['uptime_seconds'] or 1),
                    'items/sec'
                )
                
                # Log error counts
                error_counts = error_tracker.get_error_counts()
                if error_counts:
                    logger.info(f"Error counts: {error_counts}")
    
    except KeyboardInterrupt:
        logger.info("Keyboard interrupt received")
    
    except Exception as e:
        logger.error(f"Fatal error in worker: {e}", exc_info=True)
        error_tracker.log_error(e, context={'fatal': True})
    
    finally:
        logger.info("Shutting down worker...")
        await worker.stop()
        
        # Log final statistics
        status = worker.get_status()
        logger.info("=" * 60)
        logger.info("Final Statistics:")
        logger.info(f"  Total processed: {status['stats']['processed']}")
        logger.info(f"  Succeeded: {status['stats']['succeeded']}")
        logger.info(f"  Failed: {status['stats']['failed']}")
        logger.info(f"  Skipped: {status['stats']['skipped']}")
        logger.info(f"  Uptime: {status['uptime_seconds']:.2f}s")
        logger.info(f"  FloodWait errors: {status['rate_limiter']['flood_wait_count']}")
        logger.info("=" * 60)
        logger.info("Worker shutdown complete")


if __name__ == '__main__':
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger = logging.getLogger(__name__)
        logger.info("Worker terminated by user")
        sys.exit(0)
    except Exception as e:
        logger = logging.getLogger(__name__)
        logger.error(f"Worker crashed: {e}", exc_info=True)
        sys.exit(1)
