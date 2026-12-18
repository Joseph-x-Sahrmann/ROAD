import json
from datetime import date
from pathlib import Path

DATA_DIR = Path('/data')
CONFIG_FILE = DATA_DIR / 'work' / 'run_config.json'


def create_work_plan(data_dir, config):
    input_dir = data_dir / 'input' / 'parquets'
    files = sorted(input_dir.rglob('*.parquet'))
    corridors = {}
    seen = set()

    # group the detector-day files by corridor
    for file in files:
        cor_id, detector, day = file.stem.split('-')
        day = date.fromisoformat(day).isoformat()

        if config['corridors'] and cor_id not in config['corridors']:
            continue
        if config['date_start'] and day < config['date_start']:
            continue
        if config['date_end'] and day > config['date_end']:
            continue

        if file.name in seen:
            raise ValueError(f'Duplicate detector-day file: {file.name}')
        seen.add(file.name)

        if cor_id not in corridors:
            corridors[cor_id] = []
        corridors[cor_id].append({'name': file.relative_to(input_dir).as_posix(), 'detector': detector, 'day': day})

    if not corridors:
        raise ValueError('No source files found for the selected corridors and dates.')

    missing = set(config['corridors']) - set(corridors)
    if missing:
        raise ValueError(f'No source files for corridors: {sorted(missing)}')

    # each corridor becomes one baseline job
    tasks = []
    for index, cor_id in enumerate(sorted(corridors)):
        detectors = set()
        for file in corridors[cor_id]:
            detectors.add(file['detector'])

        tasks.append({
            'task_id': f'c{index:04d}',
            'cor_id': cor_id,
            'files': corridors[cor_id],
            'detectors': sorted(detectors),
            'file_count': len(corridors[cor_id])
        })

    plan = {'run_id': config['run_id'], 'task_count': len(tasks), 'tasks': tasks}
    plan_file = data_dir / 'work' / 'work_plan.json'
    plan_file.parent.mkdir(parents=True, exist_ok=True)

    with plan_file.open('w') as f:
        json.dump(plan, f, indent=4)

    print(f'Unique corridors: {len(tasks)}')
    return plan


if __name__ == '__main__':
    with CONFIG_FILE.open() as f:
        config = json.load(f)
    create_work_plan(DATA_DIR, config)
