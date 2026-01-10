"""Mapper from Synthea-like tables to MDPT expected inputs.

Maps:
- patients.csv -> data_df (patient demographics)
- observations.csv -> measurement_df
- medications.csv -> drug_df
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import pandas as pd


if TYPE_CHECKING:
    pass


class MapperError(Exception):
    """Error in mapping to MDPT format."""

    pass


class SyntheaToMDPTMapper:
    """Maps Synthea-like tables to MDPT expected DataFrame formats."""

    def map_to_data_df(self, patients_df: pd.DataFrame) -> pd.DataFrame:
        """Map patients table to MDPT data_df format.

        Args:
            patients_df: Synthea patients DataFrame

        Returns:
            DataFrame in MDPT data_df format
        """
        # MDPT expects columns like: person_id, gender, birth_datetime, etc.
        result = pd.DataFrame()

        # Map ID
        if "Id" in patients_df.columns:
            result["person_id"] = patients_df["Id"]
        elif "PATIENT_ID" in patients_df.columns:
            result["person_id"] = patients_df["PATIENT_ID"]
        else:
            result["person_id"] = range(len(patients_df))

        # Map gender
        if "GENDER" in patients_df.columns:
            result["gender_source_value"] = patients_df["GENDER"]
        elif "sex" in patients_df.columns:
            result["gender_source_value"] = patients_df["sex"]

        # Map birth date
        if "BIRTHDATE" in patients_df.columns:
            result["birth_datetime"] = pd.to_datetime(
                patients_df["BIRTHDATE"], errors="coerce"
            )

        # Map race
        if "RACE" in patients_df.columns:
            result["race_source_value"] = patients_df["RACE"]

        # Map ethnicity
        if "ETHNICITY" in patients_df.columns:
            result["ethnicity_source_value"] = patients_df["ETHNICITY"]

        return result

    def map_to_measurement_df(self, observations_df: pd.DataFrame) -> pd.DataFrame:
        """Map observations table to MDPT measurement_df format.

        Args:
            observations_df: Synthea observations DataFrame

        Returns:
            DataFrame in MDPT measurement_df format
        """
        result = pd.DataFrame()

        # Map patient ID
        if "PATIENT" in observations_df.columns:
            result["person_id"] = observations_df["PATIENT"]

        # Map measurement concept
        if "CODE" in observations_df.columns:
            result["measurement_concept_id"] = observations_df["CODE"]

        # Map value
        if "VALUE" in observations_df.columns:
            result["value_as_number"] = pd.to_numeric(
                observations_df["VALUE"], errors="coerce"
            )

        # Map units
        if "UNITS" in observations_df.columns:
            result["unit_source_value"] = observations_df["UNITS"]

        # Map date
        if "DATE" in observations_df.columns:
            result["measurement_datetime"] = pd.to_datetime(
                observations_df["DATE"], errors="coerce"
            )

        # Map description
        if "DESCRIPTION" in observations_df.columns:
            result["measurement_source_value"] = observations_df["DESCRIPTION"]

        return result

    def map_to_drug_df(self, medications_df: pd.DataFrame) -> pd.DataFrame:
        """Map medications table to MDPT drug_df format.

        Args:
            medications_df: Synthea medications DataFrame

        Returns:
            DataFrame in MDPT drug_df format
        """
        result = pd.DataFrame()

        # Map patient ID
        if "PATIENT" in medications_df.columns:
            result["person_id"] = medications_df["PATIENT"]

        # Map drug concept
        if "CODE" in medications_df.columns:
            result["drug_concept_id"] = medications_df["CODE"]

        # Map drug source value
        if "DESCRIPTION" in medications_df.columns:
            result["drug_source_value"] = medications_df["DESCRIPTION"]

        # Map start date
        if "START" in medications_df.columns:
            result["drug_exposure_start_datetime"] = pd.to_datetime(
                medications_df["START"], errors="coerce"
            )

        # Map end date
        if "STOP" in medications_df.columns:
            result["drug_exposure_end_datetime"] = pd.to_datetime(
                medications_df["STOP"], errors="coerce"
            )

        # Map reason
        if "REASONDESCRIPTION" in medications_df.columns:
            result["drug_type_source_value"] = medications_df["REASONDESCRIPTION"]

        return result

    def map_dataset(
        self,
        tables: dict[str, pd.DataFrame],
    ) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
        """Map a complete dataset to MDPT format.

        Args:
            tables: Dict with 'patients', 'observations', 'medications' DataFrames

        Returns:
            Tuple of (data_df, measurement_df, drug_df)

        Raises:
            MapperError: If required tables are missing
        """
        # Get patients table
        patients_df = tables.get("patients")
        if patients_df is None:
            raise MapperError("Missing 'patients' table")

        # Get observations table (optional)
        observations_df = tables.get("observations")
        if observations_df is None:
            observations_df = pd.DataFrame()

        # Get medications table (optional)
        medications_df = tables.get("medications")
        if medications_df is None:
            medications_df = pd.DataFrame()

        data_df = self.map_to_data_df(patients_df)
        measurement_df = self.map_to_measurement_df(observations_df)
        drug_df = self.map_to_drug_df(medications_df)

        return data_df, measurement_df, drug_df

