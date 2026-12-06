import asyncio, base64, gc, os, shutil, subprocess, tempfile
from io import BytesIO
from pathlib import Path
import edge_tts
from fastapi import FastAPI, Header, HTTPException
from fastapi.responses import FileResponse
from PIL import Image, ImageDraw, ImageFont
from pydantic import BaseModel

app = FastAPI()
WORKER_SECRET = os.environ.get("WORKER_SECRET", "iskandar_video_2026")
_LOCK = asyncio.Semaphore(1)

class VideoReq(BaseModel):
    topic: str
    script_data: dict
    photos_b64: list[str] = []

def _render_frame(row: dict, idx: int, total: int, photo_bytes: bytes | None, out_png: Path):
    w, h = 960, 540
    img = Image.new("RGB", (w, h), (18, 28, 48))
    if photo_bytes:
        try:
            bg = Image.open(BytesIO(photo_bytes)).convert("RGB").resize((w, h))
            overlay = Image.new("RGBA", (w, h), (12, 20, 38, 175))
            img = Image.alpha_composite(bg.convert("RGBA"), overlay).convert("RGB")
        except Exception:
            pass
    draw = ImageDraw.Draw(img)
    try:
        f_title = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 34)
        f_body = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 24)
        f_small = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 18)
    except Exception:
        f_title = f_body = f_small = ImageFont.load_default()

    stage = str(row.get("bosqich") or f"{idx}-qism")
    screen_txt = str(row.get("ekran_matni") or row.get("kadr") or "")
    draw.text((50, 40), f"[{idx}/{total}]  {stage}", fill=(96, 165, 250), font=f_small)

    words, lines, cur = screen_txt.split(), [], ""
    for word in words:
        if len(cur) + len(word) < 42:
            cur = f"{cur} {word}".strip()
        else:
            lines.append(cur)
            cur = word
    if cur:
        lines.append(cur)

    y = 130
    for line in lines[:7]:
        draw.text((50, y), line, fill=(255, 255, 255), font=f_title if y == 130 else f_body)
        y += 48
    img.save(out_png, "PNG")

async def _tts(text: str, out_mp3: Path) -> bool:
    try:
        comm = edge_tts.Communicate(text[:600], "uz-UZ-SardorNeural")
        await comm.save(str(out_mp3))
        return out_mp3.exists() and out_mp3.stat().st_size > 500
    except Exception:
        return False

@app.get("/")
@app.get("/health")
def health():
    return {"status": "ok", "worker": "video-render"}

@app.post("/render")
async def render_video(req: VideoReq, x_secret: str = Header(default="")):
    if WORKER_SECRET and x_secret != WORKER_SECRET:
        raise HTTPException(status_code=401, detail="Invalid secret")
    rows = req.script_data.get("qatorlar") or []
    if not rows:
        raise HTTPException(status_code=400, detail="Empty script rows")

    async with _LOCK:
        tmp_dir = Path(tempfile.mkdtemp(prefix="vid_w_"))
        try:
            segs = []
            for idx, r in enumerate(rows, 1):
                png = tmp_dir / f"s_{idx:02d}.png"
                mp3 = tmp_dir / f"v_{idx:02d}.mp3"
                seg = tmp_dir / f"seg_{idx:02d}.mp4"
                p_bytes = base64.b64decode(req.photos_b64[idx - 1]) if idx - 1 < len(req.photos_b64) and req.photos_b64[idx - 1] else None

                await asyncio.to_thread(_render_frame, r, idx, len(rows), p_bytes, png)
                has_audio = await _tts(str(r.get("voice_over") or req.topic), mp3)

                if has_audio:
                    cmd = ["ffmpeg", "-y", "-loop", "1", "-i", str(png), "-i", str(mp3),
                           "-r", "8", "-c:v", "libx264", "-preset", "ultrafast", "-crf", "28", "-threads", "1",
                           "-tune", "stillimage", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "96k", "-shortest", str(seg)]
                else:
                    cmd = ["ffmpeg", "-y", "-loop", "1", "-t", "5", "-i", str(png),
                           "-f", "lavfi", "-t", "5", "-i", "anullsrc=r=44100:cl=stereo",
                           "-r", "8", "-c:v", "libx264", "-preset", "ultrafast", "-crf", "28", "-threads", "1",
                           "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", str(seg)]
                await asyncio.to_thread(subprocess.run, cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                png.unlink(missing_ok=True)
                mp3.unlink(missing_ok=True)
                gc.collect()
                segs.append(seg)

            concat_txt = tmp_dir / "list.txt"
            concat_txt.write_text("\n".join(f"file '{s.as_posix()}'" for s in segs), encoding="utf-8")
            final_mp4 = tmp_dir / "output.mp4"
            await asyncio.to_thread(
                subprocess.run,
                ["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(concat_txt), "-c", "copy", "-movflags", "+faststart", str(final_mp4)],
                check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
            )
            data = final_mp4.read_bytes()
            shutil.rmtree(tmp_dir, ignore_errors=True)
            out_clean = Path(tempfile.mktemp(suffix=".mp4"))
            out_clean.write_bytes(data)
            return FileResponse(str(out_clean), media_type="video/mp4", filename="video_dars.mp4")
        except Exception as e:
            shutil.rmtree(tmp_dir, ignore_errors=True)
            raise HTTPException(status_code=500, detail=str(e))
