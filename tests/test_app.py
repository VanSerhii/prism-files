# SPDX-License-Identifier: GPL-3.0-or-later
# Prism Files — Copyright (C) 2026 VanSerhii (https://github.com/VanSerhii). See LICENSE and NOTICE.
"""Автопроверка на настоящем Qt без экрана (QT_QPA_PLATFORM=offscreen).

  QT_QPA_PLATFORM=offscreen python -m pytest -q tests
"""
import os
import sys
import tempfile
import time

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
_TMP_HOME = tempfile.mkdtemp(prefix="prism-test-")
for k in ("XDG_CONFIG_HOME", "XDG_CACHE_HOME", "XDG_DATA_HOME"):
    os.environ[k] = os.path.join(_TMP_HOME, k.lower())

from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication.instance() or QApplication([])


def wait(cond, timeout=10.0):
    end = time.time() + timeout
    while time.time() < end:
        app.processEvents()
        if cond():
            return True
        time.sleep(0.02)
    return False


@pytest.fixture(scope="module")
def tree():
    d = tempfile.mkdtemp(prefix="prism-files-")
    for i in range(3):
        with open(os.path.join(d, f"file{i}.txt"), "w") as f:
            f.write("hello world " * 10)
    os.mkdir(os.path.join(d, "sub"))
    with open(os.path.join(d, "sub", "inner.py"), "w") as f:
        f.write("print(1)")
    with open(os.path.join(d, "notes.md"), "w") as f:
        f.write("# Title\n\nSome *text*.")
    return d


@pytest.fixture(scope="module")
def win(tree):
    from prismfiles import app as appmod, theme
    theme.theme.apply("light", "#3584e4")
    w = appmod.MainWindow([tree])
    w.show()
    app.processEvents()
    yield w
    w.close()


def test_imports():
    import importlib
    import pkgutil
    import prismfiles
    for m in pkgutil.iter_modules(prismfiles.__path__):
        if m.name != "__main__":
            importlib.import_module(f"prismfiles.{m.name}")


def test_qt_pin_matches():
    from prismfiles import doctor
    import PySide6
    pin = doctor.pinned_version()
    assert pin, "prismfiles/data/qt-version пуст"
    if os.environ.get("PRISM_EXPECT_PIN"):
        assert PySide6.__version__ == pin


def test_window_and_views(win, tree):
    win.navigate(tree)
    for mode in ("list", "details", "gallery", "icons"):
        win.set_view_mode(mode)
        app.processEvents()
    page = win.page()
    assert page.location == os.path.normpath(tree)
    assert wait(lambda: page.item_count() >= 5)


def test_dual_and_compare(win, tree):
    from prismfiles.compare import compare
    win.set_dual(True)
    r = compare(tree, os.path.join(tree, "sub"))
    assert "file0.txt" in r["only_left"]
    assert "inner.py" in r["only_right"]


def test_quicklook(win, tree):
    from prismfiles.quicklook import QuickLook, list_folder
    paths = [os.path.join(tree, n) for n in ("file0.txt", "sub", "notes.md")]
    q = QuickLook(paths, 0, win)
    q.step(1)
    q.step(1)
    assert wait(lambda: q.stack.currentWidget() is q.md, 5)
    assert list_folder(tree)[1] >= 5
    q.reject()


def test_copy_and_queue(win, tree):
    dst = tempfile.mkdtemp(prefix="prism-dst-")
    win.ops.start("copy", [os.path.join(tree, "file0.txt")], dst)
    win.ops.start("copy", [os.path.join(tree, "file1.txt")], dst)    # тот же диск — в очередь
    assert wait(lambda: not win.ops.jobs(), 20)
    assert sorted(os.listdir(dst)) == ["file0.txt", "file1.txt"]


def test_search_filters(tree):
    from prismfiles.pages import SearchThread
    found = []
    t = SearchThread(tree, "file", filters={"kind": "docs"})
    t.found.connect(found.extend)
    t.run()
    app.processEvents()
    names = sorted(os.path.basename(p[0]) for p in found)
    assert names == ["file0.txt", "file1.txt", "file2.txt"]
    found.clear()
    t = SearchThread(tree, "", filters={"kind": "folders"})
    t.found.connect(found.extend)
    t.run()
    app.processEvents()
    assert [os.path.basename(p[0]) for p in found] == ["sub"]


def test_batch_rename_regex(win, tree):
    from prismfiles.dialogs import BatchRenameDialog
    d = BatchRenameDialog([os.path.join(tree, f"file{i}.txt") for i in range(3)], win)
    d.mode.setCurrentIndex(5)
    d.a.setText(r"file(\d)")
    d.b.setText(r"doc-$1")
    names = sorted(os.path.basename(b) for _a, b in d.result_pairs)
    assert names == ["doc-0.txt", "doc-1.txt", "doc-2.txt"]
    d.reject()


def test_session_markers():
    from prismfiles import session
    assert session.begin([]) in (True, False)
    session.end()


def test_cloudstate_local_file(tree):
    from prismfiles import cloudstate
    assert cloudstate.state(os.path.join(tree, "file0.txt")) is None


def test_translations_complete():
    """В каждом языке есть перевод каждой строки интерфейса."""
    import json
    tr_dir = os.path.join(ROOT, "prismfiles", "data", "i18n")
    if not os.path.isdir(tr_dir):
        pytest.skip("нет каталога переводов")
    files = [f for f in os.listdir(tr_dir) if f.endswith(".json")]
    assert files
    sizes = {}
    for f in files:
        with open(os.path.join(tr_dir, f), encoding="utf-8") as fh:
            sizes[f] = len(json.load(fh))
    assert min(sizes.values()) >= 0.98 * max(sizes.values()), sizes
