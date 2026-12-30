"""Shared fixtures. No ROM is stored here: tests that need one are skipped without it.

Put unheadered USA 1.0 and USA 1.1 (Rev 1) ROMs next to the repository or in it,
or set MYSTICFORGE_ROM to one path or several separated by semicolons. Every test
that needs a ROM runs once per version; -k "1.0" or -k "1.1" picks one. Settings, projects and recovery files all go to a
temporary folder, never to the user's own Documents or AppData.
"""
import hashlib
import os
import shutil
import sys
import tempfile
from pathlib import Path

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO/'src'))

import pytest
from PySide6.QtCore import QEvent, QPointF, QSettings, Qt
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox

from ffmq_editor.rom import Rom
from ffmq_editor.versions import RELEASES, USA_10, USA_11


def find_rom(release):
    named = os.environ.get('MYSTICFORGE_ROM')
    folders = (REPO, REPO.parent)
    candidates = [Path(p) for p in named.split(';')] if named else [p for f in folders for pattern in ('*.sfc', '*.smc') for p in f.glob(pattern)]
    for path in candidates:
        if path.is_file() and path.stat().st_size == 0x80000 and hashlib.sha256(path.read_bytes()).hexdigest() == release.sha256:
            return path
    return None


def rom_or_skip(release):
    path = find_rom(release)
    if path is None:
        pytest.skip(f'needs the {release.name} ROM; see tests/conftest.py')
    return path


@pytest.fixture(scope='session', params=RELEASES, ids=lambda r: r.name.split()[1])
def rom_path(request):
    return rom_or_skip(request.param)


@pytest.fixture(scope='session')
def usa_10():
    return Rom(rom_or_skip(USA_10))


@pytest.fixture(scope='session')
def usa_11():
    return Rom(rom_or_skip(USA_11))


@pytest.fixture(scope='session')
def base_rom(rom_path):
    return Rom(rom_path)


@pytest.fixture
def folder():
    # Not tmp_path: pytest's shared per-user folder can belong to an elevated run.
    path = Path(tempfile.mkdtemp(prefix='mysticforge-test-'))
    yield path
    shutil.rmtree(path, ignore_errors=True)


@pytest.fixture
def project(base_rom):
    from ffmq_editor.project import Project
    return Project(base_rom)


@pytest.fixture
def expanded(project):
    project.expanded = True
    return project


@pytest.fixture(scope='session')
def qapp():
    from ffmq_editor.app import configure_app
    app = QApplication.instance() or QApplication([])
    configure_app(app)
    return app


class Messages(list):
    """Records message boxes instead of showing them."""
    answer = QMessageBox.StandardButton.Yes


@pytest.fixture
def messages(monkeypatch):
    log = Messages()

    def box(kind):
        def show(*args, **_):
            log.append((kind, str(args[2]) if len(args) > 2 else ''))
            return log.answer
        return staticmethod(show)
    for kind in ('question', 'warning', 'information', 'critical', 'about'):
        monkeypatch.setattr(QMessageBox, kind, box(kind))
    return log


@pytest.fixture
def uncaught(monkeypatch):
    """Errors raised inside Qt callbacks. Checked when the test ends."""
    errors = []
    monkeypatch.setattr(sys, 'excepthook', lambda kind, value, tb: errors.append(f'{kind.__name__}: {value}'))
    yield errors
    assert not errors


@pytest.fixture
def make_window(qapp, base_rom, folder, messages, uncaught, monkeypatch):
    import ffmq_editor.app as app
    import ffmq_editor.paths as paths
    import ffmq_editor.session as session
    ini = str(folder/'settings.ini')
    monkeypatch.setattr(session, 'settings', lambda: QSettings(ini, QSettings.Format.IniFormat))
    for module in (paths, app):
        monkeypatch.setattr(module, 'user_directory', lambda: folder)
        monkeypatch.setattr(module, 'recovery_directory', lambda: folder)
    windows = []

    def make(area=0, expanded=False):
        window = app.MainWindow(base_rom)
        window.autosave_timer.stop()
        window.resize(1450, 950)
        window.show()
        if expanded:
            from ffmq_editor.expansion_editor import set_expansion
            set_expansion(window, True)
        if area:
            window.select_area(area)
        window.stack.setClean()
        qapp.processEvents()
        windows.append(window)
        return window
    yield make
    for window in windows:
        window.stack.setClean()
        window.budget_timer.stop()
        window.close()
        window.deleteLater()
    qapp.processEvents()


class Mouse:
    """Drives the map canvas in map cells, including cells outside the map."""
    def __init__(self, app, window):
        self.app, self.window = app, window

    def send(self, kind, x, y, button=Qt.MouseButton.LeftButton):
        canvas = self.window.canvas
        view = canvas.viewport()
        position = canvas.mapFromScene(QPointF(x*16+8, y*16+8))
        moving = kind == QEvent.Type.MouseMove
        held = Qt.MouseButton.NoButton if kind == QEvent.Type.MouseButtonRelease else button
        self.app.sendEvent(view, QMouseEvent(kind, QPointF(position), QPointF(view.mapToGlobal(position)),
                                             Qt.MouseButton.NoButton if moving else button, held, Qt.KeyboardModifier.NoModifier))
        self.app.processEvents()

    def press(self, x, y, **k): self.send(QEvent.Type.MouseButtonPress, x, y, **k)
    def move(self, x, y, **k): self.send(QEvent.Type.MouseMove, x, y, **k)
    def release(self, x, y, **k): self.send(QEvent.Type.MouseButtonRelease, x, y, **k)

    def drag(self, *points):
        self.press(*points[0])
        for point in points[1:]:
            self.move(*point)
        self.release(*points[-1])


@pytest.fixture
def mouse(qapp):
    return lambda window: Mouse(qapp, window)


@pytest.fixture
def save_as(monkeypatch):
    """Answers the next save or open dialog with this path."""
    def answer(path):
        for name in ('getSaveFileName', 'getOpenFileName'):
            monkeypatch.setattr(QFileDialog, name, staticmethod(lambda *a, **k: (str(path), '')))
    return answer
