# road_8420 | NRP execution

## 1. Prepare Jupyter

After both GitLab images are built, pull the updated code into NRP and open the notebooks. Install the dependencies in the environment used by the notebook kernel.

~~~bash
python -m pip install -r requirements-notebook.txt
~~~

Confirm kubectl is authenticated to Nautilus and that you have access to your assigned namespace. Set PULL_SECRET to the name of an existing image pull secret if your registry requires one.

## 2. Configure the run

Set the following in notebook 01.

- NAMESPACE: your assigned NRP namespace.
- RUN_ID: the identifier for this run. The default is road8420-jxsmgb-01.
- REGISTRY and IMAGE_TAG: the GitLab registry path and short SHA from the new image build.
- LOCAL_DATA_DIR: the directory of Parquet files accessible from the NRP notebook kernel. The default is data/parquets in the project repository. You can point to an existing directory instead.
- STORAGE_CLASS: a storage class available to your namespace. The default is rook-cephfs with ReadWriteMany.
- STORAGE_SIZE: space for the source Parquets and results, 10Gi by default.
- SPEED_COLUMN: speed or espeed, already in MPH.
- Corridor and date filters, reference period, excluded dates, coverage thresholds, thread count and maximum parallel Jobs.

Each baseline Job requests 2 CPUs and 4 GiB of memory by default. Three concurrent Jobs request up to 6 CPUs and 12 GiB of memory.

## 3. Execute the notebooks

| Notebook | Goal |
| --- | --- |
| 01-Workload_Preparation | Create the PVC, copy the Parquets to it and save the work plan |
| 02-Workload_Execution | Generate and run one Job per corridor in batches, then copy back the results |
| 03-Baseline_Visualization | Inspect data quality, generic statistics, historical bands and seasonality |
| 99-Cleanup | Remove run resources if execution stops before the end of notebook 03 |

Notebook 01 creates a transfer Pod that mounts the PVC at /data. The following commands illustrate the two directions of transfer; the notebook cells use the configured variables.

~~~bash
kubectl -n "$NAMESPACE" cp "$LOCAL_DATA_DIR" "$TRANSFER_POD:/data/input/parquets"
kubectl -n "$NAMESPACE" cp "$TRANSFER_POD:/data/results" "$RESULTS_DIR"
~~~

The Parquets must already be accessible on the NRP notebook filesystem. These commands run from that environment, not directly from your desktop. The destination directory of the first copy must not already exist.

NRP's [Moving Data guide](https://nrp.ai/documentation/userdocs/storage/move-data/) discourages bulk transfers through kubectl cp. Confirm the transfer is permitted for your dataset.

Set RUN_ID in notebooks 02, 03 and 99 to the ID from notebook 01. The plan, generated YAML, logs and retrieved results are under notebooks/operators/<run-id>. The results are saved directly to the notebook repository.

The transfer Pod runs for up to two hours. If it expires, delete that Pod and rerun its creation cell. If the source copy fails, run notebook 99 to remove the incomplete run before retrying. If the results copy fails, inspect or move the incomplete local results directory before retrying the copy with a ready transfer Pod.

## 4. Cleanup

Run the cleanup section of notebook 03 after verifying the results are local. Use notebook 99 if execution stops earlier.

Review the generated Job and Pod listing, then type the requested confirmation. The cleanup cells remove the Jobs, Pods and PVC labeled for this run. Confirm the last listing is empty and review execution_logs/cleanup.txt.

The original local Parquets and the retrieved results remain available. Keep the assigned NRP namespace for other work; do not delete a shared namespace.
