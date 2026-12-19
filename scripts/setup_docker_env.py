"""Create Docker-only local configuration without overwriting existing values."""
import os
from pathlib import Path
import secrets


def create_environment(path: Path) -> bool:
    content = (
        "# Local Docker Compose credentials. Do not commit this file.\n"
        f"DOCKER_POSTGRES_PASSWORD={secrets.token_hex(32)}\n"
        f"DOCKER_JWT_SECRET_KEY={secrets.token_hex(32)}\n"
        "DOCKER_API_PORT=8001\n"
    )
    try:
        with open(path, "x", encoding="utf-8", opener=lambda name, flags: os.open(name, flags, 0o600)) as output:
            output.write(content)
    except FileExistsError:
        return False
    return True


if __name__ == "__main__":
    path = Path(__file__).resolve().parents[1] / ".env"
    if create_environment(path):
        print("Created root .env with generated Docker credentials. Keep this file private.")
    else:
        print("Root .env already exists; preserved it without changes.")
