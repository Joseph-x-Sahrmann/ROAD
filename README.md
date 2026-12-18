# road_8420

Our goal is to preprocess 30-second Mayfly telemetry into five minute buckets and establish historical statistics for each corridor and detector. The dashboard can use those results without recalculating the historical data each time we visualize it.

## Project flow

1. Build the work-plan and baseline images in GitLab CI.
2. Run notebook 01 to create the PVC, copy the local Parquets to its mount and generate the work plan.
3. Run notebook 02 to create one Job per corridor, execute the Jobs and copy the resulting Parquets back to the local repository.
4. Run notebook 03 to visualize the data and remove the Jobs, Pods and PVC. Use notebook 99 if execution stops early.

```text
NRP Jupyter                              Kubernetes
                                        Work plan Job
                                             │
Local Parquets ── kubectl cp ──► Transfer Pod ⇄ Shared PVC
Local work plan ◄─ kubectl cp ──         │           ▲
                                        │           │
                       Start Jobs ──────┼────► Corridor Jobs
                                        │           │
Local results  ◄── kubectl cp ──────────┴───────────┘
      │
      ▼
Visualization and cleanup
```

- [SETUP.md](SETUP.md) covers the GitLab repository and image builds.
- [CLOUDSETUP.md](CLOUDSETUP.md) covers the notebook sequence and cleanup.
- [STATISTICS.md](STATISTICS.md) explains the output datasets and baseline calculations.
