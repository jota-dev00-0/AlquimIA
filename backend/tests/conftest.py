import os

os.environ.setdefault("DATABASE_URL", "postgresql://user:pass@localhost:6543/db")
os.environ.setdefault("DATABASE_URL_DIRECT", "postgresql://user:pass@localhost:5432/db")
os.environ.setdefault("GEMINI_API_KEY", "test-gemini-key")
os.environ.setdefault("TAVILY_API_KEY", "test-tavily-key")
os.environ.setdefault("APP_TOKEN", "test-token")
os.environ.setdefault("ALLOWED_ORIGIN", "http://localhost:5173")
