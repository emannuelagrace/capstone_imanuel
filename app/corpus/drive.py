"""Membaca PDF dari folder Google Drive (dibagikan: siapa saja yang memiliki link) lewat Drive API v3."""
import re

from app.shared.config import settings

API = "https://www.googleapis.com/drive/v3/files"
FOLDER = "application/vnd.google-apps.folder"
MAX_BYTES = 30 * 1024 * 1024


def folder_id(url: str) -> str | None:
    m = re.match(r"https://drive\.google\.com/drive/(?:u/\d+/)?folders/([\w-]+)", url or "")
    return m.group(1) if m else None


def _headers() -> dict:
    if not settings.GOOGLE_API_KEY:
        raise RuntimeError("GOOGLE_API_KEY belum diisi di .env")
    return {"X-Goog-Api-Key": settings.GOOGLE_API_KEY}  # di header agar tidak tercatat di log URL


def download(client, file_id: str) -> bytes:
    with client.stream("GET", f"{API}/{file_id}", params={"alt": "media"}, headers=_headers(),
                       follow_redirects=True) as r:
        r.raise_for_status()
        data = bytearray()
        for chunk in r.iter_bytes():
            data += chunk
            if len(data) > MAX_BYTES:
                raise ValueError("Berkas melebihi 30 MB")
        return bytes(data)


def list_pdfs(client, url: str) -> list[tuple]:
    """[(url_asal, nama, fungsi_unduh)] termasuk subfolder. md5 di URL: berkas yang diganti isinya diproses lagi."""
    found, queue, seen = [], [folder_id(url)], set()
    while queue:
        current = queue.pop()
        if current in seen:
            continue
        seen.add(current)
        token = None
        while True:
            params = {"q": f"'{current}' in parents and trashed=false", "pageSize": 100,
                      "fields": "nextPageToken,files(id,name,mimeType,md5Checksum)"}
            if token:
                params["pageToken"] = token
            r = client.get(API, params=params, headers=_headers())
            r.raise_for_status()
            body = r.json()
            for f in body.get("files", []):
                if f["mimeType"] == FOLDER:
                    queue.append(f["id"])
                elif f["mimeType"] == "application/pdf":
                    origin = f"https://drive.google.com/file/d/{f['id']}/view?md5={f.get('md5Checksum', '')}"
                    found.append((origin, f["name"], lambda i=f["id"]: download(client, i)))
            token = body.get("nextPageToken")
            if not token:
                break
    return found