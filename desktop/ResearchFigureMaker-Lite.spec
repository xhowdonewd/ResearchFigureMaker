# PyInstaller onedir build for the QWidget-based desktop application.
from pathlib import Path
import sys
bz2 = Path(sys.prefix, "Library", "bin", "libbz2.dll")
a = Analysis(['desktop_entry.py'], binaries=[(str(bz2), '.')] if bz2.exists() else [],
             excludes=['PySide6.QtNetwork', 'PySide6.QtQml', 'PySide6.QtQuick',
             'PySide6.QtPdf', 'PySide6.QtOpenGL'], optimize=1)
def needed(entry):
    name = entry[0].replace('\\','/').lower()
    if not name.startswith('pyside6/'):
        return True
    if '/translations/' in name:
        return name.endswith(('qtbase_zh_cn.qm','qtbase_zh_tw.qm','qtbase_en.qm'))
    if '/plugins/' in name:
        return name.endswith(('/qwindows.dll','/qoffscreen.dll','/qjpeg.dll','/qgif.dll','/qico.dll',
                              '/qtiff.dll','/qwebp.dll','/qsvg.dll','/qsvgicon.dll','/qmodernwindowsstyle.dll'))
    return not name.split('/')[-1].startswith(('opengl32sw.', 'qt6qml', 'qt6quick', 'qt6virtualkeyboard',
                                              'qt6opengl', 'qt6pdf', 'qt6network', 'qtnetwork.'))
a.binaries = [item for item in a.binaries if needed(item)]
a.datas = [item for item in a.datas if needed(item)]
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name='ResearchFigureMaker', console=False, upx=False)
coll = COLLECT(exe, a.binaries, a.datas, upx=False, name='ResearchFigureMaker-Lite')
