import tomllib
from pathlib import Path


def test_public_docs_have_no_private_absolute_paths() -> None:
    documents = [Path("README.md"), Path("CONTRIBUTING.md"), Path("SECURITY.md")]
    assert all("/Users/" not in document.read_text(encoding="utf-8") for document in documents)


def test_repository_has_required_public_templates() -> None:
    assert Path(".github/ISSUE_TEMPLATE/bug_report.yml").is_file()
    assert Path(".github/ISSUE_TEMPLATE/feature_request.yml").is_file()
    assert Path(".github/pull_request_template.md").is_file()


def test_sdist_does_not_reinclude_all_frontend_artifacts() -> None:
    config = tomllib.loads(Path("pyproject.toml").read_text(encoding="utf-8"))
    sdist = config["tool"]["hatch"]["build"]["targets"]["sdist"]

    assert "/frontend/**" not in sdist.get("artifacts", [])
