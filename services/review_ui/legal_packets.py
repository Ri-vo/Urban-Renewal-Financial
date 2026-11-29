"""Pinned retained documents for the Gocheok legal-notice review."""
from pathlib import Path
from .evidence_packets import packet
from .source_geo_postgres import connection

ROOT = Path(__file__).resolve().parents[2]
HASHES = {
'services/review_ui/data/administrative_context.json': '00f9bbb1f4609429348bbb5f4a981dfccfb22809707649be1ab25da64eeec91a',
'services/review_ui/data/gocheok4_approved_plan_20250814.json': '06d48d7b4cf9ffd36832abab793748665636e3927e844369bb00bf88c6608b91',
'services/review_ui/data/approval_2026_metadata.json': '5dd03b5556551d6151db6595fc5e52a304e860f4663f04be49d7a5919ecacfef',
'experiments/r8-legal-api/fixtures/administrative_context.json': '7cd2f791d063537d3a51f2b9bb1be187da3ff792c5f1cd940be52da57fcc7d78',
'experiments/r8-legal-api/reports/administrative_plot_evidence.json': '46025c106cfadaa48bae87e0f1ef6dc1b901ac1754f3b820ada93e2f0d08f456',
'experiments/r2-screening-rules/evidence/observations.json': '0396c3e0684a8c72ecf023b807c3832a09f8b6c4b13c88cf6a7c0dc8adc48c35',
'experiments/g1-official-boundary/reports/approval_2026_metadata.json': '5dd03b5556551d6151db6595fc5e52a304e860f4663f04be49d7a5919ecacfef',
'services/data_adapter/_r3/data/processed/atlas_contract_sample.json': 'cb4380fdfb4042afc2e5eadaeba8519294ded7da3f6a0ce5f7bcb04fe00a5b96',
'experiments/r8-legal-api/fixtures/real_site_packet.json': '5567f34b2ee9f0a709b39aec6450a9439f66ab4c8e30f01e8d1f072ad5311b94',
'experiments/r8-legal-api/reports/readiness_matrix.json': '649939635a58442c688e074cef2c84fd05406662155cb1f852f48dbae0188d2f',
'services/screening_adapter/fixtures/gocheok4.json': '4778c4a61567c2381f43c5b7a3911c21a0030b17539a8c3d8cd5311dbb0452bd',
}


def database_documents(names=None):
    names = HASHES if names is None else names
    with connection() as db:
        return {name: packet(db, ('b1:legal:' + name, HASHES[name])) for name in names}
