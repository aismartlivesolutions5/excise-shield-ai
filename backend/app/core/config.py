from pathlib import Path
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    app_name: str = "ExciseShield AI"
    app_version: str = "1.0.0"
    debug: bool = False
    data_dir: Path = Path(__file__).parents[4] / "data"
    supabase_url: str = ""
    supabase_anon_key: str = ""
    supabase_service_role_key: str = ""
    openai_api_key: str = ""

    class Config:
        env_file = ".env"


settings = Settings()
