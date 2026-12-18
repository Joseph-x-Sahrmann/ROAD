# NRP execution

## 1. Prepare the notebook environment

Once the GitLab images have been built, pull the repository to NRP and open the notebooks in Jupyter. Install the notebook dependencies in the environment used by your notebook kernel.

```bash
python -m pip install -r requirements-notebook.txt
```

Confirm that kubectl is installed and that you are authenticated to the correct Nautilus context and assigned namespace. The notebooks will execute kubectl directly rather than authenticate through a Python API. If your registry is private, set the name of an existing image pull secret in notebook 01. Do not put credentials or kubeconfig into Git.

The PVC uses rook-cephfs and ReadWriteMany, based on the supplied Kubernetes examples. Confirm the storage class is available for your namespace. The default PVC is 10 GiB, which can be changed in notebook 01. Each baseline Job requests 2 CPUs and 4 GiB of memory. The default of three concurrent Jobs will therefore request up to 6 CPUs and 12 GiB of memory, in addition to any other workload in the namespace.

## 2. Configure the run

Open notebook 01 and set the following inputs in the configuration cell.

- Context and assigned namespace.
- Run ID. Use a new ID for every new execution.
- GitLab registry location and commit short SHA.
- Optional registry secret.
- Corridors and date range. Leave these empty to identify the complete set of corridors.
- Speed column and the source speed unit (mph or km/h).
- Historical reference dates and dates to exclude. The date being investigated should not be part of its own baseline.
- Minimum number of observations, historical days and concurrent Jobs.

All other notebooks will use the run ID to retrieve the configuration created in notebook 01. We are not using a separate configuration framework.

## 3. Execute the notebooks

| Notebook | Goal |
| --- | --- |
| 01-Workload_Preparation | Create the PVC, stage the data and generate the work plan |
| 02-Workload_Execution | Create a manifest per corridor, start each batch of Jobs and retrieve data |
| 03-Baseline_Visualization | Review data quality, generic statistics, historical bands and seasonality |
| 99-Cleanup | Remove the resources if execution is stopped before the end of notebook 03 |

Execute the cells from top to bottom. Set RUN_ID in notebooks 02, 03 and 99 to the ID established in notebook 01.

The work plan and Jobs are generated under notebooks/operators/<run-id>. The generated manifest is based on the template in k8s. This gives us the ability to inspect the individual Jobs before submitting them. The manifests are not meant to be executed directly from the template directory before the placeholders have been populated.

The temporary Pod is only needed to copy files to and from the PVC. The PVC is not attached to the Jupyter container itself. Each Job saves the calculated data to the PVC, and notebook 02 copies the results back to the local operators directory.

## 4. Troubleshooting

The kubectl commands are visible in the notebook cells so you can identify which step failed. A command prefixed with ! is executed by the Jupyter shell. _exit_code is the return code set by IPython; a nonzero result means the command failed. The checks stop a dependent step from running after a failure.

If a Job remains Pending or fails, inspect the Jobs, Pods and their events in NRP. A wait command can time out rather than return immediately when a Job fails. Interrupt the wait if you can see that it has failed, and investigate the workload before continuing. Common issues include the image tag, registry access, quotas and the storage class. If a transfer fails, remove the incomplete local results directory only after inspecting it, remove the existing transfer Pod if necessary, and rerun the transfer steps. The PVC will still contain the results.

For this proof of concept, the notebooks use kubectl create and do not automatically replace an existing Job or PVC. If an execution fails, retain what you need, run notebook 99, and start again with a new run ID. This avoids inadvertently executing the same Job twice against the same data.

## 5. Cleanup (required)

Run the last section of notebook 03 once the results are available locally. If you stop before then, run notebook 99 with the same run ID. Review the displayed resources and type the requested confirmation. Jobs are removed first, then any remaining Pods and finally the PVC.

The kubectl selector contains the project and run labels so it will not delete unrelated resources in the namespace. The final commands verify that no resources with those labels remain and save the output to execution_logs/cleanup.txt.

Do not delete the actual NRP-assigned namespace unless NRP has explicitly authorized that namespace for deletion. This project removes the resources from the namespace rather than deleting the namespace itself.

## References

- [NRP storage](https://nrp.ai/documentation/userdocs/storage/ceph/)
- [Kubernetes Jobs](https://kubernetes.io/docs/concepts/workloads/controllers/job/)
- [kubectl cp](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_cp/)
