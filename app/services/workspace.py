"""Read-only readiness checks. Never load transaction rows during navigation."""

from pathlib import Path


def workbook_status(path: Path) -> str:
    """File presence alone does not imply validation or import."""
    try:
        if path.is_file():
            return "Workbook found · awaiting validation"
    except OSError:
        return "Workbook unavailable"
    return "No workbook found"
