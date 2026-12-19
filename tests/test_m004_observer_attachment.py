"""Regression coverage for attaching the opt-in execution observer."""

import unittest

from byte import security
from byte.execution_log import ExecutionLog, observe
from byte.orchestration import create_runtime


class ObserverAttachmentTest(unittest.TestCase):
    def test_observation_preserves_interface_and_records_each_call_once(self):
        runtime, owner = create_runtime()
        log = ExecutionLog()
        observed_runtime, observed_owner = observe(runtime, owner, log)
        self.assertEqual(runtime._fields, ("submit_task", "get_active_task"))
        self.assertEqual(observed_runtime._fields, runtime._fields)
        self.assertEqual(observed_owner._fields, owner._fields)
        self.assertIs(observed_runtime.get_active_task, runtime.get_active_task)
        self.assertIs(observed_owner.get_pending_request, owner.get_pending_request)

        args = dict(schema_version=1, objective="synthetic note",
                    required_capabilities=("review",))
        self.assertEqual(observed_runtime.submit_task(**args).status,
                         "AWAITING_APPROVAL")
        self.assertEqual(observed_runtime.submit_task(**args).code, "TASK_BUSY")
        for expected in ("AWAITING_APPROVAL", "COMPLETED"):
            pending = observed_owner.get_pending_request()
            outcome = observed_owner.decide(pending, security.Decision.APPROVE_ONCE)
            self.assertEqual(outcome.status, expected)

        self.assertEqual(
            [(event.sequence, event.operation, event.outcome)
             for event in log.read().events],
            [(1, "SUBMIT", "AWAITING_APPROVAL"), (2, "DECIDE", "AWAITING_APPROVAL"),
             (3, "DECIDE", "COMPLETED")],
        )

    def test_rejects_stacking_even_if_only_one_interface_is_wrapped(self):
        runtime, owner = create_runtime()
        initial_log = ExecutionLog()
        observed_runtime, observed_owner = observe(runtime, owner, initial_log)

        for candidate, label in (
            ((observed_runtime, observed_owner), "Runtime"),
            ((observed_runtime, owner), "Runtime"),
            ((runtime, observed_owner), "Owner"),
        ):
            with self.subTest(label=label):
                new_log = ExecutionLog()
                with self.assertRaisesRegex(ValueError, f"{label} already"):
                    observe(*candidate, new_log)
                self.assertEqual(new_log.read().events, ())
        self.assertEqual(initial_log.read().events, ())
