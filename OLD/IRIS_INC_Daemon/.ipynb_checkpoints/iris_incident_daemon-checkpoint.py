"""Collect IRIS incidents every two hours. Stop with Ctrl+C.

Install: python -m pip install pandas pyarrow requests
Run:     python -u iris_incident_daemon.py

The output path is relative to the folder where you run the script.
Each (name, event_date) keeps its latest observed values, not update history.
Incident types come from description; an unmatched description produces null.
Incidents that appear and disappear between checks cannot be collected.
Run only one copy against this file at a time.
"""

import time
from datetime import datetime
from pathlib import Path

import pandas as pd
import requests

API_URL = "https://iris.dot.state.mn.us/iris/incident"
PARQUET_FILE = Path("data/Incidents.parquet")
TEMP_FILE = PARQUET_FILE.with_suffix(".tmp.parquet")
KEY_COLUMNS = ["name", "event_date"]
COLUMNS = [
    "name", "event_date", "description", "incident_type", "road", "direction",
    "lane_type", "impact", "confirmed", "camera", "detail", "replaces", "lat", "lon",
]
INCIDENT_TYPES = ["ROADWORK", "CRASH", "STALL", "HAZARD"]
TYPE_PATTERN = r"\b(" + "|".join(INCIDENT_TYPES) + r")\b"
SLEEP_SECONDS = 60 * 30

if __name__ == "__main__":
    try:
        while True:
            try:
                # 1. Create the folder and an empty Parquet file if needed.
                PARQUET_FILE.parent.mkdir(parents=True, exist_ok=True)
                if not PARQUET_FILE.exists():
                    pd.DataFrame(columns=COLUMNS).to_parquet(
                        TEMP_FILE, engine="pyarrow", index=False
                    )
                    TEMP_FILE.replace(PARQUET_FILE)

                # 2. Load all saved incidents. Never overwrite an unreadable file.
                saved_df = pd.read_parquet(PARQUET_FILE, engine="pyarrow")
                if not set(KEY_COLUMNS).issubset(saved_df.columns):
                    raise ValueError("Saved file is missing name or event_date")
                if saved_df[KEY_COLUMNS].isna().any().any():
                    raise ValueError("Saved file has a null name or event_date")
                saved_df = saved_df.reindex(columns=COLUMNS)

                # 3. Download the current incidents into a DataFrame.
                response = requests.get(API_URL, timeout=(10, 60))
                response.raise_for_status()
                records = response.json()
                if not isinstance(records, list) or not all(
                    isinstance(record, dict) for record in records
                ):
                    raise ValueError("Expected a JSON array of incident objects")
                latest_df = pd.DataFrame(records)
                if records:
                    if not set(KEY_COLUMNS).issubset(latest_df.columns):
                        raise ValueError("API response is missing name or event_date")
                    if latest_df[KEY_COLUMNS].isna().any().any():
                        raise ValueError("API response has a null name or event_date")
                # Missing optional fields become null. Store exactly COLUMNS.
                latest_df = latest_df.reindex(columns=COLUMNS)

                # Derive types for both new and previously saved incidents.
                # Match whole words, ignore case, and normalize ROAD WORK,
                # ROAD-WORK and ROAD_WORK to ROADWORK. First match wins.
                for dataframe in (saved_df, latest_df):
                    descriptions = (
                        dataframe["description"].fillna("").astype(str).str.upper()
                        .str.replace(r"\bROAD[\s_-]*WORK\b", "ROADWORK", regex=True)
                    )
                    types = descriptions.str.extract(TYPE_PATTERN, expand=False)
                    dataframe["incident_type"] = types.where(types.notna(), None)

                saved_df = saved_df.drop_duplicates(KEY_COLUMNS, keep="last")
                latest_df = latest_df.drop_duplicates(KEY_COLUMNS, keep="last")

                # 4. Find new keys and changed values for existing keys.
                saved = saved_df.set_index(KEY_COLUMNS)
                latest = latest_df.set_index(KEY_COLUMNS)
                new_count = int((~latest.index.isin(saved.index)).sum())
                common_keys = latest.index.intersection(saved.index)
                old_rows = saved.loc[common_keys]
                new_rows = latest.loc[common_keys]
                equal_cells = old_rows.eq(new_rows) | (old_rows.isna() & new_rows.isna())
                updated_count = int((~equal_cells.all(axis=1)).sum())

                # 5. Upsert by keeping the latest row for each key. Preserve
                # older incidents absent from the API; incoming nulls clear fields.
                # Exclude all-null columns during concat to avoid dtype warnings;
                # reindex restores all requested columns in their fixed order.
                combined_df = pd.concat(
                    [dataframe.dropna(axis=1, how="all") for dataframe in (saved_df, latest_df)],
                    ignore_index=True,
                ).reindex(columns=COLUMNS).drop_duplicates(KEY_COLUMNS, keep="last")

                # Write beside the original, then replace it atomically.
                # A failed download or write leaves the original file intact.
                combined_df.to_parquet(TEMP_FILE, engine="pyarrow", index=False)
                TEMP_FILE.replace(PARQUET_FILE)
                print(
                    f"[{datetime.now():%Y-%m-%d %H:%M:%S}] "
                    f"New: {new_count} | Updated: {updated_count} | "
                    f"Total saved: {len(combined_df)}",
                    flush=True,
                )

            except Exception as error:
                # Report the failure and retry on the next scheduled check.
                print(f"[{datetime.now():%Y-%m-%d %H:%M:%S}] Check failed: {error}", flush=True)

            print("Sleeping for 30 minutes...", flush=True)
            time.sleep(SLEEP_SECONDS)

    except KeyboardInterrupt:
        print("\nStopped.", flush=True)
