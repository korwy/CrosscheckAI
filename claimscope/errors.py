"""Safe, actionable diagnostics. Never persist exception dumps or provider stderr."""


class ProviderError(RuntimeError):
    """A provider failure requiring operator attention."""


class TransientProviderError(ProviderError):
    """A transport or service failure with a bounded retry policy."""


class InvalidOutput(ProviderError):
    """The worker broke its output contract. Replaying it blindly wastes calls."""


def describe(exc: Exception, kind: str) -> str:
    if isinstance(exc, InvalidOutput):
        return f"Invalid {kind} output. {exc} Check the schema and inputs before resuming."
    if isinstance(exc, TransientProviderError):
        return f"Transient provider failure: {exc}. Wait before resuming from the checkpoint."
    if isinstance(exc, ProviderError):
        return f"{exc}. Check the {kind} configuration and input before resuming."
    if isinstance(exc, ModuleNotFoundError):
        return "Missing dependency. Run uv sync --locked --all-groups, then resume."
    if isinstance(exc, PermissionError):
        return "Policy or file access denied. Check the worker command and workspace permissions."
    if isinstance(exc, (TypeError, KeyError, ValueError, AttributeError)):
        return (
            f"Invalid {kind} output. Check required fields and source references before resuming."
        )
    return (
        f"{kind} failed ({type(exc).__name__}). Inspect the task and local setup before resuming."
    )


def diagnostic(task: dict) -> dict | None:
    message = task.get("error")
    if not message:
        return None
    transient = message.startswith("Transient provider failure:")
    code = "TASK_FAILED"
    if transient:
        code = "TRANSIENT_PROVIDER"
    elif task["status"] == "blocked":
        code = "BUDGET_EXHAUSTED"
    elif message.startswith("Invalid"):
        code = "INVALID_OUTPUT"
    elif "authentication" in message.lower():
        code = "AUTHENTICATION"
    elif "dependency" in message:
        code = "MISSING_DEPENDENCY"
    return {
        "task_id": task["id"],
        "code": code,
        "retryable": transient,
        "message": message,
        "action": "Wait and resume the same workspace."
        if transient
        else "Inspect the recorded reason and correct it before trying again.",
    }
