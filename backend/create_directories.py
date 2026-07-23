import os
import sys

# Create directories
dirs_to_create = [
    r"e:\ihsan\Ihsan's Projects\AI Agent\backend\app\api\v1",
    r"e:\ihsan\Ihsan's Projects\AI Agent\backend\alembic\versions"
]

for dir_path in dirs_to_create:
    os.makedirs(dir_path, exist_ok=True)
    print(f"Created/verified: {dir_path}")

print("✓ All directories created")
