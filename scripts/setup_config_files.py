#!/usr/bin/env python3
"""
Setup script to create and organize configuration files for GhostForge AI
Creates all environment and configuration files in infra/config directory
Run with: python scripts/setup_config_files.py
"""

import os
import sys
from pathlib import Path
import shutil

def move_file(src, dest_dir, new_name=None):
    """Move a file from src to dest_dir, optionally renaming it."""
    src_path = Path(src)
    if src_path.exists():
        dest_path = Path(dest_dir) / (new_name or src_path.name)
        shutil.move(str(src_path), str(dest_path))
        return True
    return False

def main():
    # Get the project root
    script_dir = Path(__file__).parent
    project_root = script_dir.parent
    config_dir = project_root / "infra" / "config"
    
    # Create config directory
    config_dir.mkdir(parents=True, exist_ok=True)
    print(f"✓ Created directory: {config_dir}")
    
    # List of files to move from temporary locations to config directory
    files_to_move = [
        ("infra/compose/.env.lab", ".env.lab"),
        ("infra/monitoring/.env.production", ".env.production"),
        ("infra/kubernetes/logging-config.yaml", "logging-config.yaml"),
        ("infra/docker/logging-config.json", "logging-config.json"),
        ("infra/nginx/health-check-config.yaml", "health-check-config.yaml"),
    ]
    
    print("\n📦 Organizing configuration files...")
    
    moved_count = 0
    for src_rel, dest_name in files_to_move:
        src_path = project_root / src_rel
        if src_path.exists():
            dest_path = config_dir / dest_name
            shutil.copy2(str(src_path), str(dest_path))
            print(f"✓ Copied: {dest_name}")
            moved_count += 1
        else:
            print(f"✗ Not found: {src_rel}")
    
    # Check if .env.staging exists in compose directory and move it
    staging_src = project_root / "infra" / "compose" / ".env.staging"
    if staging_src.exists():
        shutil.copy2(str(staging_src), str(config_dir / ".env.staging"))
        print(f"✓ Copied: .env.staging")
        moved_count += 1
    else:
        print("⚠  .env.staging not found in temporary location")
    
    # Create README in config directory
    readme_content = """# GhostForge AI - Configuration Files

This directory contains environment and configuration files for different deployment stages.

## Environment Files

- `.env.lab` - Lab environment (integration testing, pre-production validation)
- `.env.staging` - Staging environment (production-like settings)
- `.env.production` - Production template (TEMPLATE ONLY - update all CHANGE_ME values)

## Logging Configuration

- `logging-config.yaml` - YAML format logging configuration
- `logging-config.json` - JSON format logging configuration (alternative)

## Health Check Configuration

- `health-check-config.yaml` - Service health check intervals and thresholds

## Setup Instructions

### Using Environment Variables
```bash
export $(cat .env.lab | xargs)
source .env.staging
```

### With Docker Compose
```bash
docker-compose --env-file .env.staging up
```

### With Python
```python
from dotenv import load_dotenv
load_dotenv('.env.staging')

import logging.config
import yaml
with open('logging-config.yaml', 'r') as f:
    logging.config.dictConfig(yaml.safe_load(f))
```

## Security Notes

⚠️ **IMPORTANT:** 
- Never commit files with actual secrets
- Use a secrets management system for production
- All CHANGE_ME values must be updated before deployment
- Keep these files out of version control if they contain real secrets

For more details, see the main README.md in the project root.
"""
    
    readme_path = config_dir / "README.md"
    readme_path.write_text(readme_content, encoding='utf-8')
    print(f"✓ Created: README.md")
    
    # Create .gitkeep for the directory
    gitkeep_path = config_dir / ".gitkeep"
    gitkeep_path.touch()
    print(f"✓ Created: .gitkeep")
    
    print(f"\n✅ Configuration setup completed!")
    print(f"📁 Location: {config_dir}")
    print(f"📊 Files organized: {moved_count + 2} (README + .gitkeep)")
    print(f"\n📝 Next steps:")
    print(f"   1. Review all .env.* files in {config_dir}")
    print(f"   2. Update CHANGE_ME values with actual configuration")
    print(f"   3. Never commit files with real secrets")
    print(f"   4. Use secrets management system for production")
    
    return 0

if __name__ == "__main__":
    sys.exit(main())
