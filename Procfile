# Railway Procfile for Telegram Reposter
# This file defines the services to run on Railway

# API Service - Flask web application with Gunicorn
web: gunicorn backend.api.app:app --bind 0.0.0.0:$PORT --workers 2 --timeout 120

# Worker Service - Background worker for processing queue
worker: python backend/run_worker.py
