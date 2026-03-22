#!/usr/bin/env python3
"""
Telethon Authorization Helper

This script helps authorize the Telethon client for message scraping.
Run this script once to authenticate your Telegram account.

Usage:
    python backend/utils/authorize_telethon.py

The script will:
1. Ask for your phone number
2. Send a verification code to Telegram
3. Ask for the verification code
4. Save the session for future use

For production, use StringSession to store session in environment variable.
"""

import asyncio
import os
import sys
from pathlib import Path

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from telethon import TelegramClient
from telethon.sessions import StringSession
from telethon.errors import SessionPasswordNeededError
from backend.config import Config


async def authorize_telethon():
    """Authorize Telethon client interactively"""
    
    # Get configuration
    api_id = Config.TELETHON_API_ID
    api_hash = Config.TELETHON_API_HASH
    phone = Config.TELETHON_PHONE
    session_name = Config.TELETHON_SESSION_NAME
    
    # Validate configuration
    if not api_id or not api_hash:
        print("❌ Error: TELETHON_API_ID and TELETHON_API_HASH must be set in config.")
        print("\nTo get these values:")
        print("1. Go to https://my.telegram.org")
        print("2. Sign in with your phone number")
        print("3. Go to 'API development tools'")
        print("4. Create a new application")
        print("5. Copy the api_id and api_hash")
        print("\nAdd them to your .env file:")
        print("TELETHON_API_ID=your_api_id")
        print("TELETHON_API_HASH=your_api_hash")
        return False
    
    print(f"📱 Telethon Authorization Helper")
    print(f"=" * 40)
    print(f"API ID: {api_id}")
    print()
    
    # Ask for session type
    print("Choose session type:")
    print("1. StringSession (Recommended for production)")
    print("2. File session (For development)")
    choice = input("\nEnter choice (1 or 2): ").strip()
    
    use_string_session = choice == '1'
    
    if use_string_session:
        print("\n🔑 Using StringSession (Production Mode)")
        print("   The session string will be displayed after authorization.")
        print("   Add it to your .env file as TELETHON_SESSION_STRING")
        session = StringSession()
    else:
        # Create session directory if it doesn't exist
        session_dir = os.path.join(Config.DATA_DIR, "sessions")
        os.makedirs(session_dir, exist_ok=True)
        session_path = os.path.join(session_dir, session_name)
        print(f"\n📁 Using file session: {session_path}")
        session = session_path
    
    # Create client
    client = TelegramClient(
        session,
        api_id=int(api_id),
        api_hash=api_hash
    )
    
    try:
        # Connect to Telegram
        print("🔌 Connecting to Telegram...")
        await client.connect()
        
        # Check if already authorized
        if await client.is_user_authorized():
            me = await client.get_me()
            print(f"✅ Already authorized as: {me.first_name} (@{me.username or 'no username'})")
            print(f"   Phone: {me.phone}")
            print(f"   User ID: {me.id}")
            
            if use_string_session:
                # Get session string
                session_string = client.session.save()
                print(f"\n🔑 Your StringSession:")
                print(f"=" * 60)
                print(session_string)
                print(f"=" * 60)
                print("\nAdd this to your .env file:")
                print(f"TELETHON_SESSION_STRING={session_string}")
            else:
                # Ask if user wants to re-authorize
                response = input("\nDo you want to re-authorize with a different account? (y/N): ")
                if response.lower() != 'y':
                    print("\n✨ Authorization complete! You can now use the scraper.")
                    return True
                
                # Log out and re-authorize
                print("\n🚪 Logging out...")
                await client.log_out()
                print("✅ Logged out successfully.")
        
        # Get phone number
        if not phone:
            phone = input("\n📞 Enter your phone number (with country code, e.g., +1234567890): ")
        else:
            print(f"📞 Using phone number from config: {phone}")
            use_config = input("Use this number? (Y/n): ")
            if use_config.lower() == 'n':
                phone = input("Enter your phone number (with country code): ")
        
        # Send code
        print(f"\n📨 Sending verification code to {phone}...")
        await client.send_code_request(phone)
        
        # Get code from user
        code = input("🔑 Enter the verification code you received: ")
        
        # Sign in
        print("\n🔐 Signing in...")
        try:
            await client.sign_in(phone, code)
        except SessionPasswordNeededError:
            # 2FA is enabled, ask for password
            print("\n🔒 Two-factor authentication (2FA) is enabled on your account.")
            password = input("🔑 Enter your Telegram password (2FA): ")
            print("\n🔐 Verifying password...")
            await client.sign_in(password=password)
        
        # Get user info
        me = await client.get_me()
        print(f"\n✅ Successfully authorized!")
        print(f"   Name: {me.first_name} {me.last_name or ''}")
        print(f"   Username: @{me.username or 'no username'}")
        print(f"   Phone: {me.phone}")
        print(f"   User ID: {me.id}")
        
        # Test access to channels
        print("\n🔍 Testing channel access...")
        dialogs = await client.get_dialogs(limit=5)
        print(f"   Found {len(dialogs)} recent dialogs:")
        for dialog in dialogs[:3]:
            if hasattr(dialog, 'title'):
                print(f"   - {dialog.title}")
        
        if use_string_session:
            # Get session string
            session_string = client.session.save()
            print(f"\n🔑 Your StringSession:")
            print(f"=" * 60)
            print(session_string)
            print(f"=" * 60)
            print("\n⚠️  IMPORTANT: Add this to your .env file:")
            print(f"TELETHON_SESSION_STRING={session_string}")
            print("\nThis string contains your authentication data.")
            print("Keep it secure and never share it!")
        else:
            print(f"\n✨ Authorization complete!")
            print(f"   Session saved to: {session_path}")
            print(f"   You can now use the scraper to fetch message history.")
        
        return True
        
    except Exception as e:
        print(f"\n❌ Error during authorization: {e}")
        print("\nTroubleshooting:")
        print("1. Make sure your phone number is correct (include country code)")
        print("2. Make sure the verification code is entered correctly")
        print("3. If you have 2FA enabled, you may need to enter your password")
        print("4. Check your internet connection")
        return False
        
    finally:
        await client.disconnect()


async def check_authorization():
    """Check if Telethon client is already authorized"""
    
    api_id = Config.TELETHON_API_ID
    api_hash = Config.TELETHON_API_HASH
    session_string = Config.TELETHON_SESSION_STRING
    session_name = Config.TELETHON_SESSION_NAME
    
    if not api_id or not api_hash:
        print("❌ TELETHON_API_ID and TELETHON_API_HASH not configured")
        return False
    
    # Try StringSession first
    if session_string:
        print("🔑 Checking StringSession authorization...")
        session = StringSession(session_string)
    else:
        session_dir = os.path.join(Config.DATA_DIR, "sessions")
        session_path = os.path.join(session_dir, session_name)
        
        if not os.path.exists(session_path + '.session'):
            print("❌ No session file found. You need to authorize first.")
            return False
        
        print(f"📁 Checking file session: {session_path}")
        session = session_path
    
    client = TelegramClient(
        session,
        api_id=int(api_id),
        api_hash=api_hash
    )
    
    try:
        await client.connect()
        
        if await client.is_user_authorized():
            me = await client.get_me()
            print(f"✅ Authorized as: {me.first_name} (@{me.username or 'no username'})")
            print(f"   Phone: {me.phone}")
            print(f"   User ID: {me.id}")
            print(f"   Session type: {'StringSession' if session_string else 'File session'}")
            return True
        else:
            print("❌ Session exists but not authorized. Please re-authorize.")
            return False
            
    except Exception as e:
        print(f"❌ Error checking authorization: {e}")
        return False
        
    finally:
        await client.disconnect()


async def logout():
    """Log out from Telethon session"""
    
    api_id = Config.TELETHON_API_ID
    api_hash = Config.TELETHON_API_HASH
    session_string = Config.TELETHON_SESSION_STRING
    session_name = Config.TELETHON_SESSION_NAME
    
    if not api_id or not api_hash:
        print("❌ TELETHON_API_ID and TELETHON_API_HASH not configured")
        return False
    
    # Try StringSession first
    if session_string:
        print("🔑 Logging out from StringSession...")
        session = StringSession(session_string)
    else:
        session_dir = os.path.join(Config.DATA_DIR, "sessions")
        session_path = os.path.join(session_dir, session_name)
        print(f"📁 Logging out from file session: {session_path}")
        session = session_path
    
    client = TelegramClient(
        session,
        api_id=int(api_id),
        api_hash=api_hash
    )
    
    try:
        await client.connect()
        await client.log_out()
        print("✅ Successfully logged out. Session deleted.")
        
        if session_string:
            print("\n⚠️  Remember to remove TELETHON_SESSION_STRING from your .env file")
        else:
            print(f"\n⚠️  Session file deleted: {session_path}")
        
        return True
        
    except Exception as e:
        print(f"❌ Error logging out: {e}")
        return False
        
    finally:
        await client.disconnect()


def main():
    """Main entry point"""
    import argparse
    
    parser = argparse.ArgumentParser(description='Telethon Authorization Helper')
    parser.add_argument(
        'action',
        choices=['authorize', 'check', 'logout'],
        nargs='?',
        default='authorize',
        help='Action to perform (default: authorize)'
    )
    
    args = parser.parse_args()
    
    if args.action == 'authorize':
        asyncio.run(authorize_telethon())
    elif args.action == 'check':
        asyncio.run(check_authorization())
    elif args.action == 'logout':
        asyncio.run(logout())


if __name__ == '__main__':
    main()
