from fastapi import APIRouter

from ..models import Checklist, ChecklistCode, ChecklistSummary
from ..seed import CHECKLISTS, build_checklist

router = APIRouter(prefix="/api/checklists", tags=["checklists"])


@router.get("", response_model=list[ChecklistSummary], operation_id="listChecklists")
def list_checklists() -> list[ChecklistSummary]:
    return CHECKLISTS


@router.get("/{code}", response_model=Checklist, operation_id="getChecklist")
def get_checklist(code: ChecklistCode) -> Checklist:
    return build_checklist(code)
