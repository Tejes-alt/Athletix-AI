import ast
import importlib.util
import sys
from pathlib import Path

ROOT = Path("/app")
SCAN_DIRS = [ROOT / "app", ROOT / "scripts"]
stdlib = sys.stdlib_module_names
imports = set()

for folder in SCAN_DIRS:
    if not folder.exists():
        continue
    for file in folder.rglob("*.py"):
        try:
            tree = ast.parse(file.read_text(encoding="utf-8"))
        except Exception as e:
            print(f"PARSE ERROR: {file}: {e}")
            continue

        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imports.update(alias.name.split(".")[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                imports.add(node.module.split(".")[0])

missing = []

for name in sorted(imports - stdlib):
    try:
        if importlib.util.find_spec(name) is None:
            missing.append(name)
    except (ImportError, ModuleNotFoundError, ValueError):
        missing.append(name)

print("\n========== DEPENDENCY AUDIT ==========")
print(f"External import names checked: {len(imports - stdlib)}")

if missing:
    print("\nMISSING MODULES:")
    for name in missing:
        print(f"  - {name}")
else:
    print("\nNo missing external imports detected.")

print("\nNOTE: Review optional imports and dynamically loaded modules separately.")
