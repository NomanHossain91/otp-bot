import os
import asyncio
import logging
from datetime import datetime
from flask import Flask, jsonify, request, render_template_string
from dotenv import load_dotenv
import threading
import time

load_dotenv()

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

app = Flask(__name__)

BOT_TOKEN = os.getenv('TELEGRAM_BOT_TOKEN')
GROUP_ID = os.getenv('TELEGRAM_GROUP_ID')
IVASMS_EMAIL = os.getenv('IVASMS_EMAIL')
IVASMS_PASSWORD = os.getenv('IVASMS_PASSWORD')
CHECK_INTERVAL = int(os.getenv('CHECK_INTERVAL', 60))

bot_stats = {
    'start_time': datetime.now(),
    'total_otps_sent': 0,
    'last_check': 'Never',
    'last_error': None,
    'is_running': False,
    'successful_logins': 0,
}

bot = None
scraper = None

DASHBOARD_HTML = """
<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>OTP Bot Dashboard</title>
<style>
  body { font-family: Arial, sans-serif; background: #1a1a2e; color: #eee; margin: 0; padding: 20px; }
  .card { background: #16213e; border-radius: 10px; padding: 20px; margin: 10px 0; }
  h1 { color: #0f3460; background: #e94560; padding: 15px; border-radius: 8px; text-align: center; }
  .stat { display: inline-block; margin: 10px; padding: 15px 25px; background: #0f3460; border-radius: 8px; text-align: center; }
  .stat .val { font-size: 2em; font-weight: bold; color: #e94560; }
  .green { color: #2ecc71; } .red { color: #e74c3c; }
  a.btn { display: inline-block; padding: 8px 16px; background: #e94560; color: white; border-radius: 5px; text-decoration: none; margin: 5px; }
</style>
</head>
<body>
<h1>🤖 Telegram OTP Bot</h1>
<div class="card">
  <div class="stat"><div class="val">{{ otps }}</div><div>OTPs Sent</div></div>
  <div class="stat"><div class="val">{{ uptime }}</div><div>Uptime</div></div>
  <div class="stat"><div class="val {{ 'green' if running else 'red' }}">{{ 'ON' if running else 'OFF' }}</div><div>Monitor</div></div>
  <div class="stat"><div class="val">{{ last_check }}</div><div>Last Check</div></div>
</div>
<div class="card">
  <a class="btn" href="/check-otp">🔍 Manual Check</a>
  <a class="btn" href="/start-monitor">▶ Start Monitor</a>
  <a class="btn" href="/stop-monitor">⏹ Stop Monitor</a>
  <a class="btn" href="/test-message">🧪 Test Message</a>
  <a class="btn" href="/clear-cache">🗑 Clear Cache</a>
  <a class="btn" href="/status">📊 JSON Status</a>
</div>
{% if error %}<div class="card red">Last Error: {{ error }}</div>{% endif %}
</body>
</html>
"""


def get_uptime():
    uptime = datetime.now() - bot_stats['start_time']
    total_seconds = int(uptime.total_seconds())
    hours, remainder = divmod(total_seconds, 3600)
    minutes, seconds = divmod(remainder, 60)
    return f"{hours:02d}:{minutes:02d}:{seconds:02d}"


def initialize_bot():
    global bot, scraper
    try:
        from telegram import Bot
        from scraper import IVASMSScraper

        if not BOT_TOKEN:
            raise ValueError("TELEGRAM_BOT_TOKEN missing")
        if not GROUP_ID:
            raise ValueError("TELEGRAM_GROUP_ID missing")
        if not IVASMS_EMAIL or not IVASMS_PASSWORD:
            raise ValueError("IVASMS credentials missing")

        bot = Bot(token=BOT_TOKEN)
        scraper = IVASMSScraper(IVASMS_EMAIL, IVASMS_PASSWORD)
        logger.info("Bot and scraper initialized successfully")
        return True
    except Exception as e:
        logger.error(f"Initialization error: {e}")
        bot_stats['last_error'] = str(e)
        return False


def send_telegram_message(message, parse_mode='HTML'):
    try:
        if not bot or not GROUP_ID:
            logger.error("Bot not configured")
            return False

        async def _send():
            await bot.send_message(
                chat_id=GROUP_ID,
                text=message,
                parse_mode=parse_mode
            )

        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        loop.run_until_complete(_send())
        loop.close()
        return True
    except Exception as e:
        logger.error(f"Telegram send error: {e}")
        bot_stats['last_error'] = str(e)
        return False


def check_and_send_otps():
    global bot_stats
    try:
        if not scraper:
            logger.error("Scraper not initialized")
            return 0

        logger.info("Checking IVASMS for new OTPs...")
        messages = scraper.fetch_messages()
        bot_stats['last_check'] = datetime.now().strftime('%H:%M:%S')

        if not messages:
            logger.info("No messages found")
            return 0

        from otp_filter import otp_filter
        from utils import format_otp_message, format_multiple_otps

        new_messages = otp_filter.filter_new_otps(messages)

        if not new_messages:
            logger.info("No new OTPs (duplicates filtered)")
            return 0

        logger.info(f"Sending {len(new_messages)} new OTPs")

        if len(new_messages) == 1:
            message = format_otp_message(new_messages[0])
        else:
            message = format_multiple_otps(new_messages)

        if send_telegram_message(message):
            bot_stats['total_otps_sent'] += len(new_messages)
            logger.info(f"Sent {len(new_messages)} OTPs successfully")
            return len(new_messages)
        return 0

    except Exception as e:
        logger.error(f"check_and_send_otps error: {e}")
        bot_stats['last_error'] = str(e)
        return 0


def background_monitor():
    global bot_stats
    bot_stats['is_running'] = True
    logger.info(f"Background monitor started (interval: {CHECK_INTERVAL}s)")

    while bot_stats['is_running']:
        try:
            check_and_send_otps()
        except Exception as e:
            logger.error(f"Monitor error: {e}")
            bot_stats['last_error'] = str(e)
        time.sleep(CHECK_INTERVAL)

    logger.info("Background monitor stopped")


# ── Flask Routes ──────────────────────────────────────────────────

@app.route('/')
def home():
    accept = request.headers.get('Accept', '')
    if 'text/html' in accept:
        return render_template_string(
            DASHBOARD_HTML,
            otps=bot_stats['total_otps_sent'],
            uptime=get_uptime(),
            running=bot_stats['is_running'],
            last_check=bot_stats['last_check'],
            error=bot_stats['last_error']
        )
    return jsonify({
        'status': 'running',
        'uptime': get_uptime(),
        'total_otps_sent': bot_stats['total_otps_sent'],
        'last_check': bot_stats['last_check'],
        'monitor_running': bot_stats['is_running'],
        'last_error': bot_stats['last_error']
    })


@app.route('/check-otp')
def manual_check():
    try:
        count = check_and_send_otps()
        return jsonify({'status': 'success', 'new_otps': count, 'time': datetime.now().isoformat()})
    except Exception as e:
        return jsonify({'status': 'error', 'message': str(e)}), 500


@app.route('/status')
def bot_status():
    from otp_filter import otp_filter
    cache_stats = otp_filter.get_cache_stats()
    return jsonify({
        'uptime': get_uptime(),
        'total_otps_sent': bot_stats['total_otps_sent'],
        'last_check': bot_stats['last_check'],
        'monitor_running': bot_stats['is_running'],
        'cache_size': cache_stats['total_cached'],
        'last_error': bot_stats['last_error']
    })


@app.route('/test-message')
def test_message():
    msg = (
        "🧪 <b>Test Message</b>\n\n"
        "🔢 OTP: <code>123456</code>\n"
        "📱 Number: <code>+8801234567890</code>\n"
        "🌐 Service: <b>Test Service</b>\n"
        "⏰ Time: " + datetime.now().strftime('%H:%M:%S') + "\n\n"
        "<i>Bot is working correctly!</i>"
    )
    if send_telegram_message(msg):
        return jsonify({'status': 'success', 'message': 'Test sent'})
    return jsonify({'status': 'error', 'message': 'Failed to send'}), 500


@app.route('/clear-cache')
def clear_cache():
    from otp_filter import otp_filter
    result = otp_filter.clear_cache()
    return jsonify({'status': 'success', 'message': result})


@app.route('/start-monitor')
def start_monitor():
    if bot_stats['is_running']:
        return jsonify({'status': 'info', 'message': 'Already running'})
    t = threading.Thread(target=background_monitor, daemon=True)
    t.start()
    return jsonify({'status': 'success', 'message': 'Monitor started'})


@app.route('/stop-monitor')
def stop_monitor():
    bot_stats['is_running'] = False
    return jsonify({'status': 'success', 'message': 'Monitor stopped'})


@app.errorhandler(404)
def not_found(e):
    return jsonify({'error': 'Not found'}), 404


@app.errorhandler(500)
def server_error(e):
    return jsonify({'error': 'Server error'}), 500


def main():
    logger.info("🚀 Starting Telegram OTP Bot...")

    if not initialize_bot():
        logger.error("Failed to initialize. Check .env config.")
        return

    # Send startup notification
    send_telegram_message(
        "🚀 <b>OTP Bot Started!</b>\n\n"
        "✅ IVASMS connected\n"
        "✅ Telegram bot ready\n"
        f"🔄 Checking every {CHECK_INTERVAL} seconds\n\n"
        "<i>Monitoring for new OTPs...</i>"
    )

    # Start background monitor
    monitor_thread = threading.Thread(target=background_monitor, daemon=True)
    monitor_thread.start()

    port = int(os.environ.get('PORT', 5000))
    logger.info(f"Flask running on port {port}")
    app.run(host='0.0.0.0', port=port, debug=False, use_reloader=False)


if __name__ == '__main__':
    main()
