import re
import hashlib
import json
from typing import Dict, List, Any, Optional, Tuple
from datetime import datetime
import logging

from backend.models.base import SessionLocal, Setting

logger = logging.getLogger(__name__)

class ContentTransformer:
    """Transforms content before posting to avoid detection and add branding"""
    
    def __init__(self):
        self.db = SessionLocal()
        self.rules = self._load_rules()
    
    def __del__(self):
        self.db.close()
    
    def _load_rules(self) -> Dict:
        """Load transformation rules from database"""
        rules = {
            'append_footer': True,
            'footer_text': "Posted via Telegram Reposter",
            'remove_mentions': True,
            'remove_links': False,
            'replace_keywords': [],
            'add_watermark': False,
            'watermark_position': 'bottom_right',
            'max_length': 4096,  # Telegram limit
            'preserve_formatting': True
        }
        
        # Load from database settings
        settings = self.db.query(Setting).filter(
            Setting.key.like('transformation.%')
        ).all()
        
        for setting in settings:
            key = setting.key.replace('transformation.', '')
            if key in rules:
                rules[key] = setting.typed_value
        
        return rules
    
    def transform_text(self, text: str, context: Dict = None) -> str:
        """Transform text content according to rules"""
        if not text:
            return text
        
        transformed = text
        
        # Apply transformations in order
        if self.rules['remove_mentions']:
            transformed = self._remove_mentions(transformed)
        
        if self.rules['remove_links']:
            transformed = self._remove_links(transformed)
        
        # Replace keywords
        for replacement in self.rules['replace_keywords']:
            if isinstance(replacement, dict):
                pattern = replacement.get('pattern', '')
                replacement_text = replacement.get('replacement', '')
                if pattern:
                    transformed = re.sub(pattern, replacement_text, transformed, flags=re.IGNORECASE)
        
        # Append footer
        if self.rules['append_footer'] and self.rules['footer_text']:
            transformed = self._append_footer(transformed, self.rules['footer_text'])
        
        # Truncate if too long
        if len(transformed) > self.rules['max_length']:
            transformed = transformed[:self.rules['max_length'] - 100] + "...\n\n[Content truncated]"
        
        return transformed
    
    def _remove_mentions(self, text: str) -> str:
        """Remove @mentions from text"""
        # Remove @username mentions
        text = re.sub(r'@(\w+)', '', text)
        # Remove t.me/username links
        text = re.sub(r't\.me/(\w+)', '', text)
        return text.strip()
    
    def _remove_links(self, text: str) -> str:
        """Remove URLs from text"""
        # Remove http/https URLs
        text = re.sub(r'https?://\S+', '', text)
        # Remove telegram.me links
        text = re.sub(r'telegram\.me/\S+', '', text)
        # Remove t.me links
        text = re.sub(r't\.me/\S+', '', text)
        return text.strip()
    
    def _append_footer(self, text: str, footer: str) -> str:
        """Append footer to text if not already present"""
        if not footer:
            return text
        
        # Check if footer already exists
        if footer in text:
            return text
        
        # Add footer with appropriate spacing
        if text.endswith('\n\n'):
            return text + footer
        elif text.endswith('\n'):
            return text + '\n' + footer
        else:
            return text + '\n\n' + footer
    
    def transform_caption(self, caption: str, media_type: str = None) -> str:
        """Transform caption for media posts"""
        if not caption:
            # Generate default caption if none
            if media_type:
                return f"Media shared via Telegram Reposter"
            return ""
        
        transformed = self.transform_text(caption)
        
        # Media-specific transformations
        if media_type in ['photo', 'video']:
            # Ensure caption isn't too long for media
            max_media_caption = 1024
            if len(transformed) > max_media_caption:
                transformed = transformed[:max_media_caption - 100] + "..."
        
        return transformed
    
    def generate_content_hash(self, content: str, media_id: str = None) -> str:
        """Generate hash for duplicate detection"""
        hash_input = content or ""
        if media_id:
            hash_input += f"|{media_id}"
        
        return hashlib.sha256(hash_input.encode()).hexdigest()
    
    def is_duplicate(self, content_hash: str, channel_id: int = None) -> bool:
        """Check if content hash already exists in database"""
        from backend.models.base import Message
        
        query = self.db.query(Message).filter(Message.content_hash == content_hash)
        if channel_id:
            query = query.filter(Message.source_channel_id == channel_id)
        
        return query.first() is not None
    
    def apply_template(self, text: str, template_name: str, variables: Dict = None) -> str:
        """Apply a template to text"""
        templates = self._load_templates()
        template = templates.get(template_name)
        
        if not template:
            return text
        
        # Replace variables in template
        if variables:
            for key, value in variables.items():
                placeholder = f"{{{key}}}"
                template = template.replace(placeholder, str(value))
        
        # Insert text into template
        if "{content}" in template:
            return template.replace("{content}", text)
        else:
            return f"{template}\n\n{text}"
    
    def _load_templates(self) -> Dict:
        """Load content templates from database"""
        templates = {
            'default': "{content}",
            'news': "📰 {content}\n\n#News #Update",
            'announcement': "📢 ANNOUNCEMENT:\n\n{content}\n\n#Announcement",
            'tip': "💡 TIP:\n\n{content}\n\n#Tip #Advice",
            'quote': "💬 \"{content}\"\n\n#Quote #Inspiration"
        }
        
        # Load from database
        template_settings = self.db.query(Setting).filter(
            Setting.key.like('template.%')
        ).all()
        
        for setting in template_settings:
            key = setting.key.replace('template.', '')
            templates[key] = setting.value
        
        return templates
    
    def update_rules(self, new_rules: Dict) -> bool:
        """Update transformation rules"""
        try:
            for key, value in new_rules.items():
                setting_key = f"transformation.{key}"
                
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
                
                # Update or create setting
                setting = self.db.query(Setting).filter(Setting.key == setting_key).first()
                if setting:
                    setting.value = value_str
                    setting.value_type = value_type
                else:
                    setting = Setting(
                        key=setting_key,
                        value=value_str,
                        value_type=value_type
                    )
                    self.db.add(setting)
            
            self.db.commit()
            self.rules = self._load_rules()  # Reload rules
            logger.info("Transformation rules updated")
            return True
            
        except Exception as e:
            logger.error(f"Error updating transformation rules: {e}")
            self.db.rollback()
            return False
    
    def get_transformation_stats(self, hours: int = 24) -> Dict:
        """Get statistics on content transformations"""
        from backend.models.base import Message, QueueItem
        
        # Count transformed messages
        total_messages = self.db.query(Message).count()
        
        # Messages with transformations applied
        # This is simplified - in production you'd track transformations
        transformed_count = self.db.query(Message).filter(
            Message.content.contains(self.rules.get('footer_text', ''))
        ).count()
        
        # Duplicate detection stats
        duplicate_hashes = self.db.query(
            Message.content_hash,
            func.count(Message.id).label('count')
        ).group_by(Message.content_hash).having(func.count(Message.id) > 1).all()
        
        return {
            'total_messages': total_messages,
            'estimated_transformed': transformed_count,
            'transformation_rate': (
                transformed_count / total_messages * 100 if total_messages > 0 else 0
            ),
            'duplicate_groups': len(duplicate_hashes),
            'total_duplicates': sum(count for _, count in duplicate_hashes) - len(duplicate_hashes),
            'active_rules': self.rules,
            'timestamp': datetime.utcnow().isoformat()
        }


class KeywordReplacer:
    """Handles keyword replacement rules"""
    
    def __init__(self):
        self.replacements = self._load_replacements()
    
    def _load_replacements(self) -> List[Dict]:
        """Load keyword replacements from database"""
        default_replacements = [
            {'pattern': r'\b(spam|scam)\b', 'replacement': '***', 'case_sensitive': False},
            {'pattern': r'bit\.ly/\w+', 'replacement': '[LINK REMOVED]', 'case_sensitive': False},
            {'pattern': r'@admin', 'replacement': '@Support', 'case_sensitive': False}
        ]
        
        # Load from database
        db = SessionLocal()
        try:
            setting = db.query(Setting).filter(Setting.key == 'keyword_replacements').first()
            if setting and setting.value:
                return json.loads(setting.value)
        except:
            pass
        finally:
            db.close()
        
        return default_replacements
    
    def replace_keywords(self, text: str) -> str:
        """Apply keyword replacements to text"""
        if not text:
            return text
        
        transformed = text
        
        for replacement in self.replacements:
            pattern = replacement.get('pattern', '')
            repl = replacement.get('replacement', '')
            case_sensitive = replacement.get('case_sensitive', False)
            
            if pattern:
                flags = 0 if case_sensitive else re.IGNORECASE
                try:
                    transformed = re.sub(pattern, repl, transformed, flags=flags)
                except re.error:
                    logger.warning(f"Invalid regex pattern: {pattern}")
        
        return transformed
    
    def add_replacement(self, pattern: str, replacement: str, case_sensitive: bool = False) -> bool:
        """Add a new keyword replacement rule"""
        db = SessionLocal()
        try:
            self.replacements.append({
                'pattern': pattern,
                'replacement': replacement,
                'case_sensitive': case_sensitive
            })
            
            # Save to database
            setting = db.query(Setting).filter(Setting.key == 'keyword_replacements').first()
            if setting:
                setting.value = json.dumps(self.replacements)
            else:
                setting = Setting(
                    key='keyword_replacements',
                    value=json.dumps(self.replacements),
                    value_type='json'
                )
                db.add(setting)
            
            db.commit()
            return True
            
        except Exception as e:
            logger.error(f"Error adding replacement rule: {e}")
            db.rollback()
            return False
        finally:
            db.close()


class ContentAnalyzer:
    """Analyzes content for spam detection and quality"""
    
    def __init__(self):
        self.spam_patterns = [
            r'buy now',
            r'limited offer',
            r'click here',
            r'free money',
            r'earn \$',
            r'work from home',
            r'make money',
            r'guaranteed',
            r'100% free'
        ]
    
    def analyze_content(self, text: str) -> Dict:
        """Analyze content for spam and quality indicators"""
        if not text:
            return {'spam_score': 0, 'quality_score': 0, 'flags': []}
        
        flags = []
        spam_score = 0
        quality_score = 100
        
        # Check for spam patterns
        for pattern in self.spam_patterns:
            if re.search(pattern, text, re.IGNORECASE):
                spam_score += 10
                flags.append(f"Spam pattern detected: {pattern}")
        
        # Check for excessive links
        link_count = len(re.findall(r'https?://\S+', text))
        if link_count > 3:
            spam_score += link_count * 5
            flags.append(f"Excessive links: {link_count}")
            quality_score -= link_count * 10
        
        # Check for excessive mentions
        mention_count = len(re.findall(r'@\w+', text))
        if mention_count > 5:
            spam_score += mention_count * 2
            flags.append(f"Excessive mentions: {mention_count}")
            quality_score -= mention_count * 5
        
        # Check length
        if len(text) < 10:
            quality_score -= 30
            flags.append("Content too short")
        elif len(text) > 1000:
            quality_score -= 10
            flags.append("Content very long")
        
        # Check for capitalization
        upper_ratio = sum(1 for c in text if c.isupper()) / len(text) if text else 0
        if upper_ratio > 0.5:
            spam_score += 20
            flags.append(f"Excessive capitalization: {upper_ratio:.0%}")
            quality_score -= 20
        
        # Normalize scores
        spam_score = min(100, spam_score)
        quality_score = max(0, quality_score)
        
        return {
            'spam_score': spam_score,
            'quality_score': quality_score,
            'flags': flags,
            'link_count': link_count,
            'mention_count': mention_count,
            'length': len(text),
            'upper_ratio': upper_ratio
        }
    
    def should_filter(self, text: str, threshold: int = 50) -> bool:
        """Determine if content should be filtered based on spam score"""
        analysis = self.analyze_content(text)
        return analysis['spam_score'] >= threshold