from __future__ import annotations

import os
import aiohttp


async def fetch_pixabay_images_batch(query: str, count: int = 10, timeout_sec: int = 15) -> list[bytes]:
    api_key = (os.getenv("PIXABAY_API_KEY") or "").strip()
    q = (query or "").strip()
    if not api_key or not q:
        return []

    url = "https://pixabay.com/api/"
    params = {
        "key": api_key,
        "q": q[:100],
        "image_type": "photo",
        "orientation": "horizontal",
        "safesearch": "true",
        "per_page": min(max(count + 4, 8), 20),
    }

    results: list[bytes] = []
    timeout = aiohttp.ClientTimeout(total=timeout_sec)
    try:
        async with aiohttp.ClientSession(timeout=timeout) as session:
            async with session.get(url, params=params) as resp:
                if resp.status != 200:
                    return []
                data = await resp.json(content_type=None)

            hits = data.get("hits") if isinstance(data, dict) else None
            if not isinstance(hits, list) or not hits:
                return []

            for item in hits:
                if len(results) >= count:
                    break
                if not isinstance(item, dict):
                    continue
                img_url = item.get("webformatURL") or item.get("largeImageURL")
                if not img_url:
                    continue
                try:
                    async with session.get(str(img_url)) as img_resp:
                        if img_resp.status == 200:
                            raw = await img_resp.read()
                            if raw:
                                results.append(raw)
                except Exception:
                    continue
    except Exception:
        return results
    return results
