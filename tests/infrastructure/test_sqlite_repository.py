from collections.abc import Iterator
from pathlib import Path

import numpy as np
import pytest

from app.domain.embedding import l2_normalize
from app.domain.errors import IdentityAlreadyExists
from app.domain.models import Identity
from app.infrastructure.sqlite_repository import SqliteEmbeddingRepository


def _identity(identity_id: str, vec: list[float], shots: int = 2) -> Identity:
    return Identity(identity_id, l2_normalize(np.array(vec)), shots)


@pytest.fixture
def repo(tmp_path: Path) -> Iterator[SqliteEmbeddingRepository]:
    r = SqliteEmbeddingRepository(tmp_path / "e.sqlite3")
    yield r
    r.close()


def test_add_then_get_roundtrips_embedding_and_shots(repo: SqliteEmbeddingRepository) -> None:
    repo.add(_identity("alice", [1, 2, 3], shots=4))
    got = repo.get("alice")
    assert got is not None and got.shots == 4
    assert got.embedding.dtype == np.float32
    assert np.allclose(got.embedding, l2_normalize(np.array([1, 2, 3])))


def test_get_missing_returns_none(repo: SqliteEmbeddingRepository) -> None:
    assert repo.get("nobody") is None


def test_add_duplicate_raises_conflict_and_keeps_original(repo: SqliteEmbeddingRepository) -> None:
    repo.add(_identity("alice", [1, 0]))
    with pytest.raises(IdentityAlreadyExists):
        repo.add(_identity("alice", [0, 1]))
    stored = repo.get("alice")
    assert stored is not None and np.allclose(stored.embedding, [1, 0])


def test_delete_reports_whether_a_row_was_removed(repo: SqliteEmbeddingRepository) -> None:
    repo.add(_identity("alice", [1, 0]))
    assert repo.delete("alice") is True
    assert repo.delete("alice") is False
    assert repo.get("alice") is None


def test_snapshot_rows_align_with_ids_and_follow_writes(repo: SqliteEmbeddingRepository) -> None:
    assert repo.snapshot()[0] == []
    repo.add(_identity("b", [0, 1]))
    repo.add(_identity("a", [1, 0]))
    ids, matrix = repo.snapshot()
    assert ids == ["a", "b"] and matrix.shape == (2, 2)
    assert np.allclose(matrix, [[1, 0], [0, 1]])
    repo.delete("a")
    ids, matrix = repo.snapshot()
    assert ids == ["b"] and matrix.shape == (1, 2)


def test_snapshot_sees_writes_from_another_connection(tmp_path: Path) -> None:
    path = tmp_path / "shared.sqlite3"
    a, b = SqliteEmbeddingRepository(path), SqliteEmbeddingRepository(path)
    try:
        assert a.snapshot()[0] == []  # primes a's cache
        b.add(_identity("alice", [1, 0]))
        assert a.snapshot()[0] == ["alice"]
    finally:
        a.close()
        b.close()


def test_data_persists_across_reopen(tmp_path: Path) -> None:
    path = tmp_path / "p.sqlite3"
    first = SqliteEmbeddingRepository(path)
    first.add(_identity("alice", [1, 0]))
    first.close()
    second = SqliteEmbeddingRepository(path)
    try:
        assert second.get("alice") is not None
    finally:
        second.close()
