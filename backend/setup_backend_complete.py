#!/usr/bin/env python
"""
GhostForge AI Backend Setup Script

This script sets up the complete backend directory structure and initializes
all necessary components.

Usage:
    python setup_backend.py
"""

import os
import sys
from pathlib import Path
import shutil
import subprocess

def create_directories():
    """Create all required directories."""
    backend_path = Path(__file__).parent
    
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
    
    print("Creating directories...")
    for dir_path in directories:
        try:
            dir_path.mkdir(parents=True, exist_ok=True)
            print(f"  ✓ {dir_path.relative_to(backend_path)}")
        except Exception as e:
            print(f"  ✗ Error creating {dir_path}: {e}")
            return False
    
    return True


def setup_venv():
    """Create and activate virtual environment."""
    venv_path = Path(__file__).parent / "venv"
    
    if not venv_path.exists():
        print("\nCreating virtual environment...")
        subprocess.run([sys.executable, "-m", "venv", str(venv_path)], check=True)
        print("  ✓ Virtual environment created")
    else:
        print("  ℹ Virtual environment already exists")
    
    return venv_path


def install_dependencies():
    """Install Python dependencies."""
    print("\nInstalling dependencies...")
    
    # Determine pip path based on OS
    if sys.platform == "win32":
        pip_path = Path(__file__).parent / "venv" / "Scripts" / "pip.exe"
    else:
        pip_path = Path(__file__).parent / "venv" / "bin" / "pip"
    
    # Install from requirements-dev.txt for development
    req_file = Path(__file__).parent / "requirements-dev.txt"
    if req_file.exists():
        try:
            subprocess.run([str(pip_path), "install", "-r", str(req_file)], check=True)
            print("  ✓ Dependencies installed")
            return True
        except subprocess.CalledProcessError:
            print("  ✗ Failed to install dependencies")
            return False
    else:
        print(f"  ✗ requirements-dev.txt not found at {req_file}")
        return False


def main():
    """Run all setup steps."""
    print("=" * 60)
    print("GhostForge AI Backend Setup")
    print("=" * 60)
    
    # Create directories
    if not create_directories():
        print("\n✗ Failed to create directories")
        return 1
    
    # Setup virtual environment (optional)
    try:
        venv_path = setup_venv()
        print(f"  Virtual environment: {venv_path}")
    except Exception as e:
        print(f"  Note: Virtual environment creation optional - {e}")
    
    # Try to install dependencies
    try:
        if not install_dependencies():
            print("\n  Note: You can manually install dependencies with:")
            print("    pip install -r requirements-dev.txt")
    except Exception as e:
        print(f"\n  Note: Install dependencies manually if needed - {e}")
    
    print("\n" + "=" * 60)
    print("✓ Backend setup complete!")
    print("=" * 60)
    print("\nNext steps:")
    print("  1. Copy .env.example to .env")
    print("  2. Update .env with your database and service URLs")
    print("  3. Run database migrations: alembic upgrade head")
    print("  4. Start the server: uvicorn app.main:app --reload")
    print("\nDocumentation:")
    print("  - API docs: http://localhost:8000/docs (when running)")
    print("  - See README.md for detailed instructions")
    
    return 0


if __name__ == "__main__":
    sys.exit(main())
