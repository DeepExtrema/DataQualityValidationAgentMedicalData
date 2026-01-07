"""External tests that require Azure/Bing API keys.

Run with: pytest -m external -q

These tests are marked with @pytest.mark.external and will be:
- Skipped automatically if secrets are not set
- Run in a separate CI job (weekly schedule)
"""

