"""Workflow states and the transitions the orchestrator allows."""

ACTIVE = ("queued", "preparing", "analysing", "planning", "implementing", "verifying", "fixing", "releasing")
TERMINAL = ("pr_created", "failed", "requires_human", "cancelled")

TRANSITIONS: dict[str, tuple[str, ...]] = {
    "queued": ("preparing", "cancelled", "failed"),
    "preparing": ("analysing", "failed", "requires_human", "cancelled"),
    "analysing": ("planning", "requires_human", "failed", "cancelled"),
    "planning": ("implementing", "requires_human", "failed", "cancelled"),
    "implementing": ("verifying", "requires_human", "failed", "cancelled"),
    "verifying": ("fixing", "releasing", "requires_human", "failed", "cancelled"),
    "fixing": ("implementing", "requires_human", "failed", "cancelled"),
    "releasing": ("pr_created", "requires_human", "failed", "cancelled"),
}


class InvalidTransition(RuntimeError):
    pass


def check_transition(current: str, new: str) -> None:
    if new not in TRANSITIONS.get(current, ()):
        raise InvalidTransition(f"{current} -> {new} is not allowed")
