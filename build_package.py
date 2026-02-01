import os
import shutil
import subprocess
from pathlib import Path

def build():
    print("🔨 Building Sentinel Framework...")

    # 1. Paths
    root = Path.cwd()
    core_static = root / "sentinel_core" / "static" / "docs"
    
    # 2. Clean old docs
    if core_static.exists():
        shutil.rmtree(core_static)
    
    # 3. Build Docs using MkDocs
    # We build directly into the package folder!
    print("📚 Baking documentation into sentinel_core...")
    subprocess.run(
        ["mkdocs", "build", "-f", "mkdocs.yml", "-d", str(core_static)], 
        check=True
    )

    print("✅ Documentation baked successfully.")
    print("📦 You can now run 'python -m build' to create the distributable.")

if __name__ == "__main__":
    build()