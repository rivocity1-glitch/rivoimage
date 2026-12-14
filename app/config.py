import os
from functools import lru_cache

from dotenv import load_dotenv
from pydantic import BaseModel

# Load local development settings from .env. Existing process environment
# variables take precedence over values in the file.
load_dotenv()


class Settings(BaseModel):
    supabase_url: str
    supabase_key: str
    supabase_schema: str = "public"
    catalogue_table: str = "universal_products"
    request_timeout_seconds: float = 20.0

    @classmethod
    def from_env(cls):
        return cls(
            supabase_url=os.environ["SUPABASE_URL"].rstrip("/"),
            supabase_key=os.getenv("SUPABASE_SERVICE_ROLE_KEY") or os.environ["SUPABASE_KEY"],
            supabase_schema=os.getenv("SUPABASE_SCHEMA", "public"),
            catalogue_table=os.getenv("CATALOGUE_TABLE", "universal_products"),
            request_timeout_seconds=float(os.getenv("REQUEST_TIMEOUT_SECONDS", "20")),
        )


@lru_cache
def get_settings():
    return Settings.from_env()
