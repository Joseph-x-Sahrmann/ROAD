# Project setup

## 1. Prepare the GitLab repository

clone the road repository from the NRP gitlab.

The project is separated into the following directories:

| Directory | Purpose |
| --- | --- |
| containers | Dockerfiles for the three images |
| data | Source Mayfly Parquet data or MayFly.zip |
| k8s | Kubernetes workload templates |
| notebooks | The sequence of Jupyter Notebooks |
| notebooks/operators | Local work plans, generated Jobs, results and logs |
| scripts | Python scripts used by the images and notebooks |
| tests | Synthetic data test |

## 2. Supply the data

Place the existing MayFly.zip into the data directory, or place the extracted Parquets under data/parquets. Do not supply both.

The files should have the detector-day naming convention (e.g. TH252_NB-901-20261025.parquet). The Parquets must contain timezone-aware date_time values and the available counts, occupancy, speed or espeed measurements.

The data image will contain the Parquets rather than the PVC itself. When the data initialization Job runs in NRP, it copies these Parquets to the PVC for the other Jobs to utilize. Given the size of the original data, confirm the repository, file size and registry limits before uploading. If using Git LFS or another approved data staging process, ensure the actual bytes are available to the GitLab runner in the data directory before the image is built.

The actual Mayfly data is not included in this ZIP.

## 3. Build the images

Commit and push the files to GitLab. The existing Kaniko approach has been retained, with each of the following Jobs using its own Dockerfile.

| GitLab Job | Image location |
| --- | --- |
| build-data | PROJECT/data |
| build-work-plan | PROJECT/work-plan |
| build-baseline | PROJECT/baseline |

Each image is tagged with the commit short SHA and latest. Use the same commit SHA for all three images in notebook 01. This allows us to associate our resulting data to the version of the project used to generate it.

## 4. Optional local test

Before building the actual data image, you can execute the following from the root of the repository.

```bash
python -m pip install -r requirements-notebook.txt
python tests/smoke.py
```

This will create a temporary synthetic dataset and perform the same steps we will use to generate the corridor data. It does not interact with GitLab or NRP.

If you want to test the full NRP workflow with synthetic data, run the fixture generator before pushing to GitLab:

```bash
python scripts/make_fixture.py
```

The generator will create data/MayFly.zip. Use it only when actual data is not already staged. Do not use synthetic results as evidence of actual traffic behavior.
