"""Welcome actions and restoration of the last saved project."""
from pathlib import Path
from PySide6.QtWidgets import QApplication,QMainWindow,QWidget,QHBoxLayout,QVBoxLayout,QLabel,QPushButton,QFileDialog,QMessageBox
from .panels import Note,hint
from .ui_kit import M,XL,mark,set_margins
from .project import too_new
from .paths import application_dir,user_directory
from .rom import Rom
from .session import last_session,remember_project,remember_rom,remembered_rom
from .versions import RELEASES,release_of

ROM_NAMES=('Final Fantasy - Mystic Quest (USA).sfc','Final Fantasy - Mystic Quest (USA) (Rev 1).sfc')

def file_release(path):
    from hashlib import sha256
    try:return release_of(sha256(Path(path).read_bytes()).hexdigest())
    except OSError:return None

def ask_rom(parent,release=None):
    wanted=release.name if release else ' or '.join(r.name for r in RELEASES)
    name,_=QFileDialog.getOpenFileName(parent,f'Select original unheadered {wanted} ROM',str(application_dir()),'SNES ROM (*.sfc *.smc)')
    return Path(name) if name else None

def rom_for(parent,release,*candidates):
    """A ROM of this version: one that was used before, or the one the user picks."""
    for candidate in (*candidates,remembered_rom(release),*(application_dir()/name for name in ROM_NAMES)):
        if candidate and file_release(candidate) is release:return Path(candidate)
    return ask_rom(parent,release)

def open_editor(path,project_path=None,recovery=False):
    """A new editor window for a ROM, with a project if one is given."""
    from .app import MainWindow
    from .project import Project
    rom=Rom(path);project=Project.load(rom,project_path) if project_path else None
    editor=MainWindow(rom)
    try:
        if project is not None:
            editor.project=project;editor.area_id=project.area_id;editor.stack.clear()
            if recovery:project.path=None;editor.stack.resetClean()
            editor.select_area(project.area_id);editor.preset.setCurrentText('Custom');editor.refresh();editor.fit_views()
        editor.show();remember_rom(rom)
        if project is not None and not recovery:remember_project(project)
    except Exception:
        editor.stack.setClean();editor.close();editor.deleteLater();raise
    return editor

def replace_editor(window,path,project_path=None,recovery=False):
    """Move to another ROM. The window with the old one stays if this fails."""
    editor=open_editor(path,project_path,recovery)
    app=QApplication.instance();app.editor=editor   # Qt windows close when nothing refers to them.
    window.stack.setClean();window.close();window.deleteLater()
    return editor

class WelcomeWindow(QMainWindow):
    def __init__(self,rom_path=None):
        super().__init__();self.editor=None;self.rom_path=rom_path;self.setWindowTitle('MysticForge');self.setProperty('tidy',False);self.resize(760,480);self.setMinimumSize(480,360)
        root=QWidget();self.setCentralWidget(root);outer=set_margins(QHBoxLayout(root),XL,0);outer.addStretch(1);box=set_margins(QVBoxLayout(),0,M);outer.addLayout(box);outer.addStretch(1);box.addStretch(1)
        text=QLabel('Open a project, or start a new one from your Final Fantasy Mystic Quest ROM.');text.setWordWrap(True);text.setFixedWidth(360);box.addWidget(text)
        box.addWidget(hint('The ROM itself is never changed. You export a copy of it.'));box.addSpacing(M)
        self.resume_button=QPushButton('Continue last project');self.resume_button.clicked.connect(self.resume);box.addWidget(self.resume_button)
        project,_=last_session();self.resume_button.setVisible(bool(project));self.resume_button.setToolTip(project)
        self.open_button=QPushButton('New project…');self.open_button.clicked.connect(self.new_project);box.addWidget(self.open_button)
        self.project_button=QPushButton('Open project…');self.project_button.clicked.connect(self.open_project);box.addWidget(self.project_button)
        first=self.resume_button if project else self.open_button;mark(first,primary=True);first.setDefault(True);first.setFocus()
        self.status=Note();box.addWidget(self.status);box.addStretch(1)
    def start(self):
        if self.rom_path:self.load_rom(Path(self.rom_path));return
        project,rom=last_session()
        if project and (problem:=too_new(project)):
            # Another copy of the editor shares the remembered project. Start as if there were none.
            self.resume_button.hide();mark(self.resume_button,primary=False);self.resume_button.setDefault(False)
            mark(self.open_button,primary=True);self.open_button.setDefault(True);self.open_button.setFocus()
            self.status.setText(f'Your last project, {Path(project).name}, was not opened. {problem}');return
        if project and rom:
            if Path(project).is_file() and Path(rom).is_file():self.load_rom(Path(rom),Path(project));return
            self.status.setText('Your last project or its original ROM has moved. Choose Continue last project to locate it, or open another one.')
    def find_rom(self):
        _,remembered=last_session()
        for candidate in (self.rom_path,remembered,*map(remembered_rom,RELEASES),*(application_dir()/name for name in ROM_NAMES)):
            if candidate and file_release(candidate):return Path(candidate)
        return self.choose_rom_path()
    def choose_rom_path(self):
        path=ask_rom(self)
        if path:return path
        self.status.setText('No ROM selected. Your project has not been changed.');return None
    def choose_rom(self):
        path=self.choose_rom_path()
        if path:self.load_rom(path)
    def new_project(self):
        path=self.find_rom()
        if path:self.load_rom(path)
    def open_project(self):
        name,_=QFileDialog.getOpenFileName(self,'Open project',str(user_directory()),'FFMQ project (*.json)')
        if not name:return
        path=self.project_rom(name)
        if path:self.load_rom(path,Path(name))
    def project_rom(self,name,*candidates):
        from .project import project_release
        release=project_release(name)
        if release is None:return self.find_rom()   # Loading says what is wrong with the file.
        path=rom_for(self,release,*candidates,self.rom_path)
        if path is None:self.status.setText('No ROM selected. Your project has not been changed.')
        return path
    def resume(self):
        project,rom=last_session()
        if not project or not Path(project).is_file():self.open_project();return
        path=self.project_rom(project,rom)
        if path:self.load_rom(path,Path(project))
    def load_rom(self,path,project_path=None):
        self.open_button.setEnabled(False);self.status.setText('Loading project…' if project_path else 'Loading ROM…')
        editor=None
        try:
            self.editor=editor=open_editor(path,project_path)
            self.close()
            if project_path is None:
                from .expansion_editor import show_expansion
                show_expansion(editor,startup=True)
        except Exception as error:
            if editor is not None:editor.stack.setClean();editor.close();editor.deleteLater()
            self.editor=None
            self.status.setText('Could not open saved work. Open another project, or start a new one.')
            QMessageBox.warning(self,'Could not open project' if project_path else 'Could not open ROM',str(error))
        finally:self.open_button.setEnabled(True)
