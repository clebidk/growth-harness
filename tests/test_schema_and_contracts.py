from growth_harness.contracts import check_contracts
from growth_harness.schema import SCHEMA_FILES, check_all_schemas, validate_instance


def test_all_schemas_load():
    assert check_all_schemas() == []
    assert "brand" in SCHEMA_FILES
    assert "business_config" in SCHEMA_FILES


def test_fixtures_match_schemas(brand, prompt_set, config, facts, fixes):
    assert validate_instance("brand", brand) == []
    assert validate_instance("prompt_set", prompt_set) == []
    assert validate_instance("business_config", config) == []
    for fact in facts:
        assert validate_instance("fact", fact) == []
    for fix in fixes:
        assert validate_instance("fix", fix) == []


def test_contracts_complete():
    result = check_contracts()
    assert result.ok, result.errors
