# API Documentation

## Base URL

```
https://your-backend-url/api
```

## Authentication

All API endpoints (except `/` and `/health`) require API key authentication.

### Methods

1. **Header Authentication** (Recommended)
   ```
   X-API-Key: your-api-key
   ```

2. **Query Parameter Authentication**
   ```
   ?api_key=your-api-key
   ```

### Response Codes

| Code | Description |
|------|-------------|
| 200 | Success |
| 201 | Created |
| 400 | Bad Request |
| 401 | Unauthorized (invalid or missing API key) |
| 404 | Not Found |
| 500 | Internal Server Error |

---

## Endpoints

### Health Check

#### GET `/`

Check API status.

**Response:**
```json
{
  "name": "Telegram Reposter API",
  "version": "1.0.0",
  "status": "running",
  "endpoints": {
    "/api/bots": "Bot management",
    "/api/channels": "Channel management",
    "/api/queue": "Queue management",
    "/api/scheduler": "Scheduler control",
    "/api/logs": "Logs and errors",
    "/api/health": "System health",
    "/api/settings": "Settings management"
  }
}
```

---

### Bot Management

#### GET `/api/bots`

Get all bots.

**Query Parameters:**
| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| `active_only` | boolean | false | Return only active bots |

**Response:**
```json
{
  "bots": [
    {
      "id": 1,
      "username": "mybot",
      "first_name": "My Bot",
      "is_active": true,
      "created_at": "2024-01-01T00:00:00Z",
      "source_count": 5,
      "destination_count": 3,
      "messages_posted": 150
    }
  ]
}
```

#### POST `/api/bots`

Add a new bot.

**Request Body:**
```json
{
  "token": "1234567890:ABCdefGHIjklMNOpqrsTUVwxyz",
  "name": "My Custom Bot Name"
}
```

**Response (Success):**
```json
{
  "success": true,
  "bot_id": 1,
  "username": "mybot",
  "first_name": "My Bot",
  "message": "Bot added successfully"
}
```

**Response (Error):**
```json
{
  "success": false,
  "error": "Invalid bot token"
}
```

#### PUT `/api/bots/<bot_id>`

Update a bot.

**Request Body:**
```json
{
  "name": "Updated Bot Name",
  "is_active": true
}
```

**Response:**
```json
{
  "success": true,
  "message": "Bot updated successfully"
}
```

#### DELETE `/api/bots/<bot_id>`

Delete a bot.

**Response:**
```json
{
  "success": true,
  "message": "Bot deleted successfully"
}
```

---

### Source Channels

#### GET `/api/sources`

Get all source channels.

**Query Parameters:**
| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| `active_only` | boolean | false | Return only active channels |

**Response:**
```json
{
  "sources": [
    {
      "id": 1,
      "channel_id": "@sourcechannel",
      "title": "Source Channel",
      "bot_id": 1,
      "is_active": true,
      "verification_status": "valid",
      "total_messages": 500,
      "last_scraped": "2024-01-01T00:00:00Z"
    }
  ]
}
```

#### POST `/api/sources`

Add a new source channel.

**Request Body:**
```json
{
  "channel_id": "@sourcechannel",
  "bot_id": 1
}
```

**Response:**
```json
{
  "success": true,
  "source_id": 1,
  "verification_status": "valid",
  "message": "Source channel added successfully"
}
```

#### POST `/api/sources/<source_id>/scrape`

Scrape messages from a source channel.

**Query Parameters:**
| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| `limit` | integer | 1000 | Maximum messages to scrape |
| `resume` | boolean | true | Resume from last scraped message |

**Response:**
```json
{
  "success": true,
  "channel_id": 1,
  "scraped_count": 50,
  "duplicate_count": 10,
  "error_count": 0,
  "total_messages": 500,
  "last_scraped": "2024-01-01T00:00:00Z"
}
```

#### DELETE `/api/sources/<source_id>`

Delete a source channel.

**Response:**
```json
{
  "success": true,
  "message": "Source channel deleted successfully"
}
```

---

### Destination Channels

#### GET `/api/destinations`

Get all destination channels.

**Response:**
```json
{
  "destinations": [
    {
      "id": 1,
      "channel_id": "@destchannel",
      "title": "Destination Channel",
      "bot_id": 1,
      "is_active": true,
      "verification_status": "valid",
      "messages_posted": 150
    }
  ]
}
```

#### POST `/api/destinations`

Add a new destination channel.

**Request Body:**
```json
{
  "channel_id": "@destchannel",
  "bot_id": 1
}
```

**Response:**
```json
{
  "success": true,
  "destination_id": 1,
  "verification_status": "valid",
  "message": "Destination channel added successfully"
}
```

#### PUT `/api/destinations/<destination_id>`

Update a destination channel.

**Request Body:**
```json
{
  "is_active": true
}
```

**Response:**
```json
{
  "success": true,
  "message": "Destination updated successfully"
}
```

#### DELETE `/api/destinations/<destination_id>`

Delete a destination channel.

**Response:**
```json
{
  "success": true,
  "message": "Destination deleted successfully"
}
```

---

### Queue Management

#### GET `/api/queue`

Get queue items.

**Query Parameters:**
| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| `filter` | string | all | Filter by status (pending, processing, posted, failed, retrying) |
| `limit` | integer | 100 | Maximum items to return |

**Response:**
```json
{
  "items": [
    {
      "id": 1,
      "message_id": 100,
      "source_channel": "@sourcechannel",
      "destination_channel": "@destchannel",
      "status": "pending",
      "priority": 1,
      "retry_count": 0,
      "created_at": "2024-01-01T00:00:00Z",
      "content_preview": "Message preview..."
    }
  ]
}
```

#### POST `/api/queue/process`

Process the queue.

**Response:**
```json
{
  "success": true,
  "processed": 10,
  "failed": 0,
  "message": "Queue processed successfully"
}
```

#### POST `/api/queue/add`

Add items to queue.

**Request Body:**
```json
{
  "source_channel_id": 1,
  "destination_channel_id": 1,
  "message_ids": [1, 2, 3]
}
```

**Response:**
```json
{
  "success": true,
  "added": 3,
  "message": "Items added to queue"
}
```

#### DELETE `/api/queue/clear-failed`

Clear all failed queue items.

**Response:**
```json
{
  "success": true,
  "cleared": 5,
  "message": "Failed items cleared"
}
```

---

### Scheduler

#### GET `/api/scheduler/status`

Get scheduler status.

**Response:**
```json
{
  "status": "running",
  "posts_per_hour": 20,
  "posts_today": 15,
  "next_post_in": "00:05:30",
  "rate_limit_status": "normal"
}
```

#### POST `/api/scheduler/start`

Start the scheduler.

**Response:**
```json
{
  "success": true,
  "message": "Scheduler started"
}
```

#### POST `/api/scheduler/pause`

Pause the scheduler.

**Response:**
```json
{
  "success": true,
  "message": "Scheduler paused"
}
```

#### POST `/api/scheduler/stop`

Stop the scheduler.

**Response:**
```json
{
  "success": true,
  "message": "Scheduler stopped"
}
```

#### PUT `/api/scheduler/config`

Update scheduler configuration.

**Request Body:**
```json
{
  "posts_per_hour": 20,
  "quiet_hours_enabled": true,
  "quiet_hours_start": "22:00",
  "quiet_hours_end": "08:00"
}
```

**Response:**
```json
{
  "success": true,
  "message": "Scheduler configuration updated"
}
```

---

### Logs

#### GET `/api/logs`

Get logs.

**Query Parameters:**
| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| `level` | string | all | Filter by level (info, warning, error, critical) |
| `category` | string | all | Filter by category (api, scraper, scheduler, queue, telegram) |
| `limit` | integer | 100 | Maximum logs to return |

**Response:**
```json
{
  "logs": [
    {
      "id": 1,
      "level": "info",
      "category": "api",
      "message": "Bot added successfully",
      "timestamp": "2024-01-01T00:00:00Z"
    }
  ]
}
```

#### GET `/api/logs/export`

Export logs as JSON.

**Response:**
```json
{
  "logs": [...]
}
```

#### DELETE `/api/logs`

Clear all logs.

**Response:**
```json
{
  "success": true,
  "cleared": 100,
  "message": "Logs cleared"
}
```

---

### Statistics

#### GET `/api/stats`

Get system statistics.

**Response:**
```json
{
  "total_bots": 5,
  "total_sources": 10,
  "total_destinations": 8,
  "queue_size": 50,
  "posted_today": 15,
  "errors_today": 2,
  "uptime": "5d 12h 30m"
}
```

#### GET `/api/activity`

Get recent activity.

**Response:**
```json
{
  "activity": [
    {
      "type": "message_posted",
      "message": "Message posted to @destchannel",
      "timestamp": "2024-01-01T00:00:00Z"
    }
  ]
}
```

---

### Settings

#### GET `/api/settings`

Get system settings.

**Response:**
```json
{
  "posts_per_hour": 20,
  "max_retries": 3,
  "retry_delay": 60,
  "quiet_hours_enabled": true,
  "quiet_hours_start": "22:00",
  "quiet_hours_end": "08:00",
  "content_transformation_enabled": true,
  "branding_enabled": false
}
```

#### PUT `/api/settings`

Update system settings.

**Request Body:**
```json
{
  "posts_per_hour": 20,
  "max_retries": 3,
  "retry_delay": 60,
  "quiet_hours_enabled": true,
  "quiet_hours_start": "22:00",
  "quiet_hours_end": "08:00",
  "content_transformation_enabled": true,
  "branding_enabled": false,
  "branding_text": "Follow us for more!"
}
```

**Response:**
```json
{
  "success": true,
  "message": "Settings updated"
}
```

---

## Error Responses

All error responses follow this format:

```json
{
  "error": "Error message description"
}
```

### Common Errors

| Error | Description | Solution |
|--------|-------------|----------|
| `Invalid or missing API key` | API key is missing or incorrect | Check API key in request |
| `Bot token is required` | Bot token not provided | Include token in request body |
| `Invalid bot token` | Bot token is invalid | Verify token with @BotFather |
| `Channel not found` | Channel ID is incorrect | Verify channel ID |
| `Bot is not admin` | Bot lacks admin permissions | Make bot admin in channel |
| `Rate limit exceeded` | Too many requests | Wait and retry later |
| `Flood control exceeded` | Telegram rate limit | Wait and retry later |

---

## Rate Limiting

The API implements rate limiting to prevent abuse:

- **Default**: 100 requests per minute per IP
- **Headers**:
  - `X-RateLimit-Limit`: Request limit
  - `X-RateLimit-Remaining`: Remaining requests
  - `X-RateLimit-Reset`: Reset time (Unix timestamp)

When rate limited:
```json
{
  "error": "Rate limit exceeded. Try again later."
}
```

---

## WebSocket Events (Future)

Real-time updates via WebSocket (planned feature):

```javascript
const ws = new WebSocket('wss://your-backend-url/ws');

ws.onmessage = (event) => {
  const data = JSON.parse(event.data);
  // Handle events: message_posted, error, status_change
};
```

---

## SDK Examples

### Python

```python
import requests

API_URL = "https://your-backend-url/api"
API_KEY = "your-api-key"

headers = {"X-API-Key": API_KEY}

# Get bots
response = requests.get(f"{API_URL}/bots", headers=headers)
bots = response.json()["bots"]

# Add bot
data = {"token": "bot-token", "name": "My Bot"}
response = requests.post(f"{API_URL}/bots", json=data, headers=headers)
```

### JavaScript

```javascript
const API_URL = "https://your-backend-url/api";
const API_KEY = "your-api-key";

const headers = {
  "Content-Type": "application/json",
  "X-API-Key": API_KEY
};

// Get bots
fetch(`${API_URL}/bots`, { headers })
  .then(res => res.json())
  .then(data => console.log(data.bots));

// Add bot
fetch(`${API_URL}/bots`, {
  method: "POST",
  headers,
  body: JSON.stringify({
    token: "bot-token",
    name: "My Bot"
  })
})
  .then(res => res.json())
  .then(data => console.log(data));
```

### cURL

```bash
# Get bots
curl -H "X-API-Key: your-api-key" \
  https://your-backend-url/api/bots

# Add bot
curl -X POST \
  -H "Content-Type: application/json" \
  -H "X-API-Key: your-api-key" \
  -d '{"token":"bot-token","name":"My Bot"}' \
  https://your-backend-url/api/bots
```
