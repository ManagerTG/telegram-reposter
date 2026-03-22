# Telethon (MTProto) Scraper Documentation

## Overview

The Telegram Reposter system now uses **Telethon (MTProto)** for message scraping instead of the Telegram Bot API. This change was necessary because the Telegram Bot API does not support reading channel history - bots can only access messages sent directly to them or use `forwardMessage` from channels where they are admins.

Telethon uses the MTProto protocol (userbot API), which allows full access to message history from any channel that the authenticated user has access to.

## Key Features

- **Full Message History Access**: Scrape all messages from source channels, not just recent ones
- **Oldest to Newest Iteration**: Messages are scraped in chronological order
- **Resume Capability**: Resume scraping from the last scraped message
- **Duplicate Detection**: Automatic duplicate detection using content hashing
- **Media Support**: Extracts photos, videos, documents, and other media types
- **Session Persistence**: Telethon session is saved for reuse

## Setup Instructions

### 1. Get API Credentials

1. Go to [https://my.telegram.org](https://my.telegram.org)
2. Sign in with your phone number
3. Navigate to "API development tools"
4. Create a new application
5. Copy the `api_id` and `api_hash`

### 2. Configure Environment Variables

Add the following to your `.env` file:

```env
# Telethon (MTProto) for message scraping
TELETHON_API_ID=your_api_id_here
TELETHON_API_HASH=your_api_hash_here
TELETHON_PHONE=+1234567890
TELETHON_SESSION_NAME=telegram_scraper
```

**Important Notes:**
- `TELETHON_API_ID` and `TELETHON_API_HASH` are required
- `TELETHON_PHONE` is your phone number with country code (e.g., +1234567890)
- `TELETHON_SESSION_NAME` is optional (defaults to "telegram_scraper")

### 3. Install Dependencies

```bash
pip install telethon==1.34.0
```

Or update your requirements.txt:

```
telethon==1.34.0
```

### 4. Authorize Telethon

Run the authorization helper script:

```bash
python backend/utils/authorize_telethon.py
```

The script will:
1. Ask for your phone number (if not in config)
2. Send a verification code to Telegram
3. Ask for the verification code
4. Save the session for future use

**Alternative commands:**

```bash
# Check authorization status
python backend/utils/authorize_telethon.py check

# Logout and delete session
python backend/utils/authorize_telethon.py logout
```

### 5. Verify Authorization

Check the Telethon status via API:

```bash
curl -H "X-API-Key: your-api-key" http://localhost:5000/api/scraper/telethon/status
```

Expected response:

```json
{
  "authorized": true,
  "user": {
    "id": 123456789,
    "first_name": "John",
    "last_name": "Doe",
    "username": "johndoe",
    "phone": "+1234567890"
  }
}
```

## Usage

### Scraping a Channel

Use the existing API endpoint:

```bash
curl -X POST \
  -H "X-API-Key: your-api-key" \
  -H "Content-Type: application/json" \
  -d '{"limit": 1000, "resume": true}' \
  http://localhost:5000/api/source-channels/1/scrape
```

**Parameters:**
- `limit`: Maximum number of messages to scrape (default: 100)
- `resume`: If true, resume from last scraped message (default: true)

**Response:**

```json
{
  "success": true,
  "channel_id": 1,
  "scraped_count": 150,
  "duplicate_count": 5,
  "error_count": 0,
  "last_scraped": "2024-01-15T10:30:00"
}
```

### Scraping All Active Channels

The scraper can scrape all active channels:

```python
from backend.modules.scraper import MessageScraper
import asyncio

scraper = MessageScraper()
result = asyncio.run(scraper.scrape_all_active_channels(limit_per_channel=500))
```

## Message Types Supported

The scraper extracts the following message types:

| Type | Description |
|------|-------------|
| `text` | Plain text messages |
| `photo` | Photo messages |
| `video` | Video messages |
| `document` | File/document messages |
| `audio` | Audio messages |
| `voice` | Voice messages |
| `sticker` | Sticker messages |
| `webpage` | Web page previews |
| `geo` | Location messages |
| `contact` | Contact messages |
| `poll` | Poll messages |
| `dice` | Dice messages |
| `game` | Game messages |
| `invoice` | Invoice messages |
| `venue` | Venue messages |
| `unsupported` | Unsupported media types |

## Data Storage

Scraped messages are stored in the `Message` table with the following fields:

- `telegram_message_id`: Original Telegram message ID
- `message_type`: Type of message (see table above)
- `content`: Message text content
- `media_file_id`: File ID for media
- `media_unique_id`: Unique ID for media
- `caption`: Caption for media messages
- `timestamp`: Original message timestamp
- `content_hash`: Hash for duplicate detection
- `scraped_at`: When the message was scraped

## Duplicate Detection

The scraper uses content hashing to detect duplicates:

```python
hash_input = f"{content}|{media_file_id}|{media_unique_id}"
content_hash = hashlib.sha256(hash_input.encode()).hexdigest()
```

This ensures that:
- Messages with the same content and media are not duplicated
- Different messages with similar content are still stored separately

## Rate Limiting

To avoid Telegram rate limits:
- Small delay (0.1s) between processing each message
- Small delay (1s) between scraping different channels
- Session is reused to minimize connection overhead

## Session Management

### Session Location

Telethon sessions are stored in:
```
backend/data/sessions/telegram_scraper.session
```

### Session Security

- Session files contain authentication data
- Add `backend/data/sessions/` to `.gitignore`
- Never commit session files to version control
- Protect session files with appropriate file permissions

### Disconnecting

To disconnect the Telethon client:

```bash
curl -X POST \
  -H "X-API-Key: your-api-key" \
  http://localhost:5000/api/scraper/telethon/disconnect
```

Or use the authorization helper:

```bash
python backend/utils/authorize_telethon.py logout
```

## Troubleshooting

### "TELETHON_API_ID and TELETHON_API_HASH must be set"

**Solution:** Add the credentials to your `.env` file. Get them from https://my.telegram.org

### "Telethon client not authorized"

**Solution:** Run the authorization script:
```bash
python backend/utils/authorize_telethon.py
```

### "Failed to access channel"

**Possible causes:**
1. The authenticated user doesn't have access to the channel
2. The channel ID is incorrect
3. The channel is private and the user is not a member

**Solution:** Ensure the authenticated user is a member of the channel and has permission to read messages.

### "Session file not found"

**Solution:** Run the authorization script to create a new session:
```bash
python backend/utils/authorize_telethon.py
```

### Rate Limit Errors

**Solution:** The scraper includes built-in delays. If you still encounter rate limits:
1. Increase the delay between messages (modify `await asyncio.sleep(0.1)` in scraper.py)
2. Reduce the `limit` parameter
3. Wait before retrying

## API Endpoints

### Check Telethon Status
```
GET /api/scraper/telethon/status
```

### Disconnect Telethon
```
POST /api/scraper/telethon/disconnect
```

### Scrape Channel
```
POST /api/source-channels/<channel_id>/scrape
```

## Security Considerations

1. **API Credentials**: Never commit `TELETHON_API_ID` and `TELETHON_API_HASH` to version control
2. **Session Files**: Session files contain sensitive authentication data
3. **Phone Number**: Your phone number is stored in the session
4. **Access Control**: Ensure the API key is properly secured
5. **Channel Access**: Only scrape channels you have permission to access

## Best Practices

1. **First Run**: Start with a small `limit` (e.g., 10-50) to test
2. **Resume**: Always use `resume=true` to avoid re-scraping
3. **Monitoring**: Monitor the `error_count` in responses
4. **Rate Limits**: Respect Telegram's rate limits
5. **Session Backup**: Backup session files if important
6. **Regular Updates**: Keep Telethon updated for security patches

## Migration from Bot API

If you were previously using the Bot API scraper:

1. **Install Telethon**: `pip install telethon==1.34.0`
2. **Get Credentials**: Get API credentials from https://my.telegram.org
3. **Authorize**: Run `python backend/utils/authorize_telethon.py`
4. **Update Config**: Add Telethon credentials to `.env`
5. **Test**: Scrape a small number of messages first

The API endpoints remain the same, so no frontend changes are required.

## Support

For issues related to:
- **Telethon**: Visit [https://docs.telethon.dev](https://docs.telethon.dev)
- **Telegram API**: Visit [https://core.telegram.org/api](https://core.telegram.org/api)
- **This Project**: Check the main README.md
