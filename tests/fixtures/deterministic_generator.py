"""Deterministic fixture generator for large datasets.

Uses numpy/pandas RNG for reproducible test data generation.
Generates at test-time to avoid repo bloat.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd


class DeterministicFixtureGenerator:
    """Generates reproducible Synthea-like test fixtures.

    Uses fixed seeds for all random operations to ensure determinism.
    """

    def __init__(self, seed: int = 42) -> None:
        """Initialize with seed for reproducibility.

        Args:
            seed: Random seed for all operations
        """
        self._seed = seed
        self._rng = np.random.default_rng(seed)

    def generate_patients(self, n_rows: int) -> pd.DataFrame:
        """Generate patients table.

        Args:
            n_rows: Number of patient rows

        Returns:
            DataFrame with patient data
        """
        self._rng = np.random.default_rng(self._seed)  # Reset for reproducibility

        # Generate deterministic IDs
        ids = [f"patient_{i:05d}" for i in range(n_rows)]

        # Generate dates between 1920 and 2010
        start_year = 1920
        year_range = 90
        years = start_year + self._rng.integers(0, year_range, n_rows)
        months = self._rng.integers(1, 13, n_rows)
        days = self._rng.integers(1, 29, n_rows)  # Safe day range
        birthdates = [
            f"{y:04d}-{m:02d}-{d:02d}"
            for y, m, d in zip(years, months, days)
        ]

        # Generate gender
        genders = self._rng.choice(["M", "F"], n_rows)

        # Generate race
        races = self._rng.choice(
            ["white", "black", "asian", "native", "other"],
            n_rows,
            p=[0.6, 0.15, 0.1, 0.05, 0.1],
        )

        # Generate ethnicity
        ethnicities = self._rng.choice(
            ["nonhispanic", "hispanic"],
            n_rows,
            p=[0.85, 0.15],
        )

        return pd.DataFrame({
            "Id": ids,
            "BIRTHDATE": birthdates,
            "GENDER": genders,
            "RACE": races,
            "ETHNICITY": ethnicities,
        })

    def generate_observations(
        self, patient_ids: list[str], n_per_patient: int = 5
    ) -> pd.DataFrame:
        """Generate observations table.

        Args:
            patient_ids: List of patient IDs to reference
            n_per_patient: Average observations per patient

        Returns:
            DataFrame with observation data
        """
        rows: list[dict[str, Any]] = []

        observation_codes = [
            ("8302-2", "Body Height", "cm", 150, 200),
            ("29463-7", "Body Weight", "kg", 50, 120),
            ("8480-6", "Systolic Blood Pressure", "mmHg", 90, 180),
            ("8462-4", "Diastolic Blood Pressure", "mmHg", 60, 120),
            ("8867-4", "Heart Rate", "/min", 50, 100),
            ("2339-0", "Glucose", "mg/dL", 70, 200),
            ("2093-3", "Total Cholesterol", "mg/dL", 120, 300),
        ]

        for patient_id in patient_ids:
            n_obs = max(1, int(self._rng.poisson(n_per_patient)))
            for _ in range(n_obs):
                code_info = observation_codes[
                    self._rng.integers(0, len(observation_codes))
                ]
                code, desc, units, min_val, max_val = code_info
                value = min_val + self._rng.random() * (max_val - min_val)

                # Generate date in last 10 years
                year = 2015 + self._rng.integers(0, 10)
                month = self._rng.integers(1, 13)
                day = self._rng.integers(1, 29)

                rows.append({
                    "PATIENT": patient_id,
                    "CODE": code,
                    "DESCRIPTION": desc,
                    "VALUE": f"{value:.1f}",
                    "UNITS": units,
                    "DATE": f"{year:04d}-{month:02d}-{day:02d}",
                })

        return pd.DataFrame(rows)

    def generate_medications(
        self, patient_ids: list[str], n_per_patient: int = 2
    ) -> pd.DataFrame:
        """Generate medications table.

        Args:
            patient_ids: List of patient IDs to reference
            n_per_patient: Average medications per patient

        Returns:
            DataFrame with medication data
        """
        rows: list[dict[str, Any]] = []

        medications = [
            ("197884", "Lisinopril 10 MG Oral Tablet"),
            ("308136", "Amlodipine 5 MG Oral Tablet"),
            ("197361", "Metformin 500 MG Oral Tablet"),
            ("197378", "Atorvastatin 20 MG Oral Tablet"),
            ("314076", "Omeprazole 20 MG Delayed Release Oral Capsule"),
            ("197517", "Losartan 50 MG Oral Tablet"),
            ("198211", "Aspirin 81 MG Oral Tablet"),
        ]

        for patient_id in patient_ids:
            n_meds = max(0, int(self._rng.poisson(n_per_patient)))
            for _ in range(n_meds):
                med = medications[self._rng.integers(0, len(medications))]
                code, desc = med

                # Generate start date
                start_year = 2015 + self._rng.integers(0, 8)
                start_month = self._rng.integers(1, 13)
                start_day = self._rng.integers(1, 29)

                # 70% ongoing, 30% stopped
                if self._rng.random() < 0.3:
                    stop_year = start_year + self._rng.integers(0, 3)
                    stop_month = self._rng.integers(1, 13)
                    stop_day = self._rng.integers(1, 29)
                    stop = f"{stop_year:04d}-{stop_month:02d}-{stop_day:02d}"
                else:
                    stop = ""

                rows.append({
                    "PATIENT": patient_id,
                    "CODE": code,
                    "DESCRIPTION": desc,
                    "START": f"{start_year:04d}-{start_month:02d}-{start_day:02d}",
                    "STOP": stop,
                })

        return pd.DataFrame(rows)

    def generate_full_dataset(
        self,
        n_patients: int,
        output_dir: Path,
        *,
        observations_per_patient: int = 5,
        medications_per_patient: int = 2,
    ) -> dict[str, Path]:
        """Generate complete Synthea-like dataset and save to directory.

        Args:
            n_patients: Number of patients
            output_dir: Directory to save CSV files
            observations_per_patient: Average observations per patient
            medications_per_patient: Average medications per patient

        Returns:
            Dict mapping table name to file path
        """
        output_dir.mkdir(parents=True, exist_ok=True)

        # Generate patients
        patients_df = self.generate_patients(n_patients)
        patient_ids = patients_df["Id"].tolist()

        # Generate observations
        observations_df = self.generate_observations(
            patient_ids, observations_per_patient
        )

        # Generate medications
        medications_df = self.generate_medications(
            patient_ids, medications_per_patient
        )

        # Save to CSV
        paths = {}
        patients_path = output_dir / "patients.csv"
        patients_df.to_csv(patients_path, index=False)
        paths["patients"] = patients_path

        observations_path = output_dir / "observations.csv"
        observations_df.to_csv(observations_path, index=False)
        paths["observations"] = observations_path

        medications_path = output_dir / "medications.csv"
        medications_df.to_csv(medications_path, index=False)
        paths["medications"] = medications_path

        return paths

