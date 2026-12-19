import pytest

from byte.registry import DEFAULT, resolve, validate


def test_registry():
    validate(DEFAULT[::-1])
    assert [(a.agent_id, a.role, a.capability, a.action) for a in DEFAULT] == [
        ("Ramzy", "coordinator", "coordinate", "simulate.coordinate"),
        ("Researcher", "specialist", "research", "simulate.research"),
        ("Architect", "specialist", "design", "simulate.design"),
        ("Developer", "specialist", "implement", "simulate.implement"),
        ("Reviewer", "specialist", "review", "simulate.review"),
    ]
    with pytest.raises(AttributeError):
        DEFAULT[0].action = "*"
    with pytest.raises(TypeError):
        DEFAULT[0] = DEFAULT[1]


@pytest.mark.parametrize("registry", [
    DEFAULT[1:], DEFAULT + DEFAULT[:1], list(DEFAULT),
    *(DEFAULT[:-1] + (DEFAULT[-1]._replace(**change),) for change in (
        dict(agent_id="Ramzy"), dict(agent_id="reviewer"), dict(role="coordinator"),
        dict(capability="design"), dict(action="simulate.design"))),
])
def test_invalid_registry(registry):
    with pytest.raises(ValueError):
        validate(registry)


@pytest.mark.parametrize("cap", ["coordinate", "Research", "admin", "research"])
def test_no_unique_specialist(cap):
    with pytest.raises(LookupError):
        resolve(DEFAULT + DEFAULT[1:2], cap)
