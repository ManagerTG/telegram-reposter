from flask import Flask, request, jsonify, send_from_directory
from flask_cors import CORS
import logging
import os
import json
import asyncio
from datetime import datetime
from functools import wraps
from sqlalchemy import func

from backend.config import Config
from backend.models.base import init_db, SessionLocal
from backend.modules.bot_manager import BotManager
from backend.modules.scraper import MessageScraper
from backend.modules.queue_manager import QueueManager
from backend.modules.scheduler import AdvancedScheduler, SchedulerManager
from backend.modules.error_handler import ErrorLogger, SafetyMonitor, ErrorSeverity, ErrorCategory
from backend.modules.content_transformer import ContentTransformer
from backend.modules.channel_monitor import ChannelMonitor, ChannelHealthDashboard
from backend.modules.worker import get_worker

# Initialize Flask app
app = Flask(__name__)
CORS(app)  # Enable CORS for frontend

# Validate configuration on startup
Config.validate()

# Initialize database
init_db()

# Initialize modules
bot_manager = BotManager()
scraper = MessageScraper()
queue_manager = QueueManager()
scheduler = AdvancedScheduler()
scheduler_manager = SchedulerManager()
error_logger = ErrorLogger()
safety_monitor = SafetyMonitor()
content_transformer = ContentTransformer()
channel_monitor = ChannelMonitor()
health_dashboard = ChannelHealthDashboard()

# Configure logging
logging.basicConfig(level=getattr(logging, Config.LOG_LEVEL))
logger = logging.getLogger(__name__)

# API Key authentication
def require_api_key(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        api_key = request.headers.get('X-API-Key') or request.args.get('api_key')
        if api_key and api_key == Config.API_KEY:
            return f(*args, **kwargs)
        else:
            return jsonify({'error': 'Invalid or missing API key'}), 401
    return decorated

@app.route('/')
def index():
    return jsonify({
        'name': 'Telegram Reposter API',
        'version': '1.0.0',
        'status': 'running',
        'endpoints': {
            '/api/bots': 'Bot management',
            '/api/channels': 'Channel management',
            '/api/queue': 'Queue management',
            '/api/scheduler': 'Scheduler control',
            '/api/logs': 'Logs and errors',
            '/api/health': 'System health',
            '/api/settings': 'Settings management'
        }
    })

# Bot Management Endpoints
@app.route('/api/bots', methods=['GET'])
@require_api_key
def get_bots():
    """Get all bots"""
    active_only = request.args.get('active_only', 'false').lower() == 'true'
    bots = bot_manager.get_bots(active_only=active_only)
    return jsonify({'bots': bots})

@app.route('/api/bots', methods=['POST'])
@require_api_key
def add_bot():
    """Add a new bot"""
    data = request.json
    if not data or 'token' not in data:
        return jsonify({'error': 'Bot token is required'}), 400
    
    token = data['token']
    name = data.get('name')
    
    result = bot_manager.add_bot(token, name)
    return jsonify(result), 201 if result.get('success') else 400

@app.route('/api/bots/<int:bot_id>', methods=['DELETE'])
@require_api_key
def delete_bot(bot_id):
    """Delete a bot"""
    result = bot_manager.delete_bot(bot_id)
    return jsonify(result), 200 if result.get('success') else 404

@app.route('/api/bots/<int:bot_id>/toggle', methods=['POST'])
@require_api_key
def toggle_bot(bot_id):
    """Enable/disable a bot"""
    data = request.json
    if not data or 'active' not in data:
        return jsonify({'error': 'Active status is required'}), 400
    
    result = bot_manager.toggle_bot(bot_id, data['active'])
    return jsonify(result), 200 if result.get('success') else 404

# Source Channel Endpoints
@app.route('/api/source-channels', methods=['GET'])
@require_api_key
def get_source_channels():
    """Get all source channels"""
    bot_id = request.args.get('bot_id', type=int)
    channels = bot_manager.get_source_channels(bot_id)
    return jsonify({'channels': channels})

@app.route('/api/source-channels', methods=['POST'])
@require_api_key
def add_source_channel():
    """Add a source channel"""
    data = request.json
    if not data or 'bot_id' not in data or 'channel_id' not in data:
        return jsonify({'error': 'Bot ID and channel ID are required'}), 400
    
    result = bot_manager.add_source_channel(data['bot_id'], data['channel_id'])
    return jsonify(result), 201 if result.get('success') else 400

@app.route('/api/source-channels/<int:channel_id>/scrape', methods=['POST'])
@require_api_key
def scrape_channel(channel_id):
    """Scrape messages from a source channel using Telethon (MTProto)"""
    limit = request.json.get('limit', 100) if request.json else 100
    resume = request.json.get('resume', True) if request.json else True
    
    # Run async function in event loop
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    try:
        result = loop.run_until_complete(scraper.scrape_channel(channel_id, limit=limit, resume=resume))
    finally:
        loop.close()
    
    return jsonify(result), 200 if result.get('success') else 400

@app.route('/api/scraper/telethon/status', methods=['GET'])
@require_api_key
def get_telethon_status():
    """Check Telethon authorization status"""
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    try:
        client = loop.run_until_complete(scraper._get_telethon_client())
        is_authorized = loop.run_until_complete(client.is_user_authorized())
        
        if is_authorized:
            me = loop.run_until_complete(client.get_me())
            return jsonify({
                'authorized': True,
                'user': {
                    'id': me.id,
                    'first_name': me.first_name,
                    'last_name': me.last_name,
                    'username': me.username,
                    'phone': me.phone
                }
            })
        else:
            return jsonify({
                'authorized': False,
                'message': 'Telethon client not authorized. Run authorization script.'
            }), 400
    except Exception as e:
        return jsonify({
            'authorized': False,
            'error': str(e)
        }), 400
    finally:
        loop.close()

@app.route('/api/scraper/telethon/disconnect', methods=['POST'])
@require_api_key
def disconnect_telethon():
    """Disconnect Telethon client"""
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    try:
        loop.run_until_complete(scraper.close())
        return jsonify({'success': True, 'message': 'Telethon client disconnected'})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 400
    finally:
        loop.close()

@app.route('/api/source-channels/<int:channel_id>/toggle', methods=['POST'])
@require_api_key
def toggle_source_channel(channel_id):
    """Enable/disable a source channel"""
    data = request.json
    if not data or 'active' not in data:
        return jsonify({'error': 'Active status is required'}), 400
    
    result = bot_manager.toggle_source_channel(channel_id, data['active'])
    return jsonify(result), 200 if result.get('success') else 404

# Destination Channel Endpoints
@app.route('/api/destination-channels', methods=['GET'])
@require_api_key
def get_destination_channels():
    """Get all destination channels"""
    bot_id = request.args.get('bot_id', type=int)
    enabled_only = request.args.get('enabled_only', 'false').lower() == 'true'
    channels = bot_manager.get_destination_channels(bot_id, enabled_only)
    return jsonify({'channels': channels})

@app.route('/api/destination-channels', methods=['POST'])
@require_api_key
def add_destination_channel():
    """Add a destination channel"""
    data = request.json
    if not data or 'bot_id' not in data or 'channel_id' not in data:
        return jsonify({'error': 'Bot ID and channel ID are required'}), 400
    
    priority = data.get('priority', 1)
    result = bot_manager.add_destination_channel(data['bot_id'], data['channel_id'], priority)
    return jsonify(result), 201 if result.get('success') else 400

@app.route('/api/destination-channels/<int:channel_id>/toggle', methods=['POST'])
@require_api_key
def toggle_destination_channel(channel_id):
    """Enable/disable a destination channel"""
    data = request.json
    if not data or 'enabled' not in data:
        return jsonify({'error': 'Enabled status is required'}), 400
    
    result = bot_manager.toggle_destination_channel(channel_id, data['enabled'])
    return jsonify(result), 200 if result.get('success') else 404

# Queue Management Endpoints
@app.route('/api/queue', methods=['GET'])
@require_api_key
def get_queue():
    """Get queue items with filters"""
    state = request.args.get('state')
    channel_id = request.args.get('channel_id', type=int)
    limit = request.args.get('limit', 100, type=int)
    query = request.args.get('q')
    
    items = queue_manager.search_queue(
        query=query,
        state=state,
        channel_id=channel_id,
        limit=limit
    )
    return jsonify({'items': items})

@app.route('/api/queue/stats', methods=['GET'])
@require_api_key
def get_queue_stats():
    """Get queue statistics"""
    stats = queue_manager.get_queue_stats()
    return jsonify(stats)

@app.route('/api/queue', methods=['POST'])
@require_api_key
def add_to_queue():
    """Add messages to queue"""
    data = request.json
    if not data or 'message_id' not in data or 'destination_channel_ids' not in data:
        return jsonify({'error': 'Message ID and destination channel IDs are required'}), 400
    
    result = queue_manager.add_to_queue(
        data['message_id'],
        data['destination_channel_ids'],
        priority=data.get('priority', 1)
    )
    return jsonify(result), 201 if result.get('success') else 400

@app.route('/api/queue/<int:item_id>/retry', methods=['POST'])
@require_api_key
def retry_queue_item(item_id):
    """Retry a failed queue item"""
    result = queue_manager.mark_failed(item_id, "Manual retry triggered", retry=True)
    return jsonify({'success': result}), 200 if result else 404

# Scheduler Endpoints
@app.route('/api/scheduler/status', methods=['GET'])
@require_api_key
def get_scheduler_status():
    """Get scheduler status"""
    status = scheduler.get_status()
    return jsonify(status)

@app.route('/api/scheduler/start', methods=['POST'])
@require_api_key
def start_scheduler():
    """Start the scheduler"""
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    try:
        loop.run_until_complete(scheduler.start())
    finally:
        loop.close()
    return jsonify({'success': True, 'message': 'Scheduler started'})

@app.route('/api/scheduler/stop', methods=['POST'])
@require_api_key
def stop_scheduler():
    """Stop the scheduler"""
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    try:
        loop.run_until_complete(scheduler.stop())
    finally:
        loop.close()
    return jsonify({'success': True, 'message': 'Scheduler stopped'})

@app.route('/api/scheduler/pause', methods=['POST'])
@require_api_key
def pause_scheduler():
    """Pause the scheduler"""
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    try:
        loop.run_until_complete(scheduler.pause())
    finally:
        loop.close()
    return jsonify({'success': True, 'message': 'Scheduler paused'})

@app.route('/api/scheduler/resume', methods=['POST'])
@require_api_key
def resume_scheduler():
    """Resume the scheduler"""
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    try:
        loop.run_until_complete(scheduler.resume())
    finally:
        loop.close()
    return jsonify({'success': True, 'message': 'Scheduler resumed'})

@app.route('/api/scheduler/settings', methods=['PUT'])
@require_api_key
def update_scheduler_settings():
    """Update scheduler settings"""
    data = request.json
    if not data:
        return jsonify({'error': 'Settings data required'}), 400
    
    result = scheduler.update_settings(data)
    return jsonify(result)

# Background Worker Endpoints
@app.route('/api/worker/status', methods=['GET'])
@require_api_key
def get_worker_status():
    """Get background worker status"""
    worker = get_worker()
    return jsonify(worker.get_status())

@app.route('/api/worker/start', methods=['POST'])
@require_api_key
def start_worker():
    """Start the background worker"""
    try:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        try:
            worker = get_worker()
            loop.run_until_complete(worker.start())
        finally:
            loop.close()
        return jsonify({'success': True, 'message': 'Worker started'})
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/api/worker/stop', methods=['POST'])
@require_api_key
def stop_worker():
    """Stop the background worker"""
    try:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        try:
            worker = get_worker()
            loop.run_until_complete(worker.stop())
        finally:
            loop.close()
        return jsonify({'success': True, 'message': 'Worker stopped'})
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/api/worker/pause', methods=['POST'])
@require_api_key
def pause_worker():
    """Pause the background worker"""
    try:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        try:
            worker = get_worker()
            loop.run_until_complete(worker.pause())
        finally:
            loop.close()
        return jsonify({'success': True, 'message': 'Worker paused'})
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/api/worker/resume', methods=['POST'])
@require_api_key
def resume_worker():
    """Resume the background worker"""
    try:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        try:
            worker = get_worker()
            loop.run_until_complete(worker.resume())
        finally:
            loop.close()
        return jsonify({'success': True, 'message': 'Worker resumed'})
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/api/worker/config', methods=['PUT'])
@require_api_key
def update_worker_config():
    """Update worker configuration"""
    data = request.json
    if not data:
        return jsonify({'error': 'Config data required'}), 400
    
    try:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        try:
            worker = get_worker()
            loop.run_until_complete(worker.update_config(data))
        finally:
            loop.close()
        return jsonify({'success': True, 'message': 'Worker config updated'})
    except Exception as e:
        return jsonify({'error': str(e)}), 500

# Logs and Errors Endpoints
@app.route('/api/logs', methods=['GET'])
@require_api_key
def get_logs():
    """Get system logs"""
    level = request.args.get('level')
    component = request.args.get('component')
    hours = request.args.get('hours', 24, type=int)
    limit = request.args.get('limit', 100, type=int)
    
    logs = error_logger.get_logs(
        level=level,
        component=component,
        hours=hours,
        limit=limit
    )
    return jsonify({'logs': logs})

@app.route('/api/logs/export', methods=['GET'])
@require_api_key
def export_logs():
    """Export logs in specified format"""
    format = request.args.get('format', 'json')
    hours = request.args.get('hours', 24, type=int)
    
    try:
        exported = error_logger.export_logs(format=format, hours=hours)
        
        if format == 'json':
            return jsonify({'logs': exported})
        elif format == 'csv':
            return exported, 200, {'Content-Type': 'text/csv'}
        else:
            return jsonify({'error': 'Unsupported format'}), 400
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/api/logs/summary', methods=['GET'])
@require_api_key
def get_log_summary():
    """Get error summary"""
    hours = request.args.get('hours', 24, type=int)
    summary = error_logger.get_error_summary(hours)
    return jsonify(summary)

# Health Monitoring Endpoints
@app.route('/api/health', methods=['GET'])
@require_api_key
def get_system_health():
    """Get system health status"""
    health = safety_monitor.check_system_health()
    return jsonify(health)

@app.route('/api/health/channels', methods=['GET'])
@require_api_key
def get_channel_health():
    """Get channel health statistics"""
    stats = channel_monitor.get_channel_health_stats()
    return jsonify(stats)

@app.route('/api/health/dashboard', methods=['GET'])
@require_api_key
def get_health_dashboard():
    """Get comprehensive health dashboard"""
    dashboard = health_dashboard.get_dashboard_data()
    return jsonify(dashboard)

@app.route('/api/health/channels/<int:channel_id>/recheck', methods=['POST'])
@require_api_key
def recheck_channel(channel_id):
    """Force recheck of a channel"""
    channel_type = request.json.get('type', 'destination') if request.json else 'destination'
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    try:
        result = loop.run_until_complete(channel_monitor.force_recheck_channel(channel_id, channel_type))
    finally:
        loop.close()
    return jsonify(result)

# Settings Endpoints
@app.route('/api/settings', methods=['GET'])
@require_api_key
def get_settings():
    """Get all settings"""
    db = SessionLocal()
    from backend.models.base import Setting
    settings = db.query(Setting).all()
    db.close()
    
    settings_dict = {s.key: s.typed_value for s in settings}
    return jsonify({'settings': settings_dict})

@app.route('/api/settings', methods=['PUT'])
@require_api_key
def update_settings():
    """Update settings"""
    data = request.json
    if not data:
        return jsonify({'error': 'Settings data required'}), 400
    
    db = SessionLocal()
    from backend.models.base import Setting
    
    try:
        for key, value in data.items():
            setting = db.query(Setting).filter(Setting.key == key).first()
            
            # Determine value type
            if isinstance(value, bool):
                value_type = 'boolean'
                value_str = str(value).lower()
            elif isinstance(value, int):
                value_type = 'integer'
                value_str = str(value)
            elif isinstance(value, (dict, list)):
                value_type = 'json'
                value_str = json.dumps(value)
            else:
                value_type = 'string'
                value_str = str(value)
            
            if setting:
                setting.value = value_str
                setting.value_type = value_type
            else:
                setting = Setting(key=key, value=value_str, value_type=value_type)
                db.add(setting)
        
        db.commit()
        return jsonify({'success': True, 'message': 'Settings updated'})
    except Exception as e:
        db.rollback()
        return jsonify({'error': str(e)}), 500
    finally:
        db.close()

# Content Transformation Endpoints
@app.route('/api/transform', methods=['POST'])
@require_api_key
def transform_content():
    """Transform content using rules"""
    data = request.json
    if not data or 'content' not in data:
        return jsonify({'error': 'Content is required'}), 400
    
    content = data['content']
    context = data.get('context', {})
    
    transformed = content_transformer.transform_text(content, context)
    
    # Analyze content
    from backend.modules.content_transformer import ContentAnalyzer
    analyzer = ContentAnalyzer()
    analysis = analyzer.analyze_content(content)
    
    return jsonify({
        'original': content,
        'transformed': transformed,
        'analysis': analysis,
        'rules_applied': content_transformer.rules
    })

# System Metrics Endpoints
@app.route('/api/metrics', methods=['GET'])
@require_api_key
def get_system_metrics():
    """Get system metrics for dashboard"""
    # Queue stats
    queue_stats = queue_manager.get_queue_stats()
    
    # Scheduler stats
    scheduler_stats = scheduler.get_status()
    
    # Channel health
    channel_health = channel_monitor.get_channel_health_stats()
    
    # Error stats
    error_summary = error_logger.get_error_summary(hours=1)
    
    # Content transformation stats
    transformation_stats = content_transformer.get_transformation_stats(hours=24)
    
    return jsonify({
        'queue': queue_stats,
        'scheduler': scheduler_stats,
        'channels': channel_health,
        'errors': error_summary,
        'transformations': transformation_stats,
        'timestamp': datetime.utcnow().isoformat()
    })

# Frontend serving (for development)
@app.route('/frontend/<path:path>')
def serve_frontend(path):
    """Serve frontend files"""
    frontend_dir = os.path.join(os.path.dirname(__file__), '../../frontend')
    return send_from_directory(frontend_dir, path)

@app.route('/frontend/')
def serve_frontend_index():
    """Serve frontend index.html with API endpoint injection"""
    frontend_dir = os.path.join(os.path.dirname(__file__), '../../frontend')
    index_path = os.path.join(frontend_dir, 'index.html')
    
    # Read the HTML file
    with open(index_path, 'r', encoding='utf-8') as f:
        html_content = f.read()
    
    # Inject API endpoint - use relative path for production
    # In production, the frontend is served from the same origin as the API
    api_endpoint = '/api'
    
    # Replace the template variable
    html_content = html_content.replace("{{ api_endpoint|default('') }}", api_endpoint)
    
    return html_content

# Error handlers
@app.errorhandler(404)
def not_found(error):
    return jsonify({'error': 'Not found'}), 404

@app.errorhandler(500)
def internal_error(error):
    logger.error(f"Internal server error: {error}")
    return jsonify({'error': 'Internal server error'}), 500

if __name__ == '__main__':
    # Create data directory if it doesn't exist
    os.makedirs(Config.DATA_DIR, exist_ok=True)
    
    # Start the Flask app
    app.run(host='0.0.0.0', port=5000)