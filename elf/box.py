"""The few Box calls the elf needs, all through the Sprites connector."""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from uuid import uuid4

MAX_FILE_BYTES = 8 * 1024 * 1024
RETRY_AFTER = (2, 6)  # seconds to wait before asking again when Box stumbles


class BoxError(Exception):
    def __init__(self, status: int, action: str):
        super().__init__(f"Box answered {status} when asked to {action}")
        self.status = status

    def worth_retrying(self, method: str) -> bool:
        """Reading again is always safe. A save is repeated only if Box says it wasn't done."""
        if method == "GET":
            return self.status in (0, 429) or self.status >= 500
        return self.status in (429, 503)


@dataclass(frozen=True)
class BoxFile:
    id: str
    name: str
    sha1: str
    size: int


class Box:
    def __init__(self, base_url: str):
        self.base = base_url.rstrip("/")

    def folder_id(self, name: str, parent: str = "0") -> str | None:
        return self.folders(parent).get(name)

    def folders(self, parent: str = "0") -> dict[str, str]:
        """Folder names and their IDs."""
        return {i["name"]: i["id"] for i in self._items(parent) if i["type"] == "folder"}

    def make_folder(self, name: str, parent: str = "0") -> str:
        made = self._json(
            "POST", "/2.0/folders", "make a folder", {"name": name, "parent": {"id": parent}}
        )
        return made["id"]

    def files(self, folder_id: str) -> list[BoxFile]:
        return [
            BoxFile(i["id"], i["name"], i.get("sha1", ""), i.get("size", 0))
            for i in self._items(folder_id)
            if i["type"] == "file"
        ]

    def download(self, file: BoxFile) -> bytes:
        if file.size > MAX_FILE_BYTES:
            raise ValueError("bigger than 8 MB")
        body = self._call("GET", f"/2.0/files/{file.id}/content", "read a file")
        if len(body) > MAX_FILE_BYTES:
            raise ValueError("bigger than 8 MB")
        return body

    def leave_note(self, folder_id: str, name: str, text: str) -> None:
        """Save a text file, replacing the one already there under that name.

        The Sprites connector allows files and folders but not Box tasks or comments.
        """
        same = [f.id for f in self.files(folder_id) if f.name == name]
        path = f"/upload/files/{same[0]}/content" if same else "/upload/files/content"
        about = {"name": name} if same else {"name": name, "parent": {"id": folder_id}}
        edge = uuid4().hex
        # Box wants the attributes before the file. The name travels only as JSON.
        form = (
            f'--{edge}\r\nContent-Disposition: form-data; name="attributes"\r\n\r\n'
            f"{json.dumps(about)}\r\n"
            f'--{edge}\r\nContent-Disposition: form-data; name="file"; filename="note.txt"\r\n'
            f"Content-Type: text/plain; charset=utf-8\r\n\r\n{text}\r\n--{edge}--\r\n"
        )
        self._call(
            "POST", path, "save a reminder", form.encode(), f"multipart/form-data; boundary={edge}"
        )

    def _items(self, folder_id: str) -> list[dict]:
        found: list[dict] = []
        while True:
            query = urllib.parse.urlencode(
                {"fields": "id,type,name,sha1,size", "limit": 200, "offset": len(found)}
            )
            page = self._json("GET", f"/2.0/folders/{folder_id}/items?{query}", "list a folder")
            found += page["entries"]
            if not page["entries"] or len(found) >= page["total_count"]:
                return found

    def _json(self, method: str, path: str, action: str, body: dict | None = None) -> dict:
        data = json.dumps(body).encode() if body is not None else None
        return json.loads(self._call(method, path, action, data))

    def _call(self, method: str, path: str, action: str, *body: bytes | str) -> bytes:
        for wait in (*RETRY_AFTER, None):
            try:
                return self._call_once(method, path, action, *body)
            except BoxError as error:
                if wait is None or not error.worth_retrying(method):
                    raise
                time.sleep(wait)
        raise AssertionError("the last try returns or raises")

    def _call_once(
        self,
        method: str,
        path: str,
        action: str,
        data: bytes | None = None,
        kind: str = "application/json",
    ) -> bytes:
        request = urllib.request.Request(
            self.base + path,
            method=method,
            data=data,
            headers={"Content-Type": kind} if data is not None else {},
        )
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                return response.read(MAX_FILE_BYTES + 1)
        except urllib.error.HTTPError as error:
            error.close()
            raise BoxError(error.code, action) from None
        except (urllib.error.URLError, TimeoutError) as error:
            raise BoxError(0, action) from error
