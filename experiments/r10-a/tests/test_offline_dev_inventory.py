import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from a_compare_dev_offline import development_inputs, markdown, unlabeled_value_differences  # noqa: E402


def test_unlabeled_manifest_development_documents_are_compared():
    cases = development_inputs()
    for member, folder, as_of in (
        ('20260319001104.xml', 'r10b2_raw', '2025-12-31'),
        ('kind_20260515004630.htm', 'r10b1_raw', '2026-03-31'),
    ):
        actual_folder, family, date, digest, answers = cases[member]
        assert (actual_folder, family, date, answers) == (folder, 'A', as_of, [])
        assert digest and len(digest) == 64


def test_comparison_does_not_add_manifest_holdout_inputs():
    assert '20261113001106.xml' not in development_inputs()


def test_unlabeled_markdown_keeps_value_changes_with_unchanged_counts():
    def output(values, version_metadata):
        return {'records': [{'table': 1, 'line': line, 'auto_use': True,
                             'values': {'loan_balance': value}, **version_metadata}
                            for line, value in enumerate(values, 10)]}

    differences = unlabeled_value_differences([
        output([10, 20], {}), output([10, 20], {'pos': 3}), output([20, 10], {'pos': 3}),
    ])
    assert differences == {'loan_balance': [(0, 0), (2, 2)]}
    result = markdown({'dev.xml': {'state': 'unlabeled', 'answers': [],
                                   'emitted': [{'loan_balance': (2, 2)}] * 3,
                                   'unlabeled_value_differences': differences}},
                      'Test')
    assert '| `dev.xml` | `loan_balance` | 2/2 → 2/2 → 2/2 | 0/0 → 2/2 |' in result
