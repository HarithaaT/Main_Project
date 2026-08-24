"""
Notification Manager for Real Trading System
Handles email and SMS notifications for trades, alerts, and system events
"""
import smtplib
import logging
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from typing import Dict, List, Optional, Any
from datetime import datetime
import json
import os
from dataclasses import dataclass

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

@dataclass
class NotificationConfig:
    """Configuration for notification settings"""
    email_enabled: bool = True
    sms_enabled: bool = False
    
    # Email settings
    smtp_server: str = "smtp.gmail.com"
    smtp_port: int = 587
    email_user: str = ""
    email_password: str = ""
    email_recipients: Optional[List[str]] = None
    
    # SMS settings (Twilio example)
    twilio_account_sid: str = ""
    twilio_auth_token: str = ""
    twilio_phone_number: str = ""
    sms_recipients: Optional[List[str]] = None
    
    def __post_init__(self):
        if self.email_recipients is None:
            self.email_recipients = []
        if self.sms_recipients is None:
            self.sms_recipients = []

class NotificationManager:
    """Manages all notifications for the trading system"""
    
    def __init__(self, config_file: Optional[str] = None):
        """Initialize notification manager with configuration"""
        self.config = self._load_config(config_file)
        
    def _load_config(self, config_file: Optional[str]) -> NotificationConfig:
        """Load notification configuration from file or environment"""
        config_data = {}
        
        # Try to load from config file first
        if config_file and os.path.exists(config_file):
            try:
                with open(config_file, 'r') as f:
                    config_data = json.load(f)
                logger.info(f"Loaded notification config from {config_file}")
            except Exception as e:
                logger.warning(f"Failed to load config file {config_file}: {e}")
        
        # Override with environment variables if available
        env_config = {
            'email_enabled': os.getenv('NOTIFICATION_EMAIL_ENABLED', 'true').lower() == 'true',
            'sms_enabled': os.getenv('NOTIFICATION_SMS_ENABLED', 'false').lower() == 'true',
            'smtp_server': os.getenv('SMTP_SERVER', 'smtp.gmail.com'),
            'smtp_port': int(os.getenv('SMTP_PORT', '587')),
            'email_user': os.getenv('EMAIL_USER', ''),
            'email_password': os.getenv('EMAIL_PASSWORD', ''),
            'email_recipients': os.getenv('EMAIL_RECIPIENTS', '').split(',') if os.getenv('EMAIL_RECIPIENTS') else [],
            'twilio_account_sid': os.getenv('TWILIO_ACCOUNT_SID', ''),
            'twilio_auth_token': os.getenv('TWILIO_AUTH_TOKEN', ''),
            'twilio_phone_number': os.getenv('TWILIO_PHONE_NUMBER', ''),
            'sms_recipients': os.getenv('SMS_RECIPIENTS', '').split(',') if os.getenv('SMS_RECIPIENTS') else []
        }
        
        # Merge config file and environment variables
        config_data.update({k: v for k, v in env_config.items() if v})
        
        return NotificationConfig(**config_data)
    
    def send_trade_notification(self, trade_data: Dict[str, Any]) -> bool:
        """Send notification for executed trades"""
        try:
            symbol = trade_data.get('symbol', 'Unknown')
            side = trade_data.get('side', 'Unknown')
            quantity = trade_data.get('quantity', 0)
            price = trade_data.get('price', 0)
            region = trade_data.get('region', 'Unknown')
            timestamp = trade_data.get('timestamp', datetime.now().isoformat())
            
            subject = f"🔔 Trade Executed: {side.upper()} {symbol}"
            
            message = f"""
Trade Execution Alert
━━━━━━━━━━━━━━━━━━━━
📊 Symbol: {symbol}
🌍 Region: {region}
📈 Action: {side.upper()}
💰 Quantity: {quantity:,}
💵 Price: ₹{price:.2f}
🕐 Time: {timestamp}
💼 Total Value: ₹{quantity * price:,.2f}

Your AI trading system has successfully executed this trade.
━━━━━━━━━━━━━━━━━━━━
            """
            
            return self._send_notification(subject, message, priority='high')
            
        except Exception as e:
            logger.error(f"Failed to send trade notification: {e}")
            return False
    
    def send_alert_notification(self, alert_type: str, message: str, priority: str = 'medium') -> bool:
        """Send system alerts and warnings"""
        try:
            priority_emoji = {
                'low': '🔵',
                'medium': '🟡', 
                'high': '🟠',
                'critical': '🔴'
            }
            
            emoji = priority_emoji.get(priority, '🔔')
            subject = f"{emoji} Trading System Alert: {alert_type}"
            
            formatted_message = f"""
System Alert Notification
━━━━━━━━━━━━━━━━━━━━
⚠️ Alert Type: {alert_type}
🔴 Priority: {priority.upper()}
🕐 Time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}

📝 Message:
{message}

Please review your trading system dashboard for more details.
━━━━━━━━━━━━━━━━━━━━
            """
            
            return self._send_notification(subject, formatted_message, priority)
            
        except Exception as e:
            logger.error(f"Failed to send alert notification: {e}")
            return False
    
    def send_portfolio_update(self, portfolio_data: Dict[str, Any]) -> bool:
        """Send portfolio performance updates"""
        try:
            total_value = portfolio_data.get('total_value', 0)
            daily_pnl = portfolio_data.get('daily_pnl', 0)
            total_pnl = portfolio_data.get('total_pnl', 0)
            win_rate = portfolio_data.get('win_rate', 0)
            active_positions = portfolio_data.get('active_positions', 0)
            
            pnl_emoji = '📈' if daily_pnl >= 0 else '📉'
            subject = f"{pnl_emoji} Portfolio Update: Daily P&L ₹{daily_pnl:,.2f}"
            
            message = f"""
Portfolio Performance Update
━━━━━━━━━━━━━━━━━━━━
💼 Total Portfolio Value: ₹{total_value:,.2f}
{pnl_emoji} Daily P&L: ₹{daily_pnl:,.2f}
📊 Total P&L: ₹{total_pnl:,.2f}
🎯 Win Rate: {win_rate:.1%}
📈 Active Positions: {active_positions}
🕐 Update Time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}

Your AI trading system continues to monitor markets and execute trades.
━━━━━━━━━━━━━━━━━━━━
            """
            
            return self._send_notification(subject, message, priority='low')
            
        except Exception as e:
            logger.error(f"Failed to send portfolio update: {e}")
            return False
    
    def send_system_startup_notification(self) -> bool:
        """Send notification when trading system starts"""
        try:
            subject = "🚀 Trading System Started"
            message = f"""
AI Trading System Startup
━━━━━━━━━━━━━━━━━━━━
✅ System Status: ACTIVE
🤖 AI Engine: ONLINE
📊 Market Connections: ESTABLISHED
🕐 Startup Time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}

Your intelligent trading system is now monitoring markets and ready to execute trades.

🌍 Monitoring:
• Indian Markets (NSE/BSE)
• US Markets (NASDAQ/NYSE)

💰 Virtual Capital Allocation:
• Indian: ₹3,00,000 (60%)
• US: ₹2,00,000 (40%)

━━━━━━━━━━━━━━━━━━━━
            """
            
            return self._send_notification(subject, message, priority='medium')
            
        except Exception as e:
            logger.error(f"Failed to send startup notification: {e}")
            return False
    
    def _send_notification(self, subject: str, message: str, priority: str = 'medium') -> bool:
        """Send notification via configured channels"""
        success = True
        
        # Send email notification
        if self.config.email_enabled and self.config.email_recipients:
            if not self._send_email(subject, message):
                success = False
        
        # Send SMS notification for high priority alerts
        if (self.config.sms_enabled and self.config.sms_recipients and 
            priority in ['high', 'critical']):
            if not self._send_sms(message):
                success = False
        
        return success
    
    def _send_email(self, subject: str, message: str) -> bool:
        """Send email notification"""
        try:
            if not self.config.email_user or not self.config.email_password:
                logger.warning("Email credentials not configured")
                return False
            
            # Create message
            msg = MIMEMultipart()
            msg['From'] = self.config.email_user
            recipients = self.config.email_recipients or []
            msg['To'] = ', '.join(str(r) for r in recipients)
            msg['Subject'] = subject
            
            # Add body
            msg.attach(MIMEText(message, 'plain'))
            
            # Connect to server and send email
            with smtplib.SMTP(self.config.smtp_server, self.config.smtp_port) as server:
                server.starttls()
                server.login(self.config.email_user, self.config.email_password)
                server.send_message(msg)
            
            logger.info(f"Email notification sent: {subject}")
            return True
            
        except Exception as e:
            logger.error(f"Failed to send email: {e}")
            return False
    
    def _send_sms(self, message: str) -> bool:
        """Send SMS notification (requires Twilio)"""
        try:
            # Import Twilio only when needed
            try:
                from twilio.rest import Client
            except ImportError:
                logger.warning("Twilio package not installed. Install with: pip install twilio")
                return False
            
            if not self.config.twilio_account_sid or not self.config.twilio_auth_token:
                logger.warning("Twilio credentials not configured")
                return False
            
            client = Client(self.config.twilio_account_sid, self.config.twilio_auth_token)
            
            # Send SMS to all recipients
            recipients = self.config.sms_recipients or []
            for recipient in recipients:
                client.messages.create(
                    body=message[:1600],  # SMS character limit
                    from_=self.config.twilio_phone_number,
                    to=recipient
                )
            
            logger.info("SMS notifications sent")
            return True
            
        except ImportError:
            logger.warning("Twilio library not installed. SMS notifications disabled.")
            return False
        except Exception as e:
            logger.error(f"Failed to send SMS: {e}")
            return False
    
    def test_notifications(self) -> Dict[str, bool]:
        """Test all notification channels"""
        results = {}
        
        # Test email
        if self.config.email_enabled and self.config.email_recipients:
            results['email'] = self._send_email(
                "🧪 Test Notification - Email", 
                "This is a test email from your AI trading system."
            )
        
        # Test SMS
        if self.config.sms_enabled and self.config.sms_recipients:
            results['sms'] = self._send_sms(
                "🧪 Test SMS from your AI trading system."
            )
        
        return results

def create_sample_config():
    """Create a sample notification configuration file"""
    sample_config = {
        "email_enabled": True,
        "sms_enabled": False,
        "smtp_server": "smtp.gmail.com",
        "smtp_port": 587,
        "email_user": "your-email@gmail.com",
        "email_password": "your-app-password",
        "email_recipients": ["trader@example.com"],
        "twilio_account_sid": "your-twilio-sid",
        "twilio_auth_token": "your-twilio-token", 
        "twilio_phone_number": "+1234567890",
        "sms_recipients": ["+1987654321"]
    }
    
    config_path = "notification_config.json"
    with open(config_path, 'w') as f:
        json.dump(sample_config, f, indent=2)
    
    print(f"Sample notification config created at: {config_path}")
    print("Please update with your actual credentials and recipients.")

if __name__ == "__main__":
    # Create sample configuration file
    create_sample_config()
    
    # Test basic notification functionality
    notifier = NotificationManager()
    print("Notification manager initialized")
    print(f"Email enabled: {notifier.config.email_enabled}")
    print(f"SMS enabled: {notifier.config.sms_enabled}")