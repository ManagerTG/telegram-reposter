# Deployment Guide

This guide provides step-by-step instructions for deploying the Telegram Reposter system to various platforms.

## Table of Contents

- [Prerequisites](#prerequisites)
- [Frontend Deployment](#frontend-deployment)
- [Backend Deployment](#backend-deployment)
- [Configuration](#configuration)
- [Troubleshooting](#troubleshooting)

## Prerequisites

Before deploying, ensure you have:

1. A Telegram bot token from [@BotFather](https://t.me/botfather)
2. Source and destination channel access
3. Git repository with the project code
4. Generated API keys (see [SECURITY.md](SECURITY.md))

## Frontend Deployment

The frontend is a static HTML/CSS/JS application that can be deployed to any static hosting service.

### Option 1: GitHub Pages

1. **Push your code to GitHub**
   ```bash
   git init
   git add .
   git commit -m "Initial commit"
   git branch -M main
   git remote add origin https://github.com/yourusername/telegram-reposter.git
   git push -u origin main
   ```

2. **Enable GitHub Pages**
   - Go to repository Settings → Pages
   - Source: Deploy from a branch
   - Branch: `main` / `root`
   - Click Save

3. **Access your site**
   - URL: `https://yourusername.github.io/telegram-reposter/`

### Option 2: Cloudflare Pages

1. **Connect your repository**
   - Go to [Cloudflare Pages](https://pages.cloudflare.com/)
   - Click "Create a project"
   - Connect your GitHub repository

2. **Configure build settings**
   - Build command: (leave empty)
   - Build output directory: `frontend`
   - Click "Save and Deploy"

3. **Access your site**
   - URL: `https://your-project.pages.dev`

### Option 3: Netlify

1. **Deploy manually**
   - Go to [Netlify](https://app.netlify.com/)
   - Drag and drop the `frontend` folder

2. **Or connect Git repository**
   - Click "Add new site" → "Import an existing project"
   - Connect your GitHub repository
   - Build settings:
     - Build command: (leave empty)
     - Publish directory: `frontend`

## Backend Deployment

The backend is a Python Flask application that can be deployed to various platforms.

### Option 1: Railway

1. **Deploy via Railway CLI**
   ```bash
   npm install -g @railway/cli
   railway login
   railway init
   railway up
   ```

2. **Or deploy via Railway Dashboard**
   - Go to [Railway](https://railway.app/)
   - Click "New Project" → "Deploy from GitHub repo"
   - Select your repository
   - Railway will detect `railway.toml` configuration

3. **Set environment variables**
   - Go to your project → Variables
   - Add required variables from `.env.example`

4. **Get your API URL**
   - Railway will provide a URL like `https://your-app.up.railway.app`

### Option 2: Render

1. **Deploy via Render Dashboard**
   - Go to [Render](https://render.com/)
   - Click "New" → "Web Service"
   - Connect your GitHub repository
   - Render will detect `render.yaml` configuration

2. **Set environment variables**
   - Add required variables in the Environment section

3. **Get your API URL**
   - Render will provide a URL like `https://your-app.onrender.com`

### Option 3: Hugging Face Spaces

1. **Create a new Space**
   - Go to [Hugging Face Spaces](https://huggingface.co/spaces)
   - Click "Create new Space"
   - Select "Docker" as SDK
   - Make it public or private

2. **Upload your code**
   - Clone the space repository
   - Copy all project files
   - Push to Hugging Face

3. **Set secrets**
   - Go to Settings → Secrets
   - Add required environment variables

4. **Get your API URL**
   - URL: `https://huggingface.co/spaces/yourusername/your-space`

## Configuration

### Frontend Configuration

After deploying the frontend, you need to configure it to connect to your backend:

1. Open the frontend in your browser
2. Go to Settings
3. Set:
   - **API Endpoint**: Your backend URL (e.g., `https://your-app.up.railway.app/api`)
   - **API Key**: The API key you set in your backend

### Backend Configuration

Set these environment variables in your deployment platform:

| Variable | Description | Example |
|----------|-------------|---------|
| `SECRET_KEY` | Flask secret key | `abc123...` |
| `API_KEY` | API key for frontend | `xyz789...` |
| `DATABASE_URL` | Database URL | `sqlite:///data.db` |
| `LOG_LEVEL` | Logging level | `INFO` |
| `FRONTEND_URL` | Frontend URL for CORS | `https://your-site.github.io` |

### CORS Configuration

Make sure `FRONTEND_URL` matches your actual frontend deployment URL to allow cross-origin requests.

## Post-Deployment Setup

### 1. Add Your First Bot

1. Open the frontend
2. Go to Bot Management
3. Click "Add Bot"
4. Enter your bot token from @BotFather
5. The system will validate the bot automatically

### 2. Add Source Channels

1. Go to Source Channels
2. Click "Add Source Channel"
3. Enter channel ID or username (e.g., `@channelname` or `-1001234567890`)
4. Select a bot to use
5. Click "Scrape" to fetch messages

### 3. Add Destination Channels

1. Go to Destination Channels
2. Click "Add Destination Channel"
3. Enter channel ID or username
4. Select a bot to use
5. Make sure the bot is admin in the destination channel

### 4. Configure Scheduler

1. Go to Scheduler
2. Set posts per hour (default: 20)
3. Click "Start" to begin automatic posting

## Troubleshooting

### Frontend Issues

**Problem: Can't connect to backend**
- Check API endpoint URL in Settings
- Verify backend is running
- Check browser console for CORS errors
- Ensure `FRONTEND_URL` is set correctly in backend

**Problem: API key errors**
- Verify API key matches backend configuration
- Check that API key is being sent in headers

### Backend Issues

**Problem: Bot validation fails**
- Verify bot token is correct
- Check bot is not deleted or banned
- Ensure bot has necessary permissions

**Problem: Channel verification fails**
- Verify channel ID is correct
- Ensure bot is member of the channel
- Check channel is not private (unless bot is admin)

**Problem: Posting fails**
- Verify bot is admin in destination channel
- Check rate limits (Telegram: 20 messages/minute)
- Ensure content transformation is enabled if needed

### Deployment Issues

**Problem: Build fails**
- Check Python version compatibility (3.11+)
- Verify all dependencies are in requirements.txt
- Check for syntax errors in code

**Problem: Runtime errors**
- Check logs in deployment platform
- Verify environment variables are set
- Ensure database directory is writable

## Monitoring

### Health Check

Monitor your backend health:
```bash
curl https://your-backend-url/
```

Expected response:
```json
{
  "name": "Telegram Reposter API",
  "version": "1.0.0",
  "status": "running"
}
```

### Logs

Access logs from your deployment platform:
- Railway: View logs in project dashboard
- Render: View logs in service dashboard
- Hugging Face: View logs in Space logs

## Scaling

### Horizontal Scaling

For high-volume deployments:
1. Use PostgreSQL instead of SQLite
2. Deploy multiple backend instances
3. Use a load balancer
4. Implement Redis for queue management

### Database Migration

To switch from SQLite to PostgreSQL:

1. Update `DATABASE_URL`:
   ```
   DATABASE_URL=postgresql://user:password@host:port/database
   ```

2. Install PostgreSQL adapter:
   ```bash
   pip install psycopg2-binary
   ```

3. The SQLAlchemy models will work automatically

## Security Checklist

- [ ] Changed default API key
- [ ] Changed default SECRET_KEY
- [ ] Using HTTPS for both frontend and backend
- [ ] CORS configured with correct frontend URL
- [ ] Environment variables not committed to git
- [ ] Regular security updates applied
- [ ] Monitoring and logging enabled

## Support

For issues and questions:
- Check [SECURITY.md](SECURITY.md) for security information
- Review [README.md](README.md) for general information
- Open an issue on GitHub for bugs
