from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZIP_DEFLATED

import duckdb

OUTPUT_FILE = Path('data/MayFly.zip')


def make_fixture(output):
    output.parent.mkdir(parents=True, exist_ok=True)
    days = ['2026-09-28', '2026-10-05', '2026-10-12',
            '2026-10-19', '2026-10-26', '2026-11-01']
    corridors = [
        ['TH100_NB', ['683', '684'], 50],
        ['TH252_NB', ['901', '902'], 40]
    ]

    with TemporaryDirectory() as temp:
        with duckdb.connect() as db:
            with ZipFile(output, 'x', ZIP_DEFLATED) as archive:
                for day_index, day in enumerate(days):
                    for cor_id, detectors, speed in corridors:
                        for detector_index, detector in enumerate(detectors):
                            start = f'{day} 11:00:00+00'
                            if day_index == 5:
                                start = f'{day} 06:00:00+00'

                            q_fixture = '''
                                CREATE OR REPLACE TEMP TABLE fixture AS
                                SELECT ?::VARCHAR AS cor_id, ?::VARCHAR AS detector,
                                    ?::TIMESTAMPTZ + i * INTERVAL '30 seconds' AS date_time,
                                    CASE WHEN i = 0 THEN 0 ELSE 5 END AS counts,
                                    CASE WHEN i = 0 THEN 105 ELSE 20 END AS occupancy,
                                    CASE WHEN i = 11 THEN NULL ELSE ? + ? + ? END AS speed
                                FROM RANGE(240) AS r(i)
                            '''
                            db.execute(q_fixture, [cor_id, detector, start, speed, day_index, detector_index])

                            # add one incomplete count, duplicate and null timestamp
                            if day_index == 0 and detector_index == 0:
                                db.execute('''
                                    UPDATE fixture SET counts = NULL
                                    WHERE date_time = (SELECT MIN(date_time) FROM fixture) + INTERVAL '5 minutes'
                                ''')
                                db.execute('INSERT INTO fixture SELECT * FROM fixture LIMIT 1')
                                db.execute('INSERT INTO fixture VALUES (?, ?, NULL, NULL, NULL, NULL)', [cor_id, detector])

                            file = Path(temp) / f"{cor_id}-{detector}-{day.replace('-', '')}.parquet"
                            db.execute('COPY fixture TO ? (FORMAT PARQUET)', [str(file)])
                            archive.write(file, f'MayFly/{file.name}')
    print(f'Synthetic fixture saved: {output}')


if __name__ == '__main__':
    make_fixture(OUTPUT_FILE)
