"""
data/cache.py
Lightweight disk cache using joblib + pickle.
"""
import os
import time
import hashlib
import joblib
import functools
from pathlib import Path

CACHE_DIR = Path(__file__).resolve().parent.parent / ".cache"
CACHE_DIR.mkdir(exist_ok=True)


def _cache_path(key: str) -> Path:
    h = hashlib.md5(key.encode()).hexdigest()
    return CACHE_DIR / f"{h}.pkl"


def disk_cache(ttl_minutes: int = 30):
    """Decorator: caches function result to disk for ttl_minutes."""
    def decorator(func):
        @functools.wraps(func)
        def wrapper(*args, **kwargs):
            import json
            # Build a stable, type-safe cache key (handles any arg type safely)
            try:
                key_data = json.dumps(
                    {"fn": f"{func.__module__}.{func.__qualname__}",
                     "args": [repr(a) for a in args],
                     "kwargs": {k: repr(v) for k, v in sorted(kwargs.items())}},
                    sort_keys=True
                )
            except Exception:
                key_data = f"{func.__module__}.{func.__qualname__}:{repr(args)}:{repr(kwargs)}"
            h = hashlib.sha256(key_data.encode()).hexdigest()
            path = CACHE_DIR / f"{h}.pkl"
            if path.exists():
                age_minutes = (time.time() - path.stat().st_mtime) / 60
                if age_minutes < ttl_minutes:
                    try:
                        return joblib.load(path)
                    except Exception:
                        pass
            result = func(*args, **kwargs)
            try:
                joblib.dump(result, path)
            except Exception:
                pass
            return result
        return wrapper
    return decorator


def clear_cache():
    """Clear all cached files."""
    for f in CACHE_DIR.glob("*.pkl"):
        f.unlink()
