import csv
from pathlib import Path

HERE = Path(__file__).resolve().parent


def test_frozen_points_are_complete_and_match():
    with (HERE / 'points.csv').open(encoding='utf8', newline='') as stream:
        points = list(csv.DictReader(stream))
    assert len(points) == 102
    for site in ('gocheok4', 'sindang10'):
        for axis in ('sale', 'cost', 'rate'):
            group = [p for p in points if p['site'] == site and p['axis'] == axis]
            assert len(group) == 17
            assert all(p['residual'] == '0' and p['state'] == p['expected_state'] for p in group)
            assert len({p['input'] for p in group}) == 17
