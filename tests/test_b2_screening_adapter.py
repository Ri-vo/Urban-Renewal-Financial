"""Expose B2's own tests to the repository's unchanged root test discovery."""
from services.screening_adapter.tests.test_service import AdapterTests
from services.screening_adapter.tests.test_upstream import UpstreamTests
