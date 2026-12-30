"""Окно «Мультизагрузочная флешка»."""
import os
import shutil

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QListWidget, QListWidgetItem,
                               QComboBox, QProgressBar, QFileDialog, QWidget, QFrame, QStackedWidget, QGridLayout)

from ..i18n import tr
from ..csd import CsdDialog
from ..utils import human_size
from .. import icons


# ------------------------------------------------------------------ инфографика
COLORS = ["#3584e4", "#2ec27e", "#e66100", "#9141ac", "#c01c28", "#1c71d8", "#e5a50a", "#26a269", "#865e3c"]


class SpaceBar(QWidget):
    """Чем занята флешка: цветной отрезок на каждый образ, серое — свободно; подписи под полосой."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.parts, self.free, self.total = [], 0, 0
        self.setMinimumHeight(54)

    def set_data(self, parts, free, total):
        self.parts, self.free, self.total = parts, free, total     # parts: [(название, байт, цвет)]
        self.update()

    def paintEvent(self, _e):
        from PySide6.QtGui import QPainter, QColor, QPalette, QPainterPath
        from PySide6.QtCore import QRectF
        p = QPainter(self)
        try:
            p.setRenderHint(QPainter.Antialiasing)
            pal = self.palette()
            txt = pal.color(QPalette.WindowText)
            dim = QColor(txt)
            dim.setAlpha(140)
            track = QColor(txt)
            track.setAlpha(30)
            w = self.width()
            r = QRectF(0, 4, w, 14)
            clip = QPainterPath()
            clip.addRoundedRect(r, 7, 7)
            p.setPen(Qt.NoPen)
            p.setBrush(track)
            p.drawPath(clip)
            total = max(1, self.total)
            p.setClipPath(clip)
            x = 0.0
            for _t, size, col in self.parts:
                pw = max(2.0, w * size / total)
                p.setBrush(QColor(col))
                p.drawRect(QRectF(x, r.top(), pw, r.height()))
                x += pw + 1
            p.setClipping(False)
            fm = p.fontMetrics()
            x, y = 0.0, 26.0
            items = [(t, sz, c) for t, sz, c in self.parts] + [(tr('Свободно'), self.free, None)]
            for t, sz, col in items:
                label = f"{t} · {human_size(sz)}"
                lw = fm.horizontalAdvance(label) + 26
                if x + lw > w and x > 0:
                    x, y = 0.0, y + fm.height() + 4
                if y + fm.height() > self.height():
                    break
                if col:
                    p.setBrush(QColor(col))
                else:
                    p.setBrush(track)
                p.drawRoundedRect(QRectF(x, y + fm.height() / 2 - 5, 10, 10), 3, 3)
                p.setPen(dim)
                p.drawText(QRectF(x + 15, y, lw, fm.height()), Qt.AlignLeft | Qt.AlignVCenter, label)
                p.setPen(Qt.NoPen)
                x += lw
        finally:
            p.end()

    def sizeHint(self):
        from PySide6.QtCore import QSize
        return QSize(400, 54)


# ------------------------------------------------------------------ окно
def _copy_page():
    """Страница копирования: образ → флешка, крупный процент, время, живой график и плитки."""
    import time
    from PySide6.QtCore import QTimer
    from PySide6.QtGui import QFont
    from .. import usbwriter as uw
    page = QWidget()
    rl = QVBoxLayout(page)
    rl.setContentsMargins(0, 0, 0, 0)
    rl.setSpacing(10)
    flow = uw.FlowHeader("", "", "linux")
    flow.pickable = flow.need_pick = False
    rl.addWidget(flow)
    card = QFrame()
    card.setObjectName("Card")
    cg = QGridLayout(card)
    cg.setContentsMargins(18, 12, 18, 12)
    cg.setHorizontalSpacing(24)
    cg.setVerticalSpacing(2)
    big = QLabel("0%")
    bf = QFont(big.font())
    bf.setPointSizeF(bf.pointSizeF() * 2.6)
    bf.setBold(True)
    big.setFont(bf)
    cg.addWidget(big, 0, 0, 2, 1, Qt.AlignVCenter)
    stat = {}
    for i, (k, title) in enumerate((("elapsed", tr('Прошло')), ("left", tr('Осталось')), ("speed", tr('Скорость')))):
        t = QLabel(title)
        t.setObjectName("Muted")
        v = QLabel("—")
        vf = QFont(v.font())
        vf.setPointSizeF(vf.pointSizeF() * 1.25)
        vf.setBold(True)
        v.setFont(vf)
        cg.addWidget(t, 0, i + 1)
        cg.addWidget(v, 1, i + 1)
        stat[k] = v
    cg.setColumnStretch(0, 1)
    rl.addWidget(card)
    bar = QProgressBar()
    bar.setRange(0, 1000)
    bar.setFixedHeight(10)
    bar.setTextVisible(False)
    rl.addWidget(bar)
    row = QHBoxLayout()
    cur = QLabel()
    cur.setObjectName("Muted")
    cur.setWordWrap(True)
    row.addWidget(cur, 1)
    stop = QPushButton(icons.svg_icon("close"), tr('Остановить'))
    row.addWidget(stop, 0, Qt.AlignTop)
    rl.addLayout(row)
    chart = uw.SpeedChart()
    rl.addWidget(chart, 1)
    tiles = QHBoxLayout()
    tiles.setSpacing(8)
    tile = {}
    for k, title in (("copied", tr('Скопировано')), ("avg", tr('Средняя')), ("peak", tr('Пик')),
                     ("port", tr('Подключение'))):
        fr = QFrame()
        fr.setObjectName("Card")
        fl = QVBoxLayout(fr)
        fl.setContentsMargins(12, 8, 12, 8)
        fl.setSpacing(0)
        t = QLabel(title)
        t.setObjectName("Muted")
        v = QLabel("—")
        vf = QFont(v.font())
        vf.setBold(True)
        v.setFont(vf)
        fl.addWidget(t)
        fl.addWidget(v)
        tiles.addWidget(fr, 1)
        tile[k] = v
    rl.addLayout(tiles)
    st = {"t0": 0.0, "done": 0, "total": 1, "hist": [], "last": (0.0, 0), "peak": 0.0}
    timer = QTimer(page)
    timer.setInterval(1000)

    def tick():
        now = time.monotonic()
        lt, lb = st["last"]
        bps = (st["done"] - lb) / max(0.2, now - lt)
        st["last"] = (now, st["done"])
        chart.add(bps)
        st["hist"].append((now, st["done"]))
        st["hist"] = st["hist"][-15:]
        el = now - st["t0"]
        stat["elapsed"].setText(uw.fmt_time(el))
        if len(st["hist"]) >= 3:
            (ta, ba), (tb, bb) = st["hist"][0], st["hist"][-1]
            v = (bb - ba) / max(0.5, tb - ta)
            stat["speed"].setText(human_size(int(v)) + tr('/с'))
            if v > 0:
                stat["left"].setText("≈ " + uw.fmt_time((st["total"] - st["done"]) / v))
        if el > 0:
            tile["avg"].setText(human_size(int(st["done"] / el)) + tr('/с'))
        if bps > st["peak"]:
            st["peak"] = bps
            tile["peak"].setText(human_size(int(bps)) + tr('/с'))
    timer.timeout.connect(tick)

    def start(files, dk):
        from .. import imageinfo
        try:
            meta = imageinfo.identify(files[0])
        except Exception:  # noqa: BLE001
            meta = {"title": os.path.basename(files[0]), "badge": ("svg:disc", "#7a7a7a"), "family": "other"}
        title = meta.get("title") or os.path.basename(files[0])
        if len(files) > 1:
            title = tr('{0} и ещё {1}').format(title, len(files) - 1)
        flow.src = (title, human_size(sum(os.path.getsize(f) for f in files)))
        flow.badge = meta.get("badge")
        flow.kind = "windows" if meta.get("family") == "windows" else "linux"
        flow.set_target(dk["name"] if dk else tr('Флешка'), tr('Мультизагрузочная флешка'))
        flow.reset()
        flow.set_value(0)
        chart.reset()
        mbps, pname = uw.usb_speed(dk["path"]) if dk else (0, "")
        chart.ceiling = mbps * 125000 * 0.7 if mbps else 0
        tile["port"].setText(pname or "—")
        for v in list(stat.values()) + [tile["copied"], tile["avg"], tile["peak"]]:
            v.setText("—")
        big.setText("0%")
        bar.setValue(0)
        cur.setText(tr('Готовлюсь…'))
        st.update(t0=time.monotonic(), done=0, total=max(1, sum(os.path.getsize(f) for f in files)), hist=[],
                  last=(time.monotonic(), 0), peak=0.0)
        stop.setEnabled(True)
        timer.start()

    def progress(done, total, n, count, name):
        st["done"], st["total"] = int(done), max(1, int(total))
        pm = int(st["done"] * 1000 / st["total"])
        bar.setValue(pm)
        big.setText(f"{pm // 10}%")
        flow.set_value(pm)
        tile["copied"].setText(f"{human_size(st['done'])} / {human_size(st['total'])}")
        cur.setText((tr('Файл {0} из {1}: {2}').format(n, count, name) if count > 1 else tr('Копирую {0}…').format(name)))

    def finish(ok):
        timer.stop()
        flow.finish(ok)
        stop.setEnabled(False)
        try:
            stop.clicked.disconnect()
        except (RuntimeError, TypeError):
            pass
        el = time.monotonic() - st["t0"]
        if ok and el > 0:
            return tr('Скопировано {0} за {1}, в среднем {2}.').format(
                human_size(st["total"]), uw.fmt_time(el), human_size(int(st["total"] / el)) + tr('/с'))
        return ""

    return page, {"start": start, "progress": progress, "finish": finish, "stop": stop}


def dialog(parent=None, add=None, dev=None):
    """Окно «Мультизагрузочная флешка». add — образы, которые сразу добавить; dev — какую флешку выбрать."""
    from .. import csd, usbwriter
    from ..qtutil import on_ui
    d = usbwriter._GuardDialog(None)     # отдельное окно: главным окном можно пользоваться дальше
    d.setWindowTitle(tr('Мультизагрузочная флешка'))
    d.resize(680, 600)
    lay = QVBoxLayout(d)
    lay.setContentsMargins(20, 14, 20, 14)
    lay.setSpacing(10)
    intro = QLabel(tr('Несколько систем на одной флешке: при загрузке появится меню, в котором выбирается нужная. '
                      'Образы ISO хранятся на флешке обычными файлами — добавлять и удалять их можно в любой момент, '
                      'не стирая остальное.'))
    intro.setWordWrap(True)
    intro.setObjectName("Muted")
    lay.addWidget(intro)
    row = QHBoxLayout()
    row.addWidget(QLabel(tr('Флешка:')))
    combo = QComboBox()
    combo.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
    row.addWidget(combo, 1)
    lay.addLayout(row)
    status = QLabel()
    status.setWordWrap(True)
    status.setObjectName("NoteBox")
    lay.addWidget(status)
    from PySide6.QtWidgets import QCheckBox
    checks = {}
    orow = QHBoxLayout()
    orow.setSpacing(18)
    for k, text, tip in (
            ("auto", tr('Обновлять меню само'),
             tr('Копируйте образы ISO в папку iso на флешке любым способом — Prism Files заметит изменения и сам '
                'пересоберёт меню (в том числе перед «Безопасно извлечь»).')),
            ("others", tr('Пункт «Другие образы» в меню'),
             tr('Запасной пункт в меню флешки: при загрузке сам ищет образы в папке iso, даже если меню не '
                'обновлялось. Работает для Ubuntu, Mint, Debian и похожих систем; Windows в нём не запускается.'))):
        cb = QCheckBox(text)
        cb.setChecked(DEFAULTS[k])
        cb.setToolTip(tip)
        orow.addWidget(cb)
        checks[k] = cb
    orow.addStretch()
    lay.addLayout(orow)

    def opts_now():
        return {k: cb.isChecked() for k, cb in checks.items()}

    def opts_changed(*_):
        mnt = state.get("mount")
        if not mnt:
            return                      # флешка ещё не подготовлена — запишем после подготовки
        try:
            save_settings(mnt, opts_now())
            write_menu(mnt)
        except OSError as e:
            status.setText(str(e))
    for cb in checks.values():
        cb.toggled.connect(opts_changed)
    lst = QListWidget()
    from PySide6.QtCore import QSize
    lst.setIconSize(QSize(36, 36))
    lst.setSpacing(2)
    space = SpaceBar()
    empty = QLabel(tr('На флешке пока нет образов. Нажмите «Добавить образы…» — подойдут ISO с Linux и Windows 8.1/10/11.'))
    empty.setAlignment(Qt.AlignCenter)
    empty.setWordWrap(True)
    empty.setObjectName("Muted")
    inner = QStackedWidget()
    inner.addWidget(lst)
    inner.addWidget(empty)
    listpage = QWidget()
    ll = QVBoxLayout(listpage)
    ll.setContentsMargins(0, 0, 0, 0)
    ll.setSpacing(8)
    ll.addWidget(space)
    ll.addWidget(inner, 1)
    space.hide()
    copypage, cp = _copy_page()
    pages = QStackedWidget()
    pages.addWidget(listpage)
    pages.addWidget(copypage)
    lay.addWidget(pages, 1)
    # Secure Boot: мультизагрузочная флешка без подписи — подсказка и обычная запись Windows на отдельную флешку
    sbrow = QHBoxLayout()
    sbnote = QLabel(tr('Мультизагрузочная флешка работает при выключенном Secure Boot. Если его нельзя выключить, '
                       'запишите Windows на отдельную флешку обычной записью «Для Windows» — она загружается и с '
                       'включённым Secure Boot.') + " " +
                    tr('Windows добавляется только из оригинальных образов Microsoft; сборки и гибридные образы '
                       'записывайте на отдельную флешку.'))
    sbnote.setWordWrap(True)
    sbnote.setObjectName("Muted")
    sbrow.addWidget(sbnote, 1)
    single = QPushButton(icons.svg_icon("windows"), tr('Записать на отдельную флешку…'))
    single.setToolTip(tr('Обычная запись выбранного образа Windows на другую флешку — загружается и с включённым '
                         'Secure Boot'))
    sbrow.addWidget(single, 0, Qt.AlignVCenter)
    lay.addLayout(sbrow)

    def sel_windows():
        it = lst.currentItem()
        if it is None:
            return ""
        p = it.data(Qt.UserRole)
        return p if p in state.get("winpaths", ()) else ""

    def sel_casper():
        it = lst.currentItem()
        if it is None:
            return ""
        p = it.data(Qt.UserRole)
        return p if p in state.get("casper", ()) else ""

    def sel_changed(*_):
        single.setEnabled(bool(sel_windows()) and state.get("w") is None)
        pers.setEnabled(bool(sel_casper()) and state.get("w") is None)
        p = sel_casper()
        if p and state.get("mount"):
            has = os.path.isfile(os.path.join(state["mount"], persist_rel(os.path.relpath(p, state["mount"]))))
            pers.setText(tr('Хранилище изменений ✓') if has else tr('Сохранение изменений…'))
        else:
            pers.setText(tr('Сохранение изменений…'))

    def do_single():
        p = sel_windows()
        if p:
            usbwriter.dialog(p, parent)
    single.clicked.connect(do_single)
    bar = QProgressBar()
    bar.setRange(0, 100)
    bar.hide()
    lay.addWidget(bar)
    what = QLabel()
    what.setObjectName("Muted")
    what.hide()
    lay.addWidget(what)
    btns = QHBoxLayout()
    prep = QPushButton(icons.svg_icon("usb"), tr('Подготовить флешку…'))
    prep.setObjectName("Danger")
    addb = QPushButton(icons.svg_icon("plus"), tr('Добавить образы…'))
    addb.setObjectName("Primary")
    rem = QPushButton(icons.svg_icon("trash"), tr('Удалить с флешки'))
    pers = QPushButton(icons.svg_icon("drive"), tr('Сохранение изменений…'))
    pers.setToolTip(tr('Для Ubuntu и Linux Mint: файл на флешке, в котором сохраняются файлы, настройки и '
                       'установленные программы между запусками'))
    test = QPushButton(icons.svg_icon("play"), tr('Пробный запуск'))
    chk = QPushButton(icons.svg_icon("check"), tr('Проверить флешку'))
    chk.setToolTip(tr('Проверить, всё ли на месте для загрузки: меню, загрузчики UEFI и BIOS, файлы Windows '
                      'и WinPE. Ничего не меняет, пока вы не нажмёте «Исправить».'))
    close = QPushButton(tr('Закрыть'))
    for b in (prep, addb, rem, pers, test, chk):
        btns.addWidget(b)
    helpb = QPushButton(icons.svg_icon("info"), tr('Справка'))
    def _help():
        from ..help import show_help
        show_help(d, "usb")
    helpb.clicked.connect(_help)
    btns.addStretch()
    btns.addWidget(helpb)
    btns.addWidget(close)
    lay.addLayout(btns)
    state = {"mount": "", "w": None, "pending": list(add or [])}

    def cur():
        return combo.currentData()

    def fill_disks():
        keep = cur()["path"] if cur() else dev
        chosen = []
        combo.blockSignals(True)
        combo.clear()
        for dk in usbwriter.usb_disks():
            mark = "★ " if data_part(dk["path"]) else ""
            combo.addItem(icons.svg_icon("usb"), f"{mark}{dk['name']} · {human_size(dk['size'])} · {dk['path']}", dk)
            if dk["path"] == keep or (keep is None and mark and not chosen):
                combo.setCurrentIndex(combo.count() - 1)
                chosen.append(1)
        combo.blockSignals(False)
        refresh()

    def refresh():
        lst.clear()
        state["winpaths"] = set()
        single.setEnabled(False)
        space.hide()
        inner.setCurrentWidget(lst)
        dk = cur()
        state["mount"] = ""
        if dk is None:
            status.setText(tr('Вставьте флешку — она появится в списке.'))
            for b in (prep, addb, rem, pers, test, chk):
                b.setEnabled(False)
            return
        prep.setEnabled(True)
        test.setEnabled(not state.get("esp"))
        if data_part(dk["path"]) is None:
            status.setText(tr('Эта флешка ещё не мультизагрузочная. Нажмите «Подготовить флешку» — она будет стёрта '
                              'и размечена (раздел exFAT для образов и загрузчик для UEFI и BIOS). Это делается один раз.'))
            if state["pending"]:
                status.setText(status.text() + " " + tr('Образ добавится после подготовки: {0}.').format(
                    ", ".join(os.path.basename(f) for f in state["pending"])))
            addb.setEnabled(False)
            rem.setEnabled(False)
            chk.setEnabled(False)
            return
        mnt = mount_data(dk["path"])
        state["mount"] = mnt
        addb.setEnabled(bool(mnt))
        rem.setEnabled(bool(mnt))
        chk.setEnabled(bool(mnt) and not state.get("esp"))
        if not mnt:
            status.setText(tr('Не удалось подключить раздел с образами.'))
            return
        try:
            if state.pop("apply_opts", False):          # галочки, выбранные до подготовки флешки
                save_settings(mnt, opts_now())
            else:
                st = stick_settings(mnt)
                for k, cb in checks.items():
                    cb.blockSignals(True)
                    cb.setChecked(st[k])
                    cb.blockSignals(False)
            items = write_menu(mnt)
        except OSError as e:
            status.setText(str(e))
            return
        state["items"] = items
        try:
            free = shutil.disk_usage(mnt).free
        except OSError:
            free = 0
        ok_n = sum(1 for _p, i in items if i["ok"])
        status.setText(tr('Мультизагрузочная флешка готова. В меню: {0}. Свободно: {1}.').format(
            ok_n, human_size(free)))
        parts = []
        for k, (p, info) in enumerate(items):
            try:
                parts.append((info["title"], os.path.getsize(p), COLORS[k % len(COLORS)]))
            except OSError:
                pass
        try:
            total = shutil.disk_usage(mnt).total
        except OSError:
            total = 0
        space.set_data(parts, free, total)
        space.show()
        inner.setCurrentWidget(lst if items else empty)
        for p, info in items:
            try:
                sz = human_size(os.path.getsize(p))
            except OSError:
                sz = ""
            text = f"{info['title']}\n{os.path.basename(p)} · {sz}"
            if not info["ok"]:
                text += "\n⚠ " + info["why"]
            it = QListWidgetItem(text)
            from PySide6.QtGui import QPixmap, QPainter
            from PySide6.QtCore import QRectF
            pm = QPixmap(36, 36)
            pm.fill(Qt.transparent)
            pnt = QPainter(pm)
            pnt.setRenderHint(QPainter.Antialiasing)
            usbwriter.draw_badge(pnt, QRectF(0, 0, 36, 36), info["badge"], d.font())
            pnt.end()
            from PySide6.QtGui import QIcon
            it.setIcon(QIcon(pm))
            it.setData(Qt.UserRole, p)
            lst.addItem(it)
        state["winpaths"] = {p for p, info in items if info.get("windows") or
                             (info.get("badge") or ("",))[0] == "svg:windows"}
        state["casper"] = {p: info["title"] for p, info in items if info.get("ok") and info.get("kind") == "casper"}
        for k in range(lst.count()):                  # сразу выделить Windows, если он есть
            if lst.item(k).data(Qt.UserRole) in state["winpaths"]:
                lst.setCurrentRow(k)
                break
        sel_changed()
        if state["pending"]:
            addb.setText(tr('Добавить на эту флешку'))
            status.setText(tr('Будет добавлено на флешку «{0}» ({1}): {2}. Проверьте, что выбрана нужная флешка, '
                              'и нажмите «Добавить на эту флешку».').format(
                dk["name"], dk["path"], ", ".join(os.path.basename(f) for f in state["pending"])))
        elif any(i.get("need_wimboot") for _p, i in items) and not state.get("dl"):
            get_wimboot()
        # загрузочный раздел: загрузчик меню (один раз за открытие окна) и файлы Windows
        boot_files = any(i.get("windows") or i.get("strelec") for _p, i in items)
        if (boot_files or state.get("had_win") or state.get("esp_checked") != mnt) and not state.get("esp"):
            state["esp_checked"] = mnt
            start_esp(mnt, items)
        state["had_win"] = boot_files

    def start_esp(mnt, items):
        th = _EspSync(mnt, items)
        state["esp"] = th
        test.setEnabled(False)
        chk.setEnabled(False)          # проверка подключает загрузочный раздел — не во время записи на него      # пробный запуск отключает разделы флешки — не во время записи на неё
        test.setToolTip(tr('Подождите: идёт подготовка загрузки Windows.'))
        base = status.text()
        has_win = any(i.get("windows") or i.get("strelec") for _p, i in items)
        if has_win:
            status.setText(base + " " + tr('Готовлю загрузку Windows для UEFI…'))

        def done(res):
            state["esp"] = None
            test.setEnabled(cur() is not None)
            chk.setEnabled(bool(state.get("mount")))
            test.setToolTip("")
            notes = {"small": tr('Для установки Windows в режиме UEFI на загрузочном разделе мало места — '
                                 'подготовьте флешку заново. В режиме BIOS Windows устанавливается и так.'),
                     "error": tr('Не удалось подготовить загрузку Windows для UEFI.'),
                     "ok": "✔ " + tr('Загрузка Windows для UEFI готова.')}
            if not has_win and res in ("ok", "none"):
                return
            status.setText(base + (" " + notes[res] if res in notes else ""))
        on_ui(th.done, done, d)
        from ..qtutil import hold as _hold
        _hold(th)
        th.start()

    def get_wimboot():
        th = _Fetch()
        state["dl"] = th
        status.setText(status.text() + " " + tr('Скачиваю загрузчик для Windows…'))

        def done(ok):
            if not ok:
                status.setText(tr('Не удалось скачать загрузчик для Windows. Проверьте интернет и '
                                  'откройте это окно ещё раз — Linux-системы на флешке работают и без него.'))
                return
            state["dl"] = None
            refresh()
        on_ui(th.finished_ok, done, d)
        from ..qtutil import hold as _hold
        _hold(th)
        th.start()

    def busy(on):
        for b in (prep, addb, rem, pers, test, chk, combo):
            b.setEnabled(not on)
        pers.setEnabled(not on and bool(sel_casper()))
        single.setEnabled(not on and bool(sel_windows()))
        bar.setVisible(on)
        what.setVisible(on)

    def do_prepare():
        dk = cur()
        if dk is None:
            return
        miss = tools_missing()
        if miss:
            if csd.ask(d, tr('Мультизагрузочная флешка'), tr('Для подготовки флешки не хватает пакетов: {0}. '
                                                              'Установить их сейчас?').format(", ".join(miss)),
                       [(tr('Отмена'), "no", "normal"), (tr('Установить'), "yes", "primary")], "question") != "yes":
                return
            from PySide6.QtCore import QProcess
            proc = QProcess(d)
            state["proc"] = proc
            busy(True)
            bar.setRange(0, 0)
            what.setText(tr('Установка…'))

            def installed(code, _s):
                bar.setRange(0, 100)
                busy(False)
                left = tools_missing()
                if left:
                    csd.warning(d, tr('Ошибка'), tr('Установите вручную в терминале:') +
                                "\n\nsudo apt install " + " ".join(left))
                else:
                    do_prepare()
            proc.finished.connect(installed)
            proc.start("pkexec", ["env", "DEBIAN_FRONTEND=noninteractive", "apt-get", "install", "-y", "-q",
                                  "--no-install-recommends"] + miss)
            return
        if dk["path"] in usbwriter.image_disks(os.path.expanduser("~")):
            csd.warning(d, tr('Мультизагрузочная флешка'),
                        tr('На этом диске находится ваша домашняя папка — его нельзя стереть.'))
            return
        same = [f for f in state["pending"] if dk["path"] in usbwriter.image_disks(f)]
        if same:      # образ, который потом нужно добавить, лежит на этой же флешке — подготовка его сотрёт
            csd.warning(d, tr('Мультизагрузочная флешка'),
                        tr('Образ «{0}» лежит на этой же флешке и будет стёрт при подготовке. Сначала '
                           'скопируйте его на компьютер или на другой диск.').format(
                            ", ".join(os.path.basename(f) for f in same)))
            return
        if csd.ask(d, tr('Всё на флешке будет стёрто'),
                   tr('Флешка «{0}» ({1}) будет стёрта и подготовлена для нескольких систем. Продолжить?').format(
                       dk["name"], human_size(dk["size"])),
                   [(tr('Отмена'), "no", "normal"), (tr('Стереть и подготовить'), "yes", "danger")]) != "yes":
            return
        busy(True)
        bar.setRange(0, 0)
        what.setText(tr('Размечаю флешку и ставлю загрузчик…'))
        w = Preparer(dk)
        state["w"] = w

        def fin(ok, note):
            state["w"] = None
            bar.setRange(0, 100)
            busy(False)
            if not ok:
                csd.warning(d, tr('Мультизагрузочная флешка'), note)
            elif note:
                csd.warning(d, tr('Мультизагрузочная флешка'), tr('Флешка подготовлена.') + " " + note)
            from PySide6.QtCore import QTimer
            if ok:
                state["apply_opts"] = True
            QTimer.singleShot(1500, fill_disks)       # системе нужно мгновение, чтобы увидеть новые разделы
        on_ui(w.finished_all, fin, d)
        from ..qtutil import hold as _hold
        _hold(w)
        w.start()

    def copy_in(files):
        mnt = state["mount"]
        if not mnt or not files:
            return
        bad = []
        for f in files:
            try:
                if analyze(f).get("why") == NOT_ORIGINAL():
                    bad.append(os.path.basename(f))
            except Exception:  # noqa: BLE001
                pass
        if bad:
            csd.warning(d, tr('Мультизагрузочная флешка'), NOT_ORIGINAL() + "\n\n" + "\n".join(bad))
            files = [f for f in files if os.path.basename(f) not in bad]
            if not files:
                return
        # exFAT не различает регистр: «Ubuntu.iso» и «ubuntu.iso» — один файл. Два образа с одним именем
        # в одном добавлении — оставляем первый; образ с таким именем уже на флешке — спрашиваем
        idir = os.path.join(mnt, ISO_DIR)
        try:
            have = {n.casefold(): n for n in os.listdir(idir)}
        except OSError:
            have = {}
        seen, uniq, dups = set(), [], []
        for f in files:
            k = os.path.basename(f).casefold()
            if k in seen:
                dups.append(os.path.basename(f))
                continue
            seen.add(k)
            uniq.append(f)
        if dups:
            csd.warning(d, tr('Мультизагрузочная флешка'),
                        tr('Несколько образов с одинаковым именем — добавлен только первый:') + "\n\n" + "\n".join(dups))
        files = [f for f in uniq if not (os.path.basename(f).casefold() in have and os.path.exists(
            os.path.join(idir, have[os.path.basename(f).casefold()])) and os.path.samefile(
            f, os.path.join(idir, have[os.path.basename(f).casefold()])))]      # образ с самой флешки — уже там
        clash = [os.path.basename(f) for f in files if os.path.basename(f).casefold() in have]
        if clash:
            ans = csd.ask(d, tr('Мультизагрузочная флешка'),
                          tr('На флешке уже есть образы с такими именами:') + "\n\n" + "\n".join(clash) + "\n\n" +
                          tr('Заменить их новыми?'),
                          [(tr('Отмена'), "no", "normal"), (tr('Пропустить их'), "skip", "normal"),
                           (tr('Заменить'), "yes", "danger")])
            if ans == "skip":
                files = [f for f in files if os.path.basename(f) not in clash]
            elif ans != "yes":
                return
        if not files:
            return
        need = sum(os.path.getsize(f) for f in files)
        if need > shutil.disk_usage(mnt).free:
            csd.warning(d, tr('Мультизагрузочная флешка'), tr('На флешке не хватает места: нужно {0}.').format(
                human_size(need)))
            return
        dk = cur()
        busy(True)
        bar.hide()
        what.hide()
        pages.setCurrentWidget(copypage)
        cp["start"](files, dk)
        w = Copier(files, os.path.join(mnt, ISO_DIR))
        state["w"] = w
        cp["stop"].clicked.connect(w.stop)

        def fin(ok, msg):
            state["w"] = None
            summary = cp["finish"](ok)
            busy(False)
            pages.setCurrentWidget(listpage)
            if not ok and msg != tr('Отменено'):
                csd.warning(d, tr('Мультизагрузочная флешка'), msg)
            refresh()
            if ok and summary:
                status.setText(summary + " " + status.text())
        on_ui(w.progress, cp["progress"], d)
        on_ui(w.finished_all, fin, d)
        from ..qtutil import hold as _hold
        _hold(w)
        w.start()

    def do_add():
        if state["pending"]:
            files, state["pending"] = state["pending"], []
            addb.setText(tr('Добавить образы…'))
            copy_in(files)
            return
        files, _f = QFileDialog.getOpenFileNames(d, tr('Добавить образы'), os.path.expanduser("~/Загрузки")
                                                 if os.path.isdir(os.path.expanduser("~/Загрузки"))
                                                 else os.path.expanduser("~"), tr('Образы ISO (*.iso *.ISO)'))
        if files:
            copy_in(files)

    def do_remove():
        it = lst.currentItem()
        if it is None:
            return
        p = it.data(Qt.UserRole)
        mnt = state["mount"]
        pr = os.path.join(mnt, persist_rel(os.path.relpath(p, mnt))) if mnt else ""
        text = tr('Удалить «{0}» с флешки?').format(os.path.basename(p))
        if pr and os.path.isfile(pr):
            text += "\n\n" + tr('Хранилище изменений этой системы ({0}) останется на флешке — удалить его можно '
                                 'кнопкой «Хранилище изменений», пока образ на флешке, или вручную из папки persist.'
                                 ).format(human_size(os.path.getsize(pr)))
        if csd.ask(d, tr('Удалить с флешки'), text,
                   [(tr('Отмена'), "no", "normal"), (tr('Удалить'), "yes", "danger")]) != "yes":
            return
        try:
            os.remove(p)
        except OSError as e:
            csd.warning(d, tr('Удалить с флешки'), str(e))
        refresh()

    def do_persist():
        p = sel_casper()
        mnt = state["mount"]
        if not p or not mnt:
            return
        rel = persist_rel(os.path.relpath(p, mnt))
        full = os.path.join(mnt, rel)
        name = os.path.basename(p)
        title = tr('Сохранение изменений')
        if os.path.isfile(full):
            if csd.ask(d, title, tr('Для «{0}» есть хранилище изменений ({1}). В меню флешки есть пункт '
                                    '«с сохранением изменений». Удалить хранилище? Всё, что в нём сохранено, пропадёт.'
                                    ).format(name, human_size(os.path.getsize(full))),
                       [(tr('Отмена'), "no", "normal"), (tr('Удалить хранилище'), "yes", "danger")]) == "yes":
                try:
                    os.remove(full)
                except OSError as e:
                    csd.warning(d, title, str(e))
                refresh()
            return
        try:
            free = shutil.disk_usage(mnt).free
        except OSError:
            free = 0
        sizes = [g for g in (2, 4, 8, 16) if (g << 30) + (512 << 20) < free]
        if not sizes:
            csd.warning(d, title, tr('На флешке мало места для хранилища изменений — нужно хотя бы 3 ГБ свободного '
                                     'места.'))
            return
        btn = [(tr('Отмена'), "no", "normal")] + [(f"{g} " + tr('ГБ'), str(g), "primary" if g == 4 else "normal")
                                                  for g in sizes]
        ans = csd.ask(d, title, tr('В хранилище сохраняются файлы, настройки и установленные программы — в меню '
                                   'флешки появится пункт «{0} — с сохранением изменений». Обычный пункт по-прежнему '
                                   'запускает систему «с чистого листа». Какого размера сделать хранилище?'
                                   ).format(state["casper"].get(p, name)), btn, kind="question")
        if ans in (None, "no"):
            return
        size = int(ans) << 30
        th = _Persist(mnt, rel, size)
        state["w"] = th
        busy(True)
        bar.setValue(0)
        bar.show()
        what.setText(tr('Создаю хранилище изменений для «{0}»…').format(name))
        what.show()

        def prog(doneb, total):
            bar.setValue(int(doneb * 100 / max(total, 1)))
            what.setText(tr('Создаю хранилище изменений для «{0}»… {1} из {2}').format(
                name, human_size(doneb << 20), human_size(total << 20)))

        def fin(err):
            state["w"] = None
            bar.hide()
            what.hide()
            busy(False)
            if err and err != "stop":
                csd.warning(d, title, tr('Не удалось создать хранилище изменений: {0}').format(err))
            refresh()
        on_ui(th.progress, prog, d)
        on_ui(th.done, fin, d)
        from ..qtutil import hold as _hold
        _hold(th)
        th.start()

    usbwriter.vm_menu(test, lambda: cur(), prefer_uefi=True)
    combo.currentIndexChanged.connect(lambda *_: refresh())
    lst.currentRowChanged.connect(sel_changed)
    prep.clicked.connect(do_prepare)
    addb.clicked.connect(do_add)
    rem.clicked.connect(do_remove)
    pers.clicked.connect(do_persist)
    def do_check():
        mnt = state["mount"]
        if not mnt or state.get("esp"):
            return
        busy(True)
        base = status.text()
        status.setText(tr('Проверяю флешку…'))
        th = Checker(mnt, state.get("items") or [])
        state["w"] = th

        def done(res):
            state["w"] = None
            busy(False)
            status.setText(base)
            if res is None:
                csd.warning(d, tr('Проверить флешку'), tr('Проверка не удалась — подробности в журнале программы.'))
                return
            fixes = [x for r in res if "fix" in r and r["level"] != "ok" for x in r["fix"]]
            if results_dialog(d, res):
                do_fix(fixes)
        on_ui(th.done, done, d)
        from ..qtutil import hold as _hold
        _hold(th)
        th.start()

    def do_fix(fixes):
        mnt = state["mount"]
        busy(True)
        status.setText(tr('Исправляю…'))
        th = Checker(mnt, [], fixes)
        state["w"] = th

        def done(ok):
            state["w"] = None
            busy(False)
            if not ok:
                csd.warning(d, tr('Проверить флешку'), tr('Не удалось исправить — подробности в журнале программы. '
                                                          'Если ошибка повторится, подготовьте флешку заново.'))
            state["esp_checked"] = None      # заново записать загрузочный раздел
            refresh()
        on_ui(th.done, done, d)
        from ..qtutil import hold as _hold
        _hold(th)
        th.start()

    chk.clicked.connect(do_check)

    def do_close():
        w = state["w"]
        if isinstance(w, Copier) and w.isRunning():
            if csd.ask(d, tr('Мультизагрузочная флешка'), tr('Идёт копирование. Остановить его и закрыть окно?'),
                       [(tr('Продолжить'), "no", "primary"), (tr('Остановить'), "yes", "danger")]) != "yes":
                return
            w.stop()
        elif isinstance(w, _Persist) and w.isRunning():
            if csd.ask(d, tr('Мультизагрузочная флешка'), tr('Создаётся хранилище изменений. Остановить и закрыть окно?'),
                       [(tr('Продолжить'), "no", "primary"), (tr('Остановить'), "yes", "danger")]) != "yes":
                return
            w.stop()
        elif isinstance(w, Preparer) and w.isRunning():
            csd.warning(d, tr('Мультизагрузочная флешка'), tr('Флешка размечается — подождите, это займёт меньше минуты.'))
            return
        CsdDialog.reject(d)
    close.clicked.connect(do_close)

    def guard():
        w = state["w"]
        if w is not None and w.isRunning():
            do_close()
            return True
        return False
    d.guard = guard
    from .. import tasks
    key = f"multiboot-{id(d)}"
    tasks.register(key, tr('Мультизагрузочная флешка'),
                   lambda: state["w"] is not None and state["w"].isRunning(),
                   lambda: state["w"].stop() if hasattr(state["w"], "stop") else None, lambda: state["w"])

    def on_finished(*_):
        tasks.unregister(key)
        for k in ("dl", "w", "esp"):
            t = state.get(k)
            if t is not None and t.isRunning():
                if hasattr(t, "stop"):
                    t.stop()
                usbwriter._bg_writers.append(t)   # держим ссылку, пока поток не закончит
    d.finished.connect(on_finished)
    fill_disks()
    # флешку вставили или вынули — список обновляется сам (не во время подготовки и копирования)
    from PySide6.QtCore import QTimer as _QT
    watch = _QT(d)
    watch.setInterval(2000)
    seen = {"v": tuple(sorted((x["path"], x["size"]) for x in usbwriter.usb_disks()))}

    def poll():
        if state.get("w") is not None or state.get("esp") is not None:
            return
        try:
            now = tuple(sorted((x["path"], x["size"]) for x in usbwriter.usb_disks()))
        except Exception:  # noqa: BLE001
            return
        if now != seen["v"]:
            seen["v"] = now
            fill_disks()
    watch.timeout.connect(poll)
    watch.start()
    tasks.keep(d)


# Имена из соседних частей — в конце файла: функции обращаются к ним только при вызове,
# так части могут ссылаться друг на друга без круговых импортов.
from .analyzer import NOT_ORIGINAL, analyze  # noqa: E402,F401
from .common import ISO_DIR  # noqa: E402,F401
from .linux import _Persist, persist_rel  # noqa: E402,F401
from .menu import write_menu  # noqa: E402,F401
from .usb import Copier, DEFAULTS, Preparer, data_part, mount_data, save_settings, stick_settings, tools_missing  # noqa: E402,F401
from .check import Checker, results_dialog  # noqa: E402,F401
from .windows import _EspSync, _Fetch  # noqa: E402,F401
