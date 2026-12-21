# SPDX-License-Identifier: GPL-3.0-or-later
# Prism Files — Copyright (C) 2026 VanSerhii (https://github.com/VanSerhii). See LICENSE and NOTICE.
"""Сессии вкладок: набор вкладок обеих панелей под именем («Работа», «Фото»), открывается одним щелчком.

Хранятся в настройках: cfg["tab_sessions"] = [{"name", "panes": [[...], [...]], "active": [i, j], "dual"}]."""
import os

from .i18n import tr
from .utils import is_special


def capture(win, name):
    panes, active = [], []
    for pane in win.panes:
        panes.append([p.location for p in pane.page_list if getattr(p, "kind", "") == "folder"])
        active.append(max(0, pane.tabbar.currentIndex()))
    return {"name": name, "panes": panes, "active": active, "dual": bool(win.cfg.get("dual"))}


def summary(s):
    """«4 вкладки: Документы, Загрузки, …» — подсказка в меню."""
    from .utils import display_name
    locs = [l for pane in s.get("panes", []) for l in pane]
    names = [display_name(l) for l in locs[:4]]
    more = "…" if len(locs) > 4 else ""
    return tr('Вкладок: {0} — {1}').format(len(locs), ", ".join(names) + more)


def valid(locs):
    return [l for l in locs if is_special(l) or os.path.isdir(l)]


def restore(win, s, new_window=False):
    """Открыть сессию: в новом окне или вместо вкладок текущего окна (их можно вернуть Ctrl+Shift+T)."""
    if new_window:
        from .app import MainWindow
        first = valid(s["panes"][0] if s.get("panes") else []) or [os.path.expanduser("~")]
        w = MainWindow([first[0]])
        w.move(win.x() + 40, win.y() + 40)
        w.show()
        win = w
    for i, pane in enumerate(win.panes):
        locs = valid(s["panes"][i] if i < len(s.get("panes", [])) else []) or [os.path.expanduser("~")]
        old = list(pane.page_list)
        for l in locs:
            pane.add_tab(l, activate=False)
        for p in old:       # прежние вкладки закрываем — они попадут в «вернуть закрытую вкладку»
            idx = pane.page_list.index(p)
            pane.close_tab(idx)
        act = s.get("active", [0, 0])
        pane.tabbar.setCurrentIndex(min(act[i] if i < len(act) else 0, len(pane.page_list) - 1))
    win.set_dual(bool(s.get("dual")) and len(s.get("panes", [])) > 1 and bool(s["panes"][1]))
    win.set_active_pane(win.panes[0], force=True)
    win.toast(tr('Открыта сессия «{0}»').format(s["name"]))


def build_menu(win, menu):
    """Подменю «Сессии вкладок» в главном меню."""
    from . import icons
    from .theme import Menu
    lst = win.cfg.get("tab_sessions", [])
    menu.addAction(icons.svg_icon("plus"), win._kt(tr('Сохранить вкладки как сессию…'), "save_session"),
                   win.save_session)
    if lst:
        menu.addSeparator()
    for i, s in enumerate(lst):
        sm = Menu(menu)
        sm.setTitle(s["name"])
        sm.setIcon(icons.svg_icon("session"))
        sm.setToolTipsVisible(True)
        a = sm.addAction(icons.svg_icon("open"), tr('Открыть здесь'), lambda s=s: restore(win, s))
        a.setToolTip(summary(s))
        sm.addAction(icons.svg_icon("plus"), tr('Открыть в новом окне'), lambda s=s: restore(win, s, True))
        sm.addSeparator()
        sm.addAction(icons.svg_icon("refresh"), tr('Заменить текущими вкладками'),
                     lambda i=i: win.update_session(i))
        sm.addAction(icons.svg_icon("rename"), tr('Переименовать…'), lambda i=i: win.rename_session(i))
        sm.addAction(icons.svg_icon("trash"), tr('Удалить'), lambda i=i: win.delete_session(i))
        menu.addMenu(sm)
    if not lst:
        hint = menu.addAction(tr('Сохраните открытые вкладки, чтобы вернуться к ним одним щелчком'))
        hint.setEnabled(False)
