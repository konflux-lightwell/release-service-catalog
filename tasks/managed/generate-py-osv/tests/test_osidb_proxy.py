"""Check proxy forwarding across the Lightwell release pipeline contracts."""

import json
from pathlib import Path

import pytest
import yaml

CATALOG = Path(__file__).resolve().parents[4]


@pytest.mark.parametrize(
    ("pipeline", "consumer"),
    [
        ("slan-cuan-release", "generate-security-metadata"),
        ("calunga-push-to-pulp-lightwell", "generate-py-osv"),
    ],
)
def test_pipeline_forwards_optional_osidb_proxy(pipeline, consumer):
    """The generator must receive the proxy value extracted from release data."""
    path = CATALOG / "pipelines" / "managed" / pipeline / f"{pipeline}.yaml"
    tasks = yaml.safe_load(path.read_text())["spec"]["tasks"]
    collector = next(task for task in tasks if task["name"] == "collect-task-params")
    extraction = json.loads(
        next(
            param["value"]
            for param in collector["params"]
            if param["name"] == "keysToExtract"
        )
    )
    proxy = next(item for item in extraction if item["key"] == ".osidb.proxy")
    assert proxy["default"] == ""
    assert len({item["resultIndex"] for item in extraction}) == len(extraction)

    generator = next(task for task in tasks if task["name"] == consumer)
    value = next(
        param["value"]
        for param in generator["params"]
        if param["name"] == "OSIDB_PROXY"
    )
    assert (
        value
        == f"$(tasks.collect-task-params.results.extractedValues[{proxy['resultIndex']}])"
    )


def test_python_task_passes_proxy_only_to_slan_cuan():
    """An optional OSIDB proxy must not change the routing of other steps."""
    path = CATALOG / "tasks" / "managed" / "generate-py-osv" / "generate-py-osv.yaml"
    spec = yaml.safe_load(path.read_text())["spec"]
    proxy = next(param for param in spec["params"] if param["name"] == "OSIDB_PROXY")
    assert proxy["type"] == "string"
    assert proxy["default"] == ""
    assert all(
        env["name"] != "SLAN_CUAN_OSIDB_PROXY"
        for env in spec["stepTemplate"].get("env", [])
    )

    for step in spec["steps"]:
        env = {item["name"]: item.get("value") for item in step.get("env", [])}
        if step["name"] == "generate":
            assert step["command"] == ["slan-cuan"]
            assert env["SLAN_CUAN_OSIDB_PROXY"] == "$(params.OSIDB_PROXY)"
            assert "HTTPS_PROXY" not in env
        else:
            assert "SLAN_CUAN_OSIDB_PROXY" not in env
