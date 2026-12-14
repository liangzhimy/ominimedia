"""HMAC-SHA256 Signed Media Download Endpoint for cross-network Executor Nodes & Chrome MV3 Extension."""
from __future__ import annotations

import mimetypes
from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

from ..core.storage import compute_sha256_file, get_storage, verify_signed_token

router = APIRouter(prefix="/api/media", tags=["media"])


@router.get("/signed/{token}")
async def download_signed_media(token: str):
    payload = verify_signed_token(token)
    if not payload:
        raise HTTPException(status_code=403, detail="Invalid or expired signed media token")
    storage_key = payload.get("k", "")
    storage = get_storage()
    if not storage.exists(storage_key):
        raise HTTPException(status_code=404, detail="Media asset not found")
    path = storage.get_local_path(storage_key)
    media_type = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
    digest = compute_sha256_file(path)
    return FileResponse(
        path=path,
        media_type=media_type,
        filename=path.name,
        headers={
            "X-Omni-SHA256": digest,
            "Cache-Control": "private, max-age=300",
        },
    )
