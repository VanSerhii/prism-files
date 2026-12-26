# SPDX-License-Identifier: GPL-3.0-or-later
# Prism Files — Copyright (C) 2026 VanSerhii (https://github.com/VanSerhii). See LICENSE and NOTICE.
"""Главное окно Prism Files."""
import json
import os
import shutil
import subprocess
import sys

from PySide6.QtCore import Qt, QSettings, QTimer, QSize, QUrl, QEvent
from PySide6.QtGui import QAction, QKeySequence, QIcon, QColor, QPixmap, QPainter
from PySide6.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QSplitter,
                               QToolButton, QLineEdit, QLabel, QSlider, QButtonGroup, QFrame)

from . import icons, tags, thumbnails, fileops, csd
from .browser import Pane, FolderPage
from .dialogs import PropertiesDialog, BatchRenameDialog, OpenWithDialog, SettingsDialog
from .pages import ResultsPage, AnalyzerPage
from .preview import PreviewPanel
from .quicklook import QuickLook
from .theme import theme, Menu
from .utils import (APP_NAME, APP_ID, COMPUTER_LOCATION, NETWORK_LOCATION, is_special, human_size, items_text, open_path, open_terminal,
                    unique_name, is_archive, mime_for, apps_for_mime, launch_app, default_app_id,
                    trash_files_dir, display_name)
from .widgets import BreadcrumbBar, Sidebar, DiskStatus
from .i18n import tr

DEFAULTS = {
    "theme": "auto", "accent": "auto", "skin": "auto", "view_mode": "icons", "icon_size": 64,
    "show_hidden": False, "thumbnails": True, "restore_tabs": True, "confirm_trash": False,
    "check_updates": True, "auto_gallery": True, "animations": True,
    "dual": False, "preview": True, "sidebar": True, "bookmarks": [],
    "window_opacity": 1.0, "menu_opacity": 1.0, "language": "auto", "platform": "auto", "titlebar": "auto", "folder_color": "",
}

NTFS_HINT_SHORT = (tr('Чтобы записывать на него, загрузите Windows и выключите компьютер с зажатой Shift (или отключите «Быстрый запуск» в Windows).'))

SHORTCUTS = [
    ('Ctrl+T / Ctrl+W', tr('новая / закрыть вкладку')),
    ('Ctrl+Shift+T', tr('вернуть закрытую вкладку')),
    ('Ctrl+Tab', tr('следующая вкладка')),
    ('F3', tr('две панели')),
    ('Ctrl+Shift+E', tr('сравнить панели')),
    ('Ctrl+Shift+O', tr('операции: пауза, отмена, очередь')),
    ('F7 / F8', tr('копировать / переместить в другую панель')),
    ('Alt+P', tr('панель предпросмотра')),
    (tr('Пробел'), tr('быстрый просмотр')),
    ('Ctrl+L, Alt+D', tr('ввести путь')),
    ('Ctrl+F', tr('поиск (Enter — по всем вложенным папкам)')),
    ('Alt+← / Alt+→ / Alt+↑, Backspace', tr('назад / вперёд / вверх')),
    ('Ctrl+1 / 2 / 3 / 4', tr('значки / список / таблица / галерея')),
    (tr('Ctrl+колесо, Ctrl+= / Ctrl+-'), tr('размер значков')),
    ('Ctrl+H', tr('скрытые файлы')),
    ('F2', tr('переименовать (несколько — массово)')),
    ('Ctrl+Shift+N', tr('новая папка')),
    ('Delete / Shift+Delete', tr('в корзину / удалить навсегда')),
    ('Ctrl+Z', tr('отменить последнее действие')),
    ('Ctrl+I', tr('инвертировать выделение')),
    ('Alt+Enter', tr('свойства')),
    ('F4', tr('встроенный терминал')),
    ('Shift+F4', tr('внешний терминал здесь')),
    ('Ctrl+D', tr('добавить папку в закладки')),
    ('F9', tr('боковая панель')),
]



def templates_dir():
    try:
        out = subprocess.run(["xdg-user-dir", "TEMPLATES"], capture_output=True, text=True, timeout=2).stdout.strip()
        if out and os.path.isdir(out) and out != os.path.expanduser("~"):
            return out
    except Exception:
        pass
    for name in ("Шаблоны", "Templates"):
        p = os.path.expanduser(f"~/{name}")
        if os.path.isdir(p):
            return p
    return None


class Toast(QLabel):
    def __init__(self, parent):
        super().__init__(parent)
        self.hide()
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.hide)

    def show_text(self, text):
        self.setText(text)
        self.setStyleSheet(f"background: {theme.c['text']}; color: {theme.c['base']}; border-radius: 10px;"
                           f" padding: 8px 16px;")
        self.adjustSize()
        p = self.parentWidget()
        self.move((p.width() - self.width()) // 2, p.height() - self.height() - 24)
        self.show()
        self.raise_()
        self.timer.start(2600)


class MainWindow(QMainWindow):
    windows = []

    def __init__(self, start_paths=None, select=None):
        super().__init__()
        MainWindow.windows.append(self)
        if len(MainWindow.windows) == 1:
            # проверка обновлений — тихо, через несколько секунд после запуска и не чаще раза в сутки
            from .updater import auto_check
            QTimer.singleShot(8000, lambda: auto_check(self))
            # облачные файлы «всегда на этом компьютере» — освежаем в кэше при запуске и раз в 6 часов
            from . import cloudstate
            QTimer.singleShot(20000, cloudstate.keep_pinned_fresh)
            self._pin_timer = QTimer(self)
            self._pin_timer.setInterval(6 * 3600 * 1000)
            self._pin_timer.timeout.connect(cloudstate.keep_pinned_fresh)
            self._pin_timer.start()
        from . import nasmonitor
        self.nas = nasmonitor.monitor(QApplication.instance())
        self.nas.changed.connect(self._nas_changed)
        self.nas.reconnected.connect(self._nas_reconnected)
        self.qs = QSettings(APP_ID, APP_ID)
        self.cfg = self._load_cfg()
        if len(MainWindow.windows) == 1:
            # после обновления один раз показываем «Что нового»
            from . import __version__ as _ver
            seen = self.cfg.get("seen_version")
            if seen != _ver:
                self.cfg["seen_version"] = _ver
                self.qs.setValue("config", json.dumps(dict(self.cfg, **{k: v for k, v in getattr(self, "_safe_saved", {}).items()}),
                                                      ensure_ascii=False, default=lambda _o: None))
            if seen and seen != _ver:
                QTimer.singleShot(1500, lambda: self.show_help("new"))
        self.closed_tabs = []
        self.setWindowTitle(APP_NAME)
        self.setWindowIcon(app_icon())
        self.resize(1280, 800)
        self.ops = fileops.FileOps(self)
        self.ops.finished.connect(self._op_finished)
        from .launcher import DockProgress
        self.dock = DockProgress()
        self.dock.clear()
        self.ops.activity.connect(self._ops_activity)
        self.ops.dirsBusy.connect(self._dirs_busy)

        self.setObjectName("Main")
        tb_mode = self.cfg.get("titlebar", "auto")
        self.csd = tb_mode == "csd" or (tb_mode == "auto" and theme.skin == "ubuntu")
        self.setProperty("csd", self.csd)
        theme.csd = self.csd  # диалоги тоже рисуют заголовок сами
        self.setProperty("rounded", self.csd)
        if self.csd:
            # заголовок окна — это наша панель инструментов в цвете темы (как в Nautilus/GNOME)
            self.setWindowFlag(Qt.FramelessWindowHint, True)
            self.setMouseTracking(True)
            self.setContentsMargins(*([CSD_MARGIN] * 4))
        # прозрачность: окно не закрашивается само, фон рисует таблица стилей (rgba) —
        # работает и в X11, и в Wayland, текст при этом остаётся непрозрачным
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        central = QWidget()
        central.setObjectName("Central")
        central.setAttribute(Qt.WA_StyledBackground, True)
        self.setCentralWidget(central)
        root = QVBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        root.addWidget(self._build_toolbar())
        from . import session as _sess
        if _sess.safe_mode:
            from .browser import InfoBar
            self.safe_bar = InfoBar(self)
            self.safe_bar.label.setWordWrap(True)
            why = (tr('Прошлый запуск завершился аварийно.') if _sess.crashed_before
                   else tr('Запущено с параметром --safe-mode.'))
            self.safe_bar.show_message(
                "🛡  <b>" + tr('Безопасный режим') + "</b> — " + why + " "
                + tr('Миниатюры, прозрачность и панель предпросмотра временно выключены, ваши настройки не изменены.'),
                [(tr('Сообщить о проблеме…'), self.report_problem),
                 (tr('Обычный режим'), self._leave_safe_mode)])
            root.addWidget(self.safe_bar)

        self.split = QSplitter(Qt.Horizontal)
        self.split.setChildrenCollapsible(False)
        self.split.setHandleWidth(1)
        root.addWidget(self.split, 1)

        from .widgets import default_quick_access, QA_SPECIAL
        if "quick_access" not in self.cfg:  # первый запуск/старые настройки: стандартный набор + закладки
            qa = default_quick_access()
            self.cfg["quick_access"] = qa + [b for b in self.cfg.get("bookmarks", []) if b not in qa]
        elif not self.cfg.get("qa_v2"):
            # до 1.3.1 «Этот компьютер», «Недавние» и «Избранное» были закреплены намертво — теперь это обычные пункты
            self.cfg["quick_access"] = [k for k in QA_SPECIAL if k not in self.cfg["quick_access"]] + \
                list(self.cfg["quick_access"])
        self.cfg["qa_v2"] = True
        Sidebar.hidden_sections = set(self.cfg.get("sidebar_hidden", []))
        self.sidebar = Sidebar(self.cfg["quick_access"])
        self.sidebar.setMinimumWidth(180)
        self.sidebar.locationActivated.connect(lambda loc: self.navigate(loc))
        self.sidebar.newTabRequested.connect(lambda loc: self.active_pane.add_tab(loc))
        self.sidebar.paneRequested.connect(lambda i: self.set_active_pane(self.panes[i]) if self.cfg["dual"] else None)
        self.sidebar.tagActivated.connect(self.open_tag)
        self.sidebar.saved_searches = list(self.cfg.get("saved_searches", []))
        self.sidebar.savedSearchActivated.connect(self.open_saved_search)
        self.sidebar.vaultActivated.connect(self.open_vault)
        self.sidebar.phoneActivated.connect(self.open_phone)
        from . import phones as _phones
        _phones.watcher(QApplication.instance()).changed.connect(self._nas_changed)
        self.sidebar.vaultLockRequested.connect(self.lock_vault)
        self.sidebar.vaultAddRequested.connect(self.new_vault)
        self.sidebar.vaultForgetRequested.connect(self.forget_vault)
        self.sidebar.savedSearchRemoved.connect(self.remove_saved_search)
        self.sidebar.rebuild()
        self.sidebar.bookmarksChanged.connect(self._bookmarks_changed)
        self.sidebar.dropFiles.connect(self.do_drop)
        self.sidebar.mountRequested.connect(self.mount_device)
        self.sidebar.unmountRequested.connect(self.unmount_volume)
        self.sidebar.netAddRequested.connect(self.add_network_drive)
        self.sidebar.netMountRequested.connect(self.mount_network)
        self.sidebar.netUnmountRequested.connect(self.unmount_network)
        self.sidebar.netDeleteRequested.connect(self.delete_network)
        self.sidebar.netHostRequested.connect(self.open_network_host)
        self.sidebar.netHostUnmountRequested.connect(lambda h: self.unmount_network_host(h["host"]))
        self.sidebar.netHostUnpinRequested.connect(self._unpin_host)
        self.sidebar.gvfsUnmountRequested.connect(self.unmount_gvfs_entry)
        self.split.addWidget(self.sidebar)

        self.pane_split = QSplitter(Qt.Horizontal)
        self.pane_split.setChildrenCollapsible(False)
        self.panes = [Pane(self), Pane(self)]
        for p in self.panes:
            p.activated.connect(self.set_active_pane)
            p.currentChanged.connect(lambda p=p: self._pane_current_changed(p))
            self.pane_split.addWidget(p)
        # под панелями — место для встроенного терминала (F4)
        self.content_split = QSplitter(Qt.Vertical)
        self.content_split.setChildrenCollapsible(False)
        self.content_split.setHandleWidth(1)
        self.content_split.addWidget(self.pane_split)
        self.term_panel = None
        self.split.addWidget(self.content_split)
        self.active_pane = self.panes[0]

        self.preview = PreviewPanel()
        self.preview.openRequested.connect(lambda paths: self.open_paths(paths, self.page()))
        self.split.addWidget(self.preview)
        self.split.setStretchFactor(0, 0)
        self.split.setStretchFactor(1, 1)
        self.split.setStretchFactor(2, 0)
        self.split.setSizes([230, 800, 300])

        from . import foldercolors
        foldercolors.store().set_global(self.cfg.get("folder_color", ""))
        self._build_statusbar()
        self.toast_w = Toast(central)
        self._build_actions()
        from .browser import ItemDelegate
        ItemDelegate.hover_actions = bool(self.cfg.get("hover_actions", True))
        if self.cfg.get("trash_autoclean") and len(MainWindow.windows) == 1:
            # раз за запуск: убрать из корзины то, что лежит там дольше 30 дней
            from .trashpage import autoclean
            from .utils import run_async
            run_async(autoclean, lambda n: n and self.sidebar.update_trash_icon())

        # вкладки
        session = self.cfg.get("session") if self.cfg.get("restore_tabs") and not start_paths else None
        if start_paths:
            for p in start_paths:
                self.panes[0].add_tab(p)
            self.panes[1].add_tab(os.path.expanduser("~"))
        elif session:
            for i, pane in enumerate(self.panes):
                saved = session.get(f"pane{i}", [])
                act = session.get(f"active{i}", 0)
                ok = [k for k, l in enumerate(saved) if is_special(l) or os.path.isdir(l)]
                locs = [saved[k] for k in ok]
                for l in locs or [os.path.expanduser("~")]:
                    pane.add_tab(l, activate=False, lazy=True)
                # активная вкладка: та же, а если её папки больше нет — ближайшая перед ней
                idx = max([n for n, k in enumerate(ok) if k <= act] or [0])
                idx = min(idx, len(pane.page_list) - 1)
                pane.tabbar.setCurrentIndex(idx)
                pane._tab_changed(idx)
        else:
            self.panes[0].add_tab(os.path.expanduser("~"))
            self.panes[1].add_tab(os.path.expanduser("~"))

        self.set_dual(self.cfg["dual"], save=False)
        self.set_preview(self.cfg["preview"], save=False)
        self.sidebar.setVisible(self.cfg["sidebar"])
        self.start_maximized = False
        win = self.cfg.get("window")
        if isinstance(win, dict) and win.get("w", 0) > 300 and win.get("h", 0) > 200:
            self.resize(int(win["w"]), int(win["h"]))
            if "x" in win and "y" in win:
                self.move(int(win["x"]), int(win["y"]))  # в Wayland положение выбирает сама оболочка
            self.start_maximized = bool(win.get("max"))
        sizes = self.cfg.get("split_sizes")
        if sizes and len(sizes) == 3:
            self.split.setSizes(sizes)
        self.set_active_pane(self.panes[0], force=True)
        self._session_timer = QTimer(self)
        self._session_timer.timeout.connect(self._autosave_session)
        self._session_timer.start(5000)
        self._mb_timer = QTimer(self)             # меню мультизагрузочных флешек — само, если образы поменялись
        self._mb_timer.timeout.connect(self._multiboot_check)
        self._mb_timer.start(6000)
        if self.csd:
            self.toolbar.installEventFilter(self)
            self.centralWidget().installEventFilter(self)
            self.statusBar().installEventFilter(self)
            for p in self.panes:
                strip = p.findChild(QWidget, "TabStrip")
                if strip is not None:
                    strip.installEventFilter(self)
        QApplication.clipboard().dataChanged.connect(self._clipboard_changed)
        if select:
            QTimer.singleShot(300, lambda: self.page().select_when_ready([select]))

    # ------------------------------------------------------------ настройки
    def _load_cfg(self):
        cfg = dict(DEFAULTS)
        raw = self.qs.value("config")
        if raw:
            try:
                cfg.update(migrate_cfg(json.loads(raw)))
            except Exception:
                pass
        from . import session
        self._safe_saved = session.apply_overrides(cfg)
        return cfg

    def save_cfg(self):
        if any(getattr(w, "_loading_settings", False) for w in MainWindow.windows):
            return          # загружены настройки из файла — не затираем их при выходе
        cfg = dict(self.cfg)
        for k, v in getattr(self, "_safe_saved", {}).items():
            from .session import SAFE_OVERRIDES
            if cfg.get(k) == SAFE_OVERRIDES.get(k):   # пользователь не менял — сохраняем его прежнее значение
                cfg[k] = v
        self.qs.setValue("config", json.dumps(cfg, ensure_ascii=False, default=lambda _o: None))

    def _leave_safe_mode(self):
        from . import session
        self.save_cfg()
        session.restart_normal()
        QApplication.instance().quit()

    def settings_dict(self):
        return self.cfg

    def set_quick_access(self, keys):
        self.sidebar.bookmarks = list(keys)
        self.sidebar.rebuild()
        self._bookmarks_changed(keys)

    def set_sidebar_sections(self, hidden):
        """Скрыть или показать разделы боковой панели во всех окнах."""
        self.cfg["sidebar_hidden"] = sorted(hidden)
        self.save_cfg()
        Sidebar.hidden_sections = set(hidden)
        for w in MainWindow.windows:
            w.sidebar.rebuild()

    def _bookmarks_changed(self, bms):
        self.cfg["quick_access"] = list(bms)
        self.save_cfg()
        for w in MainWindow.windows:
            if w is not self:
                w.sidebar.bookmarks = list(bms)
                w.sidebar.rebuild()

    # ------------------------------------------------------------ интерфейс
    def _tb(self, icon, tip, cb=None, checkable=False):
        b = QToolButton()
        b.setIcon(icons.svg_icon(icon))
        b.setIconSize(QSize(18, 18))
        b.setToolTip(tip)
        b.setCheckable(checkable)
        b.setProperty("svg", icon)
        if cb:
            b.clicked.connect(cb)
        b.setFixedSize(34, 34)
        return b

    def _pick_folder_color(self, dirs, cur):
        from .dialogs import pick_color
        from . import foldercolors
        col = pick_color(self, cur or theme.accent, tr('Цвет папки'))
        if col:
            foldercolors.store().set(dirs, col)

    def _dirs_busy(self, dirs, busy):
        """Пока в папку идёт копирование, страница не следит за ней поштучно (тысячи событий
        «файл появился» подвешивали окно), а по завершении обновляется один раз."""
        for d in dirs:
            n = BUSY_DIRS.get(d, 0) + (1 if busy else -1)
            if n > 0:
                BUSY_DIRS[d] = n
            else:
                BUSY_DIRS.pop(d, None)
        for p in self.all_folder_pages():
            p.apply_watch_policy()

    def compare_panes(self):
        """Сравнение двух панелей (включает режим двух панелей, если он выключен)."""
        if not self.cfg["dual"]:
            self.set_dual(True)
        l, r = self.panes[0].current(), self.panes[1].current()
        if getattr(l, "kind", "") != "folder" or getattr(r, "kind", "") != "folder" \
                or is_special(l.location) or is_special(r.location):
            self.toast(tr('Откройте по папке в левой и правой панели — и снова выберите «Сравнить панели»'))
            return
        if os.path.normpath(l.location) == os.path.normpath(r.location):
            self.toast(tr('В обеих панелях открыта одна и та же папка'))
            return
        from .compare import CompareDialog
        CompareDialog(self, l, r).show()

    def show_operations(self):
        from .opsqueue import show_ops
        show_ops(self.ops, self)

    def _ops_activity(self, state):
        frac, count = state
        self.logo.set_busy(count > 0)
        try:
            busy = count > 0
            self.ops_btn.setText(f"{int((frac or 0) * 100)}%" + (f" · {count}" if count > 1 else "") if busy else "")
            self.ops_btn.setToolButtonStyle(Qt.ToolButtonTextBesideIcon if busy else Qt.ToolButtonIconOnly)
            self.ops_btn.setProperty("busy", busy)
            self.ops_btn.style().unpolish(self.ops_btn)
            self.ops_btn.style().polish(self.ops_btn)
        except RuntimeError:
            pass
        self.dock.update(frac, count)
        if count == 0 and not self.isActiveWindow():
            QApplication.alert(self)  # значок в доке привлекает внимание: операция завершена

    def _build_toolbar(self):
        bar = QFrame()
        bar.setObjectName("Toolbar")
        lay = QHBoxLayout(bar)
        lay.setContentsMargins(8, 6, 8, 6)
        lay.setSpacing(4)
        from .launcher import PrismLogo
        self.logo = PrismLogo(28)
        lay.addWidget(self.logo)
        # значок «Операции»: виден, пока идут копирования/перемещения или есть очередь
        self.ops_btn = QToolButton()
        self.ops_btn.setObjectName("OpsButton")
        self.ops_btn.setIcon(icons.svg_icon("transfer"))
        self.ops_btn.setProperty("svg", "transfer")
        self.ops_btn.setIconSize(QSize(18, 18))
        self.ops_btn.setMinimumWidth(34)
        self.ops_btn.setToolButtonStyle(Qt.ToolButtonIconOnly)
        self.ops_btn.setToolTip(tr('Операции: пауза, отмена и очередь (Ctrl+Shift+O)'))
        self.ops_btn.setFixedHeight(34)
        self.ops_btn.clicked.connect(self.show_operations)
        lay.addSpacing(6)
        self.back_btn = self._tb("back", tr('Назад (Alt+←)'), self.go_back)
        self.fwd_btn = self._tb("forward", tr('Вперёд (Alt+→)'), lambda: self._page_call("go_forward"))
        self.up_btn = self._tb("up", tr('Вверх (Alt+↑)'), lambda: self._page_call("go_up"))
        self.refresh_btn = self._tb("refresh", tr('Обновить (F5)'), lambda: self._page_call("refresh"))
        for b in (self.back_btn, self.fwd_btn, self.up_btn, self.refresh_btn):
            lay.addWidget(b)
        lay.addSpacing(4)
        self.crumbs = BreadcrumbBar()
        self.crumbs.navigateRequested.connect(lambda loc: self.navigate(loc))
        lay.addWidget(self.crumbs, 1)
        if self.csd:
            self.crumbs.setMaximumWidth(760)
            lay.addStretch(0)
        self.search = QLineEdit()
        self.search.setObjectName("SearchBox")
        self.search.setPlaceholderText(tr('Поиск в папке…  (Enter — везде внутри)'))
        self.search.setClearButtonEnabled(True)
        self.search_action = self.search.addAction(icons.svg_icon("search"), QLineEdit.LeadingPosition)
        self.search.setFixedHeight(34)
        self.search.setMinimumWidth(200)
        self.search.setMaximumWidth(320)
        self.search.textChanged.connect(self._search_changed)
        self.search.returnPressed.connect(self._deep_search)
        lay.addWidget(self.search)
        lay.addSpacing(4)
        self.new_folder_btn = self._tb("folder-plus", tr('Новая папка (Ctrl+Shift+N)'), self.new_folder)
        lay.addWidget(self.new_folder_btn)
        lay.addWidget(self.ops_btn)       # «Операции» — всегда на виду; во время копирования — с процентом
        self.view_group = QButtonGroup(self)
        self.view_btns = {}
        for mode, icon, tip in (("icons", "grid", tr('Значки (Ctrl+1)')), ("list", "list", tr('Список (Ctrl+2)')),
                                ("details", "details", tr('Таблица (Ctrl+3)')),
                                ("gallery", "image", tr('Галерея (Ctrl+4)'))):
            b = self._tb(icon, tip, lambda _=False, m=mode: self.set_view_mode(m), checkable=True)
            self.view_group.addButton(b)
            self.view_btns[mode] = b
            lay.addWidget(b)
        self.view_group.setExclusive(True)
        lay.addSpacing(4)
        self.dual_btn = self._tb("dual", tr('Две панели (F3)'), lambda on: self.set_dual(on), checkable=True)
        self.preview_btn = self._tb("preview", tr('Панель предпросмотра (Alt+P)'), lambda on: self.set_preview(on),
                                    checkable=True)
        self.theme_btn = self._tb("moon", tr('Светлая/тёмная тема'), self.toggle_theme)
        self.menu_btn = self._tb("menu", tr('Меню'))
        self.menu_btn.setPopupMode(QToolButton.InstantPopup)
        self.menu_btn.setMenu(self._build_main_menu())
        for b in (self.dual_btn, self.preview_btn, self.theme_btn, self.menu_btn):
            lay.addWidget(b)
        self.toolbar = bar
        if self.csd:
            left, right = window_button_layout()
            self.win_btns = {}
            for side, names in (("left", left), ("right", right)):
                btns = []
                for n in names:
                    b = QToolButton()
                    b.setObjectName("WinBtn" if n != "close" else "WinClose")
                    icon = {"minimize": "win-min", "maximize": "win-max", "close": "win-close"}[n]
                    b.setIcon(icons.svg_icon(icon, size=16))
                    b.setProperty("svg", icon)
                    b.setIconSize(QSize(14, 14))
                    b.setFixedSize(26, 26)
                    b.setToolTip({"minimize": tr('Свернуть'), "maximize": tr('Развернуть'),
                                  "close": tr('Закрыть')}[n])
                    b.clicked.connect({"minimize": self.showMinimized, "maximize": self.toggle_maximized,
                                       "close": self.close}[n])
                    self.win_btns[n] = b
                    btns.append(b)
                if side == "left" and btns:
                    for k, b in enumerate(btns):
                        lay.insertWidget(k, b)
                    lay.insertSpacing(len(btns), 8)
                elif btns:
                    lay.addSpacing(10)
                    for b in btns:
                        lay.addWidget(b)
        return bar

    # ------------------------------------------------------------ собственный заголовок окна
    def toggle_maximized(self):
        self.showNormal() if self.isMaximized() else self.showMaximized()

    def _update_csd_state(self):
        if not self.csd:
            return
        full = self.isMaximized() or self.isFullScreen()
        m = 0 if full else CSD_MARGIN
        self.setContentsMargins(m, m, m, m)
        if self.property("rounded") != (not full):
            self.setProperty("rounded", not full)
            for w in [self, self.centralWidget(), self.toolbar, self.statusBar()]:
                w.style().unpolish(w)
                w.style().polish(w)
        b = getattr(self, "win_btns", {}).get("maximize")
        if b:
            b.setIcon(icons.svg_icon("win-restore" if full else "win-max", size=16))
            b.setProperty("svg", "win-restore" if full else "win-max")
            b.setToolTip(tr('Восстановить') if full else tr('Развернуть'))
        self.update()

    def changeEvent(self, e):
        super().changeEvent(e)
        if e.type() == QEvent.WindowStateChange:
            self._update_csd_state()
        elif e.type() == QEvent.ActivationChange and self.isActiveWindow():
            # вернулись в окно — вдруг пользователь сменил тему значков в системе
            if icons.icon_theme_changed():
                self._icon_theme_refresh()
            self.sidebar.update_trash_icon()

    def _icon_theme_refresh(self):
        from .browser import FolderProxy
        FolderProxy._type_icons.clear()
        for w in MainWindow.windows:
            w.sidebar.rebuild()
            for p in w.all_folder_pages():
                p.proxy.clear_caches()
                if p.location == COMPUTER_LOCATION:
                    p.computer.refresh()
                for v in (p.icons_view, p.list_view, p.details):
                    v.viewport().update()
            for pane in w.panes:
                for i, pg in enumerate(pane.page_list):
                    if hasattr(pg, "icon"):
                        pane.tabbar.setTabIcon(i, pg.icon())

    def _edges_at(self, pos):
        if not self.csd or self.isMaximized() or self.isFullScreen():
            return Qt.Edge(0)
        m = CSD_MARGIN + 2
        x, y, w, h = pos.x(), pos.y(), self.width(), self.height()
        edges = Qt.Edge(0)
        if x < m:
            edges |= Qt.LeftEdge
        elif x > w - m:
            edges |= Qt.RightEdge
        if y < m:
            edges |= Qt.TopEdge
        elif y > h - m:
            edges |= Qt.BottomEdge
        return edges

    def mouseMoveEvent(self, e):
        if self.csd:
            edges = self._edges_at(e.position().toPoint())
            shapes = {
                (True, False): Qt.SizeHorCursor, (False, True): Qt.SizeVerCursor,
            }
            horiz = bool(edges & (Qt.LeftEdge | Qt.RightEdge))
            vert = bool(edges & (Qt.TopEdge | Qt.BottomEdge))
            if horiz and vert:
                diag = (edges & Qt.LeftEdge and edges & Qt.TopEdge) or (edges & Qt.RightEdge and edges & Qt.BottomEdge)
                self.setCursor(Qt.SizeFDiagCursor if diag else Qt.SizeBDiagCursor)
            elif horiz or vert:
                self.setCursor(shapes[(horiz, vert)])
            else:
                self.unsetCursor()
        super().mouseMoveEvent(e)

    def mousePressEvent(self, e):
        if self.csd and e.button() == Qt.LeftButton:
            edges = self._edges_at(e.position().toPoint())
            if edges and self.windowHandle() is not None:
                self.windowHandle().startSystemResize(edges)
                return
        super().mousePressEvent(e)

    def paintEvent(self, e):
        super().paintEvent(e)
        if not self.csd or self.isMaximized() or self.isFullScreen():
            self._paint_backdrop()
            return
        # мягкая тень вокруг окна (рисуем сами — у окна без рамки её нет)
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        rad = 12 if theme.skin == "ubuntu" else 7
        for i in range(CSD_MARGIN):
            alpha = int(36 * (1 - i / CSD_MARGIN) ** 2)
            p.setBrush(QColor(0, 0, 0, alpha))
            r = self.rect().adjusted(CSD_MARGIN - i, CSD_MARGIN - i + 2, -(CSD_MARGIN - i), -(CSD_MARGIN - i) + 2)
            p.drawRoundedRect(r, rad + i, rad + i)
        p.end()
        self._paint_backdrop()  # поверх тени, чтобы тень не затемняла само окно

    def _paint_backdrop(self):
        """Подложка окна с выбранной прозрачностью (под панелями и списком файлов)."""
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        col = QColor(theme.c["window"])
        col.setAlphaF(theme.window_opacity)
        p.setBrush(col)
        r = self.contentsRect()
        rounded = self.csd and not (self.isMaximized() or self.isFullScreen())
        rad = (12 if theme.skin == "ubuntu" else 7) if rounded else 0
        # подложка заменяет то, что под ней (тень), а не смешивается с ним
        p.setCompositionMode(QPainter.CompositionMode_Source)
        p.drawRoundedRect(r, rad, rad)
        p.end()

    def eventFilter(self, obj, e):
        if self.csd and e.type() == QEvent.Enter and obj in (self.centralWidget(), self.statusBar()):
            self.unsetCursor()  # курсор изменения размера не должен «прилипать»
        if self.csd and (obj is self.toolbar or obj.objectName() == "TabStrip"):
            t = e.type()
            if t in (QEvent.MouseButtonPress, QEvent.MouseButtonDblClick) and e.button() == Qt.LeftButton:
                if obj.childAt(e.position().toPoint()) is None:
                    if t == QEvent.MouseButtonDblClick:
                        self.toggle_maximized()
                    elif self.windowHandle() is not None:
                        self.windowHandle().startSystemMove()
                    return True
        return super().eventFilter(obj, e)

    def _build_main_menu(self):
        m = Menu(self)
        m.addAction(icons.svg_icon("plus"), self._kt(tr('Новое окно\tCtrl+N'), "new_window"), self.new_window)
        m.addAction(icons.svg_icon("plus"), self._kt(tr('Новая вкладка\tCtrl+T'), "new_tab"), lambda: self.new_tab())
        m.addSeparator()
        m.addAction(icons.svg_icon("pie"), tr('Анализ занятого места…'), lambda: self.open_analyzer(self.location()))
        m.addAction(icons.svg_icon("computer"), tr('Этот компьютер'), lambda: self.navigate(COMPUTER_LOCATION))
        m.addAction(icons.svg_icon("network"), tr('Обзор сети'), lambda: self.navigate(NETWORK_LOCATION))
        m.addAction(icons.svg_icon("drive"), tr('Подключить сетевой диск…'), self.add_network_drive)
        m.addAction(icons.svg_icon("terminal"), self._kt(tr('Встроенный терминал\tF4'), "terminal"), self.toggle_terminal)
        m.addAction(icons.svg_icon("terminal"), self._kt(tr('Открыть терминал здесь\tShift+F4'), "terminal_here"), self.terminal_here)
        m.addAction(icons.svg_icon("dual"), self._kt(tr('Сравнить панели…\tCtrl+Shift+E'), "compare"), self.compare_panes)
        m.addAction(icons.svg_icon("lock"), tr('Новый сейф…'), self.new_vault)
        m.addAction(icons.svg_icon("terminal"), tr('Свои действия…'), lambda: __import__(
            "prismfiles.actions", fromlist=["x"]).editor(self))
        m.addAction(icons.svg_icon("transfer"), tr('Перенос настроек…'), lambda: __import__(
            "prismfiles.transfer", fromlist=["x"]).dialog(self))
        m.addAction(icons.svg_icon("copy"), self._kt(tr('Операции…\tCtrl+Shift+O'), "operations"), self.show_operations)
        from . import sessions
        sm = m.addMenu(icons.svg_icon("session"), tr('Сессии вкладок'))
        sm.aboutToShow.connect(lambda sm=sm: (sm.clear(), sessions.build_menu(self, sm)))
        sessions.build_menu(self, sm)
        m.addSeparator()
        self.hidden_menu_action = m.addAction(icons.svg_icon("eye"), self._kt(tr('Показывать скрытые файлы\tCtrl+H'), "hidden"))
        self.hidden_menu_action.setCheckable(True)
        self.hidden_menu_action.setChecked(self.cfg["show_hidden"])
        self.hidden_menu_action.toggled.connect(self.set_show_hidden)
        sb = m.addAction(self._kt(tr('Боковая панель\tF9'), "sidebar"))
        sb.setCheckable(True)
        sb.setChecked(self.cfg["sidebar"])
        sb.toggled.connect(self.set_sidebar)
        self.sidebar_menu_action = sb
        m.addSeparator()
        m.addAction(icons.svg_icon("settings"), tr('Настройки…'), self.open_settings)
        m.addAction(icons.svg_icon("info"), self._kt(tr('Справка\tF1'), "help"), self.show_help)
        m.addAction(icons.svg_icon("download"), tr('Проверить обновления…'), self.check_updates)
        m.addAction(icons.svg_icon("info"), tr('Сообщить о проблеме…'), self.report_problem)
        m.addAction(icons.svg_icon("info"), tr('Сочетания клавиш'), self.show_shortcuts)
        m.addAction(icons.svg_icon("info"), tr('О программе'), self.about)
        return m

    def _build_statusbar(self):
        sb = self.statusBar()
        sb.setSizeGripEnabled(False)
        self.status_label = QLabel()
        sb.addWidget(self.status_label, 1)
        self.disk_status = DiskStatus()
        sb.addPermanentWidget(self.disk_status)
        self.zoom = QSlider(Qt.Horizontal)
        self.zoom.setRange(32, 256)
        self.zoom.setSingleStep(16)
        self.zoom.setPageStep(32)
        self.zoom.setFixedWidth(120)
        self.zoom.setToolTip(tr('Размер значков (Ctrl+колесо мыши)'))
        self.zoom.setValue(self.cfg["icon_size"])
        self.zoom.valueChanged.connect(self.set_icon_size)
        sb.addPermanentWidget(self.zoom)

    def _act(self, keys, cb, text=""):
        a = QAction(text, self)
        if isinstance(keys, (list, tuple)):
            a.setShortcuts([QKeySequence(k) for k in keys])
        else:
            a.setShortcut(QKeySequence(keys))
        a.setShortcutContext(Qt.WindowShortcut)
        a.triggered.connect(cb)
        self.addAction(a)
        return a

    def _build_actions(self):
        from . import shortcuts
        handlers = {
            "new_window": self.new_window,
            "new_tab": lambda: self.new_tab(),
            "close_tab": self.close_tab,
            "reopen_tab": self.reopen_tab,
            "next_tab": lambda: self._cycle_tab(1),
            "prev_tab": lambda: self._cycle_tab(-1),
            "save_session": self.save_session,
            "back": self.go_back,
            "forward": lambda: self._page_call("go_forward"),
            "up": lambda: self._page_call("go_up"),
            "refresh": lambda: self._page_call("refresh"),
            "location": self.crumbs.start_edit,
            "search": self.focus_search,
            "bookmark": self.bookmark_current,
            "hidden": lambda: self.hidden_menu_action.setChecked(not self.cfg["show_hidden"]),
            "view_icons": lambda: self.set_view_mode("icons"),
            "view_list": lambda: self.set_view_mode("list"),
            "view_details": lambda: self.set_view_mode("details"),
            "view_gallery": lambda: self.set_view_mode("gallery"),
            "zoom_in": lambda: self.zoom_step(1),
            "zoom_out": lambda: self.zoom_step(-1),
            "quick_look": self.quick_look,
            "preview": lambda: self.set_preview(not self.cfg["preview"]),
            "sidebar": lambda: self.sidebar_menu_action.setChecked(not self.cfg["sidebar"]),
            "dual": lambda: self.set_dual(not self.cfg["dual"]),
            "rename": self.rename,
            "trash": lambda: self.trash_selected(),
            "delete": lambda: self.delete_selected(),
            "copy": lambda: self.copy_selected(False),
            "cut": lambda: self.copy_selected(True),
            "paste": lambda: self.paste(),
            "select_all": lambda: self._page_call("select_all"),
            "invert": lambda: self._page_call("invert_selection"),
            "undo": self.undo,
            "new_folder": self.new_folder,
            "properties": lambda: self.properties(),
            "copy_path": self.copy_path,
            "note": self.edit_note,
            "batch_photos": self.batch_photos,
            "copy_other": lambda: self.to_other_pane("copy"),
            "move_other": lambda: self.to_other_pane("move"),
            "compare": self.compare_panes,
            "operations": self.show_operations,
            "terminal": self.toggle_terminal,
            "terminal_here": self.terminal_here,
            "help": self.show_help,
        }
        self.key_actions = {}
        for sid, *_r in shortcuts.REGISTRY:
            self.key_actions[sid] = self._act(shortcuts.keys_for(sid, self.cfg), handlers[sid])

    def _kt(self, text, sid):
        """Подпись пункта меню с текущим сочетанием клавиш (учитывает свои назначения)."""
        from . import shortcuts
        base = text.split("\t")[0]
        k = shortcuts.pretty(shortcuts.keys_for(sid, self.cfg)[:1])
        return base + ("\t" + k if k else "")

    def apply_shortcuts(self):
        """Переназначить клавиши после изменения в настройках — без перезапуска."""
        from . import shortcuts
        for sid, act in getattr(self, "key_actions", {}).items():
            act.setShortcuts([QKeySequence(k) for k in shortcuts.keys_for(sid, self.cfg)])
        self.menu_btn.setMenu(self._build_main_menu())

    # ------------------------------------------------------------ панели и страницы
    def page(self):
        return self.active_pane.current()

    def other_pane(self, pane=None):
        pane = pane or self.active_pane
        return self.panes[1] if pane is self.panes[0] else self.panes[0]

    def location(self):
        p = self.page()
        return getattr(p, "location", None) or os.path.expanduser("~")

    def folder_page(self):
        p = self.page()
        return p if getattr(p, "kind", "") == "folder" else None

    def _page_call(self, name, *args):
        p = self.page()
        if p is not None and hasattr(p, name):
            getattr(p, name)(*args)

    def wire_page(self, page, pane):
        page.openRequested.connect(lambda paths, pg=page: self.open_paths(paths, pg))
        page.contextMenuRequested.connect(lambda pos, paths, pg=page: self.context_menu(pg, pos, paths))
        page.selectionChanged.connect(lambda pg=page: self._selection_changed(pg))
        page.focused.connect(lambda pn=pane: self.set_active_pane(pn))
        if getattr(page, "kind", "") == "folder":
            page.locationChanged.connect(lambda _l, pg=page: self._location_changed(pg))
            page.openInNewTab.connect(lambda path, pn=pane: pn.add_tab(path, activate=False))
            page.dropRequested.connect(self.do_drop)
            page.zoomRequested.connect(self.zoom_step)
            page.renamed.connect(lambda o, n: self.ops.record(("rename", (o, n))))
            page.set_view_mode(self.cfg["view_mode"])
            page.set_icon_size(self.cfg["icon_size"])
        if getattr(page, "kind", "") == "search" and hasattr(page, "saveRequested"):
            page.saveRequested.connect(self.save_search)

    # ---- сохранённые поиски (виртуальные папки в боковой панели) ----
    def save_search(self, spec):
        name, ok = csd.get_text(self, tr('Сохранить поиск'), tr('Название:'), spec.get("name") or tr('Поиск'))
        name = (name or "").strip()
        if not ok or not name:
            return
        spec = dict(spec, name=name)
        lst = [s for s in self.cfg.get("saved_searches", []) if s.get("name") != name]
        lst.append(spec)
        self.cfg["saved_searches"] = lst
        self.save_cfg()
        for w in MainWindow.windows:
            try:
                w.cfg["saved_searches"] = list(lst)
                w.sidebar.saved_searches = list(lst)
                w.sidebar.rebuild()
            except RuntimeError:
                pass
        self.toast(tr('Поиск «{0}» сохранён в боковой панели').format(name))

    def open_saved_search(self, spec):
        root = spec.get("root") or os.path.expanduser("~")
        page = ResultsPage(root, spec.get("query", ""), content=spec.get("content", False),
                           hidden=self.cfg["show_hidden"], filters=spec.get("filters") or {})
        self.active_pane.add_page(page)

    def remove_saved_search(self, name):
        lst = [s for s in self.cfg.get("saved_searches", []) if s.get("name") != name]
        self.cfg["saved_searches"] = lst
        self.save_cfg()
        self.sidebar.saved_searches = list(lst)
        self.sidebar.rebuild()

    def set_active_pane(self, pane, force=False):
        if pane is self.active_pane and not force:
            return
        self.active_pane = pane
        for p in self.panes:
            p.set_active(p is pane and self.cfg["dual"])
        self._refresh_ui()

    def _pane_current_changed(self, pane):
        if pane is self.active_pane:
            self._refresh_ui()

    def _location_changed(self, page):
        if page is self.page():
            self._refresh_ui()

    def _selection_changed(self, page):
        if page is self.page():
            self._update_status()
            self._update_preview()

    def _refresh_ui(self):
        page = self.page()
        if page is None:
            return
        loc = getattr(page, "location", "")
        if self.term_panel is not None and self.term_panel.isVisible() and loc and not is_special(loc):
            self.term_panel.follow(loc)
        is_folder = getattr(page, "kind", "") == "folder"
        self.crumbs.set_location(loc if is_folder else loc)
        self.back_btn.setEnabled(bool(page.back_stack) if is_folder else getattr(page, "prev_page", None) is not None)
        self.fwd_btn.setEnabled(is_folder and bool(page.fwd_stack))
        self.up_btn.setEnabled(is_folder and not is_special(loc))
        self.new_folder_btn.setEnabled(is_folder and not is_special(loc))
        self.search.blockSignals(True)
        self.search.setText(page.proxy.raw_text if is_folder else "")
        self.search.blockSignals(False)
        self.view_btns[self.cfg["view_mode"]].setChecked(True)
        self.sidebar.select_location(loc if is_folder or getattr(page, "kind", "") == "trash" else None,
                                     tag=getattr(page, "tag", None))
        title = page.title()
        self.setWindowTitle(title)  # Qt сам добавит « — Prism Files»
        self.disk_status.update_for(loc)
        self._update_status()
        self._update_preview()

    def _update_status(self):
        page = self.page()
        if page is None:
            return
        n = page.item_count()
        sel = page.selected_paths()
        if is_special(page.location) and page.kind == "folder":
            self.status_label.setText(display_name(page.location))
            return
        if sel:
            def total(paths=tuple(sel)):
                size = files = 0
                for p in paths:
                    try:
                        st = os.stat(p)
                    except OSError:
                        continue
                    if not os.path.isdir(p):
                        size += st.st_size
                        files += 1
                return size, files

            def show(res, k=len(sel), n=n):
                if res is None or k != getattr(self, "_sel_count", -1):
                    return
                size, files = res
                extra = f" · {human_size(size)}" if files else ""
                self.status_label.setText(tr('Выбрано {0} из {1}{2}').format(k, items_text(n), extra))
            self._sel_count = len(sel)
            if len(sel) <= 200:
                show(total())
            else:  # тысячи файлов считаем в фоне
                self.status_label.setText(tr('Выбрано {0} из {1}{2}').format(len(sel), items_text(n), ""))
                from .utils import run_async
                run_async(total, show)
        else:
            self.status_label.setText(items_text(n))

    def _update_preview(self):
        if not self.preview.isVisible():
            return
        page = self.page()
        if page is None:
            return
        sel = page.selected_paths()
        if sel:
            self.preview.show_paths(sel)
        else:
            self.preview.show_location(page.location, page.item_count())

    # ------------------------------------------------------------ навигация
    def navigate(self, loc):
        from .utils import gvfs_root_of
        if isinstance(loc, str) and loc and os.path.normpath(loc) == os.path.normpath(trash_files_dir()):
            self.open_trash()
            return
        g = gvfs_root_of(loc) if isinstance(loc, str) else None
        if g and g[2] and not os.path.isdir(loc):
            # сетевая папка из быстрого доступа сейчас не подключена — подключаем и открываем
            from .netbrowse import ensure_mounted
            sub = os.path.relpath(loc, g[0])
            ensure_mounted(self, g[2], lambda p: self.navigate(os.path.normpath(os.path.join(p, sub))),
                           lambda err: self.toast(tr('Не удалось подключить')))
            return
        page = self.folder_page()
        if page is None:
            cur = self.page()
            if getattr(cur, "tag", None) or getattr(cur, "swappable", False):
                # из «Недавних», «Избранного», метки или корзины — в той же вкладке, с историей прежней папки
                prev = getattr(cur, "prev_page", None)
                if prev is not None:
                    self.active_pane.swap_current(prev)
                    page = prev
                else:
                    page = self.active_pane.swap_current(
                        FolderPage(loc, self.settings_dict(), self.active_pane))
                    page.focus_view()
                    return
            else:
                self.active_pane.add_tab(loc)
                return
        if not page.navigate(loc):
            if not is_special(loc) and not os.path.exists(os.path.expanduser(loc)):
                self.toast(tr('Путь не найден: {0}').format(loc))
        page.focus_view()

    def new_tab(self, loc=None):
        self.active_pane.add_tab(loc or COMPUTER_LOCATION)

    def close_tab(self):
        pane = self.active_pane
        pane.close_tab(pane.tabbar.currentIndex())

    def reopen_tab(self):
        while self.closed_tabs:
            loc = self.closed_tabs.pop()
            if loc and (is_special(loc) or os.path.isdir(loc)):
                self.active_pane.add_tab(loc)
                return

    def _cycle_tab(self, d):
        tb = self.active_pane.tabbar
        if tb.count():
            tb.setCurrentIndex((tb.currentIndex() + d) % tb.count())

    # ------------------------------------------------------------ сессии вкладок
    def _set_sessions(self, lst):
        for w in MainWindow.windows or [self]:
            w.cfg["tab_sessions"] = [dict(s) for s in lst]
        self.save_cfg()

    def save_session(self):
        from . import sessions
        lst = list(self.cfg.get("tab_sessions", []))
        name, ok = csd.get_text(self, tr('Сессия вкладок'), tr('Название (например, «Работа» или «Фото»):'),
                                tr('Сессия {0}').format(len(lst) + 1))
        name = name.strip()
        if not ok or not name:
            return
        s = sessions.capture(self, name)
        for i, old in enumerate(lst):
            if old["name"] == name:
                if not csd.question(self, tr('Сессия вкладок'), tr('Сессия «{0}» уже есть. Заменить?').format(name),
                                    yes=tr('Заменить')):
                    return
                lst[i] = s
                break
        else:
            lst.append(s)
        self._set_sessions(lst)
        self.toast(tr('Сессия «{0}» сохранена — она в главном меню').format(name))

    def update_session(self, i):
        from . import sessions
        lst = list(self.cfg.get("tab_sessions", []))
        if 0 <= i < len(lst):
            lst[i] = sessions.capture(self, lst[i]["name"])
            self._set_sessions(lst)
            self.toast(tr('Сессия «{0}» обновлена').format(lst[i]["name"]))

    def rename_session(self, i):
        lst = list(self.cfg.get("tab_sessions", []))
        if not 0 <= i < len(lst):
            return
        name, ok = csd.get_text(self, tr('Переименовать'), tr('Новое название:'), lst[i]["name"])
        if ok and name.strip():
            lst[i] = dict(lst[i], name=name.strip())
            self._set_sessions(lst)

    def delete_session(self, i):
        lst = list(self.cfg.get("tab_sessions", []))
        if 0 <= i < len(lst) and csd.question(self, tr('Удалить'), tr('Удалить сессию «{0}»? Папки и файлы не затрагиваются.')
                                             .format(lst[i]["name"]), yes=tr('Удалить')):
            del lst[i]
            self._set_sessions(lst)

    # ------------------------------------------------------------ заметки и фото
    def edit_note(self, path=None):
        from . import notes
        if path is None:
            page = self.page()
            sel = page.selected_paths() if page is not None and hasattr(page, "selected_paths") else []
            path = sel[0] if len(sel) == 1 else None
        if not path:
            self.toast(tr('Выделите один файл или папку'))
            return
        notes.edit_dialog(self, path)

    def batch_photos(self, paths=None):
        from . import imagetools, batchphotos
        if not paths:
            page = self.page()
            sel = page.selected_paths() if page is not None and hasattr(page, "selected_paths") else []
            paths = [p for p in sel if imagetools.is_image(p)]
            if not paths and not sel and getattr(page, "kind", "") == "folder":
                loc = page.location
                try:
                    paths = sorted(os.path.join(loc, n) for n in os.listdir(loc)
                                   if imagetools.is_image(os.path.join(loc, n)))
                except OSError:
                    paths = []
        if not paths:
            self.toast(tr('Выделите фотографии или откройте папку с ними'))
            return
        batchphotos.BatchPhotosDialog(paths, self).exec()

    def new_window(self):
        w = MainWindow([self.location()])
        w.move(self.x() + 40, self.y() + 40)
        w.show()

    def open_in_other_pane(self, loc, from_pane):
        if not loc:
            return
        if not self.cfg["dual"]:
            self.set_dual(True)
        other = self.other_pane(from_pane)
        other.add_tab(loc)
        self.set_active_pane(other)

    def set_dual(self, on, save=True):
        self.cfg["dual"] = on
        self.sidebar.dual = on
        self.panes[1].setVisible(on)
        self.dual_btn.setChecked(on)
        if not on and self.active_pane is self.panes[1]:
            self.active_pane = self.panes[0]
        for p in self.panes:
            p.set_active(on and p is self.active_pane)
        if on:
            w = self.pane_split.width()
            self.pane_split.setSizes([w // 2, w - w // 2])
        if save:
            self.save_cfg()
        self._refresh_ui()

    def set_preview(self, on, save=True):
        self.cfg["preview"] = on
        self.preview.setVisible(on)
        self.preview_btn.setChecked(on)
        if save:
            self.save_cfg()
        self._update_preview()

    def set_sidebar(self, on):
        self.cfg["sidebar"] = on
        self.sidebar.setVisible(on)
        self.save_cfg()

    def all_folder_pages(self):
        out = []
        for w in MainWindow.windows:
            for pane in w.panes:
                out += [p for p in pane.page_list if getattr(p, "kind", "") == "folder"]
        return out

    def set_view_mode(self, mode):
        self.cfg["view_mode"] = mode
        self.view_btns[mode].setChecked(True)
        for pane in self.panes:
            for p in pane.page_list:
                if getattr(p, "kind", "") == "folder":
                    p.set_view_mode(mode)
        self.save_cfg()

    def set_icon_size(self, s):
        s = int(round(s / 16) * 16)
        self.cfg["icon_size"] = s
        for pane in self.panes:
            for p in pane.page_list:
                if getattr(p, "kind", "") == "folder":
                    p.set_icon_size(s)
        if self.cfg["view_mode"] != "icons":
            self.set_view_mode("icons")
        self._save_later()

    def zoom_step(self, d):
        self.zoom.setValue(max(32, min(256, self.cfg["icon_size"] + 16 * d)))

    def _save_later(self):
        if not hasattr(self, "_save_timer"):
            self._save_timer = QTimer(self)
            self._save_timer.setSingleShot(True)
            self._save_timer.timeout.connect(self.save_cfg)
        self._save_timer.start(800)

    def set_show_hidden(self, on):
        self.cfg["show_hidden"] = on
        for p in self.all_folder_pages():
            p.set_show_hidden(on)
        self.save_cfg()

    def toggle_theme(self):
        from .theme import SKIN_DEFAULTS
        light, dark = SKIN_DEFAULTS[theme.skin]
        mode = light if theme.dark else dark
        self.cfg["theme"] = mode
        self.save_cfg()
        self.apply_theme()

    def apply_theme(self, cfg=None):
        import time as _t
        cfg = cfg or self.cfg
        t0 = _t.monotonic()
        theme.apply(cfg["theme"], cfg["accent"], cfg.get("window_opacity", 1.0), cfg.get("menu_opacity", 1.0),
                    cfg.get("skin", "auto"))
        t1 = _t.monotonic()
        for w in MainWindow.windows:
            w.setUpdatesEnabled(False)          # значки меняются без промежуточных перерисовок
            try:
                w._retint()
            finally:
                w.setUpdatesEnabled(True)
                w.update()
        t2 = _t.monotonic()
        if t2 - t0 > 0.3:
            slow_log(f"theme switch {t2 - t0:.2f}s (styles {t1 - t0:.2f}s, icons {t2 - t1:.2f}s)")

    def _retint(self):
        for b in self.findChildren(QToolButton):
            name = b.property("svg")
            if name:
                b.setIcon(icons.svg_icon(name))
        self.theme_btn.setIcon(icons.svg_icon("sun" if theme.dark else "moon"))
        self.theme_btn.setProperty("svg", "sun" if theme.dark else "moon")
        self.search_action.setIcon(icons.svg_icon("search"))
        self.menu_btn.setMenu(self._build_main_menu())
        for pane in self.panes:
            pane.add_btn.setIcon(icons.svg_icon("plus"))
            for i, p in enumerate(pane.page_list):
                pane.tabbar.setTabIcon(i, p.icon())
        self.crumbs.set_location(self.crumbs.location)
        self.sidebar.rebuild()
        for p in self.all_folder_pages():  # иконки дисков зависят от темы
            if p.location == COMPUTER_LOCATION:
                p.computer.refresh()
        self._update_preview()

    # ------------------------------------------------------------ поиск
    def focus_search(self):
        self.search.setFocus()
        self.search.selectAll()

    def _search_changed(self, text):
        page = self.folder_page()
        if page is not None and not is_special(page.location):
            page.set_filter(text)
            self._update_status()

    def _deep_search(self):
        q = self.search.text().strip()
        if not q:
            return
        root = self.location()
        if is_special(root):
            root = os.path.expanduser("~")
        page = ResultsPage(root, q, hidden=self.cfg["show_hidden"])
        self.active_pane.add_page(page)
        page.focus_view()

    def open_tag(self, tid):
        cur = self.page()
        if getattr(cur, "tag", None) == tid:
            cur.refresh()
            return
        page = ResultsPage(os.path.expanduser("~"), "", tag=tid)
        if getattr(cur, "kind", "") == "folder" or getattr(cur, "tag", None) or getattr(cur, "swappable", False):
            self.active_pane.swap_current(page)   # как в Nautilus: в той же вкладке, «Назад» вернёт папку
        else:
            self.active_pane.add_page(page)
        page.focus_view()

    def open_trash(self):
        from .trashpage import TrashPage
        cur = self.page()
        if getattr(cur, "kind", "") == "trash":
            cur.refresh()
            return
        page = TrashPage(self.cfg)
        if getattr(cur, "kind", "") == "folder" or getattr(cur, "tag", None) or getattr(cur, "swappable", False):
            self.active_pane.swap_current(page)
        else:
            self.active_pane.add_page(page)
        page.focus_view()

    def go_back(self):
        page = self.page()
        prev = getattr(page, "prev_page", None)
        if getattr(page, "kind", "") != "folder" and prev is not None:
            self.active_pane.swap_current(prev)
            prev.focus_view()
            return
        self._page_call("go_back")

    def open_analyzer(self, path):
        if not path or is_special(path):
            path = os.path.expanduser("~")
        self.active_pane.add_page(AnalyzerPage(path))

    # ------------------------------------------------------------ открытие
    def open_paths(self, paths, page=None):
        paths = [p for p in paths if p and os.path.exists(p)]
        if not paths:
            return
        dirs = [p for p in paths if os.path.isdir(p)]
        files = [p for p in paths if not os.path.isdir(p)]
        if files:
            from . import recent
            recent.record(files)
        if dirs:
            if len(dirs) == 1 and not files and page is not None and getattr(page, "kind", "") == "folder":
                page.navigate(dirs[0])
                page.focus_view()
            elif len(dirs) == 1 and not files and page is not None and getattr(page, "tag", None) \
                    and page is self.page():
                self.navigate(dirs[0])   # папка из «Избранного» открывается в той же вкладке
            else:
                for d in dirs:
                    self.active_pane.add_tab(d, activate=d is dirs[-1])
        if len(files) > 15:
            if not csd.question(self, tr('Открыть файлы'), tr('Открыть сразу {0} файлов?').format(len(files))):
                return
        from . import archives, diskimages
        for f in files:
            if len(files) == 1 and diskimages.is_image(f) and diskimages.available():
                # образ диска по двойному щелчку подключается как диск (как в Проводнике Windows);
                # «Открыть как папку» — в контекстном меню
                self.mount_image(f)
                continue
            from . import appimage
            if appimage.is_appimage(f):
                appimage.launch(f, self)        # программа одним файлом — запускаем, а не открываем как архив
                continue
            if archives.is_browsable(f) and shutil.which("gio") and len(files) == 1:
                self.open_archive(f, page)
                continue
            if is_archive(f) and os.access(os.path.dirname(f), os.W_OK):
                # архивы распаковываем сами — рядом, в папку с именем архива, и сразу открываем её
                # здесь же (иначе система запускает свой архиватор, а тот — чужой файловый менеджер)
                self.ops.start("extract", [f], os.path.dirname(f), extra={"open_after": True})
                continue
            open_path(f)

    def _appimage_menu(self, m, path):
        """Пункты для AppImage: добавить в меню приложений / убрать оттуда."""
        from . import appimage
        if appimage.in_menu(path):
            def rm():
                appimage.remove_from_menu(path)
                self.toast(tr('Убрано из меню приложений'))
            m.addAction(icons.svg_icon("trash"), tr('Убрать из меню приложений'), rm)
        else:
            def add():
                from .utils import run_async

                def done(name):
                    if name:
                        self.toast(tr('«{0}» добавлено в меню приложений').format(name))
                    else:
                        csd.warning(self, tr('Запуск AppImage'), tr('Не удалось добавить в меню приложений'))
                run_async(lambda: appimage.add_to_menu(path), done)
            m.addAction(icons.svg_icon("grid"), tr('Добавить в меню приложений'), add)

    def open_phone(self, dev):
        from . import phones
        if dev.get("path") and os.path.isdir(dev["path"]):
            self.navigate(dev["path"])
            return
        self.toast(tr('Подключаю {0}…').format(dev["name"]))
        job = phones.PhoneMount(dev, self)
        self._phone_job = job

        def done(ok, path, err):
            if ok:
                phones.watcher().refresh()
                self.navigate(path)
            else:
                csd.warning(self, dev["name"], err or tr('Не удалось открыть телефон'))
        job.finished.connect(done)
        job.start()

    def import_photos_from(self, dev):
        """Импорт с телефона из боковой панели: сначала подключить память, потом окно импорта."""
        from . import phones, photoimport
        if dev.get("path") and os.path.isdir(dev["path"]):
            photoimport.dialog(dev["path"], self)
            return
        self.toast(tr('Подключаю {0}…').format(dev["name"]))
        job = phones.PhoneMount(dev, self)
        self._phone_job = job

        def done(ok, path, err):
            if ok:
                phones.watcher().refresh()
                photoimport.dialog(path, self)
            else:
                csd.warning(self, dev["name"], err or tr('Не удалось открыть телефон'))
        job.finished.connect(done)
        job.start()

    def compare_files(self, a, b):
        from .filecompare import CompareFilesDialog
        CompareFilesDialog(a, b, self).show()

    def run_action(self, action, paths):
        from . import actions
        cwd = self._target_dir() or os.path.dirname(paths[0])

        def done(ok, err):
            self._page_call("refresh")
            if ok:
                self.toast(tr('«{0}» — готово').format(action["name"]))
            else:
                csd.warning(self, action["name"], err or tr('неизвестная ошибка'))
        try:
            actions.run(action, paths, cwd, done)
            if not action.get("terminal"):
                self.toast(tr('«{0}» выполняется…').format(action["name"]))
        except Exception as e:  # noqa: BLE001
            csd.warning(self, action["name"], str(e))

    # ---- сейфы (зашифрованные папки) ----
    def _vault(self, name):
        from . import vaults
        return next((v for v in vaults.load() if v["name"] == name), None)

    def new_vault(self):
        from . import vaults
        if not vaults.available():
            csd.information(self, tr('Сейфы'), tr('Для сейфов нужна программа gocryptfs:\n\nsudo apt install gocryptfs'))
            return
        name = vaults.create_dialog(self)
        if name:
            self._vaults_changed()
            self.open_vault(name)

    def open_vault(self, name):
        from . import vaults
        v = self._vault(name)
        if v is None:
            return
        if vaults.is_open(v):
            self.navigate(vaults.mount_point(v))
            return
        path = vaults.unlock_dialog(v, self)
        if path:
            self._vaults_changed()
            self.navigate(path)
            self.toast(tr('Сейф «{0}» отперт. Он запрётся сам, когда вы закроете программу.').format(name))

    def lock_vault(self, name):
        from . import vaults
        v = self._vault(name)
        if v is None:
            return
        mp = vaults.mount_point(v)
        self.leave_location(mp)
        ok, err = vaults.lock(v)
        self._vaults_changed()
        if ok:
            self.toast(tr('Сейф «{0}» заперт').format(name))
        else:
            csd.warning(self, tr('Не удалось запереть'), err)

    def forget_vault(self, name):
        from . import vaults
        if csd.question(self, tr('Убрать сейф из списка'),
                        tr('Сейф «{0}» пропадёт из боковой панели. Зашифрованные данные останутся на месте.').format(name)):
            vaults.forget(name)
            self._vaults_changed()

    def _vaults_changed(self):
        for w in MainWindow.windows:
            try:
                w.sidebar.rebuild()
            except RuntimeError:
                pass

    def image_action(self, kind, paths, arg):
        """Поворот, уменьшение, смена формата, очистка метаданных — в фоне, без зависания окна."""
        from . import imagetools
        from .utils import run_async
        if kind == "strip":
            if not csd.question(self, tr('Убрать данные из фото'),
                                tr('Из {0} будут удалены место съёмки (GPS), модель камеры, дата и другие сведения. '
                                   'Сами снимки не изменятся. Отменить это нельзя. Продолжить?').format(items_text(len(paths))),
                                yes=tr('Убрать')):
                return
        fn = {"rotate": imagetools.rotate, "resize": imagetools.resize, "convert": imagetools.convert,
              "strip": imagetools.strip_metadata}[kind]
        self.toast(tr('Обработка изображений: {0}…').format(items_text(len(paths))))
        dirs = sorted({os.path.dirname(p) for p in paths})
        self._dirs_busy(dirs, True)

        def work():
            return fn(paths, arg) if arg is not None else fn(paths)

        def done(res):
            self._dirs_busy(dirs, False)
            n, errors, created = res or (0, [tr('неизвестная ошибка')], [])
            for p in paths:
                thumbnails.loader().invalidate(p)
            self._page_call("refresh")
            if created:
                page = self.folder_page()
                if page is not None:
                    page.select_when_ready(created)
            if errors:
                csd.warning(self, tr('Не всё получилось'), "\n".join(errors[:10]))
            else:
                self.toast(tr('Готово: {0}').format(items_text(n)))
        run_async(work, done)

    def open_archive(self, path, page=None):
        """Архив — как папка (только чтение). Если система не умеет, распаковываем рядом, как раньше."""
        from . import archives
        job = archives.ArchiveMount(path, self)
        self._arch_job = job
        self.toast(tr('Открываю архив…'))

        def done(ok, mpath, err):
            if ok and mpath:
                pg = page if page is not None and getattr(page, "kind", "") == "folder" else self.folder_page()
                if pg is None:
                    self.active_pane.add_tab(mpath)
                else:
                    pg.navigate(mpath)
                    pg.focus_view()
            elif is_archive(path) and os.access(os.path.dirname(path), os.W_OK):
                log(f"archive mount failed ({err}), extracting instead")
                self.ops.start("extract", [path], os.path.dirname(path), extra={"open_after": True})
            else:
                csd.warning(self, tr('Не удалось открыть архив'), err or path)
        job.finished.connect(done)
        job.start()

    def close_archive(self, page, root, src):
        from . import archives
        for p in self.all_folder_pages():
            if p.location == root or p.location.startswith(root + "/"):
                p.navigate(os.path.dirname(src) if src and os.path.isdir(os.path.dirname(src)) else os.path.expanduser("~"))
        if src:
            QTimer.singleShot(300, lambda: archives.unmount(src))

    def reveal(self, path):
        page = self.folder_page()
        d = os.path.dirname(path)
        if page is None:
            page = self.active_pane.add_tab(d)
        else:
            page.navigate(d)
        page.select_when_ready([path])

    # ------------------------------------------------------------ контекстное меню
    @staticmethod
    def _writable_dir(d):
        """Можно ли менять содержимое папки (образ, CD, общая папка «только чтение» — нельзя)."""
        if not d or is_special(d):
            return True
        try:
            return os.access(d, os.W_OK)
        except OSError:
            return False

    def _paths_writable(self, paths):
        return all(self._writable_dir(os.path.dirname(p.rstrip("/"))) for p in paths)

    def _readonly_toast(self):
        self.toast(tr('Здесь только чтение — файлы можно открывать и копировать, но не изменять'))

    def quick_menu(self, page, pos, paths):
        """Короткое меню кнопки «⋯» на плитке (как в Проводнике Windows 11): ряд значков для частых
        действий, самое нужное списком и «Все действия…» — полное контекстное меню."""
        from PySide6.QtWidgets import QWidgetAction, QToolButton
        if not paths:
            return
        I = icons.svg_icon
        p0 = paths[0]
        single = len(paths) == 1
        m = Menu(self)
        row = QWidget()
        hl = QHBoxLayout(row)
        hl.setContentsMargins(8, 4, 8, 4)
        hl.setSpacing(4)

        def btn(sym, tip, fn):
            b = QToolButton()
            b.setIcon(I(sym))
            b.setIconSize(QSize(18, 18))
            b.setAutoRaise(True)
            b.setFixedSize(34, 34)
            b.setToolTip(tip)
            b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(lambda: (m.close(), fn()))
            hl.addWidget(b)

        rw = self._paths_writable(paths)
        if rw:
            btn("cut", self._kt(tr('Вырезать\tCtrl+X'), "cut").replace("\t", " — "), lambda: self.copy_selected(True, paths))
        btn("copy", self._kt(tr('Копировать\tCtrl+C'), "copy").replace("\t", " — "), lambda: self.copy_selected(False, paths))
        if single and rw:
            btn("rename", tr('Переименовать'), lambda: self.rename(paths))
        if any(os.path.isfile(p) for p in paths):
            from . import sendto

            def send_menu():
                sm = Menu(self)
                if sendto.build_menu(sm, paths, I):
                    from PySide6.QtGui import QCursor
                    sm.exec(QCursor.pos())
            btn("send", tr('Отправить'), send_menu)
        if rw:
            btn("trash", tr('В корзину'), lambda: self.trash_selected(paths))
        hl.addStretch()
        wa = QWidgetAction(m)
        wa.setDefaultWidget(row)
        m.addAction(wa)
        m.addSeparator()
        from . import diskimages, appimage
        if single and diskimages.is_image(p0) and diskimages.available():
            m.addAction(I("drive"), tr('Подключить образ как диск'), lambda: self.mount_image(p0))
            if not p0.lower().endswith(".iso"):
                m.addAction(I("drive"), tr('Подключить образ для записи'), lambda: self.mount_image(p0, True))
        elif single and appimage.is_appimage(p0):
            m.addAction(I("play"), tr('Запустить'), lambda: appimage.launch(p0, self))
            self._appimage_menu(m, p0)
        else:
            m.addAction(I("open"), tr('Открыть'), lambda: self.open_paths(paths, page))
        if single and not os.path.isdir(p0):
            ow = m.addMenu(tr('Открыть с помощью'))
            mime = mime_for(p0)
            default = default_app_id(mime.name())
            for app in apps_for_mime(mime)[:8]:
                ic = QIcon.fromTheme(app["icon"]) if app["icon"] and not app["icon"].startswith("/") else QIcon(app["icon"])
                ow.addAction(ic, app["name"] + (tr(' (по умолчанию)') if app["id"] == default else ""),
                             lambda a=app: launch_app(a, paths))
            ow.addSeparator()
            ow.addAction(tr('Другое приложение…'), lambda: OpenWithDialog(paths, self).exec())
        if single and os.path.isdir(p0):
            m.addAction(I("plus"), tr('Открыть в новой вкладке'), lambda: self.active_pane.add_tab(p0, activate=False))
        m.addSeparator()
        starred = all(tags.STAR in tags.store().tags_for(p) for p in paths)
        m.addAction(I("star"), tr('Убрать из избранного') if starred else tr('Добавить в избранное'),
                    lambda: tags.store().set_tag(paths, tags.STAR, not starred))
        if single:
            from . import notes
            m.addAction(I("note"), tr('Изменить заметку…') if notes.store().get(p0) else tr('Заметка…'),
                        lambda: self.edit_note(p0))
        m.addAction(I("copy"), tr('Копировать путь'), lambda: QApplication.clipboard().setText("\n".join(paths)))
        if single and (diskimages.is_image(p0) or p0.lower().endswith(".dmg")):
            from . import usbwriter
            if usbwriter.available():
                m.addAction(I("usb"), tr('Записать на флешку…'), lambda: usbwriter.dialog(p0, self))
            if not p0.lower().endswith(".dmg"):
                usbwriter.image_menu(m, p0, self)
        if not single and paths and all(x.lower().endswith(".iso") and os.path.isfile(x) for x in paths):
            from . import multiboot
            m.addAction(I("usb"), tr('Добавить на мультизагрузочную флешку…'),
                        lambda: multiboot.dialog(self, add=list(paths)))
        if single and os.path.isfile(p0):
            from .checksums import ChecksumDialog
            m.addAction(I("check"), tr('Контрольная сумма…'), lambda: ChecksumDialog(p0, self).exec())
        m.addAction(I("info"), tr('Свойства'), lambda: self.properties(paths))
        m.addSeparator()
        m.addAction(I("menu"), tr('Все действия…'), lambda: self.context_menu(page, pos, paths))
        m.exec(pos)

    def context_menu(self, page, pos, paths):
        m = Menu(self)
        loc = getattr(page, "location", "")
        in_trash = os.path.normpath(loc) == os.path.normpath(trash_files_dir()) and page.kind in ("folder", "trash")
        is_folder_page = getattr(page, "kind", "") == "folder" and not is_special(loc)
        I = icons.svg_icon
        if not paths:
            if not is_folder_page and not in_trash:
                return
            if in_trash:
                m.addAction(I("trash"), tr('Очистить корзину'), self.empty_trash)
                m.exec(pos)
                return
            here_rw = self._writable_dir(loc)
            nf = m.addAction(I("folder-plus"), self._kt(tr('Новая папка\tCtrl+Shift+N'), "new_folder"), self.new_folder)
            nf.setEnabled(here_rw)
            nm = m.addMenu(I("file-plus"), tr('Новый документ'))
            nm.setEnabled(here_rw)
            nm.addAction(tr('Пустой текстовый файл'), lambda: self.new_file(None))
            tdir = templates_dir()
            if tdir:
                for t in sorted(os.listdir(tdir)):
                    if not t.startswith("."):
                        nm.addAction(os.path.splitext(t)[0], lambda t=t: self.new_file(os.path.join(tdir, t)))
            clip, cut = fileops.get_clipboard()
            md = QApplication.clipboard().mimeData()
            has_img = not clip and md is not None and md.hasImage()
            has_txt = not clip and not has_img and md is not None and md.hasText() and bool(md.text().strip())
            label = tr('Вставить картинку из буфера\tCtrl+V') if has_img else \
                tr('Вставить текст как файл\tCtrl+V') if has_txt else tr('Вставить\tCtrl+V')
            pa = m.addAction(I("paste"), self._kt(label, "paste"), lambda: self.paste())
            pa.setEnabled((bool(clip) or has_img or has_txt) and here_rw)
            from . import photoimport
            if photoimport.is_phone_path(loc):
                m.addSeparator()
                m.addAction(I("image"), tr('Импортировать фото и видео…'), lambda: photoimport.dialog(loc, self))
            m.addSeparator()
            m.addAction(I("refresh"), self._kt(tr('Обновить'), "refresh"), lambda: getattr(page, "refresh", lambda: None)())
            m.addAction(self._kt(tr('Выделить всё\tCtrl+A'), "select_all"), lambda: page.select_all())
            vm = m.addMenu(I("grid"), tr('Вид'))
            for mode, label in (("icons", tr('Значки')), ("list", tr('Список')), ("details", tr('Таблица')),
                                ("gallery", tr('Галерея'))):
                a = vm.addAction(label, lambda m_=mode: self.set_view_mode(m_))
                a.setCheckable(True)
                a.setChecked(self.cfg["view_mode"] == mode)
            sm = m.addMenu(tr('Сортировка'))
            for col, label in ((0, tr('По имени')), (1, tr('По размеру')), (2, tr('По типу')), (3, tr('По дате изменения'))):
                a = sm.addAction(label, lambda c=col: self._sort(page, c))
                a.setCheckable(True)
                a.setChecked(page.proxy.sortColumn() == col)
            sm.addSeparator()
            desc = sm.addAction(tr('По убыванию'), lambda: self._sort(page, page.proxy.sortColumn(), toggle=True))
            desc.setCheckable(True)
            desc.setChecked(page.proxy.sortOrder() == Qt.DescendingOrder)
            ha = m.addAction(I("eye"), self._kt(tr('Показывать скрытые\tCtrl+H'), "hidden"))
            ha.setCheckable(True)
            ha.setChecked(self.cfg["show_hidden"])
            ha.toggled.connect(self.hidden_menu_action.setChecked)
            m.addSeparator()
            m.addAction(I("terminal"), self._kt(tr('Открыть в терминале\tF4'), "terminal"), self.terminal_here)
            m.addAction(I("pie"), tr('Анализ занятого места'), lambda: self.open_analyzer(loc))
            m.addAction(I("star"), self._kt(tr('Закрепить в быстром доступе\tCtrl+D'), "bookmark"), self.bookmark_current)
            m.addAction(I("copy"), tr('Копировать путь'), lambda: self.copy_path([loc]))
            m.addSeparator()
            m.addAction(I("info"), self._kt(tr('Свойства\tAlt+Enter'), "properties"), lambda: self.properties([loc]))
            m.exec(pos)
            return

        single = len(paths) == 1
        p0 = paths[0]
        dirs = [p for p in paths if os.path.isdir(p)]
        if in_trash:
            from .trashpage import restore_to
            m.addAction(I("restore"), tr('Восстановить'), lambda: (self.restore(paths), self._page_call("refresh")))
            m.addAction(I("folder"), tr('Восстановить в…'), lambda: restore_to(page, paths))
            m.addAction(I("trash"), tr('Удалить навсегда'), lambda: self.delete_selected(paths))
            m.addSeparator()
            m.addAction(I("info"), tr('Свойства'), lambda: self.properties(paths))
            m.exec(pos)
            return
        from . import diskimages, appimage
        if single and diskimages.is_image(p0) and diskimages.available():
            m.addAction(I("drive"), tr('Подключить образ как диск'), lambda: self.mount_image(p0))
            if not p0.lower().endswith(".iso"):
                m.addAction(I("drive"), tr('Подключить образ для записи'), lambda: self.mount_image(p0, True))
        elif single and appimage.is_appimage(p0):
            m.addAction(I("play"), tr('Запустить'), lambda: appimage.launch(p0, self))
            self._appimage_menu(m, p0)
        else:
            m.addAction(I("open"), tr('Открыть'), lambda: self.open_paths(paths, page))
        if single and (diskimages.is_image(p0) or p0.lower().endswith(".dmg")):
            from . import usbwriter
            if usbwriter.available():
                m.addAction(I("usb"), tr('Записать на флешку…'), lambda: usbwriter.dialog(p0, self))
            if not p0.lower().endswith(".dmg"):
                usbwriter.image_menu(m, p0, self)
        if not single and paths and all(x.lower().endswith(".iso") and os.path.isfile(x) for x in paths):
            from . import multiboot
            m.addAction(I("usb"), tr('Добавить на мультизагрузочную флешку…'),
                        lambda: multiboot.dialog(self, add=list(paths)))
        if single and not os.path.isdir(p0):
            ow = m.addMenu(tr('Открыть с помощью'))
            mime = mime_for(p0)
            default = default_app_id(mime.name())
            for app in apps_for_mime(mime)[:12]:
                ic = QIcon.fromTheme(app["icon"]) if app["icon"] and not app["icon"].startswith("/") else QIcon(app["icon"])
                ow.addAction(ic, app["name"] + (tr(' (по умолчанию)') if app["id"] == default else ""),
                             lambda a=app: launch_app(a, paths))
            ow.addSeparator()
            ow.addAction(tr('Другое приложение…'), lambda: OpenWithDialog(paths, self).exec())
        if dirs:
            m.addAction(I("plus"), tr('Открыть в новой вкладке'), lambda: [self.active_pane.add_tab(d, activate=False) for d in dirs])
            m.addAction(I("dual"), tr('Открыть в другой панели'), lambda: self.open_in_other_pane(dirs[0], self.active_pane))
        if page.kind in ("search", "analyzer"):
            m.addAction(I("folder"), tr('Открыть расположение'), lambda: self.reveal(p0))
        m.addSeparator()
        rw = self._paths_writable(paths)
        wr = []           # действия, которые меняют папку: в «только чтение» они выключены
        wr.append(m.addAction(I("cut"), self._kt(tr('Вырезать\tCtrl+X'), "cut"), lambda: self.copy_selected(True, paths)))
        m.addAction(I("copy"), self._kt(tr('Копировать\tCtrl+C'), "copy"), lambda: self.copy_selected(False, paths))
        if single and os.path.isdir(p0):
            clip, _ = fileops.get_clipboard()
            pa = m.addAction(I("paste"), tr('Вставить в папку'), lambda: self.paste(p0))
            pa.setEnabled(bool(clip))
        m.addAction(self._kt(tr('Копировать путь\tCtrl+Shift+C'), "copy_path"), lambda: self.copy_path(paths))
        if self.cfg["dual"]:
            m.addAction(self._kt(tr('Копировать в другую панель\tF7'), "copy_other"), lambda: self.to_other_pane("copy", paths))
            m.addAction(self._kt(tr('Переместить в другую панель\tF8'), "move_other"), lambda: self.to_other_pane("move", paths))
        m.addSeparator()
        wr.append(m.addAction(I("rename"), self._kt(tr('Переименовать…\tF2'), "rename") if not single else self._kt(tr('Переименовать\tF2'), "rename"), lambda: self.rename(paths)))
        if dirs:
            from . import foldercolors
            cm = m.addMenu(I("palette"), tr('Цвет папки'))
            cur = foldercolors.store().get(dirs[0]) if len(dirs) == 1 else None
            a0 = cm.addAction(tr('По умолчанию'), lambda: foldercolors.store().set(dirs, None))
            a0.setCheckable(True)
            a0.setChecked(cur is None)
            cm.addSeparator()
            for cname, ccol in foldercolors.COLORS:
                act = cm.addAction(color_dot(ccol), cname, lambda c=ccol: foldercolors.store().set(dirs, c))
                act.setCheckable(True)
                act.setChecked(cur == ccol)
            cm.addSeparator()
            own = cur if cur and cur not in dict((c, 1) for _n, c in foldercolors.COLORS) and cur != "accent" else None
            ca = cm.addAction(color_dot(own) if own else I("palette"), tr('Свой цвет…'),
                              lambda: self._pick_folder_color(dirs, cur))
            ca.setCheckable(True)
            ca.setChecked(bool(own))
        tm = m.addMenu(I("tag"), tr('Метки'))
        for tid, label, color in tags.TAG_COLORS:
            has = all(tid in tags.store().tags_for(p) for p in paths)
            a = tm.addAction(color_dot(color), label)
            a.setCheckable(True)
            a.setChecked(has)
            a.toggled.connect(lambda on, t=tid: tags.store().set_tag(paths, t, on))
        tm.addSeparator()
        tm.addAction(tr('Снять все метки'), lambda: tags.store().clear(paths))
        starred = all(tags.STAR in tags.store().tags_for(x) for x in paths)
        m.addAction(I("star"), tr('Убрать из избранного') if starred else tr('Добавить в избранное'),
                    lambda: tags.store().set_tag(paths, tags.STAR, not starred))
        if single:
            from . import notes
            has_note = bool(notes.store().get(p0))
            m.addAction(I("note"), self._kt(tr('Изменить заметку…') if has_note else tr('Заметка…'), "note"),
                        lambda: self.edit_note(p0))
        if single and not os.path.isdir(p0) and mime_for(p0).name().startswith("image/"):
            m.addAction(I("computer"), tr('Сделать фоном рабочего стола'), lambda: self.set_wallpaper(p0))

        from . import imagetools, sendto
        imgs = [x for x in paths if imagetools.is_image(x)]
        if imgs:
            im = m.addMenu(I("image"), tr('Изображение') if len(imgs) == 1 else tr('Изображения ({0})').format(len(imgs)))
            im.addAction(I("refresh"), tr('Повернуть вправо'), lambda: self.image_action("rotate", imgs, 90))
            im.addAction(I("refresh"), tr('Повернуть влево'), lambda: self.image_action("rotate", imgs, -90))
            im.addSeparator()
            rm = im.addMenu(tr('Уменьшить (копия)'))
            for px, label in imagetools.SIZES:
                rm.addAction(label, lambda px=px: self.image_action("resize", imgs, px))
            cm = im.addMenu(tr('Сохранить как (копия)'))
            for ext, label in imagetools.FORMATS:
                cm.addAction(label, lambda ext=ext: self.image_action("convert", imgs, ext))
            im.addSeparator()
            im.addAction(tr('Убрать место съёмки и данные камеры'), lambda: self.image_action("strip", imgs, None))
            im.addSeparator()
            im.addAction(I("photos"), self._kt(tr('Обработать фото…'), "batch_photos"),
                         lambda: self.batch_photos(imgs))
        if len(paths) == 2 and all(os.path.isfile(x) for x in paths):
            m.addAction(I("dual"), tr('Сравнить файлы'), lambda: self.compare_files(*paths))
        from . import actions as _acts
        mine = [x for x in _acts.load() if _acts.applies(x, paths)]
        am = m.addMenu(I("terminal"), tr('Действия'))
        from . import convert as _conv
        if _conv.build_menu(am, paths, self, I) and mine:
            am.addSection(tr('Свои действия'))
        for act in mine:
            am.addAction(act["name"], lambda a=act: self.run_action(a, paths))
        if mine:
            am.addSeparator()
        am.addAction(tr('Настроить действия…'), lambda: _acts.editor(self))
        if not any(os.path.isdir(x) for x in paths):
            sm = Menu(self)
            sm.setTitle(tr('Отправить'))
            sm.setIcon(I("forward"))
            if sendto.build_menu(sm, paths, I):
                m.addMenu(sm)
        wr.append(m.addAction(I("archive"), tr('Сжать в ZIP'), lambda: self.compress(paths)))
        from . import archives as _arch
        if single and _arch.is_browsable(p0):
            m.addAction(I("open"), tr('Открыть как папку'), lambda: self.open_archive(p0, page))
        arch = [p for p in paths if is_archive(p)]
        if arch:
            wr.append(m.addAction(I("archive"), tr('Извлечь сюда'), lambda: self.ops.start("extract", arch, os.path.dirname(arch[0]))))
        from .utils import is_slow_path
        if single and not is_slow_path(p0):   # облака и сетевые папки не хранят ссылки
            wr.append(m.addAction(tr('Создать ссылку'), lambda: self.make_link(p0)))
        if dirs and single:
            if all(d in self.sidebar.bookmarks for d in dirs):
                m.addAction(I("star"), tr('Убрать из быстрого доступа'), lambda: [self.sidebar.remove_bookmark(d) for d in dirs])
            else:
                m.addAction(I("star"), tr('Закрепить в быстром доступе'), lambda: self.sidebar.add_bookmarks(dirs))
            m.addAction(I("terminal"), tr('Открыть в терминале'), lambda: open_terminal(p0))
            m.addAction(I("pie"), tr('Анализ занятого места'), lambda: self.open_analyzer(p0))
        from . import cloudstate
        if cloudstate.is_cloud(p0):
            m.addSeparator()
            pinned = all(cloudstate.is_pinned(x) for x in paths)
            a = m.addAction(I("download"), tr('Всегда хранить на этом компьютере'))
            a.setCheckable(True)
            a.setChecked(pinned)
            a.setToolTip(tr('Файлы скачиваются заранее и открываются без интернета'))
            a.toggled.connect(lambda on, ps=list(paths): self._cloud_pin(ps, on))
            if not pinned:
                m.addAction(I("download"), tr('Скачать сейчас'), lambda ps=list(paths): self._cloud_download(ps))
        m.addSeparator()
        if single and os.path.isfile(p0):
            from . import checksums
            if checksums.is_sum_list(p0):
                m.addAction(I("check"), tr('Проверить файлы по этому списку'),
                            lambda: checksums.VerifyListDialog(p0, self).exec())
            m.addAction(I("check"), tr('Контрольная сумма…'), lambda: checksums.ChecksumDialog(p0, self).exec())
            m.addSeparator()
        wr.append(m.addAction(I("trash"), self._kt(tr('Переместить в корзину\tDelete'), "trash"), lambda: self.trash_selected(paths)))
        wr.append(m.addAction(self._kt(tr('Удалить навсегда\tShift+Delete'), "delete"), lambda: self.delete_selected(paths)))
        if not rw:
            for act in wr:
                act.setEnabled(False)
                act.setToolTip(tr('Только чтение'))
            m.setToolTipsVisible(True)
        m.addSeparator()
        m.addAction(I("info"), self._kt(tr('Свойства\tAlt+Enter'), "properties"), lambda: self.properties(paths))
        m.exec(pos)

    def _cloud_pin(self, paths, on):
        from . import cloudstate
        cloudstate.set_pinned(paths, on)
        self.toast(tr('Скачиваю на этот компьютер: {0}').format(items_text(len(paths))) if on
                   else tr('Файлы будут храниться только в облаке'))
        self._page_call("refresh")

    def _cloud_download(self, paths):
        from . import cloudstate
        self.toast(tr('Скачиваю на этот компьютер: {0}').format(items_text(len(paths))))
        cloudstate.warm(paths)

    def _sort(self, page, col, toggle=False):
        order = page.proxy.sortOrder()
        if toggle:
            order = Qt.DescendingOrder if order == Qt.AscendingOrder else Qt.AscendingOrder
        page.details.sortByColumn(col, order)

    # ------------------------------------------------------------ операции
    def selection(self, paths=None):
        if paths is not None:
            return paths
        p = self.page()
        return p.selected_paths() if p else []

    def _target_dir(self):
        page = self.folder_page()
        if page is None or is_special(page.location):
            return None
        return page.location

    def copy_selected(self, cut, paths=None):
        if QApplication.focusWidget() is self.search:
            return
        paths = self.selection(paths)
        if not paths:
            return
        if cut and not self._paths_writable(paths):
            self._readonly_toast()     # вырезать отсюда нельзя — только скопировать
            return
        fileops.set_clipboard(paths, cut)
        for p in self.all_folder_pages():
            p.set_cut_paths(paths if cut else [])
        self.toast(f"{tr('Вырезано') if cut else tr('Скопировано')}: {items_text(len(paths))}")

    def _clipboard_changed(self):
        clip, cut = fileops.get_clipboard()
        for p in self.all_folder_pages():
            p.set_cut_paths(clip if cut else [])

    def paste(self, target=None):
        target = target or self._target_dir()
        if not target:
            return
        if not self._writable_dir(target):
            self._readonly_toast()
            return
        paths, cut = fileops.get_clipboard()
        if not paths:
            self._paste_content(target)
            return
        self.ops.start("move" if cut else "copy", paths, target)
        if cut:
            QApplication.clipboard().clear()

    def _paste_content(self, target):
        """В буфере не файлы, а картинка (снимок экрана) или текст — сохраняем их в папку новым файлом."""
        import time as _t
        md = QApplication.clipboard().mimeData()
        if md is None or is_special(target) or not os.path.isdir(target):
            return
        stamp = _t.strftime("%Y-%m-%d %H-%M-%S")
        made = None
        try:
            if md.hasImage():
                img = QApplication.clipboard().image()
                if img.isNull():
                    return
                name = unique_name(target, tr('Изображение {0}').format(stamp) + ".png")
                made = os.path.join(target, name)
                if not img.save(made, "PNG"):
                    raise OSError(tr('не удалось сохранить'))
                self.toast(tr('Картинка из буфера сохранена: {0}').format(name))
            elif md.hasText() and md.text().strip():
                name = unique_name(target, tr('Текст {0}').format(stamp) + ".txt")
                made = os.path.join(target, name)
                with open(made, "w", encoding="utf-8") as f:
                    f.write(md.text())
                self.toast(tr('Текст из буфера сохранён: {0}').format(name))
        except OSError as e:
            self.toast(tr('Не удалось вставить: {0}').format(e))
            return
        page = self.folder_page()
        if made and page is not None and os.path.normpath(page.location) == os.path.normpath(target):
            from PySide6.QtCore import QTimer
            # файл появится в списке через мгновение — выделяем и сразу предлагаем переименовать
            QTimer.singleShot(400, lambda: page.select_paths([made], edit=True))

    def do_drop(self, paths, target, kind):
        if kind == "trash":
            self.trash_selected(paths)
        else:
            self.ops.start(kind, paths, target)

    def to_other_pane(self, kind, paths=None):
        if not self.cfg["dual"]:
            self.toast(tr('Включите режим двух панелей (F3)'))
            return
        paths = self.selection(paths)
        other = self.other_pane().current()
        dest = getattr(other, "location", None)
        if not paths or not dest or is_special(dest):
            return
        self.ops.start(kind, paths, dest)

    def trash_selected(self, paths=None):
        paths = self.selection(paths)
        if not paths:
            return
        if not self._paths_writable(paths):
            self._readonly_toast()
            return
        loc = self.location()
        if os.path.normpath(loc) == os.path.normpath(trash_files_dir()):
            return self.delete_selected(paths)
        from .netmounts import place_for_path, SERVICES_WITH_TRASH
        places = [place_for_path(p) for p in paths]
        if any(pl and pl.get("service") not in SERVICES_WITH_TRASH for pl in places):
            # FTP, SFTP, SMB, WebDAV через rclone: корзины нет, удаление окончательное — спрашиваем
            name = f"«{os.path.basename(paths[0])}»" if len(paths) == 1 else items_text(len(paths))
            if csd.ask(self, tr('Удалить навсегда'),
                       tr('На этом сервере нет корзины. Удалить {0} без возможности восстановления?').format(name),
                       [(tr('Отмена'), "no", "normal"), (tr('Удалить'), "yes", "danger")]) != "yes":
                return
        elif self.cfg.get("confirm_trash"):
            if not csd.question(self, tr('В корзину'), tr('Переместить в корзину {0}?').format(items_text(len(paths))),
                                yes=tr('В корзину')):
                return
        self.ops.start("trash", paths)

    def delete_selected(self, paths=None):
        paths = self.selection(paths)
        if not paths:
            return
        if not self._paths_writable(paths):
            self._readonly_toast()
            return
        name = f"«{os.path.basename(paths[0])}»" if len(paths) == 1 else items_text(len(paths))
        if csd.ask(self, tr('Удалить навсегда'), tr('Удалить {0} без возможности восстановления?').format(name),
                   [(tr('Отмена'), "no", "normal"), (tr('Удалить'), "yes", "danger")]) == "yes":
            self.ops.start("delete", paths, record=False)

    def restore(self, paths):
        n = 0
        for p in paths:
            try:
                fileops.restore_from_trash(p)
                n += 1
            except OSError as e:
                csd.warning(self, tr('Не удалось восстановить'), f"{os.path.basename(p)}: {e}")
        if n:
            self.toast(tr('Восстановлено: {0}').format(items_text(n)))
            self.sidebar.update_trash_icon()

    def empty_trash(self):
        n = fileops.trash_count()
        if not n:
            self.toast(tr('Корзина уже пуста'))
            return
        if csd.ask(self, tr('Очистить корзину'), tr('Удалить навсегда все {0} из корзины?').format(items_text(n)),
                   [(tr('Отмена'), "no", "normal"), (tr('Очистить'), "yes", "danger")]) == "yes":
            QApplication.setOverrideCursor(Qt.WaitCursor)
            try:
                fileops.empty_trash()
            finally:
                QApplication.restoreOverrideCursor()
            self.toast(tr('Корзина очищена'))
            self.sidebar.update_trash_icon()
            for p in self.all_folder_pages():
                if os.path.normpath(p.location) == os.path.normpath(trash_files_dir()):
                    p.refresh()

    def new_folder(self):
        target = self._target_dir()
        if not target:
            return
        if not self._writable_dir(target):
            self._readonly_toast()
            return
        name = unique_name(target, tr('Новая папка'))
        path = os.path.join(target, name)
        try:
            os.mkdir(path)
        except OSError as e:
            csd.warning(self, tr('Ошибка'), tr('Не удалось создать папку: {0}').format(e.strerror))
            return
        self.ops.record(("created", [path]))
        self.folder_page().select_when_ready([path], edit=True)

    def new_file(self, template):
        target = self._target_dir()
        if not target:
            return
        base = os.path.basename(template) if template else tr('Новый документ.txt')
        path = os.path.join(target, unique_name(target, base))
        try:
            if template:
                import shutil
                shutil.copy(template, path)
            else:
                open(path, "x").close()
        except OSError as e:
            csd.warning(self, tr('Ошибка'), tr('Не удалось создать файл: {0}').format(e.strerror))
            return
        self.ops.record(("created", [path]))
        self.folder_page().select_when_ready([path], edit=True)

    def rename(self, paths=None):
        paths = self.selection(paths)
        if not paths:
            return
        if not self._paths_writable(paths):
            self._readonly_toast()
            return
        page = self.page()
        if len(paths) == 1 and getattr(page, "kind", "") == "folder":
            page.select_paths(paths)
            page.start_rename()
            return
        if len(paths) == 1:
            old = paths[0]
            new, ok = csd.get_text(self, tr('Переименовать'), tr('Новое имя:'), os.path.basename(old))
            if ok and new and new != os.path.basename(old):
                dst = os.path.join(os.path.dirname(old), new)
                if os.path.exists(dst):
                    csd.warning(self, tr('Ошибка'), tr('Такое имя уже есть'))
                    return
                os.rename(old, dst)
                tags.store().moved(old, dst)
                self.ops.record(("rename", (old, dst)))
                self._page_call("refresh")
            return
        dlg = BatchRenameDialog(paths, self)
        if dlg.exec():
            pairs = getattr(dlg, "done_pairs", [])
            if pairs:
                self.ops.record(("rename_batch", list(pairs)))   # Ctrl+Z вернёт все имена разом
            self.toast(tr('Переименовано: {0} · Ctrl+Z — отменить всё').format(items_text(len(pairs))))

    def compress(self, paths):
        d = os.path.dirname(paths[0])
        base = os.path.splitext(os.path.basename(paths[0]))[0] if len(paths) == 1 else tr('Архив')
        out = os.path.join(d, unique_name(d, base + ".zip"))
        self.ops.start("compress", paths, d, extra={"output": out})

    def set_wallpaper(self, path):
        from .utils import set_wallpaper
        if set_wallpaper(path):
            self.toast(tr('Фон рабочего стола изменён'))
        else:
            csd.warning(self, tr('Ошибка'), tr('Не удалось сменить фон'))

    def make_link(self, path):
        d = os.path.dirname(path)
        dst = os.path.join(d, unique_name(d, tr('Ссылка на {0}').format(os.path.basename(path))))
        try:
            os.symlink(path, dst)
            self.ops.record(("created", [dst]))
        except OSError as e:
            csd.warning(self, tr('Ошибка'), str(e.strerror))

    def copy_path(self, paths=None):
        paths = self.selection(paths) or [self.location()]
        QApplication.clipboard().setText("\n".join(paths))
        self.toast(tr('Путь скопирован'))

    def properties(self, paths=None):
        paths = self.selection(paths)
        if not paths:
            loc = self.location()
            if is_special(loc):
                return
            paths = [loc]
        PropertiesDialog(paths, self).exec()
        self._update_preview()

    def undo(self):
        if QApplication.focusWidget() is self.search:
            return
        msg = self.ops.undo()
        self.toast(msg or tr('Нечего отменять'))

    def toggle_terminal(self):
        """Встроенный терминал внизу окна. Без библиотеки pyte — внешний терминал."""
        from . import terminal
        if self.term_panel is not None and self.term_panel.isVisible():
            self._close_terminal()
            return
        if not terminal.HAVE_PYTE:
            self.toast(tr('Встроенный терминал недоступен (нет модуля pyte) — открываю обычный'))
            self.terminal_here()
            return
        loc = self._target_dir() or os.path.expanduser("~")
        if self.term_panel is None:
            self.term_panel = terminal.TerminalPanel(loc, lambda p: open_terminal(p) or self.toast(tr('Терминал не найден')))
            self.term_panel.closed.connect(self._close_terminal)
            self.content_split.addWidget(self.term_panel)
            h = self.content_split.height()
            self.content_split.setSizes([max(200, h - 240), 240])
        else:
            self.term_panel.follow(loc)
        self.term_panel.show()
        self.term_panel.view.setFocus()

    def _close_terminal(self):
        if self.term_panel is None:
            return
        panel = self.term_panel
        self.term_panel = None
        panel.stop()
        panel.hide()
        panel.deleteLater()
        self._page_call("focus_view")

    def terminal_here(self):
        loc = self._target_dir() or os.path.expanduser("~")
        if not open_terminal(loc):
            self.toast(tr('Терминал не найден'))

    def bookmark_current(self):
        loc = self._target_dir()
        if loc:
            self.sidebar.add_bookmarks([loc])
            self.toast(tr('«{0}» закреплена в быстром доступе').format(display_name(loc)))

    def mount_device(self, device):
        from .pages import Mounter, device_fstype
        from . import diskimages
        fs = device_fstype(device)
        if fs in diskimages.CRYPT_FS:
            self.unlock_device(device, fs)
            return
        self.toast(tr('Подключение раздела…'))
        m = Mounter(device, self)
        self._mounter = m

        def ok(path, note):
            self.sidebar.refresh_drives()
            self.navigate(path)
            if note:
                csd.information(self, tr('Раздел подключён'), note + "\n\n" + NTFS_HINT_SHORT)

        def fail(err, kind):
            self.sidebar.refresh_drives()
            if kind == "apfs-driver":
                self._offer_apfs_driver(device)
            elif kind == "ntfs":
                from .pages import NTFS_HINT
                csd.warning(self, tr('Не удалось подключить раздел NTFS'), tr('{0}\n\nПодробности: {1}').format(NTFS_HINT, err))
            else:
                csd.warning(self, tr('Не удалось подключить раздел'), err)
        from .qtutil import on_ui
        on_ui(m.mounted, ok, self)
        on_ui(m.failed, fail, self)
        m.start()

    def unlock_device(self, device, fstype):
        """Зашифрованный раздел (LUKS, BitLocker): пароль → отпереть → подключить → открыть."""
        from . import diskimages
        from .utils import run_async
        from .pages import unmounted_partitions
        name = next((p["name"] for p in unmounted_partitions() if p["path"] == device), device)
        pw = diskimages.ask_password(self, name, fstype)
        if not pw:
            return
        self.toast(tr('Отпираю «{0}»…').format(name))

        def work():
            try:
                return ("ok", diskimages.unlock_and_mount(device, pw))
            except PermissionError as e:
                return ("pw", str(e))
            except Exception as e:  # noqa: BLE001
                return ("err", str(e))

        def done(res):
            kind, val = res or ("err", tr('Не удалось отпереть раздел'))
            self.sidebar.refresh_drives()
            if kind == "ok":
                self.navigate(val)
            elif kind == "pw":
                self.toast(tr('Неверный пароль'))
                self.unlock_device(device, fstype)      # спросить ещё раз
            else:
                csd.warning(self, tr('Не удалось открыть зашифрованный раздел'), val)
        run_async(work, done)

    def mount_image(self, path, writable=False):
        from . import diskimages
        from .utils import run_async
        if not diskimages.available():
            csd.warning(self, tr('Не удалось подключить образ'), tr('Нужна программа udisksctl (пакет udisks2).'))
            return
        self.toast(tr('Подключаю образ «{0}»…').format(os.path.basename(path)))

        def work():
            try:
                return ("ok", diskimages.mount_image(path, writable))
            except Exception as e:  # noqa: BLE001
                return ("err", str(e))

        def done(res):
            kind, val = res or ("err", "")
            self.sidebar.refresh_drives()
            if kind == "ok":
                points, _loop = val
                self.navigate(points[0])
                self.toast(tr('Образ подключён как диск — отключить можно кнопкой ⏏ в боковой панели'))
            else:
                csd.warning(self, tr('Не удалось подключить образ'), val or tr('Неизвестная ошибка'))
        run_async(work, done)

    def _offer_apfs_driver(self, device):
        if csd.ask(self, tr('Раздел macOS (APFS)'), tr('В ядре Linux нет драйвера для дисков macOS (APFS).\n\nЕго можно установить из репозитория Ubuntu — пакет apfs-dkms (понадобится пароль, установка займёт около минуты). Раздел будет доступен для чтения.'),
                   [(tr('Отмена'), "no", "normal"), (tr('Установить драйвер'), "yes", "primary")], kind="question") != "yes":
            return
        from PySide6.QtCore import QProcess
        prog = csd.busy(self, tr('Установка'), tr('Установка драйвера APFS…'))
        proc = QProcess(self)
        self._apfs_proc = proc

        def done(code, _status):
            prog.close()
            if code == 0:
                self.toast(tr('Драйвер установлен, подключаю раздел…'))
                self.mount_device(device)
            else:
                err = bytes(proc.readAllStandardError()).decode(errors="ignore").strip()[-800:]
                csd.warning(self, tr('Не удалось установить драйвер'),
                                    tr('Установите вручную в терминале:\n\nsudo apt install apfs-dkms && sudo modprobe apfs\n\n') + err)
        proc.finished.connect(done)
        proc.start("pkexec", ["sh", "-c", "DEBIAN_FRONTEND=noninteractive apt-get install -y apfs-dkms "
                                          "&& modprobe apfs"])

    # ------------------------------------------------------------ сетевые диски
    def _ensure_rclone(self, then):
        from . import netmounts
        if netmounts.rclone():
            then()
            return
        if csd.ask(self, tr('Сетевые диски'), tr('Для подключения облачных и сетевых дисков нужна программа rclone (есть в репозитории Ubuntu и Linux Mint). Установить её сейчас? Понадобится пароль.'),
                   [(tr('Отмена'), "no", "normal"), (tr('Установить'), "yes", "primary")], kind="question") != "yes":
            return
        from PySide6.QtCore import QProcess
        prog = csd.busy(self, tr('Установка'), tr('Установка rclone…'))
        proc = QProcess(self)
        self._rclone_proc = proc

        def done(code, _s):
            prog.close()
            if code == 0 and netmounts.rclone():
                then()
            else:
                csd.warning(self, tr('Ошибка'), tr('Установите вручную в терминале:') + "\n\nsudo apt install rclone fuse3")
        proc.finished.connect(done)
        proc.start("pkexec", ["sh", "-c", "DEBIAN_FRONTEND=noninteractive apt-get install -y rclone fuse3"])

    def add_network_drive(self):
        from . import netmounts

        def go():
            place = netmounts.network_dialog(self)
            if place:
                self.sidebar.rebuild()
                self.mount_network(place["remote"])
        self._ensure_rclone(go)

    def _place(self, remote):
        from . import netmounts
        return next((p for p in netmounts.load_places() if p["remote"] == remote), None)

    def mount_network(self, remote):
        from . import netmounts
        place = self._place(remote)
        if place is None:
            return
        if netmounts.is_mounted(place):
            self.navigate(place["mount"])
            return

        def go():
            self.toast(tr('Подключение {0}…').format(place["name"]))
            job = netmounts.mount_job(place, self)
            self._net_job = job

            def done(ok, msg):
                if ok or netmounts.is_mounted(place):
                    self.sidebar.rebuild()
                    # первый список файлов облака читаем в фоне, потом открываем папку уже готовой
                    from .utils import run_async

                    def warm():
                        try:
                            return len(os.listdir(place["mount"]))
                        except OSError:
                            return 0
                    run_async(warm, lambda _n: self.navigate(place["mount"]))
                else:
                    csd.warning(self, tr('Не удалось подключить'), msg or "rclone mount")
            job.finished.connect(done)
            job.start()
        self._ensure_rclone(go)

    def unmount_network(self, remote):
        from . import netmounts
        place = self._place(remote)
        if place is None:
            return
        self.leave_location(place["mount"])
        ok, err = netmounts.unmount(place)
        self.sidebar.rebuild()
        if ok:
            self.toast(tr('Диск отключён'))
        else:
            csd.warning(self, tr('Не удалось отключить'), err)

    def delete_network(self, remote):
        from . import netmounts
        place = self._place(remote)
        if place is None:
            return
        if csd.ask(self, tr('Удалить подключение'), tr('Удалить подключение «{0}»? Файлы в облаке не пострадают.').format(place["name"]),
                   [(tr('Отмена'), "no", "normal"), (tr('Удалить'), "yes", "danger")]) != "yes":
            return
        self.leave_location(place["mount"])
        netmounts.delete_place(place)
        self.sidebar.rebuild()

    def _nas_changed(self):
        try:
            self.sidebar.rebuild()
        except RuntimeError:
            pass

    def _nas_reconnected(self, name):
        self._after_net_change()
        if MainWindow.windows and self is not MainWindow.windows[0]:
            return
        self.toast(tr('«{0}» снова на связи — папки подключены').format(name))

    def open_network_host(self, h):
        from . import netmounts, nasmonitor
        fresh = next((x for x in netmounts.load_hosts() if x["host"].lower() == h["host"].lower()), h)
        mounts = [e for e in netmounts.host_mounts(fresh["host"]) if e["kind"] != "smb-server"]
        if mounts:
            self.navigate(mounts[0]["path"])
            return
        if nasmonitor.is_available(fresh["host"]) is False:
            self.toast(tr('«{0}» сейчас недоступен: проверьте, что он включён и в той же сети').format(fresh.get("name") or fresh["host"]))
        if fresh.get("remember"):
            self.toast(tr('Подключение {0}…').format(fresh.get("name") or fresh["host"]))
            if self.nas.mount_all(fresh, self, lambda path: (self._after_net_change(), self.navigate(path))):
                return
        page = self.folder_page()
        if page is None:
            page = self.active_pane.add_tab(NETWORK_LOCATION)
        else:
            page.navigate(NETWORK_LOCATION)
        page.network.open_host(h)

    def _after_net_change(self):
        self.sidebar.rebuild()
        for p in self.all_folder_pages():
            if p.location == NETWORK_LOCATION:
                p.network.render()

    def unmount_network_host(self, host):
        from . import netmounts
        for e in netmounts.host_mounts(host):
            self.leave_location(e["path"])
        ok, err = netmounts.unmount_host(host)
        self._after_net_change()
        if ok:
            self.toast(tr('Сетевой диск отключён'))
        else:
            csd.warning(self, tr('Не удалось отключить'), err)

    def unmount_gvfs_entry(self, entry):
        from . import netmounts
        self.leave_location(entry["path"])
        ok, err = netmounts.unmount_gvfs(entry)
        self._after_net_change()
        if ok:
            self.toast(tr('Папка отключена'))
        else:
            csd.warning(self, tr('Не удалось отключить'), err)

    def _unpin_host(self, h):
        from . import netmounts
        netmounts.unpin_host(h["host"])
        self.sidebar.rebuild()

    def unmount_volume(self, root, device, power_off=False):
        from .pages import Unmounter
        try:
            from . import multiboot
            if root and os.path.isfile(os.path.join(root, multiboot.DIR, "menu.cfg")):
                multiboot.auto_update(only=root)     # перед извлечением — меню по последним образам
        except Exception:  # noqa: BLE001
            pass
        self.leave_location(root)
        self.toast(tr('Отключение…'))
        u = Unmounter(root, device, power_off, self)
        self._unmounter = u

        def done(ok, err):
            self.sidebar.refresh_drives()
            for p in self.all_folder_pages():
                if is_special(p.location):
                    p.refresh()
            if ok:
                self.toast(tr('Устройство можно извлечь') if power_off else tr('Диск отключён'))
            else:
                csd.warning(self, tr('Не удалось отключить'), err)
        from .qtutil import on_ui
        on_ui(u.done, done, self)
        QTimer.singleShot(150, u.start)  # дать вкладкам уйти с диска

    def leave_location(self, root):
        home = os.path.expanduser("~")
        for p in self.all_folder_pages():
            if p.location == root or p.location.startswith(root.rstrip("/") + "/"):
                p.navigate(home)

    def quick_look(self):
        page = self.page()
        if page is None:
            return
        cur = page.current_path()
        if not cur:
            return
        visible = [p for p in page.visible_paths() if p]
        idx = visible.index(cur) if cur in visible else 0
        if cur not in visible:
            visible = [cur]
        QuickLook(visible, idx, self).exec()

    def _op_finished(self, result):
        if result.get("kind") in ("trash", "delete") or result.get("cloud_trashed"):
            self.sidebar.update_trash_icon()
        page = self.folder_page()
        if page is None:
            return
        if result.get("open_after") and result.get("created") and not result.get("errors") \
                and not result.get("cancelled"):
            page.navigate(result["created"][0])
            return
        created = list(result.get("created", [])) + [d for _s, d in result.get("pairs", [])]
        here = [c for c in created if os.path.dirname(c) == page.location]
        if here:
            page.select_when_ready(here)
        if result.get("cloud_trashed") and not result.get("errors"):
            self.toast(tr('Удалено в облаке: {0} · вернуть можно из корзины на сайте сервиса').format(
                items_text(len(result['cloud_trashed']))))
        elif result["kind"] == "trash" and result.get("trashed") and not result.get("errors"):
            self.toast(tr('В корзине: {0} · Ctrl+Z — вернуть').format(items_text(len(result['trashed']))))
        page.proxy.clear_caches()

    # ------------------------------------------------------------ прочее
    def toast(self, text):
        self.toast_w.show_text(text)

    def open_settings(self, page=None):
        dlg = SettingsDialog(self.cfg, self, live_preview=self._preview_settings, start_page=page)
        if dlg.exec():
            old = dict(self.cfg)
            self.cfg.update(dlg.values())
            self.save_cfg()
            if old.get("quick_access") != self.cfg.get("quick_access"):
                self.set_quick_access(self.cfg["quick_access"])
            from .browser import ItemDelegate
            ItemDelegate.hover_actions = bool(self.cfg.get("hover_actions", True))
            if old.get("shortcuts") != self.cfg.get("shortcuts"):
                for w in MainWindow.windows:
                    w.cfg["shortcuts"] = self.cfg.get("shortcuts", {})
                    w.apply_shortcuts()
            if sorted(old.get("sidebar_hidden", [])) != sorted(self.cfg.get("sidebar_hidden", [])):
                self.set_sidebar_sections(set(self.cfg["sidebar_hidden"]))
            self.apply_theme()
            from . import foldercolors
            foldercolors.store().set_global(self.cfg.get("folder_color", ""))
            if old.get("language", "auto") != self.cfg.get("language", "auto") or \
                    old.get("titlebar", "auto") != self.cfg.get("titlebar", "auto") or \
                    old.get("skin", "auto") != self.cfg.get("skin", "auto") or \
                    old.get("platform", "auto") != self.cfg.get("platform", "auto"):
                if csd.question(self, tr('Перезапуск'), tr('Чтобы применить язык или графическую систему, нужно перезапустить Prism Files. Перезапустить сейчас?'), yes=tr('Перезапуск')):
                    self.restart()
            if old["show_hidden"] != self.cfg["show_hidden"]:
                self.hidden_menu_action.setChecked(self.cfg["show_hidden"])
            if old["thumbnails"] != self.cfg["thumbnails"]:
                for p in self.all_folder_pages():
                    p.set_thumbnails(self.cfg["thumbnails"])
            if old.get("auto_gallery", True) != self.cfg.get("auto_gallery", True):
                for p in self.all_folder_pages():
                    p._check_gallery()

    def restart(self):
        for w in list(MainWindow.windows):
            w.close()
        os.execv(sys.executable, [sys.executable, "-m", "prismfiles"])

    def _preview_settings(self, cfg):
        """Живой предпросмотр темы, цвета и прозрачности (пересобираем стили только при изменениях)."""
        from . import foldercolors
        foldercolors.store().set_global(cfg.get("folder_color", ""))
        key = (cfg["theme"], cfg["accent"], cfg.get("skin"), round(float(cfg.get("menu_opacity", 1.0)), 2))
        if key == getattr(self, "_style_key", None):
            # поменялась только прозрачность окна — без пересборки стилей, плавно
            theme.set_window_opacity(cfg.get("window_opacity", 1.0))
            return
        if True:
            self._style_key = key
            theme.apply(cfg["theme"], cfg["accent"], cfg.get("window_opacity", 1.0), cfg.get("menu_opacity", 1.0),
                    cfg.get("skin", "auto"))

    def report_problem(self):
        from .report import show_report
        show_report(self)

    def check_updates(self):
        from .updater import check_for_updates
        check_for_updates(self, manual=True)

    def show_help(self, section=None):
        from .help import show_help
        show_help(self, section)

    def show_shortcuts(self):
        self.open_settings(page="keys")

    def about(self):
        from .about import show_about
        show_about(self)

    def showEvent(self, e):
        super().showEvent(e)
        if not getattr(self, "_tabs_kicked", False):
            # вкладки создаются до показа окна, и полоса вкладок иногда получает нулевую ширину —
            # тогда вкладки не видны, пока не перейти куда-нибудь. Пересчитываем её, когда окно уже на экране.
            self._tabs_kicked = True
            for ms in (0, 120, 400, 1000):
                QTimer.singleShot(ms, self.refresh_tabbars)

    def refresh_tabbars(self):
        for pane in self.panes:
            tb = pane.tabbar
            try:
                for i in range(tb.count()):
                    tb.setTabText(i, tb.tabText(i))      # заставляет QTabBar заново разложить вкладки
                tb.setUsesScrollButtons(False)
                tb.setUsesScrollButtons(True)
                tb.updateGeometry()
                strip = tb.parentWidget()
                if strip is not None and strip.layout() is not None:
                    strip.layout().invalidate()
                    strip.layout().activate()
                tb.update()
                cur = pane.current()
                if cur is not None:
                    pane._update_tab(cur)
            except RuntimeError:
                pass

    def session_snapshot(self):
        """Открытые вкладки и активная вкладка каждой панели. Вкладка «Корзина», «Недавние» и т. п.
        запоминается своим адресом, а если он не восстанавливается — папкой, из которой её открыли."""
        sess = {}
        for i, pane in enumerate(self.panes):
            locs = []
            for p in pane.page_list:
                loc = getattr(p, "location", None)
                if not (getattr(p, "kind", "") == "folder" or (loc and is_special(loc))):
                    prev = getattr(p, "prev_page", None)
                    loc = getattr(prev, "location", None) if prev is not None else None
                if loc:
                    locs.append(loc)
            sess[f"pane{i}"] = locs
            sess[f"active{i}"] = min(max(0, pane.tabbar.currentIndex()), max(0, len(locs) - 1))
        return sess

    def _multiboot_check(self):
        if not MainWindow.windows or MainWindow.windows[0] is not self:
            return                                  # проверяет одно окно, а не каждое
        from . import multiboot

        def done(res):
            if res:
                self.toast(tr('Меню мультизагрузочной флешки обновлено'))
        from .utils import run_async
        run_async(multiboot.auto_update, done)

    def _autosave_session(self):
        """Раз в несколько секунд: вкладки сохраняются, даже если программу закроют обновлением или сбоем."""
        if not self.cfg.get("restore_tabs") or self is not (MainWindow.windows[0] if MainWindow.windows else self):
            return
        try:
            sess = self.session_snapshot()
        except Exception:  # noqa: BLE001
            return
        if sess != self.cfg.get("session"):
            self.cfg["session"] = sess
            self.save_cfg()

    def closeEvent(self, e):
        from . import tasks
        if len(MainWindow.windows) <= 1 and not getattr(self, "_quit_ok", False):
            busy = tasks.running()
            n = len(self.ops.running) + len(getattr(self.ops, "queue", []) or [])
            if n:
                busy.insert(0, tr('Операции с файлами: {0}').format(n))
            if busy:
                from . import csd
                if csd.ask(self, tr('Закрыть Prism Files?'),
                           tr('Ещё не закончено:') + "\n\n• " + "\n• ".join(busy) + "\n\n" +
                           tr('Если закрыть программу, эти задания будут остановлены. Недописанную флешку '
                              'потом нужно будет записать заново.'),
                           [(tr('Не закрывать'), "no", "primary"), (tr('Остановить и закрыть'), "yes", "danger")]) != "yes":
                    e.ignore()
                    return
                self._quit_ok = True
                tasks.stop_all()
        if len(MainWindow.windows) <= 1:
            tasks.close_windows()        # окна записи и мультизагрузки закрываются вместе с программой
        self.dock.clear()
        if self.term_panel is not None:
            self.term_panel.stop()
        self.cfg["session"] = self.session_snapshot()
        self.cfg["split_sizes"] = self.split.sizes()
        self.save_cfg()
        g = self.normalGeometry() if (self.isMaximized() or self.isFullScreen()) else self.geometry()
        if g.width() > 300 and g.height() > 200:
            self.cfg["window"] = {"w": g.width(), "h": g.height(), "x": g.x(), "y": g.y(),
                                  "max": self.isMaximized() or self.isFullScreen()}
        self.save_cfg()
        for pane in self.panes:
            for p in pane.page_list:
                if hasattr(p, "stop"):
                    p.stop()
        for job in list(self.ops.running):
            job["worker"].cancel()
            job["thread"].quit()
            job["thread"].wait(3000)
        if self in MainWindow.windows:
            MainWindow.windows.remove(self)
        if not MainWindow.windows:
            from . import vaults
            vaults.lock_all()          # сейфы запираются вместе с программой
        e.accept()


CSD_MARGIN = 10


def window_button_layout():
    """Расположение кнопок окна из настроек GNOME/Cinnamon, например 'appmenu:minimize,maximize,close'."""
    layout = ""
    for schema in ("org.cinnamon.desktop.wm.preferences", "org.gnome.desktop.wm.preferences"):
        try:
            layout = subprocess.run(["gsettings", "get", schema, "button-layout"], capture_output=True,
                                    text=True, timeout=2).stdout.strip().strip("'")
        except Exception:
            layout = ""
        if layout:
            break
    if ":" not in layout:
        layout = ":minimize,maximize,close"
    left, right = layout.split(":", 1)
    ok = ("minimize", "maximize", "close")
    pick = lambda s: [x for x in s.split(",") if x in ok]  # noqa: E731
    return pick(left), pick(right)


def migrate_cfg(cfg):
    """Старые настройки (до стилей Ubuntu/Mint): акцент и тема берутся из системы."""
    if "skin" not in cfg:
        cfg["accent"] = "auto"
        if cfg.get("theme") in ("light", "dark"):
            cfg["theme"] = "auto"
    return cfg


def color_dot(color):
    pm = QPixmap(16, 16)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(color))
    p.drawEllipse(3, 3, 10, 10)
    p.end()
    return QIcon(pm)


def app_icon():
    path = os.path.join(os.path.dirname(__file__), "data", "prism-files.svg")
    return QIcon(path) if os.path.exists(path) else QIcon()


def setup_platform():
    """Wayland — родной режим в Ubuntu 24.04: только так работает перетаскивание файлов в другие
    программы (в GNOME 46 перетаскивание из X11-окон в Wayland-окна сломано). X11 — по выбору."""
    preset = os.environ.get("QT_QPA_PLATFORM")
    if preset and preset not in ("xcb", "wayland"):
        return  # пользователь задал что-то своё — не трогаем
    try:
        cfg = json.loads(QSettings(APP_ID, APP_ID).value("config") or "{}")
    except Exception:
        cfg = {}
    choice = cfg.get("platform", "auto")
    wayland_session = os.environ.get("XDG_SESSION_TYPE") == "wayland" or bool(os.environ.get("WAYLAND_DISPLAY"))
    if choice == "x11" or (choice == "auto" and not wayland_session):
        os.environ["QT_QPA_PLATFORM"] = "xcb;wayland"
        return
    if preset == "xcb":
        # в системе мог быть задан X11 для всех Qt-программ — для нас он ломает перетаскивание
        log(tr('QT_QPA_PLATFORM=xcb было задано в окружении, переключаюсь на Wayland').format())
    os.environ["QT_QPA_PLATFORM"] = "wayland;xcb"
    # красивый заголовок окна в стиле GNOME (Qt 6.8+), если модуль есть в сборке
    try:
        import PySide6
        deco = os.path.join(os.path.dirname(PySide6.__file__), "Qt", "plugins", "wayland-decoration-client")
        if os.path.isdir(deco) and any("adwaita" in f for f in os.listdir(deco)):
            os.environ.setdefault("QT_WAYLAND_DECORATION", "adwaita")
    except Exception:
        pass


BUSY_DIRS = {}   # папки, в которых сейчас идёт файловая операция → число операций

LOG_PATH = os.path.join(os.environ.get("XDG_CACHE_HOME", os.path.expanduser("~/.cache")), APP_ID, "prism-files.log")


def _private_cache(d):
    """Журналы программы видит только владелец; старые журналы облаков с именами файлов удаляются."""
    try:
        os.chmod(d, 0o700)
        for n in os.listdir(d):
            f = os.path.join(d, n)
            if not os.path.isfile(f) or os.path.islink(f):
                continue
            if n.startswith("rclone-") and n.endswith(".log"):
                try:
                    with open(f, encoding="utf-8", errors="ignore") as fh:
                        old = "NOTICE" in fh.read(1 << 20)
                except OSError:
                    old = False
                if old:
                    os.remove(f)
                    continue
            if n.endswith((".log", ".txt", ".fd")):
                os.chmod(f, 0o600)
    except OSError:
        pass


def setup_logging():
    """Журнал для диагностики: ошибки Python и предупреждения Qt (например, если не загрузился Wayland)."""
    import traceback
    from PySide6.QtCore import qInstallMessageHandler
    os.makedirs(os.path.dirname(LOG_PATH), exist_ok=True)
    _private_cache(os.path.dirname(LOG_PATH))
    from . import logfile
    logfile.write("start: Prism Files " + _version_for_log())

    def write(text):
        logfile.write(text)
        sys.stderr.write(text.rstrip() + "\n")

    def hook(tp, val, tb):
        write("".join(traceback.format_exception(tp, val, tb)))
    sys.excepthook = hook

    def qt_handler(_mode, _ctx, msg):
        write("Qt: " + msg)
    qInstallMessageHandler(qt_handler)
    return write


def slow_log(text):
    """Записать в журнал медленную операцию (для поиска подтормаживаний)."""
    from . import logfile
    logfile.write("slow: " + text)


def _version_for_log():
    try:
        from . import __version__
        return str(__version__)
    except Exception:  # noqa: BLE001
        return "?"


def start_freeze_watchdog(app):
    """Сторож зависаний: если окно не отвечает 4 секунды, в журнал пишется, чем занят каждый поток.
    По этой записи сразу видно место, из-за которого программа «не отвечает»."""
    import faulthandler
    try:
        app._wd_file = open(LOG_PATH, "a", encoding="utf-8")
    except OSError:
        return

    def beat():
        try:
            faulthandler.cancel_dump_traceback_later()
            faulthandler.dump_traceback_later(2, repeat=False, file=app._wd_file, exit=False)
        except Exception:
            pass
    t = QTimer(app)
    t.setInterval(500)
    t.timeout.connect(beat)
    t.start()
    app._wd_timer = t
    beat()


def log(text):
    """Запись в журнал из любого потока (см. logfile.py)."""
    from . import logfile
    logfile.write(text)


def main():
    from . import session
    session.begin(sys.argv[1:])
    import atexit
    atexit.register(session.end)
    write = setup_logging()
    setup_platform()
    QApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    app = QApplication(sys.argv)
    app.setApplicationName(APP_ID)          # WM_CLASS «Prism-files» — оболочка свяжет окно с ярлыком
    app.setApplicationDisplayName(APP_NAME)
    app.setOrganizationName(APP_ID)
    app.setDesktopFileName(APP_ID)
    session.install_signal_handlers(app)
    app.aboutToQuit.connect(session.end)
    from . import vaults as _vaults
    app.aboutToQuit.connect(_vaults.lock_all)
    start_freeze_watchdog(app)
    try:  # перевод стандартных окон Qt (палитра цветов, кнопки OK/Отмена)
        from PySide6.QtCore import QTranslator, QLibraryInfo
        from .i18n import LANG as _lang
        if _lang and _lang != "en":
            qt_tr = QTranslator(app)
            if qt_tr.load("qtbase_" + _lang, QLibraryInfo.path(QLibraryInfo.TranslationsPath)):
                app.installTranslator(qt_tr)
                app._qt_tr = qt_tr
    except Exception:
        pass
    from PySide6 import __version__ as pyside_version
    write(f"--- start: platform={app.platformName()} QT_QPA_PLATFORM={os.environ.get('QT_QPA_PLATFORM')} "
          f"session={os.environ.get('XDG_SESSION_TYPE')} PySide6={pyside_version}")
    icons.setup_icon_theme()
    qs = QSettings(APP_ID, APP_ID)  # тему применяем до создания окна
    cfg = dict(DEFAULTS)
    try:
        cfg.update(migrate_cfg(json.loads(qs.value("config") or "{}")))
    except Exception:
        pass
    session.apply_overrides(cfg)
    if session.safe_mode:
        write(f"safe mode: crashed_before={session.crashed_before}")
    theme.apply(cfg["theme"], cfg["accent"], cfg.get("window_opacity", 1.0), cfg.get("menu_opacity", 1.0),
                    cfg.get("skin", "auto"))

    args = [a for a in sys.argv[1:] if not a.startswith("-")]
    if args:
        log(f"start args: {args}")
    paths, select = [], None
    for a in args:
        # адреса, которые система передаёт файловому менеджеру (значок корзины в доке, «Сеть» и т. п.)
        low = a.lower()
        if low.startswith("trash:"):
            paths.append(trash_files_dir())
            continue
        if low.startswith("computer:"):
            paths.append(COMPUTER_LOCATION)
            continue
        if low.startswith(("network:", "smb:", "sftp:", "ftp:", "dav:", "davs:", "afp:", "nfs:")):
            paths.append(NETWORK_LOCATION)
            continue
        if low.startswith(("recent:", "starred:", "x-nautilus-desktop:")):
            paths.append(os.path.expanduser("~"))
            continue
        if a.startswith("file://"):
            a = QUrl(a).toLocalFile()
        a = os.path.abspath(os.path.expanduser(a))
        if os.path.isdir(a):
            paths.append(a)
        elif os.path.exists(a):
            paths.append(os.path.dirname(a))
            select = a
    import time as _time
    _t0 = _time.monotonic()
    w = MainWindow(paths or None, select)
    write(f"startup: window built in {_time.monotonic() - _t0:.2f}s")
    QTimer.singleShot(0, lambda: write(f"startup: first idle after {_time.monotonic() - _t0:.2f}s"))
    w.theme_btn.setIcon(icons.svg_icon("sun" if theme.dark else "moon"))
    w.theme_btn.setProperty("svg", "sun" if theme.dark else "moon")
    w.showMaximized() if w.start_maximized else w.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
