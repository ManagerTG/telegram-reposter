import asyncio
import aiohttp
import logging
from typing import Dict, Any, Optional, Tuple
from datetime import datetime

logger = logging.getLogger(__name__)

class TelegramClient:
    """Client for interacting with Telegram Bot API"""
    
    BASE_URL = "https://api.telegram.org/bot{token}/"
    
    def __init__(self, token: str):
        self.token = token
        self.base_url = self.BASE_URL.format(token=token)
        self.session = None
        
    async def __aenter__(self):
        self.session = aiohttp.ClientSession()
        return self
        
    async def __aexit__(self, exc_type, exc_val, exc_tb):
        if self.session:
            await self.session.close()
            
    async def _make_request(self, method: str, params: Dict = None) -> Dict:
        """Make a request to Telegram Bot API"""
        if not self.session:
            self.session = aiohttp.ClientSession()
            
        url = f"{self.base_url}{method}"
        try:
            async with self.session.get(url, params=params) as response:
                if response.status == 200:
                    data = await response.json()
                    if data.get('ok'):
                        return data.get('result')
                    else:
                        error_msg = data.get('description', 'Unknown error')
                        raise Exception(f"Telegram API error: {error_msg}")
                else:
                    raise Exception(f"HTTP error {response.status}")
        except Exception as e:
            logger.error(f"Telegram API request failed: {e}")
            raise
    
    async def validate_bot_token(self) -> Tuple[bool, Dict]:
        """Validate bot token using getMe endpoint"""
        try:
            bot_info = await self._make_request("getMe")
            return True, {
                'id': bot_info.get('id'),
                'username': bot_info.get('username'),
                'first_name': bot_info.get('first_name'),
                'can_join_groups': bot_info.get('can_join_groups', False),
                'can_read_all_group_messages': bot_info.get('can_read_all_group_messages', False),
                'supports_inline_queries': bot_info.get('supports_inline_queries', False)
            }
        except Exception as e:
            return False, {'error': str(e)}
    
    async def get_chat_info(self, chat_id: str) -> Tuple[bool, Dict]:
        """Get information about a chat/channel"""
        try:
            chat_info = await self._make_request("getChat", {'chat_id': chat_id})
            return True, {
                'id': chat_info.get('id'),
                'type': chat_info.get('type'),
                'title': chat_info.get('title'),
                'username': chat_info.get('username'),
                'description': chat_info.get('description'),
                'member_count': chat_info.get('member_count')
            }
        except Exception as e:
            return False, {'error': str(e)}
    
    async def check_bot_member_status(self, chat_id: str) -> Tuple[bool, Dict]:
        """Check if bot is a member of the chat and get permissions"""
        try:
            member = await self._make_request("getChatMember", {
                'chat_id': chat_id,
                'user_id': (await self._make_request("getMe"))['id']
            })
            
            status = member.get('status')
            is_member = status in ['creator', 'administrator', 'member']
            is_admin = status in ['creator', 'administrator']
            
            permissions = member.get('permissions', {})
            can_post = permissions.get('can_post_messages', False) if is_admin else False
            can_read = permissions.get('can_read_messages', True)  # Default True for members
            
            return True, {
                'is_member': is_member,
                'is_admin': is_admin,
                'status': status,
                'can_post': can_post,
                'can_read': can_read,
                'permissions': permissions
            }
        except Exception as e:
            return False, {'error': str(e)}
    
    async def send_test_message(self, chat_id: str, text: str = "Test message from reposter bot") -> Tuple[bool, Dict]:
        """Send a test message to verify posting permissions"""
        try:
            result = await self._make_request("sendMessage", {
                'chat_id': chat_id,
                'text': text,
                'parse_mode': 'HTML'
            })
            return True, {
                'message_id': result.get('message_id'),
                'date': result.get('date'),
                'chat': result.get('chat')
            }
        except Exception as e:
            return False, {'error': str(e)}
    
    async def get_chat_history(self, chat_id: str, limit: int = 100, offset: int = 0) -> Tuple[bool, Dict]:
        """
        Get recent messages from a chat.
        
        NOTE: Telegram Bot API does NOT have a getChatHistory endpoint.
        Bots can only access messages that are:
        1. Sent directly to the bot (via getUpdates)
        2. Forwarded from channels where the bot is an admin
        
        This method is a placeholder and will always return an error.
        For actual message scraping, you need to use:
        - MTProto (userbot API) - requires user credentials
        - Channel forwarding with bot as admin
        - Webhook to receive new messages only
        """
        logger.error("get_chat_history called but Telegram Bot API does not support reading channel history")
        return False, {
            'error': 'Telegram Bot API does not support reading channel history. '
                    'Bots can only access messages sent to them directly or use forwardMessage '
                    'from channels where they are admins. Consider using MTProto (userbot API) '
                    'or add the bot as an admin to source channels and use forwardMessage.'
        }
    
    async def forward_message(self, from_chat_id: str, message_id: int, to_chat_id: str) -> Tuple[bool, Dict]:
        """Forward a message from one chat to another"""
        try:
            result = await self._make_request("forwardMessage", {
                'chat_id': to_chat_id,
                'from_chat_id': from_chat_id,
                'message_id': message_id
            })
            return True, {
                'message_id': result.get('message_id'),
                'date': result.get('date'),
                'forward_date': result.get('forward_date')
            }
        except Exception as e:
            return False, {'error': str(e)}
    
    async def copy_message(self, from_chat_id: str, message_id: int, to_chat_id: str, caption: str = None) -> Tuple[bool, Dict]:
        """Copy a message with optional caption modification"""
        params = {
            'chat_id': to_chat_id,
            'from_chat_id': from_chat_id,
            'message_id': message_id
        }
        if caption:
            params['caption'] = caption
            
        try:
            result = await self._make_request("copyMessage", params)
            return True, {
                'message_id': result.get('message_id'),
                'date': result.get('date')
            }
        except Exception as e:
            return False, {'error': str(e)}


class TelegramValidator:
    """High-level validator for bots and channels"""
    
    @staticmethod
    async def validate_bot(token: str) -> Dict:
        """Validate a bot token and return detailed information"""
        async with TelegramClient(token) as client:
            valid, info = await client.validate_bot_token()
            
            result = {
                'token': token,
                'is_valid': valid,
                'timestamp': datetime.utcnow().isoformat()
            }
            
            if valid:
                result.update({
                    'bot_id': info['id'],
                    'username': info['username'],
                    'first_name': info['first_name'],
                    'capabilities': {
                        'can_join_groups': info['can_join_groups'],
                        'can_read_all_group_messages': info['can_read_all_group_messages'],
                        'supports_inline_queries': info['supports_inline_queries']
                    }
                })
            else:
                result['error'] = info['error']
                
            return result
    
    @staticmethod
    async def validate_source_channel(token: str, channel_id: str) -> Dict:
        """Validate a source channel - check existence and bot permissions"""
        async with TelegramClient(token) as client:
            # First validate bot
            bot_valid, bot_info = await client.validate_bot_token()
            if not bot_valid:
                return {
                    'channel_id': channel_id,
                    'is_valid': False,
                    'error': f"Bot token invalid: {bot_info.get('error')}"
                }
            
            # Check channel exists
            chat_valid, chat_info = await client.get_chat_info(channel_id)
            if not chat_valid:
                return {
                    'channel_id': channel_id,
                    'is_valid': False,
                    'error': f"Channel not found or inaccessible: {chat_info.get('error')}"
                }
            
            # Check bot membership and permissions
            member_valid, member_info = await client.check_bot_member_status(channel_id)
            if not member_valid:
                return {
                    'channel_id': channel_id,
                    'is_valid': False,
                    'error': f"Could not check membership: {member_info.get('error')}"
                }
            
            # Verify bot can read messages
            if not member_info.get('can_read', False):
                return {
                    'channel_id': channel_id,
                    'is_valid': False,
                    'error': "Bot does not have permission to read messages in this channel"
                }
            
            return {
                'channel_id': channel_id,
                'is_valid': True,
                'channel_info': chat_info,
                'membership_info': member_info,
                'timestamp': datetime.utcnow().isoformat()
            }
    
    @staticmethod
    async def validate_destination_channel(token: str, channel_id: str) -> Dict:
        """Validate a destination channel - check existence, admin status, and posting permissions"""
        async with TelegramClient(token) as client:
            # First validate bot
            bot_valid, bot_info = await client.validate_bot_token()
            if not bot_valid:
                return {
                    'channel_id': channel_id,
                    'is_valid': False,
                    'error': f"Bot token invalid: {bot_info.get('error')}"
                }
            
            # Check channel exists
            chat_valid, chat_info = await client.get_chat_info(channel_id)
            if not chat_valid:
                return {
                    'channel_id': channel_id,
                    'is_valid': False,
                    'error': f"Channel not found or inaccessible: {chat_info.get('error')}"
                }
            
            # Check bot membership and permissions
            member_valid, member_info = await client.check_bot_member_status(channel_id)
            if not member_valid:
                return {
                    'channel_id': channel_id,
                    'is_valid': False,
                    'error': f"Could not check membership: {member_info.get('error')}"
                }
            
            # Verify bot is admin
            if not member_info.get('is_admin', False):
                return {
                    'channel_id': channel_id,
                    'is_valid': False,
                    'error': "Bot is not an administrator in this channel"
                }
            
            # Verify bot can post messages
            if not member_info.get('can_post', False):
                return {
                    'channel_id': channel_id,
                    'is_valid': False,
                    'error': "Bot does not have permission to post messages in this channel"
                }
            
            # Optional: Send a test message to verify posting works
            test_valid, test_info = await client.send_test_message(channel_id)
            test_message_id = test_info.get('message_id') if test_valid else None
            
            return {
                'channel_id': channel_id,
                'is_valid': True,
                'channel_info': chat_info,
                'membership_info': member_info,
                'test_message_sent': test_valid,
                'test_message_id': test_message_id,
                'timestamp': datetime.utcnow().isoformat()
            }