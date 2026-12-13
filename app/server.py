"""Локальный HTTP-сервер с ограниченным набором маршрутов."""

import json
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

from .model import InputError
from .service import solve

APP = Path(__file__).resolve().parent
EXAMPLE = APP / "data/demo.json"
STATIC = {
    "/": (APP / "web/index.html", "text/html"),
    "/app.js": (APP / "web/app.js", "text/javascript"),
    "/styles.css": (APP / "web/styles.css", "text/css"),
    "/pitch": (APP.parent / "defense/pitch.html", "text/html"),
    "/pitch.css": (APP.parent / "defense/pitch.css", "text/css"),
}
MAX_BODY = 64 * 1024


class Handler(BaseHTTPRequestHandler):
    def send_body(self, status: HTTPStatus, body: bytes, kind: str) -> None:
        self.send_response(status)
        self.send_header("Content-Type", f"{kind}; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(body)

    def json_result(self, status: HTTPStatus, value: dict) -> None:
        payload = json.dumps(value, ensure_ascii=False, allow_nan=False).encode("utf-8")
        self.send_body(status, payload, "application/json")

    def do_GET(self) -> None:
        path = urlsplit(self.path).path
        if path == "/api/example":
            self.send_body(HTTPStatus.OK, EXAMPLE.read_bytes(), "application/json")
            return
        target = STATIC.get(path)
        if target is None or not target[0].is_file():
            self.json_result(HTTPStatus.NOT_FOUND, {"error": "Страница не найдена."})
            return
        file, kind = target
        self.send_body(HTTPStatus.OK, file.read_bytes(), kind)

    def do_POST(self) -> None:
        if urlsplit(self.path).path != "/api/solve":
            self.json_result(HTTPStatus.NOT_FOUND, {"error": "Адрес расчёта не найден."})
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            length = 0
        if length > MAX_BODY:
            self.json_result(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, {"error": "Запрос больше 64 КиБ."})
            return
        if length < 1:
            self.json_result(HTTPStatus.BAD_REQUEST, {"error": "Пустой запрос."})
            return
        if self.headers.get_content_type() != "application/json":
            self.json_result(HTTPStatus.UNSUPPORTED_MEDIA_TYPE, {"error": "Используйте формат JSON."})
            return
        try:
            body = json.loads(self.rfile.read(length))
            if not isinstance(body, dict):
                raise InputError("Запрос должен быть объектом JSON.")
            result = solve(body.get("problem"), body.get("method", "compare"))
        except (ValueError, UnicodeError, RecursionError) as exc:
            detail = str(exc) if isinstance(exc, InputError) else "Проверьте синтаксис JSON."
            self.json_result(HTTPStatus.BAD_REQUEST, {"error": detail})
            return
        except RuntimeError as exc:
            self.json_result(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": str(exc)})
            return
        self.json_result(HTTPStatus.OK, result)


def serve(port: int) -> None:
    with ThreadingHTTPServer(("127.0.0.1", port), Handler) as server:
        print(f"Калькулятор http://127.0.0.1:{server.server_port}", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
