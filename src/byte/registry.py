"""Static routing metadata. M002 independently authorizes every request."""
from typing import NamedTuple


class Agent(NamedTuple):
    agent_id: str
    role: str
    capability: str
    action: str


DEFAULT = (
    Agent("Ramzy", "coordinator", "coordinate", "simulate.coordinate"),
    Agent("Researcher", "specialist", "research", "simulate.research"),
    Agent("Architect", "specialist", "design", "simulate.design"),
    Agent("Developer", "specialist", "implement", "simulate.implement"),
    Agent("Reviewer", "specialist", "review", "simulate.review"),
)


def validate(registry: tuple[Agent, ...]) -> None:
    if (type(registry) is not tuple
            or any(type(a) is not Agent or any(type(v) is not str for v in a)
                   for a in registry)
            or len(registry) != 5
            or len({a.agent_id for a in registry}) != 5
            or len({a.capability for a in registry}) != 5
            or sum(a.role == "coordinator" for a in registry) != 1
            or set(registry) != set(DEFAULT)):
        raise ValueError("Expected exactly the five approved agent definitions")


def resolve(registry: tuple[Agent, ...], capability: str) -> Agent:
    matches = [a for a in registry
               if a.role == "specialist" and a.capability == capability]
    if len(matches) != 1:
        raise LookupError("Expected one registered specialist")
    return matches[0]
