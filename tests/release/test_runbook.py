from pathlib import Path


def test_release_runbook_contains_required_verification_gates() -> None:
    runbook_path = Path("docs/runbooks/local-release.md")
    assert runbook_path.exists(), "docs/runbooks/local-release.md must exist"
    text = runbook_path.read_text(encoding="utf-8")
    for marker in (
        "git rev-parse HEAD",
        "uv run pytest -q",
        "uv run ruff check .",
        "uv run mypy src",
        "uv run fincrime seed-alert-cases",
        "tests/api/test_e2e_endpoints.py",
        "docker compose -f infra/docker-compose.yml --profile app config",
        "ReleaseManifest",
    ):
        assert marker in text, f"Missing required gate marker '{marker}' in local release runbook"
