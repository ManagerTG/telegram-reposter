import asyncio
import logging
from typing import Dict, List, Any, Optional
from datetime import datetime, timedelta
import time

from backend.models.base import SessionLocal, Bot, SourceChannel, DestinationChannel, QueueItem
from backend.modules.telegram_client import TelegramValidator, TelegramClient
from backend.modules.error_handler import ErrorLogger, ErrorSeverity, ErrorCategory

logger = logging.getLogger(__name__)

class ChannelMonitor:
    """Monitors channel health and permissions"""
    
    def __init__(self):
        self.db = SessionLocal()
        self.error_logger = ErrorLogger()
        self.check_interval = 3600  # 1 hour
        self.monitoring_tasks = {}
    
    def __del__(self):
        self.db.close()
    
    async def start_monitoring(self):
        """Start periodic monitoring of all channels"""
        logger.info("Starting channel health monitoring")
        
        while True:
            try:
                await self.check_all_channels()
                await asyncio.sleep(self.check_interval)
            except Exception as e:
                logger.error(f"Error in channel monitoring: {e}")
                await asyncio.sleep(300)  # Wait 5 minutes on error
    
    async def check_all_channels(self):
        """Check health of all channels"""
        logger.debug("Running periodic channel health check")
        
        # Check source channels
        source_channels = self.db.query(SourceChannel).filter(
            SourceChannel.is_active == True
        ).all()
        
        for channel in source_channels:
            await self.check_source_channel(channel.id)
            await asyncio.sleep(1)  # Rate limiting
        
        # Check destination channels
        dest_channels = self.db.query(DestinationChannel).filter(
            DestinationChannel.is_enabled == True
        ).all()
        
        for channel in dest_channels:
            await self.check_destination_channel(channel.id)
            await asyncio.sleep(1)  # Rate limiting
        
        logger.info(f"Channel health check completed: {len(source_channels)} source, {len(dest_channels)} destination channels")
    
    async def check_source_channel(self, channel_id: int) -> Dict:
        """Check health of a source channel"""
        channel = self.db.query(SourceChannel).filter(SourceChannel.id == channel_id).first()
        if not channel:
            return {'healthy': False, 'error': 'Channel not found'}
        
        bot = self.db.query(Bot).filter(Bot.id == channel.bot_id).first()
        if not bot or not bot.is_active:
            channel.is_active = False
            self.db.commit()
            return {'healthy': False, 'error': 'Bot not active'}
        
        try:
            # Validate channel
            result = await TelegramValidator.validate_source_channel(bot.token, channel.channel_id)
            
            if result['is_valid']:
                # Update channel info
                if result.get('channel_info'):
                    channel.username = result['channel_info'].get('username')
                    channel.title = result['channel_info'].get('title')
                
                channel.verification_status = 'valid'
                channel.verification_error = None
                channel.is_active = True
                
                self.db.commit()
                
                return {
                    'healthy': True,
                    'channel_id': channel_id,
                    'message': 'Source channel is healthy'
                }
            else:
                # Channel is no longer valid
                channel.verification_status = 'invalid'
                channel.verification_error = result.get('error', 'Unknown error')
                channel.is_active = False
                self.db.commit()
                
                self.error_logger.log(
                    ErrorSeverity.WARNING,
                    ErrorCategory.VALIDATION,
                    f"Source channel {channel.channel_id} is no longer accessible",
                    {'channel_id': channel_id, 'error': result.get('error')},
                    'channel_monitor'
                )
                
                return {
                    'healthy': False,
                    'channel_id': channel_id,
                    'error': result.get('error'),
                    'action': 'Channel disabled'
                }
                
        except Exception as e:
            logger.error(f"Error checking source channel {channel_id}: {e}")
            
            self.error_logger.log(
                ErrorSeverity.ERROR,
                ErrorCategory.VALIDATION,
                f"Error checking source channel {channel.channel_id}",
                {'channel_id': channel_id, 'error': str(e)},
                'channel_monitor'
            )
            
            return {
                'healthy': False,
                'channel_id': channel_id,
                'error': str(e)
            }
    
    async def check_destination_channel(self, channel_id: int) -> Dict:
        """Check health of a destination channel"""
        channel = self.db.query(DestinationChannel).filter(DestinationChannel.id == channel_id).first()
        if not channel:
            return {'healthy': False, 'error': 'Channel not found'}
        
        bot = self.db.query(Bot).filter(Bot.id == channel.bot_id).first()
        if not bot or not bot.is_active:
            channel.is_enabled = False
            self.db.commit()
            return {'healthy': False, 'error': 'Bot not active'}
        
        try:
            # Validate channel
            result = await TelegramValidator.validate_destination_channel(bot.token, channel.channel_id)
            
            if result['is_valid']:
                # Update channel info
                if result.get('channel_info'):
                    channel.username = result['channel_info'].get('username')
                    channel.title = result['channel_info'].get('title')
                
                channel.verification_status = 'valid'
                channel.verification_error = None
                channel.is_enabled = True
                
                self.db.commit()
                
                return {
                    'healthy': True,
                    'channel_id': channel_id,
                    'message': 'Destination channel is healthy',
                    'test_message_sent': result.get('test_message_sent', False)
                }
            else:
                # Channel is no longer valid
                channel.verification_status = 'invalid'
                channel.verification_error = result.get('error', 'Unknown error')
                channel.is_enabled = False
                self.db.commit()
                
                self.error_logger.log(
                    ErrorSeverity.WARNING,
                    ErrorCategory.VALIDATION,
                    f"Destination channel {channel.channel_id} is no longer accessible",
                    {'channel_id': channel_id, 'error': result.get('error')},
                    'channel_monitor'
                )
                
                # Pause queue items for this channel
                self._pause_channel_queue(channel_id)
                
                return {
                    'healthy': False,
                    'channel_id': channel_id,
                    'error': result.get('error'),
                    'action': 'Channel disabled and queue paused'
                }
                
        except Exception as e:
            logger.error(f"Error checking destination channel {channel_id}: {e}")
            
            self.error_logger.log(
                ErrorSeverity.ERROR,
                ErrorCategory.VALIDATION,
                f"Error checking destination channel {channel.channel_id}",
                {'channel_id': channel_id, 'error': str(e)},
                'channel_monitor'
            )
            
            return {
                'healthy': False,
                'channel_id': channel_id,
                'error': str(e)
            }
    
    def _pause_channel_queue(self, channel_id: int):
        """Pause all queue items for a channel"""
        queue_items = self.db.query(QueueItem).filter(
            QueueItem.destination_channel_id == channel_id,
            QueueItem.state.in_(['pending', 'retrying'])
        ).all()
        
        for item in queue_items:
            item.state = 'skipped'
            item.last_error = f"Channel {channel_id} disabled during health check"
        
        self.db.commit()
        
        logger.info(f"Paused {len(queue_items)} queue items for channel {channel_id}")
    
    def get_channel_health_stats(self) -> Dict:
        """Get overall channel health statistics"""
        total_source = self.db.query(SourceChannel).count()
        healthy_source = self.db.query(SourceChannel).filter(
            SourceChannel.is_active == True,
            SourceChannel.verification_status == 'valid'
        ).count()
        
        total_dest = self.db.query(DestinationChannel).count()
        healthy_dest = self.db.query(DestinationChannel).filter(
            DestinationChannel.is_enabled == True,
            DestinationChannel.verification_status == 'valid'
        ).count()
        
        # Recently failed channels (last 24 hours)
        day_ago = datetime.utcnow() - timedelta(days=1)
        
        failed_source = self.db.query(SourceChannel).filter(
            SourceChannel.verification_status.in_(['invalid', 'error']),
            SourceChannel.last_scraped >= day_ago
        ).count()
        
        failed_dest = self.db.query(DestinationChannel).filter(
            DestinationChannel.verification_status.in_(['invalid', 'error']),
            DestinationChannel.last_posted >= day_ago
        ).count()
        
        return {
            'source_channels': {
                'total': total_source,
                'healthy': healthy_source,
                'unhealthy': total_source - healthy_source,
                'recently_failed': failed_source,
                'health_percentage': (healthy_source / total_source * 100) if total_source > 0 else 100
            },
            'destination_channels': {
                'total': total_dest,
                'healthy': healthy_dest,
                'unhealthy': total_dest - healthy_dest,
                'recently_failed': failed_dest,
                'health_percentage': (healthy_dest / total_dest * 100) if total_dest > 0 else 100
            },
            'timestamp': datetime.utcnow().isoformat()
        }
    
    def get_problem_channels(self, limit: int = 20) -> Dict:
        """Get list of channels with problems"""
        problem_source = self.db.query(SourceChannel).filter(
            SourceChannel.verification_status.in_(['invalid', 'error'])
        ).limit(limit).all()
        
        problem_dest = self.db.query(DestinationChannel).filter(
            DestinationChannel.verification_status.in_(['invalid', 'error'])
        ).limit(limit).all()
        
        return {
            'source_channels': [
                {
                    'id': ch.id,
                    'channel_id': ch.channel_id,
                    'title': ch.title,
                    'verification_status': ch.verification_status,
                    'verification_error': ch.verification_error,
                    'last_scraped': ch.last_scraped.isoformat() if ch.last_scraped else None
                }
                for ch in problem_source
            ],
            'destination_channels': [
                {
                    'id': ch.id,
                    'channel_id': ch.channel_id,
                    'title': ch.title,
                    'verification_status': ch.verification_status,
                    'verification_error': ch.verification_error,
                    'last_posted': ch.last_posted.isoformat() if ch.last_posted else None,
                    'failure_rate': (
                        ch.failed_posts / (ch.total_posts + ch.failed_posts) * 100
                        if (ch.total_posts + ch.failed_posts) > 0 else 0
                    )
                }
                for ch in problem_dest
            ]
        }
    
    async def force_recheck_channel(self, channel_id: int, channel_type: str = 'destination') -> Dict:
        """Force recheck of a specific channel"""
        if channel_type == 'source':
            return await self.check_source_channel(channel_id)
        else:
            return await self.check_destination_channel(channel_id)
    
    def get_channel_performance(self, channel_id: int, days: int = 7) -> Dict:
        """Get performance metrics for a channel"""
        channel = self.db.query(DestinationChannel).filter(DestinationChannel.id == channel_id).first()
        if not channel:
            return {'error': 'Channel not found'}
        
        # Calculate success rate
        total_posts = channel.total_posts or 0
        failed_posts = channel.failed_posts or 0
        success_rate = (
            total_posts / (total_posts + failed_posts) * 100
            if (total_posts + failed_posts) > 0 else 100
        )
        
        # Get recent queue stats
        day_ago = datetime.utcnow() - timedelta(days=days)
        
        recent_stats = self.db.query(
            QueueItem.state,
            func.count(QueueItem.id).label('count')
        ).filter(
            QueueItem.destination_channel_id == channel_id,
            QueueItem.updated_at >= day_ago
        ).group_by(QueueItem.state).all()
        
        # Calculate average processing time
        completed_items = self.db.query(QueueItem).filter(
            QueueItem.destination_channel_id == channel_id,
            QueueItem.state == 'posted',
            QueueItem.posted_at.isnot(None),
            QueueItem.created_at.isnot(None)
        ).limit(100).all()
        
        avg_processing_time = None
        if completed_items:
            total_seconds = sum(
                (item.posted_at - item.created_at).total_seconds()
                for item in completed_items
                if item.posted_at and item.created_at
            )
            avg_processing_time = total_seconds / len(completed_items)
        
        return {
            'channel_id': channel_id,
            'channel_name': channel.title or channel.channel_id,
            'total_posts': total_posts,
            'failed_posts': failed_posts,
            'success_rate': success_rate,
            'recent_stats': {state: count for state, count in recent_stats},
            'avg_processing_time_seconds': avg_processing_time,
            'last_posted': channel.last_posted.isoformat() if channel.last_posted else None,
            'verification_status': channel.verification_status,
            'is_enabled': channel.is_enabled
        }


class ChannelHealthDashboard:
    """Provides health dashboard for channels"""
    
    def __init__(self):
        self.monitor = ChannelMonitor()
    
    def get_dashboard_data(self) -> Dict:
        """Get comprehensive dashboard data"""
        health_stats = self.monitor.get_channel_health_stats()
        problem_channels = self.monitor.get_problem_channels(limit=10)
        
        # Get bot health
        db = SessionLocal()
        total_bots = db.query(Bot).count()
        active_bots = db.query(Bot).filter(Bot.is_active == True).count()
        valid_bots = db.query(Bot).filter(Bot.validation_status == 'valid').count()
        db.close()
        
        # Calculate overall system health score
        source_health = health_stats['source_channels']['health_percentage']
        dest_health = health_stats['destination_channels']['health_percentage']
        bot_health = (valid_bots / total_bots * 100) if total_bots > 0 else 100
        
        overall_health = (source_health + dest_health + bot_health) / 3
        
        return {
            'overall_health_score': overall_health,
            'health_status': (
                'healthy' if overall_health > 80 else
                'degraded' if overall_health > 50 else
                'critical'
            ),
            'bots': {
                'total': total_bots,
                'active': active_bots,
                'valid': valid_bots,
                'health_percentage': bot_health
            },
            'source_channels': health_stats['source_channels'],
            'destination_channels': health_stats['destination_channels'],
            'problem_channels': problem_channels,
            'recommendations': self._generate_recommendations(health_stats, problem_channels),
            'timestamp': datetime.utcnow().isoformat()
        }
    
    def _generate_recommendations(self, health_stats: Dict, problem_channels: Dict) -> List[str]:
        """Generate recommendations based on health data"""
        recommendations = []
        
        # Source channel recommendations
        if health_stats['source_channels']['unhealthy'] > 0:
            recommendations.append(
                f"Fix {health_stats['source_channels']['unhealthy']} unhealthy source channels"
            )
        
        if health_stats['source_channels']['recently_failed'] > 0:
            recommendations.append(
                f"Investigate {health_stats['source_channels']['recently_failed']} recently failed source channels"
            )
        
        # Destination channel recommendations
        if health_stats['destination_channels']['unhealthy'] > 0:
            recommendations.append(
                f"Fix {health_stats['destination_channels']['unhealthy']} unhealthy destination channels"
            )
        
        if health_stats['destination_channels']['recently_failed'] > 0:
            recommendations.append(
                f"Investigate {health_stats['destination_channels']['recently_failed']} recently failed destination channels"
            )
        
        # Specific channel recommendations
        if problem_channels['source_channels']:
            for channel in problem_channels['source_channels'][:3]:
                recommendations.append(
                    f"Recheck source channel: {channel['title'] or channel['channel_id']} "
                    f"(Error: {channel['verification_error'][:50]}...)"
                )
        
        if problem_channels['destination_channels']:
            for channel in problem_channels['destination_channels'][:3]:
                if channel.get('failure_rate', 0) > 50:
                    recommendations.append(
                        f"High failure rate ({channel['failure_rate']:.1f}%) for "
                        f"destination channel: {channel['title'] or channel['channel_id']}"
                    )
        
        return recommendations[:5]  # Limit to top 5 recommendations