#!/usr/bin/env python3
"""Generate minimal Synthea-like CSV files for Lane B testing.

This script generates a small Synthea-compatible dataset with:
- patients.csv (required for Lane B)
- observations.csv (optional, improves testing)
- medications.csv (optional, improves testing)

Run this INSIDE Docker container with data/ mounted.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pandas as pd

# Ensure we're in Docker
if not Path("/.dockerenv").exists() and os.environ.get("DQV_DOCKER") != "1":
    print("WARNING: This script is intended to run inside Docker.")
    print("Continuing anyway, but outputs may not be in expected location...")

# Create synthea_example folder
output_dir = Path("/app/data/synthea_example")
if not Path("/app/data").exists():
    # Fallback for local execution (testing)
    output_dir = Path(__file__).parent.parent / "data" / "synthea_example"

output_dir.mkdir(parents=True, exist_ok=True)

# Generate minimal Synthea-like CSV files
print(f"Generating Synthea-like dataset in {output_dir}...")

# Patients table (required for Lane B)
patients = pd.DataFrame({
    "Id": [f"PAT{i}" for i in range(1, 11)],
    "BIRTHDATE": ["1990-01-01"] * 10,
    "DEATHDATE": [None] * 10,
    "SSN": [f"123-45-{i:04d}" for i in range(6789, 6799)],
    "DRIVERS": [None] * 10,
    "PASSPORT": [None] * 10,
    "PREFIX": ["Mr"] * 5 + ["Ms"] * 5,
    "FIRST": [f"First{i}" for i in range(1, 11)],
    "LAST": [f"Last{i}" for i in range(1, 11)],
    "SUFFIX": [None] * 10,
    "MAIDEN": [None] * 10,
    "MARITAL": ["S"] * 10,
    "RACE": ["white"] * 10,
    "ETHNICITY": ["nonhispanic"] * 10,
    "GENDER": ["M"] * 5 + ["F"] * 5,
    "BIRTHPLACE": ["City"] * 10,
    "ADDRESS": [f"{i} Main St" for i in range(1, 11)],
    "CITY": ["Boston"] * 10,
    "STATE": ["MA"] * 10,
    "ZIP": ["02115"] * 10,
})

patients_path = output_dir / "patients.csv"
patients.to_csv(patients_path, index=False)
print(f"✓ Created {patients_path} ({len(patients)} rows)")

# Observations table (optional, improves Lane B testing)
observations = pd.DataFrame({
    "DATE": ["2020-01-01"] * 20,
    "PATIENT": ["PAT1"] * 5 + ["PAT2"] * 5 + ["PAT3"] * 5 + ["PAT4"] * 5,
    "ENCOUNTER": [f"ENC{i}" for i in range(1, 21)],
    "CODE": ["12345678"] * 20,
    "DESCRIPTION": ["Test observation"] * 20,
    "VALUE": [str(i) for i in range(1, 21)],
    "UNITS": ["unit"] * 20,
    "TYPE": ["numeric"] * 20,
})

observations_path = output_dir / "observations.csv"
observations.to_csv(observations_path, index=False)
print(f"✓ Created {observations_path} ({len(observations)} rows)")

# Medications table (optional, improves Lane B testing)
medications = pd.DataFrame({
    "START": ["2020-01-01"] * 15,
    "STOP": [None] * 15,
    "PATIENT": ["PAT1"] * 5 + ["PAT2"] * 5 + ["PAT3"] * 5,
    "PAYER": [None] * 15,
    "ENCOUNTER": [f"ENC{i}" for i in range(1, 16)],
    "CODE": ["98765432"] * 15,
    "DESCRIPTION": ["Test medication"] * 15,
    "BASE_COST": [10.0] * 15,
    "PAYER_COVERAGE": [8.0] * 15,
    "DISPENSES": [1] * 15,
    "TOTALCOST": [10.0] * 15,
    "REASONCODE": [None] * 15,
    "REASONDESCRIPTION": [None] * 15,
})

medications_path = output_dir / "medications.csv"
medications.to_csv(medications_path, index=False)
print(f"✓ Created {medications_path} ({len(medications)} rows)")

print(f"\n✓ Synthea-like dataset generated successfully!")
print(f"  Location: {output_dir}")
print(f"  Files: patients.csv, observations.csv, medications.csv")
print(f"\nThis dataset will be auto-discovered by the E2E script.")
