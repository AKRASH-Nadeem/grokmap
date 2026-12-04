"""0.8.0 ledger integrity: malformed records, legacy methods, scores, identities, context keys."""

import json

import pytest

from grokmap.cli import main
from grokmap.ledger import ledger_path, load_ledger


def _write_ledger(repo, *records):
    p = ledger_path(repo.root)
    p.parent.mkdir(exist_ok=True)
    p.write_text("".join((r if isinstance(r, str) else json.dumps(r)) + "\n" for r in records), encoding="utf-8")


GOOD = {
    "v": 1,
    "path": "src/ai.py",
    "who": "a@x.io",
    "score": 1,
    "method": "quiz",
    "at": "2026-02-01T00:00:00Z",
    "lines": "abcdef12",
}


@pytest.mark.parametrize("at", ["2026-01-01T00:00:00", 5, None, [], "yesterday"])
def test_bad_or_naive_times_never_crash(mixed_repo, at, capsys):
    _write_ledger(mixed_repo, {**GOOD, "at": at}, GOOD)
    recs = load_ledger(mixed_repo.root)
    if at == "2026-01-01T00:00:00":  # naive: taken as UTC, kept
        assert len(recs) == 2 and recs[0].at.tzinfo is not None
    else:
        assert len(recs) == 1
        assert "malformed" in capsys.readouterr().err
    assert main(["-C", str(mixed_repo.root), "status", "--json"]) == 0
    assert main(["-C", str(mixed_repo.root), "progress", "--json"]) == 0


@pytest.mark.parametrize("score", ["NaN", "Infinity", "-0.1", "1.5", '"high"'])
def test_impossible_scores_are_skipped(mixed_repo, score):
    bad = json.dumps({**GOOD, "score": 0}).replace('"score": 0', f'"score": {score}')
    _write_ledger(mixed_repo, bad, GOOD)
    assert len(load_ledger(mixed_repo.root, warn=False)) == 1


def test_non_object_lines_and_bad_types_are_skipped(mixed_repo):
    _write_ledger(mixed_repo, "[1, 2]", '"text"', {**GOOD, "path": 5}, {**GOOD, "lines": 7}, "{not json", GOOD)
    assert len(load_ledger(mixed_repo.root, warn=False)) == 1


def test_duplicate_records_from_union_merges_count_once(mixed_repo):
    _write_ledger(mixed_repo, GOOD, GOOD, {**GOOD, "who": "b@x.io"})
    assert len(load_ledger(mixed_repo.root)) == 2


def test_wrote_is_gone_and_old_wrote_records_count_as_review(mixed_repo, capsys):
    with pytest.raises(SystemExit):
        main(["-C", str(mixed_repo.root), "mark", "src/ai.py", "--score", "0.1", "--method", "wrote"])
    capsys.readouterr()
    _write_ledger(mixed_repo, {**GOOD, "method": "wrote", "score": 0.1})
    (rec,) = load_ledger(mixed_repo.root)
    assert rec.method == "review"
