import sys
from pathlib import Path
from tempfile import TemporaryDirectory

import duckdb
import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'scripts'))

from work_plan_creator import create_work_plan
from baseline import run_baseline
from make_fixture import make_fixture
from notebook_ops import write_manifest

CONFIG = {
    'run_id': 'fixture-v4', 'corridors': [], 'date_start': None, 'date_end': None,
    'reference_start': None, 'reference_end': None, 'exclude_dates': ['2026-10-26'],
    'speed_column': 'speed', 'threads': 2, 'duckdb_memory': '1GB',
    'min_valid_bins_speed': 8, 'min_valid_bins_occupancy': 8,
    'min_detector_fraction': 0.5, 'min_generic_days': 3, 'min_seasonal_days': 3
}


def test_processing():
    with TemporaryDirectory() as temp:
        root = Path(temp)
        data = root / 'data'
        source = data / 'input' / 'parquets'
        make_fixture(source)

        # preserve nested source folders in the plan
        nested = source / 'TH100_NB'
        nested.mkdir()
        for file in source.glob('TH100_NB-*.parquet'):
            file.rename(nested / file.name)
        plan = create_work_plan(data, CONFIG)
        assert plan['task_count'] == 2
        assert plan['tasks'][0]['files'][0]['name'].startswith('TH100_NB/')

        for task in plan['tasks']:
            run_baseline(data, root / 'scratch' / task['task_id'], CONFIG, task)

        result_dir = data / 'results' / 'c0000'
        five_minute = str(result_dir / 'five_minute.parquet')
        seasonal = str(result_dir / 'seasonal_baseline.parquet')
        audit = str(result_dir / 'file_audit.parquet')

        with duckdb.connect() as db:
            # check that a zero count is retained and a partial count is not used as a full bucket
            q_counts = '''
                SELECT observed_value, value, valid_bins
                FROM READ_PARQUET(?)
                WHERE detector = '683' AND metric = 'volume_count'
                    AND local_date = '2026-09-28' AND time_slot IN (72, 73)
                ORDER BY time_slot
            '''
            assert db.execute(q_counts, [five_minute]).fetchall() == [(45.0, 45.0, 10), (45.0, None, 9)]

            # compare the four historical Mondays against their known statistics
            q_stats = '''
                SELECT sample_count, mean, median, p10, p90, q1, q3, iqr, stdev
                FROM READ_PARQUET(?)
                WHERE detector = '683' AND metric = 'speed_mph'
                    AND day_of_week = 1 AND time_slot = 72
            '''
            stats = db.execute(q_stats, [seasonal]).fetchone()
            expected = [4, 51.5, 51.5, 50.3, 52.7, 50.75, 52.25, 1.5, 1.2909944487358056]
            for index, value in enumerate(expected):
                assert abs(stats[index] - value) < 0.000001

            # a 25 hour day contains 300 five minute intervals
            q_dst = '''
                SELECT COUNT(*)
                FROM READ_PARQUET(?)
                WHERE detector = '683' AND metric = 'speed_mph'
                    AND local_date = '2026-11-01'
            '''
            assert db.execute(q_dst, [five_minute]).fetchone()[0] == 300

            q_occupancy = '''
                SELECT SUM(occupancy_over_100)
                FROM READ_PARQUET(?)
                WHERE scope = 'detector' AND metric = 'occupancy_pct'
            '''
            assert db.execute(q_occupancy, [five_minute]).fetchone()[0] > 0

            q_audit = '''
                SELECT SUM(exact_duplicates), SUM(null_timestamps)
                FROM READ_PARQUET(?)
            '''
            assert db.execute(q_audit, [audit]).fetchone() == (1, 1)

        for task in plan['tasks']:
            files = list((data / 'results' / task['task_id']).glob('*.parquet'))
            assert len(files) == 5

        # check the baseline template and the optional registry secret
        template = ROOT / 'k8s' / 'job_baseline_template.yml'
        job_file = root / 'job.yml'
        values = {'RUN_ID': 'fixture-v4', 'PVC': 'fixture-pv', 'JOB_NAME': 'fixture-job',
                  'IMAGE': 'registry/fixture/baseline:test', 'TASK_ID': 'c0000',
                  'BATCH': 1, 'THREADS': 2}
        write_manifest(template, job_file, values, 'registry-secret')
        job = yaml.safe_load(job_file.read_text())
        spec = job['spec']['template']['spec']
        assert spec['containers'][0]['env'][0]['value'] == 'c0000'
        assert spec['imagePullSecrets'][0]['name'] == 'registry-secret'
        assert job['metadata']['labels']['road-run'] == 'fixture-v4'
        assert job['metadata']['labels']['app'] == 'road_8420'

    print('PASS: two corridor Jobs, five minute data, generic and seasonal baselines, quality data, DST and Job generation.')


if __name__ == '__main__':
    test_processing()
