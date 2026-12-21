"""Страница настроек «Клавиши»: все сочетания по группам, поиск, переназначение и сброс."""
from PySide6.QtCore import Qt, QSize
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QToolButton, QLineEdit,
                               QKeySequenceEdit)
from PySide6.QtGui import QKeySequence

from . import icons, shortcuts
from .i18n import tr


class KeyButton(QPushButton):
    """Кнопка с текущими клавишами; по щелчку ждёт новое сочетание."""

    def __init__(self, editor, sid):
        super().__init__()
        self.editor, self.sid = editor, sid
        self.setObjectName("KeyCap")
        self.setCursor(Qt.PointingHandCursor)
        self.setMinimumWidth(150)
        self.setToolTip(tr('Щёлкните и нажмите новое сочетание. Esc — отмена, Backspace — отключить.'))
        self.clicked.connect(self._capture)
        self.refresh()

    def refresh(self):
        k = shortcuts.pretty(self.editor.keys(self.sid))
        self.setText(k or tr('нет'))
        self.setProperty("empty", not k)
        self.style().unpolish(self)
        self.style().polish(self)

    def _capture(self):
        self.editor.capture(self)


class KeysEditor(QWidget):
    def __init__(self, cfg, parent=None):
        super().__init__(parent)
        from .dialogs import PrefGroup
        self.own = {k: list(v) for k, v in (cfg.get("shortcuts") or {}).items()}
        self.buttons = {}
        self.rows = {}
        self.groups = []
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(18)
        top = QHBoxLayout()
        self.filter = QLineEdit()
        self.filter.setPlaceholderText(tr('Найти действие или клавиши…'))
        self.filter.setClearButtonEnabled(True)
        self.filter.textChanged.connect(self._filter)
        top.addWidget(self.filter, 1)
        reset_all = QPushButton(icons.svg_icon("restore"), tr('Всё по умолчанию'))
        reset_all.clicked.connect(self.reset_all)
        top.addWidget(reset_all)
        lay.addLayout(top)
        hint = QLabel(tr('Щёлкните по сочетанию и нажмите новые клавиши. Изменения действуют сразу после сохранения.'))
        hint.setObjectName("Muted")
        hint.setWordWrap(True)
        lay.addWidget(hint)
        for gid, gname in shortcuts.GROUPS:
            g = PrefGroup(tr(gname))
            for sid, grp, name, _d in shortcuts.REGISTRY:
                if grp != gid:
                    continue
                h = QHBoxLayout()
                h.setContentsMargins(0, 0, 0, 0)
                h.setSpacing(6)
                b = KeyButton(self, sid)
                self.buttons[sid] = b
                rb = QToolButton()
                rb.setIcon(icons.svg_icon("restore"))
                rb.setIconSize(QSize(14, 14))
                rb.setAutoRaise(True)
                rb.setToolTip(tr('Вернуть по умолчанию: {0}').format(shortcuts.pretty(shortcuts.BY_ID[sid][3]) or tr('нет')))
                rb.clicked.connect(lambda _c=False, s=sid: self.reset(s))
                h.addWidget(b)
                h.addWidget(rb)
                b.reset_btn = rb
                row = g.add_row(tr(name), None, h)
                self.rows[sid] = (row, g)
                self._mark(sid)
            lay.addWidget(g)
            self.groups.append(g)

    # ------------------------------------------------------------ данные
    def keys(self, sid):
        return shortcuts.keys_for(sid, {"shortcuts": self.own})

    def values(self):
        return {k: v for k, v in self.own.items() if v != shortcuts.BY_ID[k][3]}

    def _mark(self, sid):
        b = self.buttons[sid]
        b.refresh()
        b.reset_btn.setVisible(sid in self.own and self.own[sid] != shortcuts.BY_ID[sid][3])

    def set_keys(self, sid, keys):
        self.own[sid] = keys
        self._mark(sid)

    def reset(self, sid):
        self.own.pop(sid, None)
        self._mark(sid)

    def reset_all(self):
        for sid in list(self.own):
            self.reset(sid)

    # ------------------------------------------------------------ ввод клавиш
    def capture(self, btn):
        from . import csd
        dlg = KeyCaptureDialog(shortcuts.title(btn.sid), self)
        if not dlg.exec():
            return
        seq = dlg.result_keys
        if seq is None:
            return
        if seq and seq[0]:
            hit = shortcuts.conflicts(btn.sid, seq, {"shortcuts": self.own})
            if hit:
                names = ", ".join(f"«{shortcuts.title(h)}»" for h in hit)
                if not csd.question(self, tr('Сочетание занято'),
                                    tr('{0} уже назначено: {1}. Переназначить на «{2}»?').format(
                                        shortcuts.pretty(seq), names, shortcuts.title(btn.sid)),
                                    yes=tr('Переназначить')):
                    return
                low = {k.lower() for k in seq}
                for h in hit:
                    self.set_keys(h, [k for k in self.keys(h) if k.lower() not in low])
        self.set_keys(btn.sid, [k for k in seq if k])

    def _filter(self, text):
        t = text.strip().lower()
        for sid, (row, g) in self.rows.items():
            hay = (shortcuts.title(sid) + " " + shortcuts.pretty(self.keys(sid))).lower()
            row.setVisible(not t or t in hay)
        for g in self.groups:
            rows = [r for r, gg in self.rows.values() if gg is g]
            g.setVisible(any(not r.isHidden() for r in rows))


def KeyCaptureDialog(title, parent):
    """Небольшое окно «Нажмите новое сочетание»."""
    if True:
        from .csd import CsdDialog
        d = CsdDialog(parent)
        d.setWindowTitle(tr('Новое сочетание'))
        d.result_keys = None
        lay = QVBoxLayout(d)
        lay.setContentsMargins(22, 16, 22, 16)
        lay.setSpacing(12)
        head = QLabel(tr('Нажмите клавиши для «{0}»').format(title))
        head.setObjectName("PrefTitle")
        head.setWordWrap(True)
        lay.addWidget(head)
        ed = QKeySequenceEdit()
        try:
            ed.setMaximumSequenceLength(1)
        except Exception:
            pass
        ed.setMinimumHeight(40)
        lay.addWidget(ed)
        note = QLabel(tr('Backspace — отключить сочетание, Esc — отмена.'))
        note.setObjectName("Muted")
        lay.addWidget(note)
        row = QHBoxLayout()
        clear = QPushButton(tr('Отключить'))
        row.addWidget(clear)
        row.addStretch()
        cancel = QPushButton(tr('Отмена'))
        ok = QPushButton(tr('Готово'))
        ok.setObjectName("Primary")
        row.addWidget(cancel)
        row.addWidget(ok)
        lay.addLayout(row)

        def done():
            s = ed.keySequence().toString(QKeySequence.PortableText)
            if s in ("Backspace", "Del"):
                d.result_keys = []
                d.accept()
            elif s:
                d.result_keys = [s.split(",")[0].strip()]
                d.accept()

        def clear_keys():
            d.result_keys = []
            d.accept()

        ed.editingFinished.connect(done)
        ok.clicked.connect(done)
        cancel.clicked.connect(d.reject)
        clear.clicked.connect(clear_keys)
        d.resize(420, 200)
        ed.setFocus()
        return d
