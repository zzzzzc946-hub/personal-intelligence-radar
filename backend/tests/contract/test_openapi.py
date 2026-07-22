from pir.core.settings import Settings
from pir.main import create_app


def test_openapi_has_stable_title_version_and_health_operation() -> None:
    schema = create_app(Settings(_env_file=None)).openapi()

    assert schema["info"]["title"] == "Personal Intelligence Radar API"
    assert schema["info"]["version"] == "0.1.1"
    assert schema["paths"]["/api/v1/health"]["get"]["operationId"] == "get_health"
    assert schema["paths"]["/api/v1/setup/catalog"]["get"]["operationId"] == "get_setup_catalog"
    assert schema["paths"]["/api/v1/setup/state"]["get"]["operationId"] == "get_setup_state"
    assert schema["paths"]["/api/v1/setup/bootstrap"]["post"]["operationId"] == "bootstrap_setup"
    assert (
        schema["paths"]["/api/v1/trends/free-feeds/jobs/{job_id}"]["get"]["operationId"]
        == "get_free_feed_job"
    )
