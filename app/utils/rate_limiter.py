import time
from collections import defaultdict
from functools import wraps
from threading import Lock
from flask import current_app, flash, jsonify, redirect, request, url_for


_rate_buckets = defaultdict(list)
_bucket_lock = Lock()


def rate_limit(max_requests: int = 20, window_seconds: int = 60, methods=("POST",)):
    """Lightweight sliding-window IP rate limiter (bypassed only in TESTING mode)."""
    def decorator(f):
        @wraps(f)
        def wrapped(*args, **kwargs):
            if current_app.config.get("TESTING") or request.method not in methods:
                return f(*args, **kwargs)

            ip = request.headers.get("X-Forwarded-For", request.remote_addr or "127.0.0.1").split(",")[0].strip()
            key = f"{request.endpoint}:{ip}"
            now = time.time()
            cutoff = now - window_seconds

            with _bucket_lock:
                hits = [t for t in _rate_buckets[key] if t > cutoff]
                if len(hits) >= max_requests:
                    _rate_buckets[key] = hits
                    if request.path.startswith("/api/") or request.is_json:
                        return jsonify({
                            "error": "Too Many Requests",
                            "message": f"Rate limit exceeded. Try again in {window_seconds} seconds.",
                            "status_code": 429,
                        }), 429
                    flash("Too many requests. Please wait a moment and try again.", "warning")
                    return redirect(request.referrer or url_for("auth.login")), 429
                hits.append(now)
                _rate_buckets[key] = hits

            return f(*args, **kwargs)
        return wrapped
    return decorator
