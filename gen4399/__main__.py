"""``python -m gen4399`` 的包入口：转发到 :func:`gen4399.cli.main`。"""

from .cli import main

if __name__ == "__main__":
    raise SystemExit(main())
