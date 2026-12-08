"""Agent configuration: defaults from agents.yaml, overrides persisted in SQLite."""

from __future__ import annotations

import yaml

from app.config import get_settings
from app.models.db import AgentConfig, session

AGENT_ORDER = ["analyst", "architect", "developer", "qa", "security", "release"]


def seed_agent_configs() -> None:
    data = yaml.safe_load(get_settings().agents_config_path.read_text())
    with session() as db:
        for position, item in enumerate(data["agents"]):
            if db.get(AgentConfig, item["id"]) is None:
                db.add(AgentConfig(position=position, temperature=item.get("temperature", 0.1), **{k: item[k] for k in ("id", "name", "role", "provider", "model")}))
        db.commit()


def all_agents() -> list[AgentConfig]:
    with session() as db:
        return list(db.query(AgentConfig).order_by(AgentConfig.position))


def get_agent(agent_id: str) -> AgentConfig:
    with session() as db:
        cfg = db.get(AgentConfig, agent_id)
        if cfg is None:
            raise KeyError(agent_id)
        return cfg
