import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import a_compare_dev_offline as comparison  # noqa: E402


@pytest.mark.parametrize('receipt', ['20261113001106', '20261116000690'])
def test_registered_holdout_in_dev_list_is_rejected_before_any_raw_read(monkeypatch, receipt):
    monkeypatch.setitem(comparison.SUPPLEMENT, receipt, '분기보고서 (2026.09)')

    def unexpected_raw_read(*args):
        pytest.fail('A development/holdout overlap must be detected before reading raw sources')

    monkeypatch.setattr(comparison, 'read_source', unexpected_raw_read)
    with pytest.raises(ValueError, match=rf'Holdout in development inputs: {receipt}\.xml'):
        comparison.compare()
