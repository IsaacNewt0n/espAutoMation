import os
import sys
from PyQt6.QtWidgets import QApplication, QMessageBox
from PyQt6.QtCore import QLockFile
from model import Store
from window import Window
from widgets import STYLE

def main():
    app = QApplication(sys.argv)
    app.setApplicationName("Relay Desk")
    app.setStyleSheet(STYLE)
    try:
        store = Store(recover=False)
        lock = QLockFile(str(store.db.execute("PRAGMA database_list").fetchone()[2]) + ".lock")
        if not lock.tryLock(100):
            raise RuntimeError("Relay Desk is already running for this configuration.")
        store.recover_jobs()
        window = Window(store)
        window.show()
        result = app.exec()
        store.db.close()
        lock.unlock()
        return result
    except Exception as error:
        QMessageBox.critical(None, "Startup failed", str(error))
        return 1

if __name__ == "__main__":
    sys.exit(main())
