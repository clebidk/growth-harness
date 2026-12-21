from growth_harness.cli import main
from growth_harness.paths import fixtures_dir


def test_cli_schema_and_lint_and_evals():
    fixture = fixtures_dir() / "synthetic" / "cedar-and-steam"
    assert main(["schema-check"]) == 0
    assert main(["contracts-check"]) == 0
    assert (
        main(
            [
                "prompt-lint",
                str(fixture / "prompt_set.v1.json"),
                "--brand",
                str(fixture / "brand.json"),
            ]
        )
        == 0
    )
    assert main(["evals"]) == 0
    assert (
        main(
            [
                "evidence-check",
                "--fixes",
                str(fixture / "fixes.json"),
                "--facts",
                str(fixture / "facts.json"),
            ]
        )
        == 0
    )
