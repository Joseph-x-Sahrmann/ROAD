# road_8420 | Source telemetry

Set LOCAL_DATA_DIR in notebook 01 to the directory containing the Mayfly Parquets on the NRP notebook filesystem. The default is data/parquets. The notebook copies that directory onto the PVC.

Use detector-day filenames in the format CORRIDOR-DETECTOR-YYYYMMDD.parquet. Nested folders are supported. Speed values must be in MPH.

Keep the original telemetry outside Git. For synthetic testing only, scripts/make_fixture.py creates Parquets in data/parquets.
