"""Typed host callbacks. These return advice and never execute a tool."""
from dataclasses import asdict, dataclass
import re


@dataclass(frozen=True)
class Client:
    runner: str
    machine: str = "local"
    model: str | None = None
    plan: str | None = None

    def event(self, payload):
        # Project host callbacks, never interpret tool output or chat as metadata.
        task, event = {
            "codex": ("turn_id", "call_id"),
            "opencode": ("sessionID", "messageID"),
            "orca": ("taskId", "eventId"),
        }[self.runner]
        return asdict(self), key(payload.get("task_id") or payload[task]), key(payload[event])


def key(value):
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9_.:-]{1,128}", value):
        raise ValueError("expected opaque identifier")
    return value


def fields(data, names):
    return {k: data[k] for k in names.split() if k in data}


def project(data):
    kind = data["kind"]
    if kind == "input":
        row = fields(data, "text subject sender recipient")
        row["context"] = [fields(c, "id subject sender recipient") for c in data["context"]]
        if not all(isinstance(row[k], str) for k in ("text", "subject")):
            raise ValueError("expected sanitized input")
        return row
    if kind not in ("tool", "delivery", "feedback"):
        raise ValueError("unknown callback")
    row = fields(data, "step tool action exitCode status elapsed_ms rework feedback "
                 "authenticated app_json missing transient checkpoint artifact linked "
                 "indexed received accepted evidence")
    for k, v in row.items():
        if k in ("step", "tool", "action", "checkpoint", "artifact", "evidence", "missing"):
            key(v)
        elif k in ("elapsed_ms", "rework", "status", "exitCode"):
            if type(v) is not int or (k != "exitCode" and v < 0):
                raise ValueError("expected measurement")
        elif k == "feedback":
            if v not in ("adopt", "edit", "reject", "abandon"):
                raise ValueError("invalid feedback")
        elif type(v) is not bool:
            raise ValueError("expected boolean")
    if kind == "tool":
        key(row["step"])
    return row


def advise(kind, row, prior, now):
    if kind == "feedback":
        return dict(action="record")
    if kind == "delivery":
        # A publication requires independent evidence of actual discoverability.
        required = ("artifact", "received", "accepted", "evidence")
        if row.get("action") == "publish":
            required += ("linked", "indexed")
        gaps = [k for k in required if not row.get(k)]
        if row.get("exitCode", 0) or row.get("status", 200) >= 400:
            gaps.append("tool_success")
        return dict(action="verify" if gaps else "delivered", gaps=gaps)
    if prior.get("action") == "done":
        return dict(prior, action="deduplicate")
    if row.get("status") == 403:
        if row.get("authenticated") and row.get("app_json") is False:
            return dict(action="inspect_response_source")
        return dict(action="review_access")
    if row.get("missing"):
        return dict(action="missing_input", field=row["missing"])
    if row.get("transient") and (row.get("status") in (None, 408, 429) or
                                  row.get("status", 0) >= 500):
        attempts = prior.get("attempts", 0) + 1
        return dict(action="backoff", attempts=attempts, retry_at=now + min(300, 2**min(attempts, 9)),
                    checkpoint=row.get("checkpoint", prior.get("checkpoint")))
    if row.get("exitCode") == 0 and row.get("status", 200) < 400 and row.get("evidence"):
        return dict(action="done", checkpoint=row.get("checkpoint"))
    return dict(action="verify")
