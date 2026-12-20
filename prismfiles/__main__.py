# SPDX-License-Identifier: GPL-3.0-or-later
# Prism Files — Copyright (C) 2026 VanSerhii (https://github.com/VanSerhii). See LICENSE and NOTICE.
import sys

if "--repair" in sys.argv[1:]:
    from .doctor import main as _doctor
    sys.exit(_doctor(["--repair"]))

try:
    from .app import main
except ImportError as _e:
    # Qt повреждён или не установлен: проверяем, чиним и пробуем ещё раз
    from .doctor import preflight, log
    log(f"import failed: {_e}")
    if not preflight():
        sys.exit(1)
    from .app import main

main()
