from pydantic_settings import BaseSettings, SettingsConfigDict
from pathlib import Path
class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    openai_api_key: str = ""
    llm_model: str = "gpt-4o-mini"
    llm_base_url: str | None = None
    data_dir: Path = Path("./data")
    checkpoint_db: str = "./checkpoints.sqlite"
    mcp_url: str = "http://claims-mcp:8001/mcp"
    mcp_read_token: str = "claims-read-dev"
    mcp_write_token: str = "claims-write-dev"
    max_steps: int = 12
    max_cost_usd_per_claim: float = 0.02
    # USD per 1M tokens. Override when using another model/provider/base URL.
    llm_input_cost_per_1m: float = 0.15
    llm_output_cost_per_1m: float = 0.60
    llm_max_completion_tokens: int = 512
    handler_name: str = "Demo Claims Handler"
settings = Settings()
