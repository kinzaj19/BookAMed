# app_theme.py - makes every window open full screen and styles every table the same way.
# main.py calls app_theme.install(app) once; nothing else needs to change per screen.
from PyQt6.QtCore import QObject, QEvent, QTimer, Qt
from PyQt6.QtWidgets import QMainWindow, QTableWidget, QHeaderView

# False -> windows open maximized (title bar + taskbar stay visible)
# True  -> windows open in true full screen (no title bar)
FULLSCREEN = False


def _go_big(window):
    if FULLSCREEN:
        window.showFullScreen()
    else:
        window.showMaximized()


class _ThemeFilter(QObject):
    def eventFilter(self, obj, event):
        kind = event.type()
        if kind == QEvent.Type.Polish:
            if isinstance(obj, QMainWindow) and obj.isWindow():
                # runs just before the window is first shown, so there is no flicker
                state = Qt.WindowState.WindowFullScreen if FULLSCREEN else Qt.WindowState.WindowMaximized
                obj.setWindowState(obj.windowState() | state)
            elif isinstance(obj, QTableWidget):
                # columns share the width of the table equally
                obj.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        elif kind == QEvent.Type.Show:
            # safety net in case the window was not enlarged before it appeared
            if isinstance(obj, QMainWindow) and obj.isWindow() and not getattr(obj, "_big_done", False):
                obj._big_done = True
                if not (obj.isMaximized() or obj.isFullScreen()):
                    QTimer.singleShot(0, lambda w=obj: _go_big(w))
        return False


def install(app):
    app._theme_filter = _ThemeFilter(app)
    app.installEventFilter(app._theme_filter)
