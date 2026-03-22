---
title: Telegram Reposter
emoji: 📱
colorFrom: blue
colorTo: indigo
sdk: docker
pinned: false
license: mit
---

# Telegram Reposter

A fully automated Telegram reposting system with web-based control panel.

## Features

- 🤖 **Bot Management**: Add and manage multiple Telegram bots
- 📥 **Source Channels**: Scrape messages from source channels
- 📤 **Destination Channels**: Post to multiple destination channels
- ⏰ **Advanced Scheduler**: Rate-limited posting with human-like randomization
- 📋 **Intelligent Queue**: State-based queue management with retry logic
- 📝 **Logs & Errors**: Comprehensive logging and error tracking
- ⚙️ **Settings Panel**: Configure all aspects of the system
- 🔒 **Security**: API key authentication and secure deployment

## Quick Start

### Local Development

1. **Clone the repository**
   ```bash
   git clone <repository-url>
   cd telegram-reposter
   ```

2. **Install dependencies**
   ```bash
   pip install -r backend/requirements.txt
   ```

3. **Configure environment**
   ```bash
   cp .env.example .env
   # Edit .env with your configuration
   ```

4. **Start the backend**
   ```bash
   python -m backend.api.app
   ```

5. **Open the frontend**
   Open `frontend/index.html` in your browser

### Deployment

#### Frontend (Static)

Deploy the `frontend/` directory to:
- **GitHub Pages**: Push to a repository and enable Pages
- **Cloudflare Pages**: Connect your repository
- **Netlify**: Drag and drop the frontend folder

**Important**: After deploying the frontend, update the API endpoint in [`frontend/app.js`](frontend/app.js:5) to point to your Railway API URL.

#### Backend (API)

Deploy the backend to:
- **Railway**: Connect your repository with `railway.toml`
- **Render**: Connect your repository with `render.yaml`
- **Hugging Face Spaces**: Use this README configuration

## Railway Deployment Guide

This project is configured for easy deployment on Railway with two services:

### Prerequisites

1. **GitHub Repository**: Push your code to a GitHub repository
2. **Railway Account**: Sign up at [railway.app](https://railway.app)
3. **Telegram API Credentials**: Get API ID and Hash from [my.telegram.org](https://my.telegram.org)

### Step-by-Step Deployment

#### 1. Deploy to Railway

1. Go to [railway.app](https://railway.app) and click "New Project"
2. Select "Deploy from GitHub repo"
3. Choose your repository
4. Railway will automatically detect the configuration from [`railway.toml`](railway.toml)

#### 2. Configure Services

Railway will create two services:

**API Service** (`web`):
- Runs [`backend/api/app.py`](backend/api/app.py)
- Exposes HTTP on port 5000
- Health check at `/`

**Worker Service** (`worker`):
- Runs [`backend/run_worker.py`](backend/run_worker.py)
- Processes the message queue continuously
- Auto-restarts on failure

#### 3. Add Environment Variables

Go to each service's "Variables" tab and add the following:

**Required Variables:**

| Variable | Description | Example |
|----------|-------------|---------|
| `SECRET_KEY` | Flask secret key (generate a random string) | `your-random-secret-key-here` |
| `API_KEY` | API key for frontend authentication | `your-api-key-here` |
| `DATABASE_URL` | PostgreSQL connection (Railway provides this) | `postgresql://user:pass@host:port/db` |

**Telethon Variables (for message scraping):**

| Variable | Description | Example |
|----------|-------------|---------|
| `TELETHON_API_ID` | Telegram API ID | `12345678` |
| `TELETHON_API_HASH` | Telegram API Hash | `your-api-hash-here` |
| `TELETHON_PHONE` | Your phone number | `+1234567890` |
| `TELETHON_SESSION_STRING` | StringSession (see below) | `1BQAN...` |

**Optional Variables:**

| Variable | Description | Default |
|----------|-------------|---------|
| `LOG_LEVEL` | Logging level | `INFO` |
| `LOG_JSON` | Use JSON format for logs | `false` |
| `FRONTEND_URL` | Frontend URL for CORS | `*` |
| `WORKER_BASE_DELAY` | Base delay between posts (seconds) | `3.0` |
| `WORKER_MAX_DELAY` | Maximum delay between posts (seconds) | `60.0` |
| `WORKER_POLL_INTERVAL` | Queue poll interval (seconds) | `5.0` |
| `WORKER_BATCH_SIZE` | Items to process per batch | `10` |

#### 4. Generate Telethon Session String

For production, use a StringSession instead of file-based sessions:

1. Run locally: `python backend/utils/authorize_telethon.py`
2. Follow the prompts to sign in to Telegram
3. Copy the generated session string
4. Add it as `TELETHON_SESSION_STRING` environment variable

#### 5. Deploy Frontend

1. Deploy the `frontend/` folder to a static hosting service (Netlify, Vercel, GitHub Pages)
2. Open [`frontend/app.js`](frontend/app.js:5) and update the default API endpoint:
   ```javascript
   this.apiEndpoint = localStorage.getItem('apiEndpoint') || 'https://your-app.railway.app/api';
   ```
3. Or configure it through the Settings panel in the frontend

#### 6. Verify Deployment

1. Check the API service logs for startup messages
2. Check the worker service logs for "Worker started successfully"
3. Open your frontend and configure the API endpoint
4. Add a bot and test the system

### Troubleshooting

**Worker not starting:**
- Check that all Telethon environment variables are set
- Verify the session string is valid
- Check worker logs for errors

**Database connection errors:**
- Railway automatically provides `DATABASE_URL` - don't override it
- Ensure PostgreSQL plugin is added to your project

**API not responding:**
- Check health check logs
- Verify `SECRET_KEY` and `API_KEY` are set
- Check port 5000 is exposed

### Monitoring

- **API Service**: View logs in Railway dashboard under the API service
- **Worker Service**: View logs in Railway dashboard under the Worker service
- **Database**: Use Railway's built-in PostgreSQL viewer
- **Metrics**: Railway provides CPU, memory, and network metrics

## Configuration

### Required Environment Variables

| Variable | Description |
|----------|-------------|
| `SECRET_KEY` | Flask secret key |
| `API_KEY` | API key for authentication |

### Optional Environment Variables

| Variable | Description | Default |
|----------|-------------|---------|
| `DATABASE_URL` | Database connection string | `sqlite:///data.db` |
| `LOG_LEVEL` | Logging level | `INFO` |
| `FRONTEND_URL` | Frontend URL for CORS | `http://localhost:3000` |

## API Documentation

### Authentication

All API endpoints require an API key:
```
X-API-Key: your-api-key
```

### Endpoints

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/api/bots` | GET | Get all bots |
| `/api/bots` | POST | Add a new bot |
| `/api/bots/<id>` | PUT | Update a bot |
| `/api/bots/<id>` | DELETE | Delete a bot |
| `/api/sources` | GET | Get all source channels |
| `/api/sources` | POST | Add a source channel |
| `/api/sources/<id>/scrape` | POST | Scrape messages from source |
| `/api/destinations` | GET | Get all destination channels |
| `/api/destinations` | POST | Add a destination channel |
| `/api/queue` | GET | Get queue items |
| `/api/queue/process` | POST | Process the queue |
| `/api/scheduler/start` | POST | Start the scheduler |
| `/api/scheduler/stop` | POST | Stop the scheduler |
| `/api/logs` | GET | Get logs |
| `/api/stats` | GET | Get system statistics |

## Security

See [SECURITY.md](SECURITY.md) for detailed security information.

## License

MIT License - see LICENSE file for details.

## Support

For issues and questions, please open an issue on GitHub.
