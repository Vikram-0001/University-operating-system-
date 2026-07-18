import time
from collections import defaultdict
from fastapi import Request, HTTPException, status
import config

class RateLimiter:
    def __init__(self, limit: int = config.RATE_LIMIT_LIMIT, period: int = config.RATE_LIMIT_PERIOD):
        self.limit = limit
        self.period = period
        # Maps user key (IP or username) to list of request timestamps
        self.history = defaultdict(list)

    def check(self, key: str):
        now = time.time()
        # Filter out timestamps older than the rate limit period
        self.history[key] = [t for t in self.history[key] if now - t < self.period]
        
        if len(self.history[key]) >= self.limit:
            # Calculate wait time
            wait_time = int(self.period - (now - self.history[key][0]))
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail=f"Rate limit exceeded. Please wait {wait_time} seconds before retrying."
            )
            
        self.history[key].append(now)

# Create a global rate limiter instance
limiter = RateLimiter()

def rate_limit_by_ip(request: Request):
    """FastAPI dependency to rate limit requests by Client IP address."""
    client_ip = request.client.host if request.client else "unknown"
    limiter.check(client_ip)
