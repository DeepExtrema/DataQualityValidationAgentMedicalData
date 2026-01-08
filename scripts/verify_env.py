#!/usr/bin/env python3
"""Verify environment variables and test external API connectivity.

This script checks that all required environment variables are configured
and tests connectivity to Azure OpenAI and Google Search API.

Usage:
    python scripts/verify_env.py

Exit codes:
    0 - All checks passed
    1 - One or more checks failed
    2 - Error loading environment or dependencies
"""

from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Any

# Fix Windows console encoding for Unicode characters
if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[union-attr]

# Try to load .env file if python-dotenv is available
try:
    from dotenv import load_dotenv

    # Load .env file from project root
    env_path = Path(__file__).parent.parent / ".env"
    if env_path.exists():
        load_dotenv(env_path)
except ImportError:
    # python-dotenv not installed, rely on environment variables already set
    pass


# Required environment variables
REQUIRED_VARS = {
    "AZURE_API_KEY_4o": {
        "description": "Azure OpenAI API Key (KEY 1 from Azure Portal)",
        "min_length": 32,
        "prefix": None,  # Azure keys don't have a consistent prefix
    },
    "AZURE_ENDPOINT_4o": {
        "description": "Azure OpenAI Endpoint URL",
        "min_length": 10,
        "prefix": "https://",
        "suffix": ".openai.azure.com/",
    },
    "GOOGLE_API_KEY": {
        "description": "Google Custom Search API Key",
        "min_length": 30,
        "prefix": None,  # Keys can have various formats
    },
    "GOOGLE_SEARCH_ENGINE_ID": {
        "description": "Google Custom Search Engine ID",
        "min_length": 10,
        "prefix": None,
    },
}


def check_env_variables() -> tuple[list[str], list[str]]:
    """Check that all required environment variables are present and valid.

    Returns:
        Tuple of (failures, passes) where each is a list of messages
    """
    failures: list[str] = []
    passes: list[str] = []

    print("[1/4] Checking environment variables...")

    for var_name, validation in REQUIRED_VARS.items():
        value = os.environ.get(var_name)

        if not value:
            failures.append(f"  ✗ {var_name}: MISSING")
            continue

        value = value.strip()

        # Check minimum length
        if len(value) < validation["min_length"]:
            failures.append(
                f"  ✗ {var_name}: Too short ({len(value)} chars, "
                f"expected >= {validation['min_length']})"
            )
            continue

        # Check prefix if specified
        if validation["prefix"] and not value.startswith(validation["prefix"]):
            failures.append(
                f"  ✗ {var_name}: Invalid prefix (expected '{validation['prefix']}')"
            )
            continue

        # Check suffix if specified
        if validation.get("suffix") and not value.endswith(validation["suffix"]):
            failures.append(
                f"  ✗ {var_name}: Invalid suffix (expected '{validation['suffix']}')"
            )
            continue

        # Check for placeholder values
        if value.startswith("your_") or value == "your-key-here":
            failures.append(
                f"  ✗ {var_name}: Contains placeholder value - replace with real key"
            )
            continue

        # Format value for display (mask sensitive parts)
        if var_name.endswith("_KEY") or "KEY" in var_name:
            display_value = f"****{value[-4:]} ({len(value)} chars)"
        elif var_name.endswith("_ENDPOINT"):
            display_value = value
        else:
            display_value = value

        passes.append(f"  ✓ {var_name}: {display_value}")

    return failures, passes


def test_azure_openai() -> tuple[bool, str]:
    """Test Azure OpenAI connectivity.

    Returns:
        Tuple of (success, message)
    """
    print("\n[2/4] Testing Azure OpenAI connection...")

    try:
        from openai import AzureOpenAI
    except ImportError:
        return False, "  ✗ openai package not installed (pip install openai)"

    api_key = os.environ.get("AZURE_API_KEY_4o")
    endpoint = os.environ.get("AZURE_ENDPOINT_4o")

    if not api_key or not endpoint:
        return False, "  ✗ Missing AZURE_API_KEY_4o or AZURE_ENDPOINT_4o"

    try:
        client = AzureOpenAI(
            api_key=api_key,
            api_version="2024-05-01-preview",
            azure_endpoint=endpoint,
        )

        # Simple test call
        response = client.chat.completions.create(
            model="gpt-4o",
            messages=[{"role": "user", "content": "Reply with only 'OK'"}],
            max_tokens=5,
            temperature=0,
        )

        reply = response.choices[0].message.content.strip()
        if reply.upper() == "OK":
            return True, "  ✓ Successfully connected to Azure OpenAI (gpt-4o)"
        else:
            return True, f"  ✓ Connected to Azure OpenAI (got: {reply})"

    except Exception as e:
        error_msg = str(e)
        # Provide helpful error messages
        if "401" in error_msg or "authentication" in error_msg.lower():
            return False, "  ✗ Authentication failed - check AZURE_API_KEY_4o"
        elif "404" in error_msg or "not found" in error_msg.lower():
            return False, (
                f"  ✗ Resource not found - This usually means:\n"
                f"      1. Model 'gpt-4o' is not deployed in Azure OpenAI Studio\n"
                f"      2. Deployment name differs (e.g., 'gpt-4o-deployment')\n"
                f"      Endpoint: {endpoint}"
            )
        elif "model" in error_msg.lower() or "deployment" in error_msg.lower():
            return False, "  ✗ Model 'gpt-4o' not deployed - deploy it in Azure OpenAI Studio"
        else:
            return False, f"  ✗ Connection failed: {error_msg}"


def test_google_search() -> tuple[bool, str]:
    """Test Google Search API connectivity.

    Returns:
        Tuple of (success, message)
    """
    print("\n[3/4] Testing Google Search API...")

    api_key = os.environ.get("GOOGLE_API_KEY")
    search_engine_id = os.environ.get("GOOGLE_SEARCH_ENGINE_ID")

    if not api_key or not search_engine_id:
        return False, "  ✗ Missing GOOGLE_API_KEY or GOOGLE_SEARCH_ENGINE_ID"

    try:
        # Import the query_google function
        # Add mdpt-main directory to path to import modules
        mdpt_path = Path(__file__).parent.parent / "mdpt-main"
        if mdpt_path.exists():
            sys.path.insert(0, str(mdpt_path))
            from query_google import query_google
        else:
            return False, "  ✗ mdpt-main directory not found"

        # Test query
        result = query_google("test query health statistics")

        # Check if we got valid results
        if "items" in result or "searchInformation" in result:
            # Try to get remaining queries from rate limiter
            try:
                from query_google import _get_rate_limiter

                limiter = _get_rate_limiter()
                remaining = limiter.get_remaining()
                return True, f"  ✓ Google Search API working ({remaining} queries remaining today)"
            except Exception:
                return True, "  ✓ Google Search API working"

        return False, "  ✗ Invalid response format from Google Search API"

    except ImportError as e:
        return False, f"  ✗ Failed to import query_google: {e}"
    except Exception as e:
        error_msg = str(e)
        if "RateLimitExceeded" in error_msg or "rate limit" in error_msg.lower():
            return False, "  ✗ Daily rate limit exceeded (95 queries/day)"
        elif "401" in error_msg or "403" in error_msg or "invalid" in error_msg.lower():
            return False, "  ✗ Authentication failed - check GOOGLE_API_KEY and GOOGLE_SEARCH_ENGINE_ID"
        else:
            return False, f"  ✗ API call failed: {error_msg}"


def print_summary(
    env_failures: list[str],
    env_passes: list[str],
    azure_success: bool,
    azure_msg: str,
    google_success: bool,
    google_msg: str,
) -> None:
    """Print verification summary.

    Args:
        env_failures: List of environment variable failures
        env_passes: List of environment variable passes
        azure_success: Whether Azure test passed
        azure_msg: Azure test message
        google_success: Whether Google test passed
        google_msg: Google test message
    """
    print("\n[4/4] Summary")
    print("=" * 60)

    all_passed = (
        len(env_failures) == 0 and azure_success and google_success
    )

    if env_passes:
        for msg in env_passes:
            print(msg)

    if env_failures:
        print("\nEnvironment Variable Issues:")
        for msg in env_failures:
            print(msg)

    print(f"\n{azure_msg}")
    print(google_msg)

    print("\n" + "=" * 60)

    if all_passed:
        print("\n✓ All checks passed! Environment is ready.")
    else:
        print("\n✗ Some checks failed. Please fix the issues above.")


def main() -> int:
    """Main entry point.

    Returns:
        Exit code (0=success, 1=failures, 2=error)
    """
    print("=" * 60)
    print("DQV Environment Verification")
    print("=" * 60)

    try:
        # Phase 1: Check environment variables
        env_failures, env_passes = check_env_variables()

        # Phase 2: Test Azure OpenAI (only if env vars are present)
        if not env_failures or all(
            "AZURE" not in f for f in env_failures
        ):
            azure_success, azure_msg = test_azure_openai()
        else:
            azure_success = False
            azure_msg = "  ✗ Skipped (missing Azure environment variables)"

        # Phase 3: Test Google Search (only if env vars are present)
        if not env_failures or all(
            "GOOGLE" not in f for f in env_failures
        ):
            google_success, google_msg = test_google_search()
        else:
            google_success = False
            google_msg = "  ✗ Skipped (missing Google environment variables)"

        # Phase 4: Print summary
        print_summary(
            env_failures,
            env_passes,
            azure_success,
            azure_msg,
            google_success,
            google_msg,
        )

        # Return appropriate exit code
        if len(env_failures) == 0 and azure_success and google_success:
            return 0
        else:
            return 1

    except Exception as e:
        print(f"\n✗ ERROR: {e}")
        import traceback

        traceback.print_exc()
        return 2


if __name__ == "__main__":
    sys.exit(main())
