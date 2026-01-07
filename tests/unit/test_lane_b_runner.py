"""Unit tests for Lane B MDPT/DFtest Runner.

Tests runner, reference_pack, results, and mapper modules.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pandas as pd
import pytest


# ============================================
# Mapper Tests
# ============================================


class TestMDPTMapper:
    """Tests for MDPT mapper functionality."""

    def test_mapper_imports(self) -> None:
        """Mapper module should be importable."""
        from src.lane_b_mdpt_dftest_runner import mapper

        assert mapper is not None

    def test_synthea_mapper_class_exists(self) -> None:
        """SyntheaToMDPTMapper class should exist."""
        from src.lane_b_mdpt_dftest_runner.mapper import SyntheaToMDPTMapper

        assert SyntheaToMDPTMapper is not None

    def test_mapper_map_to_data_df_with_id(self) -> None:
        """Mapper should map Id column to person_id."""
        from src.lane_b_mdpt_dftest_runner.mapper import SyntheaToMDPTMapper

        df = pd.DataFrame({
            "Id": ["p1", "p2"],
            "BIRTHDATE": ["1990-01-01", "1985-06-15"],
            "GENDER": ["M", "F"],
        })

        mapper = SyntheaToMDPTMapper()
        result = mapper.map_to_data_df(df)

        assert "person_id" in result.columns

    def test_mapper_map_to_data_df_with_patient_id(self) -> None:
        """Mapper should map PATIENT_ID column to person_id."""
        from src.lane_b_mdpt_dftest_runner.mapper import SyntheaToMDPTMapper

        df = pd.DataFrame({
            "PATIENT_ID": ["p1", "p2"],
            "BIRTHDATE": ["1990-01-01", "1985-06-15"],
        })

        mapper = SyntheaToMDPTMapper()
        result = mapper.map_to_data_df(df)

        assert "person_id" in result.columns

    def test_mapper_map_to_measurement_df(self) -> None:
        """Mapper should map observations to measurements."""
        from src.lane_b_mdpt_dftest_runner.mapper import SyntheaToMDPTMapper

        df = pd.DataFrame({
            "PATIENT": ["p1"],
            "CODE": ["12345"],
            "VALUE": [100],
            "UNITS": ["mg/dL"],
        })

        mapper = SyntheaToMDPTMapper()
        result = mapper.map_to_measurement_df(df)

        assert isinstance(result, pd.DataFrame)

    def test_mapper_map_to_drug_df(self) -> None:
        """Mapper should map medications to drugs."""
        from src.lane_b_mdpt_dftest_runner.mapper import SyntheaToMDPTMapper

        df = pd.DataFrame({
            "PATIENT": ["p1"],
            "CODE": ["12345"],
            "DESCRIPTION": ["Aspirin"],
        })

        mapper = SyntheaToMDPTMapper()
        result = mapper.map_to_drug_df(df)

        assert isinstance(result, pd.DataFrame)


# ============================================
# Results Tests
# ============================================


class TestMDPTResults:
    """Tests for MDPT results processing."""

    def test_results_imports(self) -> None:
        """Results module should be importable."""
        from src.lane_b_mdpt_dftest_runner import results

        assert results is not None


# ============================================
# Reference Pack Tests
# ============================================


class TestReferencePack:
    """Tests for reference pack management."""

    def test_reference_pack_imports(self) -> None:
        """Reference pack module should be importable."""
        from src.lane_b_mdpt_dftest_runner import reference_pack

        assert reference_pack is not None


# ============================================
# Runner Tests
# ============================================


class TestMDPTRunnerImpl:
    """Tests for MDPTRunnerImpl."""

    def test_runner_instantiation(self) -> None:
        """MDPTRunnerImpl should be instantiable."""
        from src.lane_b_mdpt_dftest_runner.runner import MDPTRunnerImpl

        runner = MDPTRunnerImpl()
        assert runner is not None

    def test_runner_has_run_method(self) -> None:
        """MDPTRunnerImpl should have run method."""
        from src.lane_b_mdpt_dftest_runner.runner import MDPTRunnerImpl

        runner = MDPTRunnerImpl()
        assert hasattr(runner, "run")
        assert callable(runner.run)
