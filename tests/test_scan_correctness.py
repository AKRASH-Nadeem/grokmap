"""0.8.0 scan correctness: excludes, config validation, cache vs history, shallow clones, briefs."""

import json

import pytest

from grokmap.cli import main
from grokmap.config import Config, ConfigError, load_config


@pytest.mark.parametrize(
    "path",
    ["src/app/build/compiler.py", "lib/vendor/x.py", "pkg/out/emit.go", "src/coverage/report.py", "src/target/aim.py"],
)
def test_nested_folders_named_like_build_output_are_scanned(path):
    assert Config().is_included(path)


@pytest.mark.parametrize(
    "path", ["build/x.py", "web/node_modules/a.js", "a/b/__pycache__/c.py", ".gitattributes", "sub/.gitmodules"]
)
def test_real_build_output_and_dependencies_are_excluded(path):
    assert not Config().is_included(path)


def test_status_reports_excluded_and_minified_files(mixed_repo, capsys):
    mixed_repo.write("dist/bundle.js", "x=1\n")
    mixed_repo.write("src/app.min2.js", ("a" * 900 + "\n") * 3)
    mixed_repo.commit("more")
    assert main(["-C", str(mixed_repo.root), "status", "--json"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["excluded_files"] >= 2  # package-lock.json, dist/bundle.js
    assert out["skipped_files"] >= 2 and "src/app.min2.js" not in out["files"]
    assert main(["-C", str(mixed_repo.root), "status"]) == 0
    assert "Not scanned" in capsys.readouterr().out


@pytest.mark.parametrize(
    "toml,err",
    [
        ("pass_score = 70", None),
        ("pass_score = 1.5", "pass_score"),
        ("decay_days = -3", "decay_days"),
        ("decay_days = 0", None),
        ("max_debt = 140", "max_debt"),
        ("exclude = 'docs'", "list of strings"),
        ("ignore_commits = ['not-a-sha']", "ignore_commits"),
        ("pass_scor = 0.7", "unknown setting"),
        ("[grokmap.ai_patterns]\nbad = '(unclosed'", "regular expression"),
    ],
)
def test_config_values_are_validated_when_read(repo, toml, err):
    (repo.root / ".grokmap.toml").write_text(f"[grokmap]\n{toml}\n")
    if err is None:
        load_config(repo.root)
    else:
        with pytest.raises(ConfigError, match=err):
            load_config(repo.root)


def test_bad_config_is_a_clear_cli_error(mixed_repo, capsys):
    (mixed_repo.root / ".grokmap.toml").write_text("[grokmap]\ndecay_days = -3\n")
    assert main(["-C", str(mixed_repo.root), "status"]) == 2
    assert "bad configuration: decay_days" in capsys.readouterr().err


def test_config_set_allows_decay_days_zero(mixed_repo):
    assert main(["-C", str(mixed_repo.root), "config", "set", "decay_days", "0"]) == 0
    assert load_config(mixed_repo.root).decay_days == 0
