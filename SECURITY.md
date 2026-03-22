# Security Guide

## Overview

This document outlines the security measures implemented in the Telegram Reposter system and provides guidelines for secure deployment.

## API Key Authentication

All API endpoints (except `/` and `/api/health`) require API key authentication.

### How It Works

1. **API Key Storage**: The API key is stored in the `API_KEY` environment variable
2. **Authentication Method**: The API key can be provided via:
   - HTTP Header: `X-API-Key: your-api-key`
   - Query Parameter: `?api_key=your-api-key`

### Implementation

```python
def require_api_key(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        api_key = request.headers.get('X-API-Key') or request.args.get('api_key')
        if api_key and api_key == Config.API_KEY:
            return f(*args, **kwargs)
        else:
            return jsonify({'error': 'Invalid or missing API key'}), 401
    return decorated
```

### Frontend Integration

The frontend stores the API key in localStorage and includes it in all API requests:

```javascript
async apiCall(endpoint, method = 'GET', data = null) {
    const headers = {
        'Content-Type': 'application/json'
    };

    if (this.apiKey) {
        headers['X-API-Key'] = this.apiKey;
    }
    // ... rest of implementation
}
```

## Environment Variables

### Required Variables

| Variable | Description | Example |
|----------|-------------|---------|
| `SECRET_KEY` | Flask secret key for session encryption | `your-secret-key-here` |
| `API_KEY` | API key for authentication | `your-api-key-here` |

### Optional Variables

| Variable | Description | Default |
|----------|-------------|---------|
| `DATABASE_URL` | Database connection string | `sqlite:///data.db` |
| `LOG_LEVEL` | Logging level | `INFO` |
| `FRONTEND_URL` | Frontend URL for CORS | `http://localhost:3000` |
| `ADMIN_TELEGRAM_IDS` | Comma-separated admin Telegram IDs | `123456789,987654321` |

## Security Best Practices

### 1. Generate Strong Keys

Use a cryptographically secure random generator for your keys:

```bash
# Generate SECRET_KEY
python -c "import secrets; print(secrets.token_hex(32))"

# Generate API_KEY
python -c "import secrets; print(secrets.token_urlsafe(32))"
```

### 2. Never Commit Secrets

- **DO NOT** commit `.env` file to version control
- **DO NOT** hardcode secrets in code
- Use `.env.example` as a template

### 3. Use HTTPS in Production

Always use HTTPS for production deployments:
- Frontend: Deploy on GitHub Pages, Cloudflare Pages, or Netlify (HTTPS by default)
- Backend: Use Railway, Render, or Hugging Face with HTTPS enabled

### 4. CORS Configuration

The backend uses Flask-CORS with the `FRONTEND_URL` environment variable:

```python
CORS(app, origins=[Config.FRONTEND_URL])
```

In production, set `FRONTEND_URL` to your actual frontend domain.

### 5. Rate Limiting

The system implements rate limiting to prevent abuse:
- Default: 20 posts per hour
- Configurable via settings
- Automatic backoff on flood errors

### 6. Input Validation

All user inputs are validated:
- Bot tokens are validated against Telegram API
- Channel IDs are verified before use
- SQL injection protection via SQLAlchemy ORM

### 7. Error Handling

- Sensitive information is not exposed in error messages
- Detailed errors are logged server-side
- Generic error messages returned to clients

## Deployment Security

### Railway

1. Set environment variables in Railway dashboard
2. Enable automatic deployments
3. Use Railway's built-in HTTPS

### Render

1. Set environment variables in Render dashboard
2. Enable automatic deployments
3. Render provides HTTPS by default

### Hugging Face Spaces

1. Use Secrets tab for environment variables
2. Spaces provide HTTPS automatically
3. Consider making the space private

## Monitoring and Logging

### Security Events Logged

- Failed authentication attempts
- Unauthorized access attempts
- Rate limit violations
- Suspicious activity patterns

### Log Files

- Location: `logs/app.log` (configurable)
- Rotation: Configure logrotate for production
- Access: Restrict log file permissions

## Admin Access

Admin Telegram IDs can be configured for additional privileges:

```bash
ADMIN_TELEGRAM_IDS=123456789,987654321
```

These IDs can be used for:
- Admin-only commands
- Emergency notifications
- System status updates

## Regular Security Audits

Perform regular security audits:
1. Review access logs
2. Check for unused API keys
3. Update dependencies
4. Review error logs for patterns
5. Test authentication mechanisms

## Incident Response

If a security incident occurs:

1. **Immediate Actions**
   - Rotate API keys
   - Change SECRET_KEY
   - Review access logs

2. **Investigation**
   - Identify affected systems
   - Determine scope of breach
   - Preserve evidence

3. **Recovery**
   - Patch vulnerabilities
   - Restore from backups if needed
   - Notify affected users

## Contact

For security concerns or vulnerabilities, please contact the development team.
