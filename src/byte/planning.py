"""Pure routing in owner-specified order."""
from .registry import Agent, resolve
from .tasks import Step, Task


def preflight(task: Task, registry: tuple[Agent, ...]) -> None:
    for capability in task.required_capabilities:
        resolve(registry, capability)


def plan(task: Task, registry: tuple[Agent, ...]) -> tuple[Step, ...]:
    steps = []
    for index, capability in enumerate(task.required_capabilities, 1):
        agent = resolve(registry, capability)
        steps.append(Step(task.task_id, index, capability, agent.agent_id, agent.action))
    return tuple(steps)


def valid_plan(task: Task, registry: tuple[Agent, ...], steps: tuple[Step, ...]) -> bool:
    """Check completeness and scope before submitting the first specialist."""
    caps = task.required_capabilities
    if type(steps) is not tuple or len(steps) != len(caps):
        return False
    for index, step in enumerate(steps, 1):
        if (type(step) is not Step or len(step) != len(Step._fields)
                or type(step.task_id) is not str or type(step.step_id) is not int
                or type(step.capability) is not str or type(step.agent) is not str
                or type(step.action) is not str):
            return False
        if (step.task_id != task.task_id or step.step_id != index
                or step.capability != caps[index - 1]
                or Agent(step.agent, "specialist", step.capability, step.action)
                not in registry):
            return False
    return True
