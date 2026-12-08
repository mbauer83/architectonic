"""The chart installs the image for the installed product version by default."""

from pathlib import Path

from src.domain.yaml_documents import parse_yaml
from src.infrastructure.product_version import product_version

_CHART = Path(__file__).resolve().parents[2] / "deploy/helm/architectonic/Chart.yaml"


def test_chart_and_application_versions_follow_the_product() -> None:
    chart = parse_yaml(_CHART.read_text(encoding="utf-8"))
    assert chart["appVersion"] == product_version()
    assert chart["version"] == product_version()
