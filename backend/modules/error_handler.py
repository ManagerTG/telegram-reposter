import logging
import time
import json
from typing import Dict, List, Any, Optional
from datetime import datetime, timedelta
from enum import Enum

from backend.models.base import SessionLocal, QueueItem, LogEntry, DestinationChannel
from backend.config import Config

logger = logging.getLogger(__name__)

class ErrorSeverity(Enum):
    INFO = 'info'
    WARNING = 'warning'
    ERROR = 'error'
    CRITICAL = 'critical'

class ErrorCategory(Enum):
    TELEGRAM_API = 'telegram_api'
    NETWORK = 'network'
    VALIDATION = 'validation'
    DATABASE = 'database'
    RATE_LIMIT = 'rate_limit'
    PERMISSION = 'permission'
    CONTENT = 'content'
    SYSTEM = 'system'

class RetryHandler:
    """Handles retry logic for failed operations"""
    
    def __init__(self, max_retries: int = None, backoff_factor: float = None):
        self.max_retries = max_retries or Config.MAX_RETRIES
        self.backoff_factor = backoff_factor or Config.RETRY_BACKOFF_FACTOR
        self.failure_history = {}
    
    def should_retry(self, error_type: str, error_count: int, last_error_time: float = None) -> bool:
        """Determine if an operation should be retried"""
        if error_count >= self.max_retries:
            return False
        
        # Check for permanent errors (no retry)
        permanent_errors = [
            'invalid token',
            'chat not found',
            'bot was blocked',
            'not enough rights',
            'message not found'
        ]
        
        if any(perm_error in error_type.lower() for perm_error in permanent_errors):
            return False
        
        # Check if we need a cooldown period
        if last_error_time:
            time_since_last = time.time() - last_error_time
            cooldown = self._calculate_cooldown(error_count)
            if time_since_last < cooldown:
                return False
        
        return True
    
    def _calculate_cooldown(self, error_count: int) -> float:
        """Calculate cooldown period based on error count"""
        base_cooldown = 60  # 1 minute
        return min(base_cooldown * (self.backoff_factor ** error_count), 3600)  # Max 1 hour
    
    def get_retry_delay(self, error_count: int, error_type: str = None) -> float:
        """Calculate delay before next retry"""
        base_delay = 60  # 1 minute
        
        # Adjust delay based on error type
        multiplier = 1.0
        if error_type and 'flood' in error_type.lower():
            multiplier = 3.0
        elif error_type and 'rate_limit' in error_type.lower():
            multiplier = 2.0
        
        delay = min(base_delay * (self.backoff_factor ** error_count) * multiplier, 3600)
        
        # Add random jitter (±20%)
        import random
        jitter = random.uniform(-0.2, 0.2)
        return delay * (1 + jitter)
    
    def record_failure(self, operation_id: str, error_type: str, error_message: str):
        """Record a failure for tracking"""
        if operation_id not in self.failure_history:
            self.failure_history[operation_id] = {
                'count': 0,
                'first_failure': time.time(),
                'last_failure': time.time(),
                'errors': []
            }
        
        history = self.failure_history[operation_id]
        history['count'] += 1
        history['last_failure'] = time.time()
        history['errors'].append({
            'type': error_type,
            'message': error_message,
            'timestamp': time.time()
        })
        
        # Trim old errors
        if len(history['errors']) > 10:
            history['errors'] = history['errors'][-10:]
    
    def record_success(self, operation_id: str):
        """Record a success, clearing failure history"""
        if operation_id in self.failure_history:
            del self.failure_history[operation_id]
    
    def get_failure_stats(self, operation_id: str = None) -> Dict:
        """Get failure statistics"""
        if operation_id:
            if operation_id in self.failure_history:
                history = self.failure_history[operation_id]
                return {
                    'operation_id': operation_id,
                    'failure_count': history['count'],
                    'first_failure': datetime.fromtimestamp(history['first_failure']).isoformat(),
                    'last_failure': datetime.fromtimestamp(history['last_failure']).isoformat(),
                    'recent_errors': history['errors'][-5:]
                }
            else:
                return {'operation_id': operation_id, 'failure_count': 0}
        else:
            return {
                'total_operations_tracked': len(self.failure_history),
                'operations_with_failures': [
                    {
                        'operation_id': op_id,
                        'failure_count': data['count'],
                        'last_failure': datetime.fromtimestamp(data['last_failure']).isoformat()
                    }
                    for op_id, data in self.failure_history.items()
                ]
            }

class ErrorLogger:
    """Logs errors and system events"""
    
    def __init__(self):
        self.db = SessionLocal()
    
    def __del__(self):
        self.db.close()
    
    def log(self, level: ErrorSeverity, category: ErrorCategory, 
            message: str, details: Dict = None, component: str = None) -> int:
        """Log an error or system event"""
        log_entry = LogEntry(
            level=level.value,
            component=component or 'system',
            message=message,
            details=json.dumps(details) if details else None,
            timestamp=datetime.utcnow()
        )
        
        self.db.add(log_entry)
        self.db.commit()
        self.db.refresh(log_entry)
        
        # Also log to console based on severity
        log_method = {
            ErrorSeverity.INFO: logger.info,
            ErrorSeverity.WARNING: logger.warning,
            ErrorSeverity.ERROR: logger.error,
            ErrorSeverity.CRITICAL: logger.critical
        }.get(level, logger.info)
        
        log_method(f"[{category.value}] {message}")
        
        return log_entry.id
    
    def get_logs(self, level: str = None, category: str = None, 
                component: str = None, limit: int = 100, 
                hours: int = 24) -> List[Dict]:
        """Retrieve logs with filters"""
        query = self.db.query(LogEntry)
        
        if level:
            query = query.filter(LogEntry.level == level)
        
        if component:
            query = query.filter(LogEntry.component == component)
        
        if hours:
            cutoff = datetime.utcnow() - timedelta(hours=hours)
            query = query.filter(LogEntry.timestamp >= cutoff)
        
        logs = query.order_by(LogEntry.timestamp.desc()).limit(limit).all()
        
        return [self._log_to_dict(log) for log in logs]
    
    def _log_to_dict(self, log: LogEntry) -> Dict:
        """Convert LogEntry to dictionary"""
        return {
            'id': log.id,
            'level': log.level,
            'component': log.component,
            'message': log.message,
            'details': json.loads(log.details) if log.details else None,
            'timestamp': log.timestamp.isoformat() if log.timestamp else None
        }
    
    def get_error_summary(self, hours: int = 24) -> Dict:
        """Get summary of errors in the last N hours"""
        cutoff = datetime.utcnow() - timedelta(hours=hours)
        
        # Count by level
        level_counts = self.db.query(
            LogEntry.level,
            func.count(LogEntry.id).label('count')
        ).filter(
            LogEntry.timestamp >= cutoff
        ).group_by(LogEntry.level).all()
        
        # Count by component
        component_counts = self.db.query(
            LogEntry.component,
            func.count(LogEntry.id).label('count')
        ).filter(
            LogEntry.timestamp >= cutoff,
            LogEntry.level.in_(['error', 'critical'])
        ).group_by(LogEntry.component).all()
        
        # Get recent critical errors
        recent_critical = self.db.query(LogEntry).filter(
            LogEntry.level == 'critical',
            LogEntry.timestamp >= cutoff
        ).order_by(LogEntry.timestamp.desc()).limit(5).all()
        
        return {
            'period_hours': hours,
            'level_counts': {level: count for level, count in level_counts},
            'error_by_component': {component: count for component, count in component_counts},
            'recent_critical_errors': [self._log_to_dict(log) for log in recent_critical],
            'total_errors': sum(count for level, count in level_counts if level in ['error', 'critical'])
        }
    
    def export_logs(self, format: str = 'json', hours: int = 24) -> str:
        """Export logs in specified format"""
        logs = self.get_logs(hours=hours, limit=1000)
        
        if format == 'json':
            return json.dumps(logs, indent=2, default=str)
        elif format == 'csv':
            import csv
            import io
            
            output = io.StringIO()
            writer = csv.DictWriter(output, fieldnames=['timestamp', 'level', 'component', 'message'])
            writer.writeheader()
            
            for log in logs:
                writer.writerow({
                    'timestamp': log['timestamp'],
                    'level': log['level'],
                    'component': log['component'],
                    'message': log['message'][:200]  # Truncate long messages
                })
            
            return output.getvalue()
        else:
            raise ValueError(f"Unsupported format: {format}")

class SafetyMonitor:
    """Monitors system health and triggers safety measures"""
    
    def __init__(self):
        self.db = SessionLocal()
        self.error_logger = ErrorLogger()
        self.cooldown_active = False
        self.cooldown_until = None
        self.error_thresholds = {
            'consecutive_failures': 5,
            'failures_per_minute': 10,
            'flood_errors_per_hour': 3
        }
    
    def check_system_health(self) -> Dict:
        """Check overall system health"""
        health_checks = {
            'database': self._check_database(),
            'queue_health': self._check_queue_health(),
            'channel_health': self._check_channel_health(),
            'error_rate': self._check_error_rate(),
            'cooldown_status': self._check_cooldown_status()
        }
        
        all_healthy = all(check['healthy'] for check in health_checks.values())
        
        return {
            'healthy': all_healthy,
            'checks': health_checks,
            'timestamp': datetime.utcnow().isoformat()
        }
    
    def _check_database(self) -> Dict:
        """Check database connectivity"""
        try:
            self.db.execute("SELECT 1")
            return {'healthy': True, 'message': 'Database connected'}
        except Exception as e:
            return {'healthy': False, 'message': f'Database error: {str(e)}'}
    
    def _check_queue_health(self) -> Dict:
        """Check queue health (failure rate, stuck items)"""
        hour_ago = datetime.utcnow() - timedelta(hours=1)
        
        # Count failures in last hour
        failures = self.db.query(QueueItem).filter(
            QueueItem.state == 'failed',
            QueueItem.updated_at >= hour_ago
        ).count()
        
        # Count stuck items (processing for too long)
        stuck_threshold = datetime.utcnow() - timedelta(minutes=30)
        stuck_items = self.db.query(QueueItem).filter(
            QueueItem.state == 'processing',
            QueueItem.updated_at <= stuck_threshold
        ).count()
        
        healthy = failures < 20 and stuck_items == 0
        
        return {
            'healthy': healthy,
            'failures_last_hour': failures,
            'stuck_items': stuck_items,
            'threshold': 20
        }
    
    def _check_channel_health(self) -> Dict:
        """Check health of destination channels"""
        channels = self.db.query(DestinationChannel).filter(
            DestinationChannel.is_enabled == True
        ).all()
        
        unhealthy_channels = []
        for channel in channels:
            # Check if channel has high failure rate
            day_ago = datetime.utcnow() - timedelta(days=1)
            failures = self.db.query(QueueItem).filter(
                QueueItem.destination_channel_id == channel.id,
                QueueItem.state == 'failed',
                QueueItem.updated_at >= day_ago
            ).count()
            
            total = self.db.query(QueueItem).filter(
                QueueItem.destination_channel_id == channel.id,
                QueueItem.updated_at >= day_ago
            ).count()
            
            failure_rate = failures / total if total > 0 else 0
            
            if failure_rate > 0.5:  # More than 50% failure rate
                unhealthy_channels.append({
                    'channel_id': channel.id,
                    'name': channel.title or channel.channel_id,
                    'failure_rate': failure_rate,
                    'failures': failures,
                    'total': total
                })
        
        healthy = len(unhealthy_channels) == 0
        
        return {
            'healthy': healthy,
            'unhealthy_channels': unhealthy_channels,
            'total_channels': len(channels)
        }
    
    def _check_error_rate(self) -> Dict:
        """Check error rate in logs"""
        minute_ago = datetime.utcnow() - timedelta(minutes=1)
        
        errors = self.db.query(LogEntry).filter(
            LogEntry.level.in_(['error', 'critical']),
            LogEntry.timestamp >= minute_ago
        ).count()
        
        healthy = errors < self.error_thresholds['failures_per_minute']
        
        return {
            'healthy': healthy,
            'errors_last_minute': errors,
            'threshold': self.error_thresholds['failures_per_minute']
        }
    
    def _check_cooldown_status(self) -> Dict:
        """Check if cooldown is active"""
        if self.cooldown_active and self.cooldown_until:
            if datetime.utcnow() < self.cooldown_until:
                remaining = (self.cooldown_until - datetime.utcnow()).total_seconds()
                return {
                    'healthy': False,
                    'cooldown_active': True,
                    'cooldown_until': self.cooldown_until.isoformat(),
                    'remaining_seconds': remaining,
                    'message': 'System in cooldown'
                }
            else:
                self.cooldown_active = False
                self.cooldown_until = None
        
        return {
            'healthy': True,
            'cooldown_active': False,
            'message': 'No cooldown active'
        }
    
    def trigger_cooldown(self, duration_minutes: int = 30, reason: str = None):
        """Trigger a system cooldown (pause operations)"""
        self.cooldown_active = True
        self.cooldown_until = datetime.utcnow() + timedelta(minutes=duration_minutes)
        
        self.error_logger.log(
            ErrorSeverity.WARNING,
            ErrorCategory.SYSTEM,
            f"System cooldown triggered for {duration_minutes} minutes",
            {'reason': reason, 'cooldown_until': self.cooldown_until.isoformat()},
            'safety_monitor'
        )
        
        logger.warning(f"Safety cooldown triggered: {reason}. Will resume at {self.cooldown_until}")
    
    def check_and_trigger_cooldown(self) -> bool:
        """Check conditions and trigger cooldown if necessary"""
        health = self.check_system_health()
        
        # Check for critical issues
        critical_issues = []
        
        if not health['checks']['error_rate']['healthy']:
            critical_issues.append(f"High error rate: {health['checks']['error_rate']['errors_last_minute']} errors/min")
        
        if not health['checks']['queue_health']['healthy']:
            critical_issues.append(f"Queue health poor: {health['checks']['queue_health']['failures_last_hour']} failures/hour")
        
        if not health['checks']['channel_health']['healthy']:
            unhealthy_channels = health['checks']['channel_health']['unhealthy_channels']
            critical_issues.append(f"{len(unhealthy_channels)} channels with high failure rate")
        
        if critical_issues:
            reason = "; ".join(critical_issues)
            self.trigger_cooldown(duration_minutes=60, reason=reason)
            return True
        
        return False
    
    def get_safety_status(self) -> Dict:
        """Get current safety status"""
        health = self.check_system_health()
        
        return {
            'overall_health': health['healthy'],
            'cooldown_active': self.cooldown_active,
            'cooldown_until': self.cooldown_until.isoformat() if self.cooldown_until else None,
            'health_checks': health['checks'],
            'error_thresholds': self.error_thresholds,
            'timestamp': datetime.utcnow().isoformat()
        }