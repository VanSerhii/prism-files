"""Сочетания клавиш: список действий, клавиши по умолчанию и свои назначения пользователя.

Свои назначения хранятся в настройках как {"id": ["Ctrl+K", ...]}; пустой список — сочетание отключено."""
from .i18n import tr

# (id, группа, название, клавиши по умолчанию)
REGISTRY = [
    ("new_window", "win", 'Новое окно', ["Ctrl+N"]),
    ("new_tab", "win", 'Новая вкладка', ["Ctrl+T"]),
    ("close_tab", "win", 'Закрыть вкладку', ["Ctrl+W"]),
    ("reopen_tab", "win", 'Вернуть закрытую вкладку', ["Ctrl+Shift+T"]),
    ("next_tab", "win", 'Следующая вкладка', ["Ctrl+Tab"]),
    ("prev_tab", "win", 'Предыдущая вкладка', ["Ctrl+Shift+Tab"]),
    ("save_session", "win", 'Сохранить вкладки как сессию', ["Ctrl+Shift+S"]),

    ("back", "nav", 'Назад', ["Alt+Left", "Back"]),
    ("forward", "nav", 'Вперёд', ["Alt+Right", "Forward"]),
    ("up", "nav", 'На уровень вверх', ["Alt+Up"]),
    ("refresh", "nav", 'Обновить', ["F5", "Ctrl+R"]),
    ("location", "nav", 'Ввести путь', ["Ctrl+L", "Alt+D"]),
    ("search", "nav", 'Поиск', ["Ctrl+F", "Ctrl+E"]),
    ("bookmark", "nav", 'Закрепить в быстром доступе', ["Ctrl+D"]),

    ("hidden", "view", 'Показывать скрытые файлы', ["Ctrl+H"]),
    ("view_icons", "view", 'Значки', ["Ctrl+1"]),
    ("view_list", "view", 'Список', ["Ctrl+2"]),
    ("view_details", "view", 'Таблица', ["Ctrl+3"]),
    ("view_gallery", "view", 'Галерея', ["Ctrl+4"]),
    ("zoom_in", "view", 'Крупнее', ["Ctrl+=", "Ctrl++"]),
    ("zoom_out", "view", 'Мельче', ["Ctrl+-"]),
    ("quick_look", "view", 'Быстрый просмотр', ["Space"]),
    ("preview", "view", 'Панель предпросмотра', ["Alt+P"]),
    ("sidebar", "view", 'Боковая панель', ["F9"]),
    ("dual", "view", 'Две панели', ["F3"]),

    ("rename", "files", 'Переименовать', ["F2"]),
    ("trash", "files", 'В корзину', ["Delete"]),
    ("delete", "files", 'Удалить навсегда', ["Shift+Delete"]),
    ("copy", "files", 'Копировать', ["Ctrl+C"]),
    ("cut", "files", 'Вырезать', ["Ctrl+X"]),
    ("paste", "files", 'Вставить (и картинку из буфера)', ["Ctrl+V"]),
    ("select_all", "files", 'Выделить всё', ["Ctrl+A"]),
    ("invert", "files", 'Обратить выделение', ["Ctrl+I"]),
    ("undo", "files", 'Отменить последнее действие', ["Ctrl+Z"]),
    ("new_folder", "files", 'Новая папка', ["Ctrl+Shift+N"]),
    ("properties", "files", 'Свойства', ["Alt+Return", "Alt+Enter"]),
    ("copy_path", "files", 'Копировать путь', ["Ctrl+Shift+C"]),
    ("note", "files", 'Заметка к файлу', ["Ctrl+Shift+M"]),
    ("batch_photos", "files", 'Обработать фото…', []),

    ("copy_other", "tools", 'Копировать в другую панель', ["F7"]),
    ("move_other", "tools", 'Переместить в другую панель', ["F8"]),
    ("compare", "tools", 'Сравнить панели', ["Ctrl+Shift+E"]),
    ("operations", "tools", 'Операции', ["Ctrl+Shift+O"]),
    ("terminal", "tools", 'Встроенный терминал', ["F4"]),
    ("terminal_here", "tools", 'Внешний терминал здесь', ["Shift+F4"]),
    ("help", "tools", 'Справка', ["F1"]),
]

GROUPS = [("win", 'Окна и вкладки'), ("nav", 'Переходы'), ("view", 'Вид'), ("files", 'Файлы'),
          ("tools", 'Панели и инструменты')]

BY_ID = {r[0]: r for r in REGISTRY}


def keys_for(sid, cfg):
    own = (cfg or {}).get("shortcuts", {})
    if sid in own:
        return list(own[sid])
    return list(BY_ID[sid][3]) if sid in BY_ID else []


def title(sid):
    return tr(BY_ID[sid][2])


def pretty(keys):
    """Как показать сочетания человеку: «Ctrl+Shift+T», «Alt+←»."""
    rep = {"Left": "←", "Right": "→", "Up": "↑", "Down": "↓", "Return": "Enter", "Space": tr('Пробел'),
           "Back": None, "Forward": None}
    out = []
    for k in keys:
        if k in ("Back", "Forward"):
            continue    # кнопки мыши «назад/вперёд» — показывать не нужно
        parts = k.split("+") if k != "Ctrl++" else ["Ctrl", "+"]
        parts = [rep.get(p, p) or p for p in parts]
        s = "+".join(parts)
        if s not in out:
            out.append(s)
    return ", ".join(out)


def conflicts(sid, keys, cfg):
    """Какие другие действия уже заняли эти клавиши."""
    want = {k.lower() for k in keys}
    hit = []
    for other, *_r in REGISTRY:
        if other != sid and want & {k.lower() for k in keys_for(other, cfg)}:
            hit.append(other)
    return hit


def rows(cfg):
    """(клавиши, описание) для справки — с учётом своих назначений."""
    out = []
    for gid, _g in GROUPS:
        for sid, grp, name, _d in REGISTRY:
            if grp == gid:
                k = pretty(keys_for(sid, cfg))
                if k:
                    out.append((k, tr(name)))
    return out
