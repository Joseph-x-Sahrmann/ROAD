# road_8420 | Local testing

Install the notebook requirements, then run python tests/smoke.py. The test generates synthetic Parquets for two corridors, including a nested source directory, and runs the work-plan and baseline functions. It checks the output Parquets, MPH speed statistics, coverage, seasonality, missing readings, duplicate timestamps and daylight saving time.

Live validation requires the GitLab images, an NRP namespace and the source Parquet directory. Follow CLOUDSETUP.md to run the copy, processing and cleanup notebooks.
