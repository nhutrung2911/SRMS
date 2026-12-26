import io
from fastapi import APIRouter, Depends, UploadFile, File, Form, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session
from sqlalchemy import desc
from app.config import settings
from app.database import get_db
from app.models import ImportBatch, User
from app.permissions import require_permission
from app.services.import_service import OmnichannelImportService
from app.services.activity_logger import ActivityLogger
from app.tenant import require_workspace_id

router = APIRouter(prefix="/api/imports", tags=["Omnichannel Imports"])

@router.get("/template/{channel}")
def download_import_template(
    channel: str,
    current_user: User = Depends(require_permission("orders.import")),
):
    content, filename = OmnichannelImportService.generate_template_excel(channel)
    return StreamingResponse(
        io.BytesIO(content),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )

SUPPORTED_EXTENSIONS = (".xlsx", ".csv")
UPLOAD_CHUNK_BYTES = 64 * 1024  # 64 KB streaming chunks


def _validate_filename(filename: str | None) -> str:
    if not filename:
        raise HTTPException(status_code=422, detail="Only .xlsx or .csv files are supported.")
    lower = filename.lower()
    if lower.endswith(".xls"):
        raise HTTPException(
            status_code=422,
            detail="Legacy .xls files are not supported. Please save your spreadsheet as .xlsx or .csv.",
        )
    if not lower.endswith(SUPPORTED_EXTENSIONS):
        raise HTTPException(status_code=422, detail="Only .xlsx or .csv files are supported.")
    return filename


async def _read_upload_bounded(file: UploadFile, max_bytes: int) -> bytes:
    """
    Reads an uploaded file in fixed-size chunks and aborts immediately with HTTP 413
    the moment cumulative bytes exceed max_bytes, preventing unbounded RAM exhaustion.
    """
    buf = bytearray()
    while True:
        chunk = await file.read(UPLOAD_CHUNK_BYTES)
        if not chunk:
            break
        if len(buf) + len(chunk) > max_bytes:
            limit_mb = max(1, max_bytes // (1024 * 1024))
            raise HTTPException(
                status_code=413,
                detail=f"File exceeds maximum allowed size ({limit_mb} MB).",
            )
        buf.extend(chunk)
    return bytes(buf)


@router.post("/preview")
async def preview_import(
    file: UploadFile = File(...),
    channel: str = Form("shopee"),
    current_user: User = Depends(require_permission("orders.import")),
    db: Session = Depends(get_db),
):
    fname = _validate_filename(file.filename)
    data = await _read_upload_bounded(file, settings.MAX_UPLOAD_BYTES)
    try:
        ws_id = require_workspace_id(current_user)
        parsed = OmnichannelImportService.parse_file(db, data, fname, channel, workspace_id=ws_id)
        return {"summary": parsed["summary"], "preview": parsed["preview"]}
    except Exception as exc:
        raise HTTPException(status_code=422, detail=f"Could not parse file: {str(exc)}")


@router.post("/commit", status_code=201)
async def commit_import(
    file: UploadFile = File(...),
    channel: str = Form("shopee"),
    current_user: User = Depends(require_permission("orders.import")),
    db: Session = Depends(get_db),
):
    fname = _validate_filename(file.filename)
    data = await _read_upload_bounded(file, settings.MAX_UPLOAD_BYTES)
    try:
        result = OmnichannelImportService.commit_import(db, data, fname, channel, current_user)
    except Exception as exc:
        db.rollback()
        raise HTTPException(status_code=422, detail=f"Import failed: {str(exc)}")

    ActivityLogger.log(
        db=db,
        user_id=current_user.id,
        action="orders.imported",
        subject_type="import",
        subject_id=result["batch_id"],
        description=f"Imported {result['summary']['new_orders']} {result['summary']['channel']} orders from '{file.filename}'",
        metadata={
            "channel": result["summary"]["channel"],
            "net_revenue": result["summary"]["net_revenue"],
            "total_fees": result["summary"]["total_fees"],
            "true_net_profit": result["summary"]["true_net_profit"],
        }
    )
    return result

@router.get("/history")
def get_import_history(
    current_user: User = Depends(require_permission("orders.import")),
    db: Session = Depends(get_db),
):
    ws_id = require_workspace_id(current_user)
    batches = (
        db.query(ImportBatch)
        .filter(ImportBatch.workspace_id == ws_id)
        .order_by(desc(ImportBatch.created_at), desc(ImportBatch.id))
        .limit(20)
        .all()
    )
    return [
        {
            "id": b.id,
            "channel": b.channel,
            "filename": b.filename,
            "total_rows": b.total_rows,
            "imported_orders": b.imported_orders,
            "skipped_duplicates": b.skipped_duplicates,
            "error_rows": b.error_rows,
            "total_revenue": float(b.total_revenue or 0),
            "total_fees": float(b.total_fees or 0),
            "net_profit": float(b.net_profit or 0),
            "created_at": b.created_at.isoformat() if b.created_at else None,
        }
        for b in batches
    ]
