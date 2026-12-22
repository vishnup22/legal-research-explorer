import ipaddress
from typing import Self

from psycopg.conninfo import make_conninfo
from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


def _is_this_computer(address: str) -> bool:
    if address == "localhost":
        return True
    try:
        return ipaddress.ip_address(address).is_loopback
    except ValueError:
        return False


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    postgres_user: str = "legal_research"
    postgres_password: str = "local_demo_only"
    postgres_db: str = "legal_research"
    postgres_host: str = "localhost"
    postgres_port: int = 55432  # The port Compose publishes. Never another local PostgreSQL's 5432.

    qdrant_url: str = "http://localhost:6333"
    qdrant_collection: str = "mock_passages"

    neo4j_uri: str = "bolt://localhost:7687"
    neo4j_user: str = "neo4j"
    neo4j_password: str = "local_demo_only"

    # Shown on the sign-in page and in the sidebar, for example "Prepared for Smith & Lee".
    client_name: str = ""
    # Required at sign-in when set. Must be set before other computers may connect.
    access_code: str = ""
    bind_address: str = "127.0.0.1"

    embedding_dim: int = 48
    mock_embedding_model_id: str = "mock-embedding-v1"

    @model_validator(mode="after")
    def _open_to_others_needs_a_code(self) -> Self:
        if self.access_code and len(self.access_code) < 8:
            raise ValueError("ACCESS_CODE must have at least 8 characters.")
        if not self.access_code and not _is_this_computer(self.bind_address):
            raise ValueError("Set ACCESS_CODE before BIND_ADDRESS lets other computers connect.")
        return self

    @property
    def postgres_dsn(self) -> str:
        return make_conninfo(
            host=self.postgres_host,
            port=self.postgres_port,
            user=self.postgres_user,
            password=self.postgres_password,
            dbname=self.postgres_db,
            connect_timeout=3,
        )


settings = Settings()
