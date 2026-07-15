#!/usr/bin/env python
"""Create complete backend directory structure"""
import os
import sys
from pathlib import Path

backend_path = Path(r"e:\ihsan\Ihsan's Projects\AI Agent\backend")

# Define all directories that need to exist
directories = [
    backend_path / "app" / "api" / "v1",
    backend_path / "app" / "core",
    backend_path / "app" / "db",
    backend_path / "app" / "models",
    backend_path / "app" / "schemas",
    backend_path / "app" / "services",
    backend_path / "tests",
    backend_path / "alembic" / "versions",
]

created = []
for dir_path in directories:
    try:
        dir_path.mkdir(parents=True, exist_ok=True)
        created.append(str(dir_path))
    except Exception as e:
        print(f"Error creating {dir_path}: {e}")

print(f"✓ Created {len(created)} directory paths")
for d in created:
    print(f"  - {d}")
