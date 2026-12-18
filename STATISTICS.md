# Statistical preprocessing

The purpose of these calculations is to establish a historical reference for each metric. We are using two levels of analysis, the individual detector and the average behavior of the detectors along a corridor. The corridor level gives us a general sense of changes along the roadway, while the detector level allows us to narrow down where those changes took place.

## 1. Five minute telemetry

Each normal five minute interval contains ten 30-second readings. Rather than using each individual record in our downstream visualizations, we can aggregate the records using the following methodology.

| Metric | Aggregation |
| --- | --- |
| Speed | Arithmetic mean of the valid recordings, converted to mph if needed |
| Volume | Sum of the ten 30-second counts |
| Occupancy | Arithmetic mean of the valid recordings |

Zero-valued readings are retained. Missing readings are not assigned a value of zero. Speed and occupancy require eight valid readings by default. A volume count requires all ten readings; partial sums remain in observed_value but are excluded from the baseline (value is null). Occupancy above 100 is retained and flagged rather than silently discarded.

The calculation uses UTC five minute intervals and converts them to America/Chicago to establish the local date, weekday and time of day. This is important as the data crosses daylight saving time. The time grid creates missing buckets for files that exist, but does not create an entire missing detector-day file.

The corridor metric is an equal-weight average of available detector values, not a geographically or vehicle-weighted average. Corridor volume is the average detector count, not total corridor throughput. The contributor counts help us identify whether the corridor average is representative of the available detectors.

## 2. Generic baselines

The generic baseline establishes the historical statistics for each combination of corridor, detector and metric in the reference period.

- Mean (average)
- Median (P50)
- Sample standard deviation
- Minimum and maximum
- P10 and P90
- Q1 and Q3
- Interquartile range (IQR = Q3 - Q1)
- Sample count and number of valid dates

The SQL uses a CTE to calculate the statistics first and then exclude the statistical values where the number of historical days is below the configured minimum. The counts are kept so that we can understand why the statistics may be missing.

## 3. Seasonality and historical bands

The generic statistics are also calculated based on the ISO weekday (Monday=1, Sunday=7) and five minute clock slot (0-287). We first calculate a single value per local date and time slot, which prevents the repeated clock hour on a daylight saving fall-back day from counting as two historical days.

The P10 to P90 band describes the central 80 percent of the historical observations, whereas the Q1 to Q3 band describes the central 50 percent. This allows us to compare the observed metric to what has historically occurred at that time of day. These are empirical bands, not predictions or confidence intervals. A reference period may still include incidents and atypical days if they have not been excluded.

## 4. Output datasets

| Parquet | Purpose |
| --- | --- |
| five_minute.parquet | Observed five minute telemetry, including metric values, local time and coverage |
| generic_baseline.parquet | Statistics for each corridor, detector and metric |
| seasonal_baseline.parquet | Statistics by day of week and five minute time slot |
| data_quality.parquet | Expected vs observed and valid data coverage by date |
| file_audit.parquet | Source row counts, null timestamps and exact duplicates |

The output datasets follow version 1's structure. Each corridor also has a small manifest.json recording its task ID, resulting tables and row counts.

Read the five minute and baseline data based on the scope, cor_id, detector and metric fields. Associate the five minute observations with the seasonal baseline using day_of_week and time_slot. The original UTC bucket identifies the time instant, while the local clock time allows us to establish the appropriate historical reference.
