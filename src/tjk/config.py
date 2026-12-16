"""Environment configuration."""
import os
from dataclasses import dataclass
from dotenv import load_dotenv

load_dotenv()

@dataclass(frozen=True)
class Settings:
    database_url: str | None
    tjk_base_url: str

def get_settings() -> Settings:
    return Settings(
        database_url=os.getenv("DATABASE_URL"),
        tjk_base_url=os.getenv("TJK_BASE_URL", "https://www.tjk.org").rstrip("/"),
    )
