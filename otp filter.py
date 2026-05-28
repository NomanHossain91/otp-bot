import json
import os
import logging
from datetime import datetime, timedelta

logger = logging.getLogger(__name__)


class OTPFilter:
    """
    Duplicate OTP filter with in-memory cache + optional JSON persistence.
    On Railway/cloud, file writes may not persist across restarts — that's fine,
    because OTPs expire in 30 min anyway and in-memory is fast.
    """

    def __init__(self, cache_file: str = 'otp_cache.json', expire_minutes: int = 30):
        self.cache_file = cache_file
        self.expire_minutes = expire_minutes
        self._cache: dict[str, dict] = {}
        self._load_from_file()

    # ── Persistence ────────────────────────────────────────────────

    def _load_from_file(self):
        if os.path.exists(self.cache_file):
            try:
                with open(self.cache_file, 'r') as f:
                    self._cache = json.load(f)
                logger.debug(f"Loaded {len(self._cache)} cache entries from file")
            except Exception as e:
                logger.warning(f"Could not load cache file: {e}")
                self._cache = {}

    def _save_to_file(self):
        try:
            with open(self.cache_file, 'w') as f:
                json.dump(self._cache, f, indent=2)
        except Exception as e:
            logger.debug(f"Cache file save skipped: {e}")

    # ── Internal ───────────────────────────────────────────────────

    def _cleanup(self):
        """Remove expired entries"""
        now = datetime.now()
        expired = [
            k for k, v in self._cache.items()
            if now - datetime.fromisoformat(v['timestamp']) > timedelta(minutes=self.expire_minutes)
        ]
        for k in expired:
            del self._cache[k]

    def _make_key(self, otp_data: dict) -> str:
        otp = otp_data.get('otp', '').strip()
        phone = otp_data.get('phone', '').strip()
        service = otp_data.get('service', '').strip().lower()
        return f"{otp}|{phone}|{service}"

    # ── Public API ─────────────────────────────────────────────────

    def is_duplicate(self, otp_data: dict) -> bool:
        self._cleanup()
        return self._make_key(otp_data) in self._cache

    def mark_seen(self, otp_data: dict):
        key = self._make_key(otp_data)
        self._cache[key] = {
            'timestamp': datetime.now().isoformat(),
            'otp': otp_data.get('otp', ''),
            'phone': otp_data.get('phone', ''),
            'service': otp_data.get('service', ''),
        }
        self._save_to_file()

    def filter_new_otps(self, otp_list: list[dict]) -> list[dict]:
        """Return only OTPs not seen before, and mark them as seen"""
        new_otps = []
        for otp_data in otp_list:
            if not self.is_duplicate(otp_data):
                new_otps.append(otp_data)
                self.mark_seen(otp_data)
            else:
                logger.debug(f"Duplicate OTP filtered: {otp_data.get('otp')}")
        return new_otps

    def get_cache_stats(self) -> dict:
        self._cleanup()
        return {
            'total_cached': len(self._cache),
            'cache_file': self.cache_file,
            'expire_minutes': self.expire_minutes,
        }

    def clear_cache(self) -> str:
        count = len(self._cache)
        self._cache.clear()
        self._save_to_file()
        logger.info(f"Cache cleared ({count} entries removed)")
        return f"Cleared {count} cached OTPs"


# Singleton instance
otp_filter = OTPFilter()
