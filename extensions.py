from flask import request
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from flask_wtf.csrf import CSRFProtect

csrf = CSRFProtect()
# Storage comes from app.config["RATELIMIT_STORAGE_URI"], which config.py sets from REDIS_URL.
# With a Redis every limit here is shared across workers; without one it is per-process, and the
# counts that protect an account are kept in the database instead - see authguard.py.
limiter = Limiter(key_func=get_remote_address, default_limits=["2000 per day", "600 per hour"])


@limiter.request_filter
def _skip_static():
    return request.endpoint in ("static", "health")
