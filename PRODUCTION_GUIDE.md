# Production Deployment Guide

This guide covers deploying the Telegram Reposter system for 24/7 operation in production environments.

## Table of Contents

1. [Prerequisites](#prerequisites)
2. [Environment Configuration](#environment-configuration)
3. [Telethon Authorization](#telethon-authorization)
4. [Deployment Options](#deployment-options)
5. [Running the System](#running-the-system)
6. [Monitoring and Maintenance](#monitoring-and-maintenance)
7. [Troubleshooting](#troubleshooting)

## Prerequisites

### Required Software

- Python 3.9 or higher
- pip (Python package manager)
- Git (for cloning the repository)

### Required Accounts

- Telegram Bot Token (from [@BotFather](https://t.me/botfather))
- Telegram API ID and Hash (from [my.telegram.org](https://my.telegram.org))
- A Telegram account for Telethon (MTProto) authorization

## Environment Configuration

### 1. Copy Environment Template

```bash
cp .env.example .env
```

### 2. Configure Required Variables

Edit `.env` and set the following required values:

```env
# Security (CHANGE THESE IN PRODUCTION!)
SECRET_KEY=your-random-secret-key-here
API_KEY=your-api-key-here

# Telegram Bot Token
# Get this from @BotFather
# Example: 1234567890:ABCdefGHIjklMNOpqrsTUVwxyz

# Telethon (MTProto) Configuration
# Get these from https://my.telegram.org
TELETHON_API_ID=your-api-id
TELETHON_API_HASH=your-api-hash
TELETHON_PHONE=+1234567890

# StringSession (Production Mode)
# Run: python backend/utils/authorize_telethon.py
# Then paste the session string here
TELETHON_SESSION_STRING=your-string-session-here
```

### 3. Optional Configuration

```env
# Background Worker Configuration
WORKER_BASE_DELAY=3.0      # Base delay between posts (seconds)
WORKER_MAX_DELAY=60.0      # Maximum delay between posts (seconds)
WORKER_POLL_INTERVAL=5.0   # Time between queue polls (seconds)
WORKER_BATCH_SIZE=10       # Items to process per batch

# Logging Configuration
LOG_LEVEL=INFO             # DEBUG, INFO, WARNING, ERROR, CRITICAL
LOG_FILE=logs/app.log
LOG_JSON=false             # Set to true for JSON format logs

# Database
DATABASE_URL=sqlite:///data.db  # Or PostgreSQL for production
```

## Telethon Authorization

### For Production (StringSession - Recommended)

StringSession stores your Telegram session as an environment variable, which is ideal for production deployments.

1. Run the authorization script:
   ```bash
   python backend/utils/authorize_telethon.py
   ```

2. Select option 1 (StringSession - Production Mode)

3. Enter your phone number when prompted

4. Enter the verification code sent to your Telegram app

5. Copy the session string displayed after authorization

6. Add it to your `.env` file:
   ```env
   TELETHON_SESSION_STRING=1BQAN... (paste the long string here)
   ```

### For Development (File Session)

File session stores your session in a file, which is easier for development but not recommended for production.

1. Run the authorization script:
   ```bash
   python backend/utils/authorize_telethon.py
   ```

2. Select option 2 (File session - Development)

3. Follow the prompts to authorize

4. The session file will be saved to `data/sessions/telegram_scraper.session`

## Deployment Options

### Option 1: Docker (Recommended)

Docker provides the easiest deployment method with proper isolation.

#### Build the Docker Image

```bash
docker build -t telegram-reposter .
```

#### Run with Docker Compose

Create `docker-compose.yml`:

```yaml
version: '3.8'

services:
  api:
    build: .
    command: python backend/api/app.py
    ports:
      - "5000:5000"
    environment:
      - DATABASE_URL=postgresql://user:password@db:5432/reposter
    depends_on:
      - db
    volumes:
      - ./data:/app/data
      - ./logs:/app/logs
    restart: unless-stopped

  worker:
    build: .
    command: python backend/run_worker.py
    environment:
      - DATABASE_URL=postgresql://user:password@db:5432/reposter
    depends_on:
      - db
    volumes:
      - ./data:/app/data
      - ./logs:/app/logs
    restart: unless-stopped

  db:
    image: postgres:14
    environment:
      - POSTGRES_USER=user
      - POSTGRES_PASSWORD=password
      - POSTGRES_DB=reposter
    volumes:
      - postgres_data:/var/lib/postgresql/data
    restart: unless-stopped

volumes:
  postgres_data:
```

Start the services:

```bash
docker-compose up -d
```

### Option 2: Systemd Service (Linux)

For native Linux deployment, use systemd services.

#### API Service

Create `/etc/systemd/system/telegram-reposter-api.service`:

```ini
[Unit]
Description=Telegram Reposter API
After=network.target

[Service]
Type=simple
User=your-user
WorkingDirectory=/path/to/telegram-reposter
Environment="PATH=/path/to/telegram-reposter/venv/bin"
ExecStart=/path/to/telegram-reposter/venv/bin/python backend/api/app.py
Restart=always
RestartSec=10

[Install]
WantedBy=multi-user.target
```

#### Worker Service

Create `/etc/systemd/system/telegram-reposter-worker.service`:

```ini
[Unit]
Description=Telegram Reposter Worker
After=network.target

[Service]
Type=simple
User=your-user
WorkingDirectory=/path/to/telegram-reposter
Environment="PATH=/path/to/telegram-reposter/venv/bin"
ExecStart=/path/to/telegram-reposter/venv/bin/python backend/run_worker.py
Restart=always
RestartSec=10

[Install]
WantedBy=multi-user.target
```

Enable and start services:

```bash
sudo systemctl enable telegram-reposter-api
sudo systemctl enable telegram-reposter-worker
sudo systemctl start telegram-reposter-api
sudo systemctl start telegram-reposter-worker
```

### Option 3: Cloud Platforms

#### Railway

1. Connect your GitHub repository to Railway
2. Railway will automatically detect the project
3. Set environment variables in Railway dashboard
4. Deploy

#### Render

1. Create a new Web Service for the API
2. Create a new Worker Service for the background worker
3. Set environment variables
4. Deploy

See `render.yaml` for Render configuration.

## Running the System

### Development Mode

Run API and worker separately:

```bash
# Terminal 1: API
python backend/api/app.py

# Terminal 2: Worker
python backend/run_worker.py
```

### Production Mode

Use Docker Compose or systemd services as described above.

## Monitoring and Maintenance

### Health Checks

The API provides health check endpoints:

```bash
# System health
curl http://localhost:5000/api/health

# Worker status
curl http://localhost:5000/api/worker/status

# Queue statistics
curl http://localhost:5000/api/queue/stats
```

### Logs

Logs are stored in the `logs/` directory:

- `logs/app.log` - Main application logs
- `logs/errors.log` - Error-only logs
- `logs/worker.log` - Worker-specific logs (if configured)

View logs in real-time:

```bash
tail -f logs/app.log
```

### Performance Metrics

The worker logs performance metrics every 10 processed items:

- Queue processing rate (items/second)
- Success/failure/skip counts
- FloodWait error counts
- Current rate limiter delay

### Database Maintenance

For SQLite (development):

```bash
# Backup
cp data.db data.db.backup

# Vacuum to reclaim space
sqlite3 data.db "VACUUM;"
```

For PostgreSQL (production):

```bash
# Backup
pg_dump -U user -d reposter > backup.sql

# Restore
psql -U user -d reposter < backup.sql
```

### Log Rotation

Logs are automatically rotated when they reach 10 MB, keeping up to 10 backup files.

## Troubleshooting

### Worker Not Processing Queue Items

1. Check worker status:
   ```bash
   curl http://localhost:5000/api/worker/status
   ```

2. Verify worker is running:
   ```bash
   ps aux | grep run_worker
   ```

3. Check logs for errors:
   ```bash
   tail -f logs/app.log | grep ERROR
   ```

### FloodWait Errors

FloodWait errors are normal and handled automatically. The rate limiter will:

1. Detect FloodWait errors
2. Increase delay between posts
3. Gradually reduce delay after successful posts

If you see frequent FloodWait errors:

- Increase `WORKER_BASE_DELAY` in `.env`
- Reduce `WORKER_BATCH_SIZE` in `.env`

### Telethon Authorization Issues

If you see authorization errors:

1. Re-authorize with StringSession:
   ```bash
   python backend/utils/authorize_telethon.py
   ```

2. Update `TELETHON_SESSION_STRING` in `.env`

3. Restart the worker

### Database Connection Errors

For SQLite:
- Ensure the `data/` directory exists and is writable
- Check file permissions

For PostgreSQL:
- Verify database is running
- Check connection string in `DATABASE_URL`
- Ensure database user has proper permissions

### Memory Issues

If the worker uses too much memory:

1. Reduce `WORKER_BATCH_SIZE`
2. Increase `WORKER_POLL_INTERVAL`
3. Consider using PostgreSQL instead of SQLite

### Worker Crashes

If the worker crashes repeatedly:

1. Check logs for the error:
   ```bash
   tail -100 logs/app.log
   ```

2. Check error log:
   ```bash
   tail -100 logs/errors.log
   ```

3. Verify all environment variables are set correctly

4. Ensure Telethon session is valid

## Security Best Practices

1. **Never commit `.env` file** to version control
2. **Use strong random values** for `SECRET_KEY` and `API_KEY`
3. **Use HTTPS** in production
4. **Restrict API access** with firewall rules
5. **Regularly update dependencies**:
   ```bash
   pip install --upgrade -r backend/requirements.txt
   ```
6. **Monitor logs** for suspicious activity
7. **Use PostgreSQL** instead of SQLite for production

## Scaling

### Horizontal Scaling

For high-volume deployments:

1. Run multiple worker instances
2. Use a message queue (Redis, RabbitMQ) instead of database queue
3. Use load balancer for API instances

### Vertical Scaling

For single-instance scaling:

1. Increase `WORKER_BATCH_SIZE`
2. Use faster storage (SSD)
3. Use PostgreSQL instead of SQLite
4. Increase server resources (CPU, RAM)

## Backup Strategy

### Daily Backups

```bash
# Backup database
pg_dump -U user -d reposter > backup_$(date +%Y%m%d).sql

# Backup logs
tar -czf logs_$(date +%Y%m%d).tar.gz logs/

# Backup configuration
cp .env .env.backup
```

### Automated Backups

Add to crontab:

```bash
# Daily at 2 AM
0 2 * * * /path/to/backup_script.sh
```

## Support

For issues and questions:

1. Check logs for error messages
2. Review this troubleshooting section
3. Check TELETHON_SETUP.md for Telethon-specific issues
4. Review API.md for API documentation
