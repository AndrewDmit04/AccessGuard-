import os

ADMIN_DSN = os.getenv("ADMIN_DSN", "postgresql://postgres:postgres@localhost:5432/accessguard")
APP_DB_PASSWORD = os.getenv("APP_DB_PASSWORD", "app-dev-only")
APP_DSN = os.getenv(
    "APP_DSN", f"postgresql://accessguard_app:{APP_DB_PASSWORD}@localhost:5432/accessguard"
)
JWT_SECRET = os.getenv("JWT_SECRET", "dev-only-secret-change-me-32-bytes-min")
DEMO_MODE = os.getenv("DEMO_MODE") == "1"  # enables the demo page's user switcher
EMBEDDER = os.getenv("EMBEDDER", "hash")  # "hash" or "fastembed"
ANTHROPIC_MODEL = os.getenv("ANTHROPIC_MODEL", "claude-haiku-5-5")
TOP_K = 5
