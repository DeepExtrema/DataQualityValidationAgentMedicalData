"""Default data evaluation script.

Performs basic data quality checks without DFtest dependency.
This pack is used for testing and as a fallback.
"""

import json


def data_eval(data_df, measurement_df, drug_df):
    """Evaluate data quality with basic checks.

    Args:
        data_df: Patient demographics DataFrame
        measurement_df: Measurements/observations DataFrame
        drug_df: Medications DataFrame

    Returns:
        List of test results
    """
    results = []

    # Test 1: Check data_df has rows
    results.append({
        "name": "demographics_not_empty",
        "passed": len(data_df) > 0,
        "expected": "> 0 rows",
        "actual": f"{len(data_df)} rows",
        "message": "Demographics data present" if len(data_df) > 0 else "No demographics data",
    })

    # Test 2: Check for person_id column
    has_person_id = "person_id" in data_df.columns
    results.append({
        "name": "demographics_has_person_id",
        "passed": has_person_id,
        "expected": "person_id column",
        "actual": "present" if has_person_id else "missing",
        "message": "person_id column exists" if has_person_id else "Missing person_id column",
    })

    # Test 3: Check for gender column
    has_gender = "gender_source_value" in data_df.columns
    results.append({
        "name": "demographics_has_gender",
        "passed": has_gender,
        "expected": "gender_source_value column",
        "actual": "present" if has_gender else "missing",
        "message": "Gender column exists" if has_gender else "Missing gender column",
    })

    # Test 4: Check measurement_df
    results.append({
        "name": "measurements_present",
        "passed": len(measurement_df) >= 0,  # Empty is OK
        "expected": ">= 0 rows",
        "actual": f"{len(measurement_df)} rows",
        "message": f"Measurements: {len(measurement_df)} rows",
    })

    # Test 5: Check drug_df
    results.append({
        "name": "drugs_present",
        "passed": len(drug_df) >= 0,  # Empty is OK
        "expected": ">= 0 rows",
        "actual": f"{len(drug_df)} rows",
        "message": f"Drugs: {len(drug_df)} rows",
    })

    # Write output files
    diagnoses_results = [r for r in results if "demographics" in r["name"]]
    measurements_results = [r for r in results if "measurement" in r["name"]]
    drugs_results = [r for r in results if "drug" in r["name"]]

    with open("test_results_diagnoses.json", "w") as f:
        json.dump({"tests": diagnoses_results}, f, indent=2)

    with open("test_results_measurements.json", "w") as f:
        json.dump({"tests": measurements_results}, f, indent=2)

    with open("test_results_drugs.json", "w") as f:
        json.dump({"tests": drugs_results}, f, indent=2)

    return results


if __name__ == "__main__":
    import pandas as pd

    # Load data from CSVs
    data_df = pd.read_csv("data.csv")
    measurement_df = pd.read_csv("measurements.csv")
    drug_df = pd.read_csv("drugs.csv")

    # Run evaluation
    results = data_eval(data_df, measurement_df, drug_df)
    print(f"Completed {len(results)} tests")

