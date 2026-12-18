# ROAD - DSA 8420

The goal of this project is to use Kubernetes to preprocess our 30-second Mayfly telemetry into five minute buckets and establish the historical statistics for each corridor and detector. This then allows us to visualize the data against a historical baseline without having to recalculate those statistics each time.

We are utilizing the Jupyter Notebooks to generate and execute the Kubernetes workloads rather than building out our own orchestration application. Each corridor gets its own Job, giving us the ability to distribute the processing across the resources available in Nautilus.

## Project flow

1. Build the data, work plan and baseline images in GitLab CI.
2. Use notebook 01 to create the PVC, copy the data and identify the corridor workloads.
3. Use notebook 02 to generate the Job files, execute the Jobs and retrieve the preprocessed Parquets.
4. Use notebook 03 to visualize the results and clean up the namespace.
5. Use notebook 99 if you need to clean up before reaching the end of notebook 03.

The scope is statistical and descriptive analysis. There is no machine learning or model inference.

## Getting started

- [SETUP.md](SETUP.md): Prepare the repository and build the images.
- [CLOUDSETUP.md](CLOUDSETUP.md): Run the notebooks in NRP.
- [STATISTICS.md](STATISTICS.md): Understand the data and how the statistics were calculated.

Version 2 retains the original statistical outputs. However, it reduces the operational logic to simple Python functions, Kubernetes YAML files and kubectl commands that can be executed directly in Jupyter. The source Parquets still need to be supplied.
