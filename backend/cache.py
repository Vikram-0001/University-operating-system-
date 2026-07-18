import redis
import json
import config
import requests
from typing import Any, Optional

class UpstashRESTClient:
    """HTTP client wrapper to perform Upstash Redis commands over REST."""
    def __init__(self, url: str, token: str):
        self.url = url.rstrip("/")
        self.token = token
        self.headers = {
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json"
        }

    def ping(self) -> bool:
        try:
            r = requests.post(self.url, headers=self.headers, json=["PING"])
            return r.status_code == 200 and r.json().get("result") == "PONG"
        except Exception:
            return False

    def get(self, key: str) -> Optional[str]:
        try:
            r = requests.post(self.url, headers=self.headers, json=["GET", key])
            if r.status_code == 200:
                return r.json().get("result")
        except Exception as e:
            print(f"Upstash GET error: {e}")
        return None

    def setex(self, key: str, expire: int, value: str) -> None:
        try:
            requests.post(self.url, headers=self.headers, json=["SET", key, value, "EX", expire])
        except Exception as e:
            print(f"Upstash SET error: {e}")

    def delete(self, key: str) -> None:
        try:
            requests.post(self.url, headers=self.headers, json=["DEL", key])
        except Exception as e:
            print(f"Upstash DEL error: {e}")

class CacheManager:
    def __init__(self):
        self.use_redis = False
        self.redis_client = None
        self.memory_cache = {}

        # 1. Attempt Upstash REST connection first if specified
        if config.UPSTASH_REDIS_REST_URL and config.UPSTASH_REDIS_REST_TOKEN:
            url = config.UPSTASH_REDIS_REST_URL.strip('"\'')
            token = config.UPSTASH_REDIS_REST_TOKEN.strip('"\'')
            print(f"Upstash REST configuration detected ({url}). Connecting...")
            client = UpstashRESTClient(url=url, token=token)
            if client.ping():
                self.redis_client = client
                self.use_redis = True
                print("Upstash REST Cache successfully initialized and verified.")
                return
            else:
                print("Warning: Upstash REST ping failed. Falling back to TCP/Local Redis.")

        # 2. Attempt standard TCP Redis connection
        try:
            if config.REDIS_URL:
                self.redis_client = redis.Redis.from_url(
                    config.REDIS_URL,
                    socket_connect_timeout=2
                )
            else:
                # Auto-enable SSL for remote/Upstash TCP endpoints
                use_ssl = False
                if "upstash.io" in config.REDIS_HOST.lower() or config.REDIS_HOST not in ["localhost", "127.0.0.1"]:
                    use_ssl = True
                    
                self.redis_client = redis.Redis(
                    host=config.REDIS_HOST,
                    port=config.REDIS_PORT,
                    password=config.REDIS_PASSWORD,
                    ssl=use_ssl,
                    ssl_cert_reqs=None,
                    socket_connect_timeout=2
                )
            # Ping standard Redis to verify
            if self.redis_client.ping():
                self.use_redis = True
                print("Standard Redis TCP Cache successfully connected.")
        except Exception as e:
            print(f"Redis not available ({e}). Falling back to local in-memory cache.")

    def get(self, key: str) -> Optional[Any]:
        """Retrieves a value from the cache."""
        if self.use_redis and self.redis_client:
            try:
                data = self.redis_client.get(key)
                if data:
                    if isinstance(data, bytes):
                        data = data.decode("utf-8")
                    return json.loads(data)
            except Exception as e:
                print(f"Cache GET error: {e}. Falling back to memory cache.")
                
        # In-memory fallback
        return self.memory_cache.get(key)

    def set(self, key: str, value: Any, expire: int = 300) -> None:
        """Caches a value with a standard expiration time (in seconds)."""
        if self.use_redis and self.redis_client:
            try:
                self.redis_client.setex(key, expire, json.dumps(value))
                return
            except Exception as e:
                print(f"Cache SET error: {e}. Falling back to memory cache.")
                
        # In-memory fallback
        self.memory_cache[key] = value

    def delete(self, key: str) -> None:
        """Deletes a key from cache."""
        if self.use_redis and self.redis_client:
            try:
                self.redis_client.delete(key)
                return
            except Exception as e:
                print(f"Cache DELETE error: {e}")
                
        if key in self.memory_cache:
            del self.memory_cache[key]

# Global cache instance
cache = CacheManager()
