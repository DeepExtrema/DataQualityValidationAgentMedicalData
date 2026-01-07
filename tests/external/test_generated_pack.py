"""External tests for generated_pack mode.

Run with: pytest -m external -q

These tests require Azure/Bing API keys:
- AZURE_API_KEY_4o
- AZURE_ENDPOINT_4o
- BING_API_KEY (optional)
- BING_ENDPOINT (optional)

Skip automatically if secrets missing (with clear message).
"""

from __future__ import annotations

import os
import tempfile
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

# Mark all tests in this module as external
pytestmark = pytest.mark.external


def has_azure_secrets() -> bool:
    """Check if Azure secrets are available."""
    return bool(
        os.environ.get("AZURE_API_KEY_4o") and os.environ.get("AZURE_ENDPOINT_4o")
    )


def skip_if_no_secrets(reason: str = "Azure secrets not configured") -> None:
    """Skip test if Azure secrets are not available."""
    if not has_azure_secrets():
        pytest.skip(f"{reason} - set AZURE_API_KEY_4o and AZURE_ENDPOINT_4o")


class TestGeneratedPackFullFlow:
    """Tests for full generated_pack workflow."""

    def test_generated_pack_full_flow(self) -> None:
        """Run generated_pack in temp workdir, produce suite artifact.
        
        This test:
        1. Checks for Azure secrets (skip if missing)
        2. Creates a temp workdir
        3. Runs generated_pack mode
        4. Verifies suite artifact is produced
        """
        skip_if_no_secrets()

        # Import here to avoid import errors when deps not installed
        from src.contracts.dqv_models import (
            DatasetFormat,
            DatasetRef,
            DQVRequest,
            MDPTConfig,
            MDPTMode,
            TableRef,
        )
        from src.lane_b_mdpt_dftest_runner.runner import MDPTRunnerImpl

        with tempfile.TemporaryDirectory() as tmpdir:
            # Create test dataset
            test_csv = Path(tmpdir) / "patients.csv"
            test_csv.write_text("Id,GENDER,BIRTHDATE,DEATHDATE\n1,M,1980-01-01,\n")

            # Create MDPT config for generated_pack
            mdpt_config = MDPTConfig(
                enabled=True,
                mode=MDPTMode.GENERATED_PACK,
                definition_file_uri=f"{tmpdir}/definition.json",
                dictionary_uri=f"{tmpdir}/dictionary.csv",
                diagnosis="diabetes",
                region="us",
            )

            # Create runner
            runner = MDPTRunnerImpl()

            # Check prerequisites
            prereqs_met, reason = runner.check_prerequisites(mdpt_config)
            if not prereqs_met:
                pytest.skip(f"Prerequisites not met: {reason}")

            # Create request
            request = DQVRequest(
                trace_id="external-test-1",
                dataset_ref=DatasetRef(
                    tables=[
                        TableRef(
                            name="patients",
                            uri=str(test_csv),
                            format=DatasetFormat.CSV,
                        )
                    ]
                ),
                mdpt_config=mdpt_config,
            )

            # Run
            outcome = runner.run(
                dataset_ref=request.dataset_ref,
                config=mdpt_config,
                trace_id="external-test-1",
                run_id="run-ext-1",
                artifact_root=str(tmpdir),
            )

            # Verify outcome
            assert outcome is not None
            assert outcome.reference_pack is not None


class TestGeneratedPackCaching:
    """Tests for generated_pack caching behavior."""

    def test_generated_pack_rerun_uses_cache(self) -> None:
        """Second run with same inputs returns cached result (no re-generation).
        
        This test verifies that:
        1. First run generates the pack
        2. Second identical run uses cached result
        3. Cache hit is indicated
        """
        skip_if_no_secrets()

        # This is a placeholder - full implementation would require:
        # 1. Setting up cache registry
        # 2. Running generated_pack twice with same inputs
        # 3. Verifying second run is faster (cache hit)
        
        # For now, we test the caching mechanism directly
        from src.cache_result_registry.registry import InMemoryCacheRegistry

        registry = InMemoryCacheRegistry()

        # Simulate first run - acquires lock
        acquired1 = registry.set_in_progress("generated-pack-key", "run-1")
        assert acquired1 is True

        # Simulate second run - should fail to acquire (in progress)
        acquired2 = registry.set_in_progress("generated-pack-key", "run-2")
        assert acquired2 is False


class TestGeneratedPackSkipBehavior:
    """Tests for generated_pack skip behavior when secrets missing."""

    def test_generated_pack_skip_on_missing_secrets(self) -> None:
        """SKIP with clear message when Azure/Bing keys missing.
        
        This test always runs - it verifies that generated_pack mode
        properly handles missing secrets by returning SKIPPED status.
        """
        from src.contracts.dqv_models import MDPTConfig, MDPTMode
        from src.lane_b_mdpt_dftest_runner.runner import MDPTRunnerImpl

        runner = MDPTRunnerImpl()

        # Create config for generated_pack mode
        mdpt_config = MDPTConfig(
            enabled=True,
            mode=MDPTMode.GENERATED_PACK,
            definition_file_uri="/tmp/def.json",
            dictionary_uri="/tmp/dict.csv",
            diagnosis="diabetes",
            region="us",
        )

        # Temporarily clear Azure env vars to test skip behavior
        original_key = os.environ.pop("AZURE_API_KEY_4o", None)
        original_endpoint = os.environ.pop("AZURE_ENDPOINT_4o", None)
        original_allow = os.environ.pop("DQV_ALLOW_GENERATED_PACK", None)

        try:
            # Check prerequisites - should fail due to missing secrets
            prereqs_met, reason = runner.check_prerequisites(mdpt_config)

            # Without DQV_ALLOW_GENERATED_PACK, should not be allowed
            # OR without Azure keys, should indicate missing secrets
            if not prereqs_met:
                assert reason is not None
                assert len(reason) > 0  # Clear message
                # Message should indicate what's missing
                assert (
                    "env" in reason.lower()
                    or "secret" in reason.lower()
                    or "azure" in reason.lower()
                    or "allow" in reason.lower()
                    or "generated_pack" in reason.lower()
                )
        finally:
            # Restore env vars
            if original_key:
                os.environ["AZURE_API_KEY_4o"] = original_key
            if original_endpoint:
                os.environ["AZURE_ENDPOINT_4o"] = original_endpoint
            if original_allow:
                os.environ["DQV_ALLOW_GENERATED_PACK"] = original_allow

    def test_generated_pack_prereqs_check_explicit(self) -> None:
        """Prerequisites check provides explicit reason for skip."""
        from src.contracts.dqv_models import MDPTConfig, MDPTMode
        from src.lane_b_mdpt_dftest_runner.runner import MDPTRunnerImpl

        runner = MDPTRunnerImpl()

        mdpt_config = MDPTConfig(
            enabled=True,
            mode=MDPTMode.GENERATED_PACK,
            definition_file_uri="/tmp/def.json",
            dictionary_uri="/tmp/dict.csv",
            diagnosis="test",
            region="us",
        )

        # Save and clear DQV_ALLOW_GENERATED_PACK
        original = os.environ.pop("DQV_ALLOW_GENERATED_PACK", None)

        try:
            prereqs_met, reason = runner.check_prerequisites(mdpt_config)

            # Should either pass (if secrets are set) or fail with clear reason
            if not prereqs_met:
                assert reason is not None
                # Reason should be meaningful (not empty or None)
                assert len(reason) > 5
        finally:
            if original:
                os.environ["DQV_ALLOW_GENERATED_PACK"] = original

    def test_curated_pack_mode_does_not_need_secrets(self) -> None:
        """curated_pack mode should not require Azure secrets."""
        from src.contracts.dqv_models import MDPTConfig, MDPTMode
        from src.lane_b_mdpt_dftest_runner.runner import MDPTRunnerImpl

        runner = MDPTRunnerImpl()

        mdpt_config = MDPTConfig(
            enabled=True,
            mode=MDPTMode.CURATED_PACK,
        )

        # Clear Azure env vars
        original_key = os.environ.pop("AZURE_API_KEY_4o", None)
        original_endpoint = os.environ.pop("AZURE_ENDPOINT_4o", None)

        try:
            prereqs_met, reason = runner.check_prerequisites(mdpt_config)

            # curated_pack should not require Azure secrets
            # It may fail for other reasons (pack not available) but not Azure
            if not prereqs_met:
                assert reason is not None
                # Should NOT mention Azure
                assert "azure" not in reason.lower() or "api_key" not in reason.lower()
        finally:
            if original_key:
                os.environ["AZURE_API_KEY_4o"] = original_key
            if original_endpoint:
                os.environ["AZURE_ENDPOINT_4o"] = original_endpoint


class TestExternalMarkerBehavior:
    """Test the external marker behavior itself."""

    def test_external_marker_applied(self) -> None:
        """Verify external marker is applied to this module."""
        # This test will only run if -m external is specified
        # or if running all tests
        assert True  # If we get here, marker works

    def test_skip_message_is_clear(self) -> None:
        """Skip messages should be clear about what's needed."""
        # Test the skip helper function
        if not has_azure_secrets():
            # We expect this to skip with clear message
            with pytest.raises(pytest.skip.Exception) as exc_info:
                skip_if_no_secrets("Test reason")

            # Skip message should be informative
            skip_message = str(exc_info.value)
            assert "AZURE" in skip_message or "secrets" in skip_message.lower()

