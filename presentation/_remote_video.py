import asyncio, base64, os
from pathlib import Path
import httpx

WORKER_URL = os.environ.get("VIDEO_WORKER_URL", "https://ai-slide-video-worker.onrender.com").rstrip("/")
WORKER_SECRET = os.environ.get("WORKER_SECRET", "iskandar_video_2026")

async def _try_remote_render(topic: str, script_data: dict, photos: list[bytes], tmp_dir: Path) -> Path | None:
    if not WORKER_URL:
        return None
    payload = {
        "topic": topic,
        "script_data": script_data,
        "photos_b64": [base64.b64encode(p).decode("ascii") if p else "" for p in (photos or [])[:12]],
    }
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(180.0, connect=25.0)) as client:
            resp = await client.post(
                f"{WORKER_URL}/render",
                json=payload,
                headers={"x-secret": WORKER_SECRET},
            )
            if resp.status_code == 200 and len(resp.content) > 1024:
                out_mp4 = tmp_dir / "video_dars.mp4"
                out_mp4.write_bytes(resp.content)
                return out_mp4
    except Exception:
        return None
    return None
