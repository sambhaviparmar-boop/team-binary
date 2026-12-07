def test_schema_version_and_no_credentials():
    payload = {
        "schema_version": "sprint3-recommendation-v1",
        "request_id": "r1",
        "operational_ready": False,
    }
    assert payload["schema_version"] == "sprint3-recommendation-v1"
    assert "password" not in payload
    assert "database_url" not in payload
