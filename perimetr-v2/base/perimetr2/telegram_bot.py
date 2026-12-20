"""Telegram: тревоги, снимки, команды. Только свои chat_id.

Чистый urllib, без зависимостей. Токен только из локального конфига.
"""
import json
import os
import urllib.request
import uuid

COMMANDS = ("/status", "/snap", "/clip", "/arm", "/disarm", "/cameras", "/help")


def parse_command(text):
    """'/snap 2' -> ('/snap', ['2']); не команда -> (None, [])."""
    if not text or not text.startswith("/"):
        return None, []
    parts = text.strip().split()
    cmd = parts[0].split("@")[0].lower()
    if cmd not in COMMANDS:
        return None, []
    return cmd, parts[1:]


class TelegramBot:
    def __init__(self, token, chat_ids):
        self.token = token
        self.chat_ids = {int(c) for c in chat_ids}
        self.offset = 0

    @property
    def enabled(self):
        return bool(self.token and self.chat_ids)

    def _api(self, method, data=None, files=None, timeout=35):
        url = f"https://api.telegram.org/bot{self.token}/{method}"
        if files:
            body, ctype = _multipart(data or {}, files)
            req = urllib.request.Request(url, data=body,
                                         headers={"Content-Type": ctype})
        else:
            body = json.dumps(data or {}).encode()
            req = urllib.request.Request(
                url, data=body, headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode())

    def send_text(self, text):
        if not self.enabled:
            return False
        for chat_id in self.chat_ids:
            self._api("sendMessage", {"chat_id": chat_id, "text": text})
        return True

    def send_photo(self, path, caption=""):
        if not self.enabled or not os.path.exists(path):
            return False
        for chat_id in self.chat_ids:
            with open(path, "rb") as f:
                self._api("sendPhoto",
                          {"chat_id": str(chat_id), "caption": caption},
                          files={"photo": (os.path.basename(path), f.read())})
        return True

    def send_video(self, path, caption=""):
        if not self.enabled or not os.path.exists(path):
            return False
        for chat_id in self.chat_ids:
            with open(path, "rb") as f:
                self._api("sendVideo",
                          {"chat_id": str(chat_id), "caption": caption},
                          files={"video": (os.path.basename(path), f.read())})
        return True

    def poll_commands(self):
        """Новые команды только от своих chat_id: [(chat_id, cmd, args)]."""
        if not self.enabled:
            return []
        result = self._api("getUpdates",
                           {"offset": self.offset, "timeout": 0})
        out = []
        for update in result.get("result", []):
            self.offset = update["update_id"] + 1
            msg = update.get("message") or {}
            chat_id = (msg.get("chat") or {}).get("id")
            if chat_id not in self.chat_ids:
                continue
            cmd, args = parse_command(msg.get("text", ""))
            if cmd:
                out.append((chat_id, cmd, args))
        return out


def _multipart(fields, files):
    boundary = uuid.uuid4().hex
    chunks = []
    for name, value in fields.items():
        chunks.append(f"--{boundary}\r\nContent-Disposition: form-data; "
                      f'name="{name}"\r\n\r\n{value}\r\n'.encode())
    for name, (filename, content) in files.items():
        chunks.append(f"--{boundary}\r\nContent-Disposition: form-data; "
                      f'name="{name}"; filename="{filename}"\r\n'
                      f"Content-Type: application/octet-stream\r\n\r\n".encode()
                      + content + b"\r\n")
    chunks.append(f"--{boundary}--\r\n".encode())
    return b"".join(chunks), f"multipart/form-data; boundary={boundary}"
