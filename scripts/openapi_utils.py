"""Shared response selection for API guides, validation and offline exports."""


def success_status(operation: dict) -> str:
    """Use the lowest explicit 2xx status, including 201 for created resources."""
    for status in sorted(operation["responses"]):
        if len(status) == 3 and status.isdigit() and status.startswith("2"):
            return status
    raise ValueError(f"No successful response for {operation.get('operationId')}")
