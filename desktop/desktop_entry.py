"""Windows executable entry point, including a headless packaging check."""
import json
import os
import sys
from pathlib import Path


def run():
    checking = len(sys.argv) == 4 and sys.argv[1] == "--self-test"
    if checking:
        os.environ["QT_QPA_PLATFORM"] = "offscreen"
    from PySide6.QtWidgets import QApplication
    from PySide6.QtGui import QImage
    from main import APP_NAME, MainWindow, read_project

    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setStyle("Fusion")
    window = MainWindow()
    if checking:
        source, destination = map(Path, sys.argv[2:])
        document, window.portable = read_project(source, window.scratch.name)
        for slot in document.slots:
            for path in (slot.path, slot.nested_path):
                if path and QImage(path).isNull():
                    raise RuntimeError(f"Cannot load image: {path}")
        window.set_document(document)
        if not window.canvas.export_image(str(destination), 1.0):
            raise RuntimeError("PNG export failed")
        if QImage(str(destination)).isNull():
            raise RuntimeError("Exported PNG cannot be read")
        destination.with_suffix(".json").write_text(
            json.dumps({"ok": True, "slots": len(document.slots),
                        "width": document.canvas_width, "height": document.canvas_height}),
            encoding="utf-8",
        )
        return 0
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(run())
