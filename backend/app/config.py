"""Runtime configuration, read from environment variables (and backend/.env)."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent
REPO_ROOT = BACKEND_DIR.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=(REPO_ROOT / ".env", BACKEND_DIR / ".env"), extra="ignore")

    # live: real LLM calls, repository operations and GitHub. simulation: clearly labelled replay.
    taskforge_mode: Literal["live", "simulation"] = "live"

    # GitHub. Prefer a GitHub App (short-lived tokens, its own identity); a PAT also works.
    github_repo: str = ""  # "owner/name"
    github_api_url: str = "https://api.github.com"
    github_app_id: str = ""
    github_app_private_key_path: str = ""
    github_token: str = ""
    github_base_branch: str = "main"
    # Override the push/fetch URL (tests use a local bare repository). Default: https://github.com/<repo>.git
    git_remote_url: str = ""

    # Local clone of github_repo that contains the target application.
    target_repo_path: Path = REPO_ROOT
    target_app_dir: str = "demo-app"
    # More applications the factory builds, each in its own repository (YAML; see backend/projects.yaml).
    # Unset: one project, from GITHUB_REPO / TARGET_REPO_PATH / TARGET_APP_DIR.
    projects_config_path: Path | None = None

    # LLM providers. Keys are read by LiteLLM from the standard variables
    # (ANTHROPIC_API_KEY, OPENAI_API_KEY, GEMINI_API_KEY); Ollama needs only its URL.
    ollama_api_base: str = "http://localhost:11434"
    # Ollama Cloud: set OLLAMA_API_BASE=https://ollama.com and OLLAMA_API_KEY. Sent as a Bearer token;
    # never passed to agents or the workspace.
    ollama_api_key: str = ""
    # Ollama's default context (2048) is too small for tool loops; 16k fits the WorkBoard comfortably.
    ollama_num_ctx: int = 16384
    agents_config_path: Path = BACKEND_DIR / "agents.yaml"  # relative paths resolve from the repository root

    # Storage
    data_dir: Path = BACKEND_DIR / ".data"
    database_url: str = ""

    # Bounded execution
    max_fix_attempts: int = Field(2, ge=0, le=5)  # developer re-runs after a failed verification
    run_timeout_seconds: int = 2700
    llm_call_timeout_seconds: int = 600
    run_token_budget: int = 600_000
    developer_max_steps: int = 40
    architect_max_steps: int = 10
    command_timeout_seconds: int = 240
    # Model calls in flight at once, across every run (Ollama Cloud Pro and Pay as you go allow 3).
    # Further calls wait their turn instead of failing.
    llm_max_concurrency: int = Field(3, ge=1, le=32)

    def model_post_init(self, __context) -> None:
        if not self.agents_config_path.is_absolute():
            self.agents_config_path = REPO_ROOT / self.agents_config_path
        if self.projects_config_path and not self.projects_config_path.is_absolute():
            self.projects_config_path = REPO_ROOT / self.projects_config_path
        if not self.target_repo_path.is_absolute():
            self.target_repo_path = (REPO_ROOT / self.target_repo_path).resolve()

    @property
    def db_url(self) -> str:
        return self.database_url or f"sqlite:///{self.data_dir / 'taskforge.db'}"

    @property
    def ollama_is_cloud(self) -> bool:
        return "ollama.com" in self.ollama_api_base

    @property
    def ollama_headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self.ollama_api_key}"} if self.ollama_api_key else {}

    @property
    def worktrees_dir(self) -> Path:
        return self.data_dir / "worktrees"

    @property
    def github_configured(self) -> bool:
        has_auth = bool(self.github_token) or bool(self.github_app_id and self.github_app_private_key_path)
        return bool(self.github_repo) and has_auth


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    settings.worktrees_dir.mkdir(parents=True, exist_ok=True)
    return settings
