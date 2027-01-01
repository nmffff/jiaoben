"""仅创建自制测试窗口，不读桌面。Windows 托管会话可能无前台。"""

import json
import time
from pathlib import Path

from PySide6.QtWidgets import QApplication

from gva.preview import PreviewDialog


def main():
    app = QApplication([])
    dialog = PreviewDialog()
    dialog.show()
    dialog.consent.setChecked(True)
    dialog.open_fixture()
    deadline = time.monotonic() + 12
    states = set()
    visible = 0
    try:
        while time.monotonic() < deadline and dialog.process and visible < 3:
            app.processEvents()
            state = dialog.status.text()
            if state in ("可见", "失焦", "可能遮挡", "层级未知"):
                states.add(state)
                if state == "可见":
                    assert dialog.view.original is not None
                    visible += 1
                else:
                    assert dialog.view.original is None
            time.sleep(0.15)
    finally:
        dialog.shutdown()
    assert states and dialog.view.original is None and dialog.process is None
    data = dict(states=sorted(states), visible_polls=visible)
    print("owned preview", json.dumps(data))
    Path("runs/native/preview-status.json").write_text(
        json.dumps(data), encoding="utf8"
    )


if __name__ == "__main__":
    main()
