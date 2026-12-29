"""Alert state persistence: atomic writes and corruption handling."""

import json

import pytest

from src.errors import StateError, ValidationError
from src.state import STATE_VERSION, StateStore


class TestStateStore:
    def test_missing_file_gives_fresh_state(self, tmp_path):
        store = StateStore(tmp_path / "state.json")
        state = store.load()
        assert state["version"] == STATE_VERSION
        assert state["engine"] == {}
        assert state["runs"] == 0

    def test_round_trip(self, tmp_path):
        path = tmp_path / "state.json"
        store = StateStore(path)
        state = store.fresh()
        state["engine"] = {"cpu:gt:90": {"active": True, "consecutive": 2}}
        store.save(state)
        loaded = StateStore(path).load()
        assert loaded["engine"]["cpu:gt:90"]["active"] is True

    def test_save_creates_parent_directories(self, tmp_path):
        path = tmp_path / "nested" / "dir" / "state.json"
        store = StateStore(path)
        store.save(store.fresh())
        assert path.exists()

    def test_save_is_atomic_no_temp_leftovers(self, tmp_path):
        path = tmp_path / "state.json"
        StateStore(path).save(StateStore.fresh())
        leftovers = [p for p in tmp_path.iterdir() if p.suffix == ".tmp"]
        assert leftovers == []
        assert json.loads(path.read_text(encoding="utf-8"))["version"] == STATE_VERSION

    def test_corrupt_json_raises_state_error(self, tmp_path):
        path = tmp_path / "state.json"
        path.write_text("{ truncated", encoding="utf-8")
        with pytest.raises(StateError, match="corrupt"):
            StateStore(path).load()

    def test_wrong_version_raises(self, tmp_path):
        path = tmp_path / "state.json"
        path.write_text('{"version": 99, "engine": {}}', encoding="utf-8")
        with pytest.raises(StateError, match="unsupported format"):
            StateStore(path).load()

    def test_missing_engine_section_raises(self, tmp_path):
        path = tmp_path / "state.json"
        path.write_text('{"version": 1}', encoding="utf-8")
        with pytest.raises(StateError, match="engine"):
            StateStore(path).load()

    def test_empty_file_is_fresh_state(self, tmp_path):
        path = tmp_path / "state.json"
        path.write_text("", encoding="utf-8")
        assert StateStore(path).load()["runs"] == 0

    def test_update_increments_runs(self, tmp_path):
        store = StateStore(tmp_path / "state.json")

        def bump(state):
            state["runs"] = state.get("runs", 0) + 1

        store.update(bump)
        store.update(bump)
        assert store.load()["runs"] == 2

    def test_rejects_empty_path(self):
        with pytest.raises(ValidationError):
            StateStore("   ")

    def test_rejects_non_mapping_save(self, tmp_path):
        store = StateStore(tmp_path / "state.json")
        with pytest.raises(ValidationError):
            store.save(["not", "a", "mapping"])
