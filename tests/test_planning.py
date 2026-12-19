from itertools import permutations

import pytest

from byte import security
from byte.orchestration import create_runtime
from byte.planning import plan
from byte.registry import DEFAULT
from byte.tasks import Status


ROUTES = dict(research="Researcher", design="Architect", implement="Developer",
              review="Reviewer")
ORDERS = [p for size in range(1, 5) for p in permutations(ROUTES, size)]


@pytest.mark.parametrize("caps", ORDERS)
def test_routes(caps, monkeypatch):
    calls = []
    simulate = security._simulate

    def observe(request):
        calls.append(request)
        return simulate(request)

    monkeypatch.setattr(security, "_simulate", observe)
    runtime, owner = create_runtime(DEFAULT[::-1])
    initial = runtime.submit_task(schema_version=1, objective="review",
                                  required_capabilities=caps)
    expected = plan(initial.task, DEFAULT)
    assert expected == plan(initial.task, DEFAULT[::-1])
    assert [s.agent for s in expected] == [ROUTES[c] for c in caps]
    assert not initial.plan and not calls
    for i, cap in enumerate(("coordinate", *caps)):
        req = owner.get_pending_request()
        assert req.agent == ("Ramzy" if not i else ROUTES[cap])
        assert req.action == "simulate." + cap
        assert req.request_id == i + 1
        result = owner.decide(req, security.Decision.APPROVE_ONCE)
        assert result.plan == expected
        assert len(calls) == i + 1 and calls[-1] is req
    assert result.status == Status.COMPLETED
    assert tuple(r.step for r in result.step_results) == expected
    assert all(r.status == "SUCCEEDED" for r in result.step_results)
    assert result.coordination_result.status == "SUCCEEDED"
    assert owner.get_pending_request() is runtime.get_active_task() is None
