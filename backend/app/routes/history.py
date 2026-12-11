from fastapi import APIRouter, HTTPException, Query, status

from app.services import history_service


router = APIRouter(
    prefix="/api/v1/history",
    tags=["History"]
)


@router.get("")
def list_history(
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
) -> dict:
    """Past analyses, newest first (summary fields only)."""
    return history_service.list_analyses(limit=limit, offset=offset)


@router.get("/{analysis_id}")
def get_history_entry(analysis_id: int) -> dict:
    """One past analysis with the original request and the full report."""
    entry = history_service.get_analysis(analysis_id)
    if entry is None:
        raise HTTPException(status_code=404, detail="Analysis not found in history.")
    return entry


@router.delete("/{analysis_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_history_entry(analysis_id: int) -> None:
    if not history_service.delete_analysis(analysis_id):
        raise HTTPException(status_code=404, detail="Analysis not found in history.")


@router.delete("")
def clear_history() -> dict:
    return {"deleted": history_service.clear_history()}
