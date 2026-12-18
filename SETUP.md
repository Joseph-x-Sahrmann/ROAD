# road_8420 | Project setup

## 1. Prepare the GitLab repository

Copy the road_8420 project files to the repository root, including the hidden files. Merge the CI configuration with any unrelated jobs in the repository. If updating an existing checkout, clean up the previous run first and remove these obsolete files if present: `containers/Dockerfile.data`, `scripts/initialize_data.py`, `k8s/job_initialize_data.yml` and `k8s/pod_stage_data.yml`.

| Directory | Purpose |
| --- | --- |
| containers | Dockerfiles for the work-plan and baseline images |
| data | Local source Parquet directory |
| k8s | Kubernetes PVC, Pod and Job templates |
| notebooks | The NRP notebook sequence |
| notebooks/operators | Local work plans, generated Jobs, results and logs |
| scripts | Python code for generating work plans and preprocessing |
| tests | Synthetic data test |

The telemetry stays outside Git and the container build. If Git already tracks a telemetry file, remove it from tracking before pushing. Adding a file to .gitignore only applies to untracked files.

## 2. Build the images

Commit the code and push it to GitLab. The Kaniko pipeline builds and publishes two images.

| GitLab job | Registry image |
| --- | --- |
| build-work-plan | PROJECT/work-plan |
| build-baseline | PROJECT/baseline |

Both images use the commit short SHA and latest tags. Set IMAGE_TAG in notebook 01 to the short SHA from the new build. The work-plan image is also used by the transfer Pod and contains tar, which is required by kubectl cp.

## 3. Prepare the Mayfly data

Make the original detector-day Parquets available in the NRP Jupyter filesystem. Use filenames such as TH252_NB-901-20261025.parquet. Nested directories are supported. Each detector-day filename must be unique. The worker expects timezone-aware date_time values and the available counts, occupancy and speed (or espeed) measurements. Speed must already be in MPH.

Follow [CLOUDSETUP.md](CLOUDSETUP.md) to copy the source directory onto the PVC.

## 4. Optional local test

Run the test from the project directory.

~~~bash
python -m pip install -r requirements-notebook.txt
python tests/smoke.py
~~~

To generate synthetic Parquets for a separate NRP test, run python scripts/make_fixture.py. The script writes to data/parquets and requires an empty directory. Do not run it against the real telemetry directory.
