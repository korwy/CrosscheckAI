"""Final independent report gate. Deny missing or inconsistent inputs."""

import json
import sys


def allowed(event: dict) -> bool:
    if not isinstance(event, dict) or event.get("state") != "complete":
        return False
    coverage = event.get("coverage")
    if not isinstance(coverage, dict) or coverage.get("complete") is not True:
        return False
    if coverage.get("warnings") != []:
        return False
    findings = event.get("findings")
    # A clean comparison can legitimately have no matching pairs.
    return isinstance(findings, list) and all(
        isinstance(f, dict)
        and (
            f.get("decision") == "rejected"
            or (f.get("verified") is True and f.get("decision") == "approved")
        )
        for f in findings
    )


def main() -> int:
    try:
        if allowed(json.load(sys.stdin)):
            return 0
    except (ValueError, TypeError, RecursionError):
        pass
    print(
        "Export blocked. Resolve coverage warnings and finish human review of every finding.",
        file=sys.stderr,
    )
    return 2


if __name__ == "__main__":
    sys.exit(main())
