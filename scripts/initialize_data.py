import shutil
from pathlib import Path
from zipfile import ZipFile

SEED_DIR = Path('/seed')
DATA_DIR = Path('/data')
INPUT_DIR = DATA_DIR / 'input' / 'parquets'


def copy_data(seed_dir, input_dir, check=False):
    archives = sorted(seed_dir.glob('*.zip'))
    files = sorted(seed_dir.rglob('*.parquet'))

    if len(archives) > 1 or (archives and files):
        raise ValueError('Supply one ZIP or extracted Parquets, not both.')

    if archives:
        with ZipFile(archives[0]) as archive:
            members = []
            for name in archive.namelist():
                if name.endswith('.parquet'):
                    members.append(name)

            names = []
            for member in members:
                names.append(Path(member).name)

            if not names or len(names) != len(set(names)):
                raise ValueError('ZIP has no Parquets or contains duplicate file names.')

            if not check:
                input_dir.mkdir(parents=True, exist_ok=True)
                # copy only parquet files using their names, not archive paths
                for member in members:
                    with archive.open(member) as source:
                        with (input_dir / Path(member).name).open('wb') as target:
                            shutil.copyfileobj(source, target)
            file_count = len(members)

    else:
        names = []
        for file in files:
            names.append(file.name)

        if not names or len(names) != len(set(names)):
            raise ValueError('No Parquets found or duplicate file names.')

        if not check:
            input_dir.mkdir(parents=True, exist_ok=True)
            for file in files:
                shutil.copy2(file, input_dir / file.name)
        file_count = len(files)

    print(f'Parquet files: {file_count}')


if __name__ == '__main__':
    copy_data(SEED_DIR, INPUT_DIR)
