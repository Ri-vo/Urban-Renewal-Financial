"""The Review selection boundary must not load the X1 HTTP layer."""
import subprocess
import sys


def test_selection_import_does_not_load_x1_api():
    subprocess.run(
        [sys.executable, '-c',
         "import sys; import services.review_ui.selection; "
         "assert 'services.x1_consumer.api' not in sys.modules"],
        check=True,
    )


def test_api_keeps_factory_compatibility_import():
    from services.x1_consumer import api, factory

    assert api.build_pipeline is factory.build_pipeline
    assert api.CASES is factory.CASES
