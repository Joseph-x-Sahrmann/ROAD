import json
import math
import os
from pathlib import Path

import duckdb

DATA_DIR = Path('/data')
SCRATCH_DIR = Path('/scratch')
CONFIG_FILE = DATA_DIR / 'work' / 'run_config.json'
PLAN_FILE = DATA_DIR / 'work' / 'work_plan.json'


def load_data(db, data_dir, task, config):
    input_dir = data_dir / 'input' / 'parquets'
    files = []
    inventory = []

    for file in task['files']:
        path = str(input_dir / file['name'])
        files.append(path)
        inventory.append([path, task['cor_id'], file['detector'], file['day']])

    db.execute('''
        CREATE TEMP TABLE inventory (
            filename VARCHAR, cor_id VARCHAR, detector VARCHAR, archive_day DATE
        )
    ''')
    db.executemany('INSERT INTO inventory VALUES (?, ?, ?, ?)', inventory)

    # use duckdb to read the assigned files without loading a pandas dataframe
    source = db.read_parquet(files, union_by_name=True, filename=True)
    source.create_view('source_data')

    speed_column = config['speed_column']
    if speed_column not in ('speed', 'espeed'):
        raise ValueError('Select speed or espeed as the source column.')

    if 'date_time' not in source.columns:
        raise ValueError('Parquet data must contain date_time.')
    if str(source.types[source.columns.index('date_time')]) != 'TIMESTAMP WITH TIME ZONE':
        raise ValueError('date_time must include a timezone.')

    # the embedded detector and corridor should agree with the work plan
    for column in ('cor_id', 'detector'):
        if column in source.columns:
            q_identity = f'''
                SELECT i.filename
                FROM source_data AS s
                JOIN inventory AS i ON s.filename = i.filename
                WHERE s.{column} IS NOT NULL AND s.{column}::VARCHAR <> i.{column}
                LIMIT 1
            '''
            if db.execute(q_identity).fetchone():
                raise ValueError(f'Parquet {column} does not match the file name.')

    # check the metric columns across the selected parquets
    columns = []
    for source_column, alias in ((speed_column, 'speed'), ('counts', 'counts'), ('occupancy', 'occupancy')):
        if source_column in source.columns:
            columns.append(f'TRY_CAST(s.{source_column} AS DOUBLE) AS {alias}')
        else:
            columns.append(f'NULL::DOUBLE AS {alias}')

    metric_columns = ', '.join(columns)
    q_raw = f'''
        CREATE TEMP TABLE raw AS
        SELECT i.cor_id, i.detector, i.archive_day, i.filename, s.date_time,
            {metric_columns}
        FROM source_data AS s
        JOIN inventory AS i ON s.filename = i.filename
    '''
    db.execute(q_raw)

    # remove duplicate observations but do not silently combine conflicting timestamps
    db.execute('''
        CREATE TEMP TABLE readings AS
        SELECT DISTINCT *
        FROM raw
        WHERE date_time IS NOT NULL
    ''')
    q_duplicates = '''
        SELECT filename, date_time, COUNT(*) AS records
        FROM readings
        GROUP BY filename, date_time
        HAVING COUNT(*) > 1
        LIMIT 1
    '''
    if db.execute(q_duplicates).fetchone():
        raise ValueError('Conflicting readings for the same detector and timestamp.')

    q_alignment = '''
        SELECT filename
        FROM readings
        WHERE EPOCH(date_time) % 30 <> 0
            OR TIMEZONE('America/Chicago', date_time)::DATE <> archive_day
        LIMIT 1
    '''
    if db.execute(q_alignment).fetchone():
        raise ValueError('Source timestamp is not aligned to the detector-day file.')

    q_audit = '''
        CREATE TEMP TABLE file_audit AS
        WITH raw_counts AS (
            SELECT filename, COUNT(*) AS raw_rows,
                COUNT(*) FILTER (WHERE date_time IS NULL) AS null_timestamps
            FROM raw
            GROUP BY filename
        ), unique_counts AS (
            SELECT filename, COUNT(*) AS unique_rows
            FROM readings
            GROUP BY filename
        )
        SELECT i.cor_id, i.detector, i.archive_day, i.filename,
            COALESCE(r.raw_rows, 0) AS raw_rows,
            COALESCE(r.null_timestamps, 0) AS null_timestamps,
            COALESCE(u.unique_rows, 0) AS unique_rows,
            COALESCE(r.raw_rows, 0) - COALESCE(r.null_timestamps, 0)
                - COALESCE(u.unique_rows, 0) AS exact_duplicates
        FROM inventory AS i
        LEFT JOIN raw_counts AS r ON i.filename = r.filename
        LEFT JOIN unique_counts AS u ON i.filename = u.filename
    '''
    db.execute(q_audit)


def aggregate_telemetry(db, task, config):
    speed_unit = config['speed_unit']
    if speed_unit == 'mph':
        speed_scale = 1
    elif speed_unit == 'km/h':
        speed_scale = 0.621371192237334
    else:
        raise ValueError('Confirm the source speed unit.')

    speed_bins = config['min_valid_bins_speed']
    occ_bins = config['min_valid_bins_occupancy']
    detector_count = len(task['detectors'])
    min_detectors = math.ceil(detector_count * config['min_detector_fraction'])

    # build each detector's five minute timeline in UTC
    # the start and end of each local day account for daylight saving time
    q_grid = '''
        CREATE TEMP TABLE time_grid AS
        SELECT i.cor_id, i.detector, i.archive_day, t.bucket_utc
        FROM inventory AS i,
        LATERAL GENERATE_SERIES(
            TIMEZONE('America/Chicago', i.archive_day::TIMESTAMP),
            TIMEZONE('America/Chicago', (i.archive_day + 1)::TIMESTAMP) - INTERVAL '5 minutes',
            INTERVAL '5 minutes'
        ) AS t(bucket_utc)
    '''
    db.execute(q_grid)

    # calculate the speed, count and occupancy for each five minute interval
    q_buckets = f'''
        CREATE TEMP TABLE telemetry_5min AS
        WITH valid_readings AS (
            SELECT cor_id, detector, date_time,
                CASE WHEN ISFINITE(speed) AND speed >= 0 THEN speed * {speed_scale} END AS speed_mph,
                CASE WHEN ISFINITE(counts) AND counts >= 0 AND counts = TRUNC(counts) THEN counts END AS volume_count,
                CASE WHEN ISFINITE(occupancy) AND occupancy >= 0 THEN occupancy END AS occupancy_pct
            FROM readings
        ), bucketed AS (
            SELECT cor_id, detector, TIME_BUCKET(INTERVAL '5 minutes', date_time) AS bucket_utc,
                COUNT(*) AS recorded_bins,
                COUNT(speed_mph) AS speed_valid, AVG(speed_mph) AS speed_observed,
                COUNT(volume_count) AS volume_valid, SUM(volume_count) AS volume_observed,
                COUNT(occupancy_pct) AS occupancy_valid, AVG(occupancy_pct) AS occupancy_observed,
                COUNT(*) FILTER (WHERE occupancy_pct > 100) AS occupancy_over_100
            FROM valid_readings
            GROUP BY cor_id, detector, bucket_utc
        )
        SELECT g.cor_id, g.detector, g.bucket_utc,
            COALESCE(b.recorded_bins, 0) AS recorded_bins,
            COALESCE(b.speed_valid, 0) AS speed_valid, b.speed_observed,
            COALESCE(b.volume_valid, 0) AS volume_valid, b.volume_observed,
            COALESCE(b.occupancy_valid, 0) AS occupancy_valid, b.occupancy_observed,
            COALESCE(b.occupancy_over_100, 0) AS occupancy_over_100
        FROM time_grid AS g
        LEFT JOIN bucketed AS b
            ON g.cor_id = b.cor_id AND g.detector = b.detector AND g.bucket_utc = b.bucket_utc
    '''
    db.execute(q_buckets)

    # put the metrics into the same format so they can use the same baseline calculations
    metrics = [
        ['speed_mph', 'speed', speed_bins, '0'],
        ['volume_count', 'volume', 10, '0'],
        ['occupancy_pct', 'occupancy', occ_bins, 'occupancy_over_100']
    ]
    queries = []
    for metric, column, minimum, flag in metrics:
        q_metric = f'''
            SELECT 'detector' AS scope, cor_id, detector, bucket_utc, '{metric}' AS metric,
                {column}_observed AS observed_value,
                CASE WHEN {column}_valid >= {minimum} THEN {column}_observed END AS value,
                10 AS expected_bins, recorded_bins, {column}_valid AS valid_bins,
                {flag} AS occupancy_over_100,
                CASE WHEN {column}_valid >= {minimum} THEN 1 ELSE 0 END AS contributors,
                1 AS expected_contributors
            FROM telemetry_5min
        '''
        queries.append(q_metric)

    db.execute('CREATE TEMP TABLE detector_5min AS ' + ' UNION ALL '.join(queries))

    # calculate a corridor average, not the sum of overlapping detectors
    q_corridor = f'''
        CREATE TEMP TABLE corridor_5min AS
        SELECT 'corridor' AS scope, cor_id, NULL::VARCHAR AS detector, bucket_utc, metric,
            AVG(observed_value) AS observed_value,
            CASE WHEN COUNT(value) >= {min_detectors} THEN AVG(value) END AS value,
            10 * {detector_count} AS expected_bins,
            SUM(recorded_bins) AS recorded_bins,
            SUM(valid_bins) AS valid_bins,
            SUM(occupancy_over_100) AS occupancy_over_100,
            COUNT(value) AS contributors,
            {detector_count} AS expected_contributors
        FROM detector_5min
        GROUP BY cor_id, bucket_utc, metric
    '''
    db.execute(q_corridor)

    q_local_time = '''
        CREATE TEMP TABLE five_minute AS
        WITH combined AS (
            SELECT * FROM detector_5min
            UNION ALL
            SELECT * FROM corridor_5min
        ), local_readings AS (
            SELECT *, TIMEZONE('America/Chicago', bucket_utc) AS local_time
            FROM combined
        )
        SELECT *, local_time::DATE AS local_date,
            ISODOW(local_time) AS day_of_week,
            HOUR(local_time) * 12 + FLOOR(MINUTE(local_time) / 5)::INTEGER AS time_slot,
            local_time::TIME AS time_of_day
        FROM local_readings
    '''
    db.execute(q_local_time)


def calculate_statistics(db, name, source, group_by, min_days):
    # both the generic and seasonal baselines use this same set of statistics
    q_stats = f'''
        CREATE TEMP TABLE {name} AS
        WITH stats AS (
            SELECT {group_by}, COUNT(*) AS eligible_rows,
                COUNT(value) AS sample_count,
                COUNT(DISTINCT CASE WHEN value IS NOT NULL THEN local_date END) AS valid_days,
                AVG(value) AS mean, MEDIAN(value) AS median,
                STDDEV_SAMP(value) AS stdev,
                MIN(value) AS minimum, MAX(value) AS maximum,
                QUANTILE_CONT(value, 0.10) AS p10, QUANTILE_CONT(value, 0.90) AS p90,
                QUANTILE_CONT(value, 0.25) AS q1, QUANTILE_CONT(value, 0.75) AS q3
            FROM {source}
            GROUP BY {group_by}
        )
        SELECT {group_by}, eligible_rows, sample_count, valid_days,
            CASE WHEN valid_days >= {min_days} THEN mean END AS mean,
            CASE WHEN valid_days >= {min_days} THEN median END AS median,
            CASE WHEN valid_days >= {min_days} THEN stdev END AS stdev,
            CASE WHEN valid_days >= {min_days} THEN minimum END AS minimum,
            CASE WHEN valid_days >= {min_days} THEN maximum END AS maximum,
            CASE WHEN valid_days >= {min_days} THEN p10 END AS p10,
            CASE WHEN valid_days >= {min_days} THEN p90 END AS p90,
            CASE WHEN valid_days >= {min_days} THEN q1 END AS q1,
            CASE WHEN valid_days >= {min_days} THEN q3 END AS q3,
            CASE WHEN valid_days >= {min_days} THEN q3 - q1 END AS iqr
        FROM stats
    '''
    db.execute(q_stats)


def calculate_baselines(db, config):
    # exclude the date being investigated from its own historical baseline
    db.execute('CREATE TEMP TABLE excluded_dates (local_date DATE)')
    for day in config['exclude_dates']:
        db.execute('INSERT INTO excluded_dates VALUES (?)', [day])

    start = config['reference_start']
    end = config['reference_end']
    q_reference = '''
        CREATE TEMP TABLE reference AS
        SELECT *
        FROM five_minute
        WHERE (?::DATE IS NULL OR local_date >= ?::DATE)
            AND (?::DATE IS NULL OR local_date <= ?::DATE)
            AND local_date NOT IN (SELECT local_date FROM excluded_dates)
    '''
    db.execute(q_reference, [start, start, end, end])

    keys = 'scope, cor_id, detector, metric'
    calculate_statistics(db, 'generic_baseline', 'reference', keys, config['min_generic_days'])

    # a repeated clock time during daylight saving is represented once per local date
    q_seasonal = '''
        CREATE TEMP TABLE seasonal_reference AS
        SELECT scope, cor_id, detector, metric, local_date, day_of_week, time_slot,
            time_of_day, AVG(value) AS value
        FROM reference
        GROUP BY scope, cor_id, detector, metric, local_date, day_of_week, time_slot, time_of_day
    '''
    db.execute(q_seasonal)
    seasonal_keys = keys + ', day_of_week, time_slot, time_of_day'
    calculate_statistics(db, 'seasonal_baseline', 'seasonal_reference',
                         seasonal_keys, config['min_seasonal_days'])

    q_quality = '''
        CREATE TEMP TABLE data_quality AS
        SELECT scope, cor_id, detector, metric, local_date,
            COUNT(*) AS expected_bucket_rows, COUNT(value) AS valid_bucket_rows,
            SUM(expected_bins) AS expected_source_bins, SUM(recorded_bins) AS recorded_source_bins,
            SUM(valid_bins) AS valid_source_bins, SUM(occupancy_over_100) AS occupancy_over_100
        FROM five_minute
        GROUP BY scope, cor_id, detector, metric, local_date
    '''
    db.execute(q_quality)


def run_baseline(data_dir, scratch_dir, config, task):
    output_dir = data_dir / 'results' / task['task_id']
    output_dir.mkdir(parents=True, exist_ok=True)
    scratch_dir.mkdir(parents=True, exist_ok=True)

    db = duckdb.connect()
    try:
        db.execute("SET TimeZone = 'UTC'")
        db.execute('SET threads = ?', [config['threads']])
        db.execute('SET memory_limit = ?', [config['duckdb_memory']])
        db.execute('SET temp_directory = ?', [str(scratch_dir)])

        print(f"Processing {task['cor_id']}: {task['file_count']} files")
        load_data(db, data_dir, task, config)
        aggregate_telemetry(db, task, config)
        calculate_baselines(db, config)

        # save all five datasets to the corridor's directory on the pvc
        tables = ['five_minute', 'generic_baseline', 'seasonal_baseline', 'data_quality', 'file_audit']
        outputs = []
        for table in tables:
            output = output_dir / f'{table}.parquet'
            db.execute(f'COPY (SELECT * FROM {table}) TO ? (FORMAT PARQUET, COMPRESSION ZSTD)', [str(output)])
            rows = db.execute(f'SELECT COUNT(*) FROM {table}').fetchone()[0]
            outputs.append({'name': output.name, 'rows': rows})
            print(f'{table}: {rows} rows')

        manifest = {'run_id': config['run_id'], 'cor_id': task['cor_id'],
                    'task_id': task['task_id'], 'outputs': outputs}
        with (output_dir / 'manifest.json').open('w') as f:
            json.dump(manifest, f, indent=4)
    finally:
        db.close()


if __name__ == '__main__':
    TASK_ID = os.environ['TASK_ID']

    with CONFIG_FILE.open() as f:
        config = json.load(f)
    with PLAN_FILE.open() as f:
        plan = json.load(f)

    task = None
    for item in plan['tasks']:
        if item['task_id'] == TASK_ID:
            task = item

    if task is None:
        raise ValueError(f'No work plan task found for {TASK_ID}')

    run_baseline(DATA_DIR, SCRATCH_DIR, config, task)
