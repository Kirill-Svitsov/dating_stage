from typing import Optional

from fastapi import APIRouter, Depends, File, Query, Request, UploadFile
from fastapi.responses import FileResponse

from api.v1.deps import get_current_user, require_verified
from constatns import ErrorCode
from core.exceptions import raise_error
from models.user import User
from schemas.media import FileUploadResponse
from services.file_storage import file_storage

router = APIRouter(prefix="/uploads", tags=["Uploads"])


@router.post("/profile/image", response_model=FileUploadResponse)
async def upload_profile_image(
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    request: Request = None,
):
    return await file_storage.save_profile_file(
        file=file,
        file_type="image",
        user_id=current_user.id,
        gender=current_user.gender,
        request=request,
    )


@router.post("/profile/voice", response_model=FileUploadResponse)
async def upload_profile_voice(
    file: UploadFile = File(...),
    duration: Optional[int] = Query(None),
    current_user: User = Depends(get_current_user),
    request: Request = None,
):
    result = await file_storage.save_profile_file(file, "voice", current_user.id, request)
    if duration:
        result["duration"] = duration
    return result


@router.post("/chat/image", response_model=FileUploadResponse)
async def upload_chat_image(
    file: UploadFile = File(...),
    chat_id: int = Query(...),
    current_user: User = Depends(require_verified),
    request: Request = None,
):
    return await file_storage.save_chat_file(file, "image", chat_id, current_user.id, request)


@router.post("/chat/video", response_model=FileUploadResponse)
async def upload_chat_video(
    file: UploadFile = File(...),
    chat_id: int = Query(...),
    duration: Optional[int] = Query(None),
    current_user: User = Depends(require_verified),
    request: Request = None,
):
    result = await file_storage.save_chat_file(file, "video", chat_id, current_user.id, request)
    if duration:
        result["duration"] = duration
    return result


@router.post("/chat/voice", response_model=FileUploadResponse)
async def upload_chat_voice(
    file: UploadFile = File(...),
    chat_id: int = Query(...),
    duration: Optional[int] = Query(None),
    current_user: User = Depends(require_verified),
    request: Request = None,
):
    result = await file_storage.save_chat_file(file, "voice", chat_id, current_user.id, request)
    if duration:
        result["duration"] = duration
    return result


@router.post("/chat/file", response_model=FileUploadResponse)
async def upload_chat_file(
    file: UploadFile = File(...),
    chat_id: int = Query(...),
    current_user: User = Depends(require_verified),
    request: Request = None,
):
    return await file_storage.save_chat_file(file, "file", chat_id, current_user.id, request)


@router.get("/files/{file_path:path}")
async def get_file(file_path: str):
    full_path = file_storage.UPLOAD_DIR / file_path
    if not full_path.exists():
        raise_error(ErrorCode.NOT_FOUND, "Файл не найден", field="file_path", http_status=404)
    return FileResponse(full_path)
