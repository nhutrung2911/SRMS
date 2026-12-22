from pydantic import BaseModel
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from app.database import get_db
from app.models import User
from app.permissions import require_permission
from app.services.copilot_service import CopilotService
from app.tenant import require_workspace_id

router = APIRouter(prefix="/api/copilot", tags=["AI Business Copilot"])


class CopilotChatRequest(BaseModel):
    message: str
    language: str = "en"


@router.post("/chat")
def copilot_chat(
    payload: CopilotChatRequest,
    current_user: User = Depends(require_permission("insights.view")),
    db: Session = Depends(get_db),
):
    msg = payload.message.strip()
    if not msg:
        raise HTTPException(status_code=422, detail="Message cannot be empty.")
    ws_id = require_workspace_id(current_user)
    return CopilotService.chat(db, msg, workspace_id=ws_id, language=payload.language)
