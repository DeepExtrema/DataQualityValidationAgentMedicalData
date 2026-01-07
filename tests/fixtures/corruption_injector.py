"""Corruption injector for test fixtures.

Injects specific corruption types to verify DQV detection.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Any

import numpy as np
import pandas as pd


class CorruptionType(str, Enum):
    """Types of corruption that can be injected."""

    REFERENTIAL_INTEGRITY = "referential_integrity"
    TEMPORAL_INCONSISTENCY = "temporal_inconsistency"
    CATEGORY_EXPLOSION = "category_explosion"


@dataclass(frozen=True)
class CorruptionSpec:
    """Specification for a corruption injection."""

    corruption_type: CorruptionType
    expected_lane: str  # "A" or "B" or "both"
    description: str


# Corruption contract table - documents expected detection lane
CORRUPTION_CONTRACT: dict[CorruptionType, CorruptionSpec] = {
    CorruptionType.REFERENTIAL_INTEGRITY: CorruptionSpec(
        corruption_type=CorruptionType.REFERENTIAL_INTEGRITY,
        expected_lane="B",
        description="Observations reference non-existent patient IDs",
    ),
    CorruptionType.TEMPORAL_INCONSISTENCY: CorruptionSpec(
        corruption_type=CorruptionType.TEMPORAL_INCONSISTENCY,
        expected_lane="both",
        description="Medication dates precede patient birth dates",
    ),
    CorruptionType.CATEGORY_EXPLOSION: CorruptionSpec(
        corruption_type=CorruptionType.CATEGORY_EXPLOSION,
        expected_lane="A",
        description="Gender column has many unexpected values",
    ),
}


class CorruptionInjector:
    """Injects corruptions into Synthea-like DataFrames.

    Each corruption type is designed to be detectable by
    specific validation lanes.
    """

    def __init__(self, seed: int = 42) -> None:
        """Initialize with seed for reproducibility.

        Args:
            seed: Random seed
        """
        self._seed = seed
        self._rng = np.random.default_rng(seed)

    def inject_referential_integrity(
        self,
        observations_df: pd.DataFrame,
        valid_patient_ids: set[str],
        *,
        corruption_ratio: float = 0.1,
    ) -> pd.DataFrame:
        """Inject referential integrity violations.

        Some observations will reference patient IDs that don't exist.

        Args:
            observations_df: Observations DataFrame
            valid_patient_ids: Set of valid patient IDs
            corruption_ratio: Fraction of rows to corrupt

        Returns:
            Corrupted DataFrame
        """
        df = observations_df.copy()
        n_corrupt = int(len(df) * corruption_ratio)

        if n_corrupt == 0:
            return df

        # Select random rows to corrupt
        corrupt_indices = self._rng.choice(
            len(df), size=n_corrupt, replace=False
        )

        # Generate invalid patient IDs
        for idx in corrupt_indices:
            # Generate an ID that doesn't exist
            fake_id = f"nonexistent_patient_{self._rng.integers(100000, 999999)}"
            df.at[idx, "PATIENT"] = fake_id

        return df

    def inject_temporal_inconsistency(
        self,
        medications_df: pd.DataFrame,
        patients_df: pd.DataFrame,
        *,
        corruption_ratio: float = 0.1,
    ) -> pd.DataFrame:
        """Inject temporal inconsistencies.

        Some medication start dates will precede patient birth dates,
        which is logically impossible.

        Args:
            medications_df: Medications DataFrame
            patients_df: Patients DataFrame (for birth dates)
            corruption_ratio: Fraction of rows to corrupt

        Returns:
            Corrupted medications DataFrame
        """
        df = medications_df.copy()
        n_corrupt = int(len(df) * corruption_ratio)

        if n_corrupt == 0:
            return df

        # Build patient ID -> birthdate mapping
        birthdate_map: dict[str, str] = {}
        for _, row in patients_df.iterrows():
            patient_id = row.get("Id") or row.get("PATIENT_ID")
            birthdate = row.get("BIRTHDATE")
            if patient_id and birthdate:
                birthdate_map[str(patient_id)] = str(birthdate)

        # Select random rows to corrupt
        corrupt_indices = self._rng.choice(
            len(df), size=min(n_corrupt, len(df)), replace=False
        )

        for idx in corrupt_indices:
            patient_id = str(df.at[idx, "PATIENT"])
            if patient_id in birthdate_map:
                # Set medication start date to before birth
                birthdate = birthdate_map[patient_id]
                try:
                    birth_year = int(birthdate[:4])
                    # Set medication to 10 years before birth
                    bad_year = birth_year - 10
                    df.at[idx, "START"] = f"{bad_year}-01-15"
                except (ValueError, TypeError):
                    pass

        return df

    def inject_category_explosion(
        self,
        patients_df: pd.DataFrame,
        *,
        n_new_categories: int = 50,
        corruption_ratio: float = 0.1,
    ) -> pd.DataFrame:
        """Inject category explosion in gender column.

        Adds many unexpected gender values that weren't in the schema.
        This should be detected by Lane A (TFDV domain anomaly).

        Args:
            patients_df: Patients DataFrame
            n_new_categories: Number of new fake categories to add
            corruption_ratio: Fraction of rows to corrupt

        Returns:
            Corrupted DataFrame
        """
        df = patients_df.copy()
        n_corrupt = int(len(df) * corruption_ratio)

        if n_corrupt == 0:
            return df

        # Generate fake gender values
        fake_genders = [f"GENDER_{i}" for i in range(n_new_categories)]

        # Select random rows to corrupt
        corrupt_indices = self._rng.choice(
            len(df), size=n_corrupt, replace=False
        )

        for idx in corrupt_indices:
            fake_gender = fake_genders[self._rng.integers(0, len(fake_genders))]
            df.at[idx, "GENDER"] = fake_gender

        return df

    def apply_corruptions(
        self,
        patients_df: pd.DataFrame,
        observations_df: pd.DataFrame,
        medications_df: pd.DataFrame,
        *,
        corruption_types: list[CorruptionType] | None = None,
        corruption_ratio: float = 0.1,
    ) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, list[CorruptionSpec]]:
        """Apply multiple corruptions to a dataset.

        Args:
            patients_df: Patients DataFrame
            observations_df: Observations DataFrame
            medications_df: Medications DataFrame
            corruption_types: Types to apply (all if None)
            corruption_ratio: Fraction of rows to corrupt for each type

        Returns:
            Tuple of (corrupted patients, observations, medications, applied specs)
        """
        if corruption_types is None:
            corruption_types = list(CorruptionType)

        corrupted_patients = patients_df.copy()
        corrupted_observations = observations_df.copy()
        corrupted_medications = medications_df.copy()
        applied_specs: list[CorruptionSpec] = []

        for corruption_type in corruption_types:
            spec = CORRUPTION_CONTRACT[corruption_type]
            applied_specs.append(spec)

            if corruption_type == CorruptionType.REFERENTIAL_INTEGRITY:
                valid_ids = set(corrupted_patients["Id"].astype(str))
                corrupted_observations = self.inject_referential_integrity(
                    corrupted_observations, valid_ids, corruption_ratio=corruption_ratio
                )

            elif corruption_type == CorruptionType.TEMPORAL_INCONSISTENCY:
                corrupted_medications = self.inject_temporal_inconsistency(
                    corrupted_medications,
                    corrupted_patients,
                    corruption_ratio=corruption_ratio,
                )

            elif corruption_type == CorruptionType.CATEGORY_EXPLOSION:
                corrupted_patients = self.inject_category_explosion(
                    corrupted_patients, corruption_ratio=corruption_ratio
                )

        return (
            corrupted_patients,
            corrupted_observations,
            corrupted_medications,
            applied_specs,
        )

