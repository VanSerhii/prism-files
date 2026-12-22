# SPDX-License-Identifier: GPL-3.0-or-later
# Prism Files — Copyright (C) 2026 VanSerhii (https://github.com/VanSerhii). See LICENSE and NOTICE.
"""Настройки установки Windows 10/11 для флешки: файл autounattend.xml в корне флешки.

Установщик Windows читает его сам: убирает проверки TPM/Secure Boot/памяти, не требует учётную
запись Microsoft, создаёт локального пользователя, пропускает вопросы о конфиденциальности и т. д.
"""
import os
import re
from xml.sax.saxutils import escape

TOKEN = 'publicKeyToken="31bf3856ad364e35" language="neutral" versionScope="nonSxS"'
ARCH = {"x64": "amd64", "x86": "x86", "ARM64": "arm64"}
BAD_NAME = re.compile(r'[\\/"\[\]:|<>+=;,?*@%]')
RESERVED = {"administrator", "guest", "defaultaccount", "wdagutilityaccount", "system", "user", "users",
            "администратор", "гость", "none"}

# часовые пояса: IANA → имена Windows (самые частые; остальные — UTC)
TZ = {
    "Europe/Warsaw": "Central European Standard Time", "Europe/Prague": "Central Europe Standard Time",
    "Europe/Budapest": "Central Europe Standard Time", "Europe/Belgrade": "Central Europe Standard Time",
    "Europe/Berlin": "W. Europe Standard Time", "Europe/Vienna": "W. Europe Standard Time",
    "Europe/Rome": "W. Europe Standard Time", "Europe/Amsterdam": "W. Europe Standard Time",
    "Europe/Zurich": "W. Europe Standard Time", "Europe/Stockholm": "W. Europe Standard Time",
    "Europe/Paris": "Romance Standard Time", "Europe/Madrid": "Romance Standard Time",
    "Europe/Brussels": "Romance Standard Time", "Europe/Lisbon": "GMT Standard Time",
    "Europe/London": "GMT Standard Time", "Europe/Dublin": "GMT Standard Time",
    "Europe/Kyiv": "FLE Standard Time", "Europe/Kiev": "FLE Standard Time", "Europe/Vilnius": "FLE Standard Time",
    "Europe/Riga": "FLE Standard Time", "Europe/Tallinn": "FLE Standard Time", "Europe/Helsinki": "FLE Standard Time",
    "Europe/Sofia": "FLE Standard Time", "Europe/Athens": "GTB Standard Time", "Europe/Bucharest": "GTB Standard Time",
    "Europe/Chisinau": "E. Europe Standard Time", "Europe/Minsk": "Belarus Standard Time",
    "Europe/Moscow": "Russian Standard Time", "Europe/Istanbul": "Turkey Standard Time",
    "Europe/Kaliningrad": "Kaliningrad Standard Time", "Europe/Samara": "Russia Time Zone 3",
    "Asia/Yekaterinburg": "Ekaterinburg Standard Time", "Asia/Omsk": "Omsk Standard Time",
    "Asia/Novosibirsk": "N. Central Asia Standard Time", "Asia/Krasnoyarsk": "North Asia Standard Time",
    "Asia/Irkutsk": "North Asia East Standard Time", "Asia/Yakutsk": "Yakutsk Standard Time",
    "Asia/Vladivostok": "Vladivostok Standard Time", "Asia/Almaty": "Central Asia Standard Time",
    "Asia/Tashkent": "West Asia Standard Time", "Asia/Tbilisi": "Georgian Standard Time",
    "Asia/Yerevan": "Caucasus Standard Time", "Asia/Baku": "Azerbaijan Standard Time",
    "America/New_York": "Eastern Standard Time", "America/Chicago": "Central Standard Time",
    "America/Denver": "Mountain Standard Time", "America/Los_Angeles": "Pacific Standard Time",
    "America/Sao_Paulo": "E. South America Standard Time", "Asia/Tokyo": "Tokyo Standard Time",
    "Asia/Shanghai": "China Standard Time", "Asia/Kolkata": "India Standard Time", "UTC": "UTC", "Etc/UTC": "UTC",
}


def local_timezone():
    try:
        tz = open("/etc/timezone").read().strip()
        if tz:
            return tz
    except OSError:
        pass
    try:
        p = os.path.realpath("/etc/localtime")
        return p.split("zoneinfo/", 1)[1] if "zoneinfo/" in p else ""
    except OSError:
        return ""


def local_locale():
    """ru_RU.UTF-8 → ru-RU"""
    for v in ("LC_ALL", "LC_MESSAGES", "LANG"):
        x = os.environ.get(v, "")
        m = re.match(r"([a-z]{2,3})_([A-Z]{2})", x)
        if m:
            return f"{m.group(1)}-{m.group(2)}"
    return "en-US"


def default_user():
    import getpass
    try:
        n = getpass.getuser()
    except Exception:  # noqa: BLE001
        n = ""
    n = BAD_NAME.sub("", n)[:20]
    return n.capitalize() if n and n.lower() not in RESERVED else "User"


def check_user(name):
    """Пустая строка — имя годится, иначе текст ошибки (непереведённый ключ)."""
    name = name.strip()
    if not name:
        return 'Введите имя пользователя'
    if len(name) > 20:
        return 'Имя пользователя — не длиннее 20 символов'
    if BAD_NAME.search(name) or name.endswith("."):
        return 'В имени нельзя использовать символы \\ / " [ ] : | < > + = ; , ? * @ %'
    if name.lower() in RESERVED:
        return 'Это имя занято системой Windows — выберите другое'
    return ""


def build(opts, archs):
    """opts: bypass, no_account, user (имя или ''), privacy, regional, no_bitlocker. archs: ['x64', …]."""
    archs = [ARCH[a] for a in archs if a in ARCH] or ["amd64"]

    def comp(name, body):
        return "".join(f'    <component name="{name}" processorArchitecture="{a}" {TOKEN}>\n{body}    </component>\n'
                       for a in archs)

    def run(cmds, tag="RunSynchronousCommand", wrap="RunSynchronous", field="Path"):
        if not cmds:
            return ""
        items = "".join(f'        <{tag} wcm:action="add"><Order>{i}</Order><{field}>{escape(c)}</{field}>'
                        f'</{tag}>\n' for i, c in enumerate(cmds, 1))
        return f"      <{wrap}>\n{items}      </{wrap}>\n"

    out = ['<?xml version="1.0" encoding="utf-8"?>\n',
           '<!-- Prism Files: настройки установки Windows -->\n',
           '<unattend xmlns="urn:schemas-microsoft-com:unattend" '
           'xmlns:wcm="http://schemas.microsoft.com/WMIConfig/2002/State">\n']
    if opts.get("bypass"):
        cmds = [f"reg add HKLM\\SYSTEM\\Setup\\LabConfig /v {k} /t REG_DWORD /d 1 /f"
                for k in ("BypassTPMCheck", "BypassSecureBootCheck", "BypassRAMCheck", "BypassCPUCheck",
                          "BypassStorageCheck")]
        out.append('  <settings pass="windowsPE">\n' + comp("Microsoft-Windows-Setup", run(cmds)) + '  </settings>\n')
    spec = []
    if opts.get("no_account") or opts.get("user"):
        spec.append("reg add HKLM\\SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\OOBE /v BypassNRO /t REG_DWORD /d 1 /f")
    if opts.get("bypass"):
        spec.append("reg add HKLM\\SYSTEM\\Setup\\MoSetup /v AllowUpgradesWithUnsupportedTPMOrCPU /t REG_DWORD /d 1 /f")
    if opts.get("no_bitlocker"):
        spec.append("reg add HKLM\\SYSTEM\\CurrentControlSet\\Control\\BitLocker /v PreventDeviceEncryption "
                    "/t REG_DWORD /d 1 /f")
    if spec:
        out.append('  <settings pass="specialize">\n' +
                   comp("Microsoft-Windows-Deployment", run(spec)) + '  </settings>\n')
    oobe = ""
    if opts.get("regional"):
        loc = local_locale()
        inputs = loc if loc == "en-US" else f"{loc};en-US"
        oobe += comp("Microsoft-Windows-International-Core",
                     f"      <InputLocale>{inputs}</InputLocale>\n      <SystemLocale>{loc}</SystemLocale>\n"
                     f"      <UserLocale>{loc}</UserLocale>\n")
    shell = ""
    if opts.get("regional"):
        shell += f"      <TimeZone>{escape(TZ.get(local_timezone(), 'UTC'))}</TimeZone>\n"
    o = []
    if opts.get("no_account") or opts.get("user"):
        o.append("        <HideOnlineAccountScreens>true</HideOnlineAccountScreens>\n")
    if opts.get("user"):
        o.append("        <HideLocalAccountScreen>true</HideLocalAccountScreen>\n")
    if opts.get("privacy"):
        o.append("        <ProtectYourPC>3</ProtectYourPC>\n")
    if o:
        shell += "      <OOBE>\n" + "".join(o) + "      </OOBE>\n"
    user = (opts.get("user") or "").strip()
    if user:
        u = escape(user)
        shell += ("      <UserAccounts>\n        <LocalAccounts>\n          <LocalAccount wcm:action=\"add\">\n"
                  f"            <Name>{u}</Name>\n            <DisplayName>{u}</DisplayName>\n"
                  "            <Group>Administrators</Group>\n"
                  "            <Password><Value></Value><PlainText>true</PlainText></Password>\n"
                  "          </LocalAccount>\n        </LocalAccounts>\n      </UserAccounts>\n")
        # пароль пустой; при первом входе Windows попросит задать свой
        shell += run([f'net user "{user}" /logonpasswordchg:yes', "net accounts /maxpwage:unlimited"],
                     tag="SynchronousCommand", wrap="FirstLogonCommands", field="CommandLine")
    if shell:
        oobe += comp("Microsoft-Windows-Shell-Setup", shell)
    if oobe:
        out.append('  <settings pass="oobeSystem">\n' + oobe + '  </settings>\n')
    out.append("</unattend>\n")
    return "".join(out)
