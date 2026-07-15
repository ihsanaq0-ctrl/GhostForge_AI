"""
GhostForge AI Backend Complete Initialization

This script completes the backend bootstrap setup by:
1. Creating all required directories
2. Initializing virtual environment
3. Installing dependencies
4. Creating default .env file
5. Setting up Alembic configuration

Run this after cloning to fully initialize the backend.
"""

import os
import sys
import subprocess
from pathlib import Path
import shutil


def ensure_python_version():
    """Check Python version is 3.12+"""
    if sys.version_info < (3, 12):
        print(f"✗ Python 3.12+ required, found {sys.version_info.major}.{sys.version_info.minor}")
        sys.exit(1)
    print(f"✓ Python {sys.version_info.major}.{sys.version_info.minor} detected")


def create_directories(backend_path):
    """Create all required directories."""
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
    
    print("\n📁 Creating directories...")
    for dir_path in directories:
        try:
            dir_path.mkdir(parents=True, exist_ok=True)
            rel_path = dir_path.relative_to(backend_path)
            print(f"  ✓ {rel_path}")
        except Exception as e:
            print(f"  ✗ Failed to create {dir_path}: {e}")
            return False
    
    return True


def create_alembic_files(backend_path):
    """Create Alembic configuration files."""
    print("\n⚙️  Creating Alembic configuration...")
    
    alembic_dir = backend_path / "alembic"
    
    # Create alembic.ini
    alembic_ini = alembic_dir / "alembic.ini"
    if not alembic_ini.exists():
        ini_content = """# Alembic Configuration File
# ==========================

script_location = alembic
sqlalchemy.url = driver://user:pass@localhost/dbname

[loggers]
keys = root,sqlalchemy,alembic

[handlers]
keys = console

[formatters]
keys = generic

[logger_root]
level = WARN
handlers = console
qualname =

[logger_sqlalchemy]
level = WARN
handlers =
qualname = sqlalchemy.engine

[logger_alembic]
level = INFO
handlers =
qualname = alembic

[handler_console]
class = StreamHandler
args = (sys.stderr,)
level = NOTSET
formatter = generic

[formatter_generic]
format = %%(levelname)-5.5s [%%(name)s] %%(message)s
datefmt = %%H:%%M:%%S

sqlalchemy.url = esc%%(ENV_SQLALCHEMY_URL)s
"""
        try:
            alembic_ini.write_text(ini_content)
            print("  ✓ alembic.ini created")
        except Exception as e:
            print(f"  ✗ Failed to create alembic.ini: {e}")
            return False
    
    # Create env.py
    env_py = alembic_dir / "env.py"
    if not env_py.exists():
        env_content = '''"""Alembic environment configuration."""

from logging.config import fileConfig
from sqlalchemy import engine_from_config, pool
from alembic import context

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = None


def run_migrations_offline() -> None:
    url = config.get_main_option("sqlalchemy.url")
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    import os
    sqlalchemy_url = os.environ.get("DATABASE_URL") or config.get_main_option("sqlalchemy.url")
    configuration = config.get_section(config.config_ini_section)
    configuration["sqlalchemy.url"] = sqlalchemy_url
    connectable = engine_from_config(configuration, prefix="sqlalchemy.", poolclass=pool.NullPool)
    with connectable.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata)
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
'''
        try:
            env_py.write_text(env_content)
            print("  ✓ env.py created")
        except Exception as e:
            print(f"  ✗ Failed to create env.py: {e}")
            return False
    
    # Create script.py.mako
    script_mako = alembic_dir / "script.py.mako"
    if not script_mako.exists():
        mako_content = '''"""${message}

Revision ID: ${up_revision}
Revises: ${down_revision | comma,n}
Create Date: ${create_date}

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa
${imports if imports else ""}

revision: str = ${repr(up_revision)}
down_revision: Union[str, None] = ${repr(down_revision)}
branch_labels: Union[str, Sequence[str], None] = ${repr(branch_labels)}
depends_on: Union[str, Sequence[str], None] = ${repr(depends_on)}


def upgrade() -> None:
    ${upgrades if upgrades else "pass"}


def downgrade() -> None:
    ${downgrades if downgrades else "pass"}
'''
        try:
            script_mako.write_text(mako_content)
            print("  ✓ script.py.mako created")
        except Exception as e:
            print(f"  ✗ Failed to create script.py.mako: {e}")
            return False
    
    # Create .gitkeep in versions
    gitkeep = alembic_dir / "versions" / ".gitkeep"
    if not gitkeep.exists():
        try:
            gitkeep.touch()
            print("  ✓ versions/.gitkeep created")
        except Exception as e:
            print(f"  ✗ Failed to create .gitkeep: {e}")
    
    return True


def create_env_file(backend_path):
    """Create .env file from example if it doesn't exist."""
    print("\n🔐 Setting up environment configuration...")
    
    env_file = backend_path / ".env"
    env_example = backend_path / ".env.example"
    
    if not env_file.exists() and env_example.exists():
        try:
            shutil.copy(env_example, env_file)
            print("  ✓ .env created from .env.example")
            print("  ⚠️  Please edit .env with your actual configuration")
        except Exception as e:
            print(f"  ⚠️  Could not create .env: {e}")
    elif env_file.exists():
        print("  ✓ .env already exists")
    else:
        print("  ⚠️  .env.example not found")


def create_gitkeep_files(backend_path):
    """Create .gitkeep files in key directories."""
    print("\n📌 Creating .gitkeep files...")
    
    gitkeep_dirs = [
        backend_path / "app" / "models",
        backend_path / "app" / "services",
        backend_path / "app" / "api" / "v1",
    ]
    
    for dir_path in gitkeep_dirs:
        gitkeep = dir_path / ".gitkeep"
        dir_path.mkdir(parents=True, exist_ok=True)
        if not gitkeep.exists():
            try:
                gitkeep.touch()
                rel_path = dir_path.relative_to(backend_path)
                print(f"  ✓ {rel_path}/.gitkeep")
            except Exception as e:
                print(f"  ⚠️  Could not create .gitkeep in {dir_path}: {e}")


def setup_venv(backend_path):
    """Create virtual environment."""
    print("\n🐍 Setting up virtual environment...")
    
    venv_path = backend_path / "venv"
    
    if venv_path.exists():
        print("  ✓ Virtual environment already exists")
        return True
    
    try:
        subprocess.run([sys.executable, "-m", "venv", str(venv_path)], check=True)
        print(f"  ✓ Virtual environment created at {venv_path}")
        
        # Print activation instructions
        if sys.platform == "win32":
            activate_cmd = f"  venv\\Scripts\\activate"
        else:
            activate_cmd = f"  source venv/bin/activate"
        print(f"  Activate with: {activate_cmd}")
        
        return True
    except Exception as e:
        print(f"  ⚠️  Could not create virtual environment: {e}")
        return False


def install_dependencies(backend_path):
    """Install Python dependencies."""
    print("\n📦 Installing dependencies...")
    
    req_file = backend_path / "requirements-dev.txt"
    
    if not req_file.exists():
        print(f"  ⚠️  requirements-dev.txt not found")
        return False
    
    # Determine pip path
    if sys.platform == "win32":
        pip_path = backend_path / "venv" / "Scripts" / "pip.exe"
    else:
        pip_path = backend_path / "venv" / "bin" / "pip"
    
    if not pip_path.exists():
        print(f"  ⚠️  Virtual environment not found at {backend_path / 'venv'}")
        print("  Install dependencies manually with: pip install -r requirements-dev.txt")
        return False
    
    try:
        subprocess.run([str(pip_path), "install", "-r", str(req_file)], check=True)
        print("  ✓ Dependencies installed successfully")
        return True
    except subprocess.CalledProcessError as e:
        print(f"  ✗ Failed to install dependencies: {e}")
        print("  You can install manually with: pip install -r requirements-dev.txt")
        return False
    except Exception as e:
        print(f"  ⚠️  Error during installation: {e}")
        return False


def main():
    """Run all initialization steps."""
    print("=" * 70)
    print("  GhostForge AI - Backend Bootstrap Initialization")
    print("=" * 70)
    
    # Get backend directory
    backend_path = Path(__file__).parent
    print(f"\n📍 Backend directory: {backend_path}")
    
    # Check Python version
    ensure_python_version()
    
    # Create directories
    if not create_directories(backend_path):
        print("\n✗ Failed to create directories")
        return 1
    
    # Create Alembic files
    if not create_alembic_files(backend_path):
        print("\n⚠️  Failed to create some Alembic files")
    
    # Create .gitkeep files
    create_gitkeep_files(backend_path)
    
    # Create .env
    create_env_file(backend_path)
    
    # Setup virtual environment
    setup_venv(backend_path)
    
    # Install dependencies
    try:
        install_dependencies(backend_path)
    except Exception as e:
        print(f"  ℹ️  Dependency installation optional: {e}")
    
    # Print summary
    print("\n" + "=" * 70)
    print("  ✅ Backend initialization complete!")
    print("=" * 70)
    print("\n📖 Next steps:")
    print("  1. Edit .env with your database configuration")
    print("  2. Activate virtual environment:")
    if sys.platform == "win32":
        print("     venv\\Scripts\\activate")
    else:
        print("     source venv/bin/activate")
    print("  3. Run the application:")
    print("     uvicorn app.main:app --reload")
    print("\n📚 Documentation:")
    print("  - See SETUP_INSTRUCTIONS.md for detailed setup")
    print("  - See README.md for project overview")
    print("  - API docs available at http://localhost:8000/docs (when running)")
    print("\n" + "=" * 70)
    
    return 0


if __name__ == "__main__":
    sys.exit(main())
