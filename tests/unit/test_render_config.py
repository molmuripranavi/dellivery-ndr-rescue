"""The Render configuration must stay free of charge."""

from pathlib import Path

import yaml

BLUEPRINT = yaml.safe_load(Path("render.yaml").read_text())


def test_creates_one_free_web_service_and_nothing_else():
    assert list(BLUEPRINT) == ["services"]
    [service] = BLUEPRINT["services"]
    assert (service["type"], service["plan"]) == ("web", "free")
    assert not {"disk", "scaling", "numInstances", "preDeployCommand"} & service.keys()


def test_database_url_is_entered_by_hand():
    [service] = BLUEPRINT["services"]
    [database] = [v for v in service["envVars"] if v["key"] == "DATABASE_URL"]
    assert database == {"key": "DATABASE_URL", "sync": False}
