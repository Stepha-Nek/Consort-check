from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, Request, Response, UploadFile, status

from ..auth import CurrentUser, OptionalUser, StoreDep
from ..export import build_docx, build_pdf
from ..models import (
    Check,
    CheckDocument,
    ChecklistCode,
    CheckListEntry,
    CreateCheckResponse,
    ExportFormat,
    ItemResult,
    PatchItemRequest,
)
from ..processing import run_check
from ..seed import build_checklist
from ..store import StoredCheck, summarise

router = APIRouter(prefix="/api/checks", tags=["checks"])

MAX_UPLOAD_BYTES = 20 * 1024 * 1024
MAX_TEXT_CHARS = 2_000_000
NOT_FOUND = "This check was not found. It may have been deleted."
MEDIA_TYPES = {
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "pdf": "application/pdf",
}


def accessible_check(check_id: str, store: StoreDep, user: OptionalUser) -> StoredCheck:
    """Anonymous checks are reachable by id alone (capability URL).
    Checks created while signed in are only reachable by their owner."""
    sc = store.get_check(check_id)
    if sc is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, NOT_FOUND)
    if sc.owner_id is not None:
        if user is None:
            raise HTTPException(
                status.HTTP_401_UNAUTHORIZED, "Please sign in to view this check.", {"WWW-Authenticate": "Bearer"}
            )
        if user.id != sc.owner_id:
            raise HTTPException(status.HTTP_404_NOT_FOUND, NOT_FOUND)  # don't reveal it exists
    return sc


CheckDep = Annotated[StoredCheck, Depends(accessible_check)]


@router.get("", response_model=list[CheckListEntry], operation_id="listMyChecks")
def list_my_checks(user: CurrentUser, store: StoreDep) -> list[CheckListEntry]:
    return [CheckListEntry(**sc.check.model_dump(include=set(CheckListEntry.model_fields))) for sc in store.checks_for_user(user.id)]


@router.post(
    "",
    response_model=CreateCheckResponse,
    status_code=status.HTTP_202_ACCEPTED,
    operation_id="createCheck",
)
async def create_check(
    request: Request,
    background: BackgroundTasks,
    store: StoreDep,
    user: OptionalUser,
    checklist_code: Annotated[ChecklistCode, Form()],
    file: Annotated[UploadFile | None, File()] = None,
    text: Annotated[str | None, Form()] = None,
) -> CreateCheckResponse:
    if file is not None and not file.filename:
        file = None  # an empty file field
    if (file is None) == (text is None):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Send either a file or pasted text, not both.")

    if file is not None:
        filename = file.filename or "upload"
        if not filename.lower().endswith((".pdf", ".docx")):
            raise HTTPException(status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, "Only PDF and DOCX files are supported.")
        data = await file.read(MAX_UPLOAD_BYTES + 1)
        if len(data) > MAX_UPLOAD_BYTES:
            raise HTTPException(status.HTTP_413_CONTENT_TOO_LARGE, "The file is larger than 20 MB.")
        if not data:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "The uploaded file is empty.")
        job = {"filename": filename, "data": data}
    else:
        assert text is not None
        if len(text) > MAX_TEXT_CHARS:
            raise HTTPException(status.HTTP_413_CONTENT_TOO_LARGE, "The pasted text is too long.")
        filename = "pasted-text.txt"
        job = {"text": text}

    sc = store.create_check(checklist_code, filename, user.id if user else None)
    background.add_task(
        run_check, store, sc.check.check_id, stage_delay=request.app.state.settings.stage_delay, **job
    )
    return CreateCheckResponse(check_id=sc.check.check_id)


@router.get("/{check_id}", response_model=Check, operation_id="getCheck")
def get_check(sc: CheckDep) -> Check:
    return sc.check


@router.delete("/{check_id}", status_code=status.HTTP_204_NO_CONTENT, operation_id="deleteCheck")
def delete_check(sc: CheckDep, store: StoreDep) -> Response:
    store.delete_check(sc.check.check_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/{check_id}/document", response_model=CheckDocument, operation_id="getDocument")
def get_document(sc: CheckDep) -> CheckDocument:
    if sc.document is None:
        if sc.check.status == "error":
            raise HTTPException(status.HTTP_404_NOT_FOUND, sc.check.error or "This manuscript could not be read.")
        raise HTTPException(status.HTTP_409_CONFLICT, "The manuscript is still being processed.")
    return sc.document


@router.patch("/{check_id}/items/{item_id}", response_model=ItemResult, operation_id="patchItem")
def patch_item(item_id: str, body: PatchItemRequest, sc: CheckDep, store: StoreDep) -> ItemResult:
    with store.lock:
        result = next((r for r in sc.check.results if r.item_id == item_id), None)
        if result is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "This checklist item was not found.")
        result.user_override = body.user_override
        location = (body.user_location or "").strip()
        result.user_location = location or None
        if sc.check.status == "done":
            sc.check.summary = summarise(sc.check.results)
        return result.model_copy()


@router.get(
    "/{check_id}/export",
    operation_id="exportCheck",
    response_class=Response,
    responses={200: {"content": {t: {} for t in MEDIA_TYPES.values()}}, 409: {"description": "Check not finished yet"}},
)
def export_check(format: ExportFormat, sc: CheckDep) -> Response:
    check = sc.check
    if check.status != "done":
        raise HTTPException(status.HTTP_409_CONFLICT, "The check hasn't finished yet.")
    checklist = build_checklist(check.checklist_code)
    content = build_docx(check, checklist) if format == "docx" else build_pdf(check, checklist)
    name = f"consort-check-{check.check_id}.{format}"
    return Response(
        content,
        media_type=MEDIA_TYPES[format],
        headers={"Content-Disposition": f'attachment; filename="{name}"'},
    )
