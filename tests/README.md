# Local testing

Run `python tests/smoke.py` from the project directory after installing the notebook and worker requirements. This creates synthetic telemetry for two corridors and checks the Parquet outputs, five minute calculations, seasonal statistics, missing readings, duplicate timestamps and daylight saving time.

Version 2 was tested against this fixture. The notebook code cells were checked for valid IPython syntax, the YAML files were parsed and notebook 03 generated both plots using the fixture results.

The GitLab CI builds and Kubernetes execution in NRP have not been tested with the actual Mayfly data. Follow CLOUDSETUP.md and review the inputs in notebook 01 before running the Jobs.
