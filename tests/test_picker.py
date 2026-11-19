import sys
import time
import types
from pathlib import Path


def test_native_folder_picker_publishes_selection(client, monkeypatch, tmp_path: Path):
    class FakeRoot:
        def withdraw(self):
            pass

        def attributes(self, *_args):
            pass

        def destroy(self):
            pass

    dialogs = types.ModuleType("tkinter.filedialog")
    dialogs.askdirectory = lambda **_kwargs: str(tmp_path)
    tkinter = types.ModuleType("tkinter")
    tkinter.Tk = FakeRoot
    tkinter.filedialog = dialogs
    monkeypatch.setitem(sys.modules, "tkinter", tkinter)
    monkeypatch.setitem(sys.modules, "tkinter.filedialog", dialogs)

    started = client.post("/api/picker")
    assert started.status_code == 200
    picker_id = started.json()["picker_id"]
    for _ in range(50):
        state = client.get(f"/api/picker/{picker_id}").json()
        if state["status"] != "opening":
            break
        time.sleep(0.01)
    assert state == {"status": "selected", "directory": str(tmp_path)}
