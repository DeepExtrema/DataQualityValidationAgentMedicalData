# Copyright (c) 2026 Nimblemind. All rights reserved.
# Licensed under the MIT License.

"""Google Custom Search API wrapper with daily rate limiting.

Replaces the Bing Search API. Limited to 95 queries per day, resets at midnight.
"""

from __future__ import annotations

import json
import os
from datetime import date
from pathlib import Path
from typing import Any

import requests


class RateLimitExceeded(Exception):
    """Raised when the daily rate limit of 95 queries is exceeded."""

    def __init__(self, count: int, limit: int = 95) -> None:
        self.count = count
        self.limit = limit
        super().__init__(
            f"Daily rate limit exceeded: {count}/{limit} queries used. "
            f"Limit resets at midnight."
        )


class GoogleSearchRateLimiter:
    """Manages the daily rate limit for Google Search API.
    
    State is persisted to a JSON file so limits are preserved across restarts.
    """

    DEFAULT_DAILY_LIMIT = 95

    def __init__(
        self,
        state_file: str | Path | None = None,
        daily_limit: int = DEFAULT_DAILY_LIMIT,
    ) -> None:
        """Initialize the rate limiter.
        
        Args:
            state_file: Path to state file. Defaults to artifacts/.google_rate_limit.json
            daily_limit: Maximum queries per day (default: 95)
        """
        if state_file is None:
            # Store in artifacts directory (works in Docker and locally)
            artifacts_dir = Path(os.environ.get("DQV_ARTIFACT_ROOT", "./artifacts"))
            artifacts_dir.mkdir(parents=True, exist_ok=True)
            state_file = artifacts_dir / ".google_rate_limit.json"
        
        self._state_file = Path(state_file)
        self._daily_limit = daily_limit

    def _load_state(self) -> dict[str, Any]:
        """Load state from file, returning empty state if file doesn't exist."""
        if not self._state_file.exists():
            return {"date": "", "count": 0}
        
        try:
            with open(self._state_file) as f:
                return json.load(f)
        except (json.JSONDecodeError, IOError):
            return {"date": "", "count": 0}

    def _save_state(self, state: dict[str, Any]) -> None:
        """Save state to file."""
        self._state_file.parent.mkdir(parents=True, exist_ok=True)
        with open(self._state_file, "w") as f:
            json.dump(state, f, indent=2)

    def check_and_increment(self) -> int:
        """Check rate limit and increment counter if allowed.
        
        Returns:
            Current count after increment
            
        Raises:
            RateLimitExceeded: If daily limit is reached
        """
        state = self._load_state()
        today = date.today().isoformat()
        
        # Reset counter if new day
        if state.get("date") != today:
            state = {"date": today, "count": 0}
        
        # Check limit
        if state["count"] >= self._daily_limit:
            raise RateLimitExceeded(state["count"], self._daily_limit)
        
        # Increment and save
        state["count"] += 1
        self._save_state(state)
        
        return state["count"]

    def get_remaining(self) -> int:
        """Get remaining queries for today."""
        state = self._load_state()
        today = date.today().isoformat()
        
        if state.get("date") != today:
            return self._daily_limit
        
        return max(0, self._daily_limit - state.get("count", 0))


# Global rate limiter instance
_rate_limiter: GoogleSearchRateLimiter | None = None


def _get_rate_limiter() -> GoogleSearchRateLimiter:
    """Get or create the global rate limiter instance."""
    global _rate_limiter
    if _rate_limiter is None:
        _rate_limiter = GoogleSearchRateLimiter()
    return _rate_limiter


def query_google(query: str) -> dict[str, Any]:
    """Query Google Custom Search API with rate limiting.
    
    This is a drop-in replacement for query_bing().
    
    Args:
        query: The search query string
        
    Returns:
        JSON response from Google Custom Search API
        
    Raises:
        RateLimitExceeded: If 95 queries/day limit is reached
        requests.RequestException: If API call fails
    """
    # Check rate limit first
    limiter = _get_rate_limiter()
    count = limiter.check_and_increment()
    
    # Get credentials from environment
    api_key = os.environ.get("GOOGLE_API_KEY")
    search_engine_id = os.environ.get("GOOGLE_SEARCH_ENGINE_ID")
    
    if not api_key or not search_engine_id:
        raise ValueError(
            "Missing required environment variables: "
            "GOOGLE_API_KEY and GOOGLE_SEARCH_ENGINE_ID"
        )
    
    # Google Custom Search API endpoint
    endpoint = "https://www.googleapis.com/customsearch/v1"
    
    # Build request parameters
    params = {
        "key": api_key,
        "cx": search_engine_id,
        "q": query,
        "num": 10,  # Number of results (max 10 per request)
    }
    
    # Make the API call
    response = requests.get(endpoint, params=params, timeout=30)

    # Handle rate limit errors gracefully
    try:
        response.raise_for_status()
    except requests.exceptions.HTTPError as e:
        if response.status_code == 429:
            # Rate limit exceeded - return empty results
            print(f"[Google Search] Rate limit exceeded (429). Returning empty results.")
            remaining = limiter.get_remaining()
            return {
                "webPages": {
                    "value": []
                }
            }
        else:
            # Re-raise other HTTP errors
            raise

    result = response.json()

    # Log usage info
    remaining = limiter.get_remaining()
    print(f"[Google Search] Query {count}/95 today. Remaining: {remaining}")

    # Convert Google Custom Search API format to Bing-compatible format
    # Google format: {"items": [{"title", "link", "snippet"}, ...]}
    # Bing format: {"webPages": {"value": [{"name", "url", "snippet"}, ...]}}
    bing_compatible = {
        "webPages": {
            "value": []
        }
    }

    if "items" in result:
        for item in result["items"]:
            bing_compatible["webPages"]["value"].append({
                "name": item.get("title", ""),
                "url": item.get("link", ""),
                "snippet": item.get("snippet", ""),
            })

    return bing_compatible


# Backwards compatibility alias
query_bing = query_google
