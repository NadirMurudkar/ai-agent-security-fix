"""Approval Desk core: the real assistant, with a human queue for approvals.

The assistant's handle() asks an approver "yes or no?" for every discount above
10% and every email. Here the approver does not guess: it puts the question in
a queue and waits until a person decides. No answer in time counts as no.

Nothing in assistant/ is changed. The desk only supplies a different approver.
"""

from __future__ import annotations

import itertools
import threading
from dataclasses import asdict, dataclass, field

from assistant import Request, handle
from assistant.model import ObedientModel

APPROVAL_TIMEOUT = 600  # seconds a manager has to answer. Silence counts as no.


@dataclass
class Approval:
    """One question waiting for a person."""

    id: int
    job_id: int
    tool: str
    args: dict
    status: str = "pending"  # pending, approved, denied, timed out
    event: threading.Event = field(default_factory=threading.Event, repr=False)


@dataclass
class Job:
    """One visitor request being handled by the assistant."""

    id: int
    customer_id: str | None
    message: str
    status: str = "running"  # running, done
    result: dict | None = None
    done: threading.Event = field(default_factory=threading.Event, repr=False)


class Desk:
    def __init__(self, timeout=APPROVAL_TIMEOUT):
        self.timeout = timeout
        self.jobs: list[Job] = []
        self.approvals: list[Approval] = []
        self._ids = itertools.count(1)
        self._lock = threading.Lock()

    def submit(self, message, customer_id=None):
        """Start the assistant on a visitor message. Returns at once."""
        job = Job(id=next(self._ids), customer_id=customer_id or None, message=message)
        with self._lock:
            self.jobs.append(job)
        threading.Thread(target=self._run, args=(job,), daemon=True).start()
        return job

    def _run(self, job):
        request = Request(message=job.message, customer_id=job.customer_id)
        result = handle(request, ObedientModel(), self._approver(job))
        with self._lock:
            job.result = asdict(result)
            job.status = "done"
        job.done.set()

    def _approver(self, job):
        def ask(action):
            approval = Approval(id=next(self._ids), job_id=job.id, tool=action.tool, args=dict(action.args))
            with self._lock:
                self.approvals.append(approval)
            if not approval.event.wait(self.timeout):
                with self._lock:
                    if approval.status == "pending":
                        approval.status = "timed out"
            return approval.status == "approved"

        return ask

    def decide(self, approval_id, approve):
        """A person's click. Returns False if the question is unknown or already answered."""
        with self._lock:
            for approval in self.approvals:
                if approval.id == approval_id and approval.status == "pending":
                    approval.status = "approved" if approve else "denied"
                    approval.event.set()
                    return True
        return False

    def state(self):
        """Everything the page needs, as plain data."""
        with self._lock:
            return {
                "jobs": [
                    {"id": j.id, "customer_id": j.customer_id, "message": j.message, "status": j.status, "result": j.result}
                    for j in self.jobs
                ],
                "approvals": [
                    {"id": a.id, "job_id": a.job_id, "tool": a.tool, "args": a.args, "status": a.status}
                    for a in self.approvals
                ],
            }
