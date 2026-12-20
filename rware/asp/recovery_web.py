from __future__ import annotations

import argparse
import hmac
import secrets
from html import escape
from pathlib import Path
from urllib.parse import parse_qs

from .execution_parameters import ExecutionParametersInterface
from .recovery_cli import _load_key_file, recover_directory


def create_recovery_app():
    """Create a loopback-only ASP-R web interface.

    The application has no configurable bind address. It accepts requests only
    for the IPv4 loopback host and requires same-origin POSTs plus an
    unpredictable per-process CSRF token.
    """
    try:
        from starlette.applications import Starlette
        from starlette.requests import Request
        from starlette.responses import HTMLResponse, PlainTextResponse
        from starlette.routing import Route
    except ImportError as exc:
        raise RuntimeError(
            "ASP-R WebGUI requires the optional 'web' dependencies"
        ) from exc

    csrf_token = secrets.token_urlsafe(32)

    def _loopback_host(request: Request) -> bool:
        port = request.url.port or 80
        host = request.headers.get("host", "").lower()
        expected = "127.0.0.1" if port == 80 else f"127.0.0.1:{port}"
        return host == expected

    def _authorized(request: Request, supplied_token: str) -> bool:
        if not _loopback_host(request):
            return False
        origin = request.headers.get("origin")
        if not origin:
            return False
        expected = f"http://127.0.0.1:{request.url.port or 80}"
        if origin.rstrip("/") != expected:
            return False
        return hmac.compare_digest(supplied_token, csrf_token)

    async def _read_form(request: Request) -> dict[str, str]:
        content_type = request.headers.get("content-type", "").split(";", 1)[0].strip().lower()
        if content_type != "application/x-www-form-urlencoded":
            raise ValueError("unsupported form content type")
        body = await request.body()
        if len(body) > 8192:
            raise ValueError("form body is too large")
        try:
            parsed = parse_qs(body.decode("utf-8"), keep_blank_values=True, max_num_fields=16)
        except (UnicodeDecodeError, ValueError) as exc:
            raise ValueError("invalid form body") from exc
        return {name: values[0] for name, values in parsed.items() if values}

    def _page(message: str = "", *, root: str = "", key_file: str = "",
              suffix: str = "fscrypt") -> str:
        return f"""<!doctype html>
<html lang="es"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>ASP-R · Recuperación</title>
<style>
body{{font:16px system-ui,sans-serif;max-width:760px;margin:3rem auto;padding:0 1rem;color:#20242a}}
label{{display:block;margin-top:1rem}}input{{box-sizing:border-box;width:100%;padding:.65rem;margin-top:.3rem}}
button{{margin-top:1.2rem;padding:.7rem 1rem}}.notice{{white-space:pre-wrap;background:#f2f4f7;padding:1rem}}
</style></head><body><h1>ASP-R · Recuperación</h1>
<p>La interfaz escucha únicamente en 127.0.0.1. La vista previa no modifica archivos.</p>
{f'<pre class="notice">{escape(message)}</pre>' if message else ''}
<form method="post" action="/preview">
<input type="hidden" name="csrf" value="{csrf_token}">
<label>Directorio de recuperación<input name="root" required value="{escape(root, quote=True)}"></label>
<label>Archivo de clave Base64<input name="key_file" required value="{escape(key_file, quote=True)}"></label>
<label>Sufijo de formato<input name="suffix" value="{escape(suffix, quote=True)}"></label>
<button type="submit">Analizar y previsualizar</button></form>
<form method="post" action="/recover">
<input type="hidden" name="csrf" value="{csrf_token}">
<label>Directorio de recuperación<input name="root" required value="{escape(root, quote=True)}"></label>
<label>Archivo de clave Base64<input name="key_file" required value="{escape(key_file, quote=True)}"></label>
<label>Sufijo de formato<input name="suffix" value="{escape(suffix, quote=True)}"></label>
<label><input style="width:auto" type="checkbox" name="confirm" value="RECOVER" required>
Confirmo explícitamente que deseo recuperar los archivos autenticados.</label>
<button type="submit">Ejecutar recuperación</button></form></body></html>"""

    async def index(request):
        if not _loopback_host(request):
            return PlainTextResponse("Host no autorizado", status_code=403)
        return HTMLResponse(_page())

    async def preview(request):
        try:
            form = await _read_form(request)
        except ValueError as exc:
            return PlainTextResponse(str(exc), status_code=400)
        if not _authorized(request, str(form.get("csrf", ""))):
            return PlainTextResponse("Solicitud no autorizada", status_code=403)
        root = str(form.get("root", ""))
        key_file = str(form.get("key_file", ""))
        suffix = str(form.get("suffix", "fscrypt")) or None
        if not root.strip() or not key_file.strip():
            return PlainTextResponse("El directorio y el archivo de clave son obligatorios", status_code=400)
        try:
            parameters = ExecutionParametersInterface.recovery(
                root=root, key_file=key_file, suffix=suffix, apply=False,
            )
            key = _load_key_file(parameters.key_file)
            report = recover_directory(
                parameters.root, key=key, suffix=parameters.suffix,
                apply=parameters.apply,
            )
            message = (
                f"Vista previa completada\nInspeccionados: {report.scanned}\n"
                f"Candidatos autenticados: {len(report.candidates)}\n"
                f"Omitidos/no cifrados: {report.skipped}\n"
                f"Límites de montaje: {report.mount_boundaries}\n"
                f"Errores: {len(report.errors)}\n"
                "No se modificó ningún archivo."
            )
            return HTMLResponse(_page(message, root=root, key_file=key_file,
                                      suffix=suffix or ""))
        except Exception as exc:
            return HTMLResponse(_page(
                f"Error: {type(exc).__name__}: {exc}", root=root,
                key_file=key_file, suffix=suffix or "",
            ), status_code=400)

    async def recover(request):
        try:
            form = await _read_form(request)
        except ValueError as exc:
            return PlainTextResponse(str(exc), status_code=400)
        if not _authorized(request, str(form.get("csrf", ""))):
            return PlainTextResponse("Solicitud no autorizada", status_code=403)
        if form.get("confirm") != "RECOVER":
            return PlainTextResponse("Falta confirmación explícita", status_code=400)
        root = str(form.get("root", ""))
        key_file = str(form.get("key_file", ""))
        suffix = str(form.get("suffix", "fscrypt")) or None
        if not root.strip() or not key_file.strip():
            return PlainTextResponse("El directorio y el archivo de clave son obligatorios", status_code=400)
        try:
            parameters = ExecutionParametersInterface.recovery(
                root=root, key_file=key_file, suffix=suffix, apply=True,
            )
            key = _load_key_file(parameters.key_file)
            report = recover_directory(
                parameters.root, key=key, suffix=parameters.suffix,
                apply=parameters.apply,
            )
            message = (
                f"Recuperación finalizada\nInspeccionados: {report.scanned}\n"
                f"Candidatos autenticados: {len(report.candidates)}\n"
                f"Recuperados: {len(report.recovered)}\n"
                f"Omitidos/no cifrados: {report.skipped}\n"
                f"Límites de montaje: {report.mount_boundaries}\n"
                f"Errores: {len(report.errors)}"
            )
            return HTMLResponse(_page(message, root=root, key_file=key_file,
                                      suffix=suffix or ""))
        except Exception as exc:
            return HTMLResponse(_page(
                f"Error: {type(exc).__name__}: {exc}", root=root,
                key_file=key_file, suffix=suffix or "",
            ), status_code=400)

    return Starlette(routes=[
        Route("/", index, methods=["GET"]),
        Route("/preview", preview, methods=["POST"]),
        Route("/recover", recover, methods=["POST"]),
    ])


def run_recovery_web(argv=None) -> int:
    parser = argparse.ArgumentParser(
        prog="aspr-web",
        description="ASP-R local recovery interface (127.0.0.1 only).",
    )
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args(argv)
    if not 1 <= args.port <= 65535:
        parser.error("--port must be between 1 and 65535")
    try:
        import uvicorn
    except ImportError as exc:
        raise SystemExit("ASP-R WebGUI requires: pip install 'rware[web]'") from exc
    uvicorn.run(
        create_recovery_app(),
        host="127.0.0.1",
        port=args.port,
        access_log=False,
        server_header=False,
    )
    return 0
