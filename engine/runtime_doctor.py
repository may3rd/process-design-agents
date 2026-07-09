from __future__ import annotations

import importlib
import json
import sys

MODULES = [
    "CoolProp.CoolProp",
    "thermo",
    "chemicals",
    "fluids",
    "numpy",
    "scipy",
    "docx",
]


def main() -> int:
    report = {
        "python_executable": sys.executable,
        "python_version": sys.version,
        "modules": {},
    }
    ok = True
    for name in MODULES:
        try:
            importlib.import_module(name)
            report["modules"][name] = {"status": "OK"}
        except Exception as e:
            ok = False
            report["modules"][name] = {"status": "FAIL", "error": str(e)}
    print(json.dumps(report, indent=2))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
