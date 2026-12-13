"""Build the portable Windows application from an isolated Python environment."""
import os
from pathlib import Path
import subprocess
import sys


def main():
    if sys.platform != "win32" or sys.maxsize <= 2**32:
        raise SystemExit("请在 Windows 上使用 64 位 Python 打包。")
    root = Path(__file__).resolve().parent
    args = [sys.executable, "-m", "PyInstaller", "--onefile", "--noconsole",
            "--name", "跳一跳助手", "--clean", "--noconfirm"]
    for module in ("matplotlib", "scipy", "IPython", "pandas", "PIL", "pytest",
                   "setuptools", "packaging", "numpy.f2py", "numpy.testing"):
        args.extend(["--exclude-module", module])
    env = os.environ.copy()
    env["PYTHONUTF8"] = "1"
    subprocess.run([*args, "app.py"], cwd=root, env=env, check=True)
    print(root / "dist" / "跳一跳助手.exe")


if __name__ == "__main__":
    main()
