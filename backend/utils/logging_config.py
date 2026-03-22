"""
Enhanced Logging Configuration for Telegram Reposter

This module provides a comprehensive logging system with:
- Structured logging with JSON format support
- Log rotation to prevent disk space issues
- Separate log files for different components
- Configurable log levels per component
- Performance metrics logging
- Error tracking and alerting
"""

import logging
import logging.handlers
import os
import sys
from datetime import datetime
from pathlib import Path
from typing import Optional, Dict, Any
import json

from backend.config import Config


class JSONFormatter(logging.Formatter):
    """
    Custom JSON formatter for structured logging.
    
    Outputs logs in JSON format for better parsing and analysis.
    """
    
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._skip_fields = {'name', 'msg', 'args', 'levelname', 'levelno', 
                           'pathname', 'filename', 'module', 'exc_info',
                           'exc_text', 'stack_info', 'lineno', 'funcName',
                           'created', 'msecs', 'relativeCreated', 'thread',
                           'threadName', 'processName', 'process'}
    
    def format(self, record: logging.LogRecord) -> str:
        """Format log record as JSON"""
        log_entry = {
            'timestamp': datetime.utcnow().isoformat() + 'Z',
            'level': record.levelname,
            'logger': record.name,
            'message': record.getMessage(),
            'module': record.module,
            'function': record.funcName,
            'line': record.lineno,
        }
        
        # Add extra fields if present
        for key, value in record.__dict__.items():
            if key not in self._skip_fields and not key.startswith('_'):
                log_entry[key] = value
        
        # Add exception info if present
        if record.exc_info:
            log_entry['exception'] = self.formatException(record.exc_info)
        
        # Add stack trace if present
        if record.stack_info:
            log_entry['stack_trace'] = self.formatStack(record.stack_info)
        
        return json.dumps(log_entry)


class ComponentFilter(logging.Filter):
    """
    Filter logs by component name.
    
    Allows setting different log levels for different components.
    """
    
    def __init__(self, component: str, level: int = logging.INFO):
        super().__init__()
        self.component = component
        self.level = level
    
    def filter(self, record: logging.LogRecord) -> bool:
        """Filter log records based on component and level"""
        # Check if this record belongs to the component
        if record.name.startswith(self.component):
            return record.levelno >= self.level
        return True


class PerformanceLogger:
    """
    Logger for performance metrics and timing information.
    
    Tracks execution times, queue processing rates, and other metrics.
    """
    
    def __init__(self, name: str = 'performance'):
        self.logger = logging.getLogger(name)
        self._timings: Dict[str, float] = {}
    
    def log_timing(self, operation: str, duration: float, **kwargs):
        """
        Log timing information for an operation.
        
        Args:
            operation: Name of the operation
            duration: Duration in seconds
            **kwargs: Additional context
        """
        self.logger.info(
            f"Operation: {operation}, Duration: {duration:.3f}s",
            extra={
                'operation': operation,
                'duration_seconds': duration,
                **kwargs
            }
        )
    
    def log_metric(self, metric_name: str, value: float, unit: str = '', **kwargs):
        """
        Log a metric value.
        
        Args:
            metric_name: Name of the metric
            value: Metric value
            unit: Unit of measurement
            **kwargs: Additional context
        """
        self.logger.info(
            f"Metric: {metric_name} = {value}{unit}",
            extra={
                'metric_name': metric_name,
                'metric_value': value,
                'metric_unit': unit,
                **kwargs
            }
        )
    
    def start_timing(self, operation: str):
        """Start timing an operation"""
        self._timings[operation] = datetime.utcnow().timestamp()
    
    def end_timing(self, operation: str, **kwargs):
        """End timing an operation and log the result"""
        if operation in self._timings:
            duration = datetime.utcnow().timestamp() - self._timings[operation]
            self.log_timing(operation, duration, **kwargs)
            del self._timings[operation]


class ErrorTracker:
    """
    Track and log errors with context for debugging.
    
    Provides enhanced error logging with stack traces and context.
    """
    
    def __init__(self, name: str = 'error_tracker'):
        self.logger = logging.getLogger(name)
        self._error_counts: Dict[str, int] = {}
    
    def log_error(self, error: Exception, context: Optional[Dict[str, Any]] = None):
        """
        Log an error with full context.
        
        Args:
            error: The exception to log
            context: Additional context information
        """
        error_type = type(error).__name__
        error_message = str(error)
        
        # Count errors by type
        self._error_counts[error_type] = self._error_counts.get(error_type, 0) + 1
        
        # Log the error
        self.logger.error(
            f"Error: {error_type}: {error_message}",
            exc_info=error,
            extra={
                'error_type': error_type,
                'error_message': error_message,
                'error_count': self._error_counts[error_type],
                **(context or {})
            }
        )
    
    def get_error_counts(self) -> Dict[str, int]:
        """Get error counts by type"""
        return self._error_counts.copy()


def setup_logging(
    log_level: str = None,
    log_file: str = None,
    use_json: bool = False,
    component_levels: Optional[Dict[str, str]] = None
) -> logging.Logger:
    """
    Setup comprehensive logging configuration.
    
    Args:
        log_level: Global log level (DEBUG, INFO, WARNING, ERROR, CRITICAL)
        log_file: Path to log file
        use_json: Whether to use JSON format for logs
        component_levels: Dictionary mapping component names to log levels
        
    Returns:
        The root logger
    """
    # Use config values if not provided
    log_level = log_level or Config.LOG_LEVEL
    log_file = log_file or Config.LOG_FILE
    
    # Create logs directory if it doesn't exist
    log_path = Path(log_file)
    log_dir = log_path.parent
    log_dir.mkdir(parents=True, exist_ok=True)
    
    # Get root logger
    root_logger = logging.getLogger()
    root_logger.setLevel(getattr(logging, log_level.upper()))
    
    # Remove existing handlers
    root_logger.handlers.clear()
    
    # Create formatters
    if use_json:
        formatter = JSONFormatter()
    else:
        formatter = logging.Formatter(
            fmt='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
            datefmt='%Y-%m-%d %H:%M:%S'
        )
    
    # Console handler
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setLevel(getattr(logging, log_level.upper()))
    console_handler.setFormatter(formatter)
    root_logger.addHandler(console_handler)
    
    # File handler with rotation
    file_handler = logging.handlers.RotatingFileHandler(
        log_file,
        maxBytes=10 * 1024 * 1024,  # 10 MB
        backupCount=10
    )
    file_handler.setLevel(logging.DEBUG)  # File gets all logs
    file_handler.setFormatter(formatter)
    root_logger.addHandler(file_handler)
    
    # Separate error log file
    error_log_file = log_dir / 'errors.log'
    error_handler = logging.handlers.RotatingFileHandler(
        str(error_log_file),
        maxBytes=5 * 1024 * 1024,  # 5 MB
        backupCount=5
    )
    error_handler.setLevel(logging.ERROR)
    error_handler.setFormatter(formatter)
    root_logger.addHandler(error_handler)
    
    # Component-specific log levels
    if component_levels:
        for component, level in component_levels.items():
            component_logger = logging.getLogger(component)
            component_logger.setLevel(getattr(logging, level.upper()))
    
    # Set specific log levels for noisy components
    logging.getLogger('urllib3').setLevel(logging.WARNING)
    logging.getLogger('aiohttp').setLevel(logging.WARNING)
    logging.getLogger('telethon').setLevel(logging.INFO)
    
    # Log startup message
    logger = logging.getLogger(__name__)
    logger.info("=" * 60)
    logger.info("Logging system initialized")
    logger.info(f"Log level: {log_level}")
    logger.info(f"Log file: {log_file}")
    logger.info(f"JSON format: {use_json}")
    logger.info("=" * 60)
    
    return root_logger


def get_logger(name: str) -> logging.Logger:
    """
    Get a logger instance for a specific component.
    
    Args:
        name: Name of the logger/component
        
    Returns:
        Logger instance
    """
    return logging.getLogger(name)


# Global instances
performance_logger = PerformanceLogger()
error_tracker = ErrorTracker()


def init_logging():
    """Initialize logging system with default configuration"""
    setup_logging(
        log_level=Config.LOG_LEVEL,
        log_file=Config.LOG_FILE,
        use_json=os.getenv('LOG_JSON', 'false').lower() == 'true'
    )


if __name__ == '__main__':
    # Test logging configuration
    init_logging()
    
    logger = get_logger('test')
    logger.debug("Debug message")
    logger.info("Info message")
    logger.warning("Warning message")
    logger.error("Error message")
    
    # Test performance logging
    performance_logger.start_timing('test_operation')
    import time
    time.sleep(0.1)
    performance_logger.end_timing('test_operation', context={'test': 'value'})
    
    # Test error tracking
    try:
        raise ValueError("Test error")
    except Exception as e:
        error_tracker.log_error(e, context={'test_context': 'value'})
    
    print("Logging test complete")
