import re
from datetime import datetime


# ── OTP Extraction ──────────────────────────────────────────────────────────

def extract_otp_from_text(text: str) -> str | None:
    """Extract OTP from SMS body text"""
    if not text:
        return None

    patterns = [
        r'(?:otp|code|pin|verification\s*code|one.time)[:\s#-]*(\d{4,8})',
        r'\b(\d{6})\b',
        r'\b(\d{5})\b',
        r'\b(\d{4})\b',
        r'\b(\d{7,8})\b',
    ]
    for p in patterns:
        m = re.search(p, text, re.IGNORECASE)
        if m:
            return m.group(1)
    return None


def clean_phone_number(phone: str) -> str:
    """Normalize phone number to +XXXXXXXXXXX format"""
    if not phone:
        return 'N/A'
    cleaned = re.sub(r'[^\d+]', '', phone)
    if cleaned and not cleaned.startswith('+'):
        cleaned = '+' + cleaned
    return cleaned or phone


def clean_service_name(service: str) -> str:
    """Normalize service/brand name"""
    if not service:
        return 'Unknown'

    KNOWN = {
        'fb': 'Facebook', 'facebook': 'Facebook',
        'google': 'Google', 'gmail': 'Google',
        'whatsapp': 'WhatsApp', 'wa': 'WhatsApp',
        'telegram': 'Telegram', 'tg': 'Telegram',
        'instagram': 'Instagram', 'ig': 'Instagram',
        'twitter': 'Twitter', 'x': 'Twitter',
        'discord': 'Discord',
        'tiktok': 'TikTok',
        'snapchat': 'Snapchat',
        'linkedin': 'LinkedIn',
        'amazon': 'Amazon',
        'netflix': 'Netflix',
        'uber': 'Uber',
        'paypal': 'PayPal',
        'apple': 'Apple',
        'microsoft': 'Microsoft',
        'steam': 'Steam',
    }
    key = service.strip().lower()
    return KNOWN.get(key, service.strip().title())


# ── Message Formatting ──────────────────────────────────────────────────────

def format_otp_message(otp_data: dict) -> str:
    """Format single OTP as Telegram HTML message"""
    otp = otp_data.get('otp', 'N/A')
    phone = otp_data.get('phone', 'N/A')
    service = otp_data.get('service', 'Unknown')
    timestamp = otp_data.get('timestamp', datetime.now().strftime('%H:%M:%S'))
    raw = otp_data.get('raw_message', '')

    lines = [
        "🔐 <b>New OTP Received</b>",
        "",
        f"🔢 OTP: <code>{otp}</code>",
        f"📱 Number: <code>{phone}</code>",
        f"🌐 Service: <b>{service}</b>",
        f"⏰ Time: {timestamp}",
    ]

    if raw and len(raw) < 200:
        safe_raw = sanitize_html(raw)
        lines += ["", f"💬 <i>{safe_raw}</i>"]

    lines += ["", "<i>Tap the OTP to copy it!</i>"]
    return "\n".join(lines)


def format_multiple_otps(otp_list: list[dict]) -> str:
    """Format multiple OTPs into one Telegram message"""
    if not otp_list:
        return "No new OTPs found."
    if len(otp_list) == 1:
        return format_otp_message(otp_list[0])

    lines = [f"🔐 <b>{len(otp_list)} New OTPs Received</b>", ""]
    for i, otp_data in enumerate(otp_list, 1):
        otp = otp_data.get('otp', 'N/A')
        phone = otp_data.get('phone', 'N/A')
        service = otp_data.get('service', 'Unknown')
        ts = otp_data.get('timestamp', '')
        lines.append(
            f"<b>{i}.</b> <code>{otp}</code> │ {service} │ <code>{phone}</code>"
            + (f" │ {ts}" if ts else "")
        )

    lines += ["", "<i>Tap any OTP to copy it!</i>"]
    return "\n".join(lines)


# ── Helpers ─────────────────────────────────────────────────────────────────

def sanitize_html(text: str) -> str:
    """Escape HTML special chars for safe Telegram HTML parsing"""
    return (
        text
        .replace('&', '&amp;')
        .replace('<', '&lt;')
        .replace('>', '&gt;')
    )


def truncate_message(message: str, max_length: int = 4096) -> str:
    """Trim message to Telegram's 4096 char limit"""
    if len(message) <= max_length:
        return message
    return message[:max_length - 40] + "\n\n<i>...(truncated)</i>"


def get_status_message(stats: dict) -> str:
    """Build bot status Telegram message"""
    uptime = stats.get('uptime', 'N/A')
    total = stats.get('total_otps_sent', 0)
    last = stats.get('last_check', 'Never')
    cache = stats.get('cache_size', 0)
    running = stats.get('monitor_running', False)
    status_icon = "🟢 Running" if running else "🔴 Stopped"

    return (
        "🤖 <b>Bot Status</b>\n\n"
        f"⚡ Monitor: {status_icon}\n"
        f"⏱️ Uptime: {uptime}\n"
        f"📨 Total OTPs Sent: <b>{total}</b>\n"
        f"🔍 Last Check: {last}\n"
        f"💾 Cache Size: {cache} items\n\n"
        "<i>Bot is monitoring IVASMS for new OTPs</i>"
    )
