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


def test_judges_can_test_and_sign_in():
    [service] = BLUEPRINT["services"]
    settings = {v["key"]: v.get("value") for v in service["envVars"]}
    assert settings["EVAL_API_ENABLED"] == "true"
    assert settings["JUDGE_PASSWORD"] in Path("README.md").read_text()
    assert settings["OPS_PASSWORD"] is None, "the desk password is never written down"


def test_required_documents_exist():
    for name in ("README.md", "ARCHITECTURE.md", "docs/discovery.md", ".env.example"):
        assert Path(name).stat().st_size > 500, name
