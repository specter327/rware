from __future__ import annotations

import argparse
import hmac
import secrets
from html import escape
from pathlib import Path
from urllib.parse import parse_qs

from .execution_parameters import ExecutionParametersInterface
from .recovery_cli import (
    _load_key_file,
    discover_recovery_volumes,
    recover_directory,
    select_recovery_volume,
)
from .multi_recovery import recover_selected_volumes


def create_recovery_app():
    """Create a loopback-only ASP-R web interface."""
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
        return origin.rstrip("/") == expected and hmac.compare_digest(
            supplied_token, csrf_token,
        )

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

    def _inventory_text() -> str:
        try:
            inventory = discover_recovery_volumes()
        except Exception as exc:
            return f"Descubrimiento no disponible: {type(exc).__name__}: {exc}"
        lines = [
            f"Plataforma: {inventory['platform']} · proveedor: {inventory['provider_id']}",
            f"Inventario completo: {'sí' if inventory['complete'] else 'no'}",
        ]
        for volume in inventory["volumes"]:
            points = ", ".join(volume["access_points"]) or "(sin puntos de acceso)"
            lines.append(
                f"{volume['volume_id']} | {points} | {volume['filesystem_type'] or 'desconocido'}"
                f" | rol {volume['role']} | {'pseudo' if volume['pseudo_filesystem'] else 'seleccionable'}"
            )
        if inventory["issues"]:
            lines.append("Incidencias: " + ", ".join(inventory["issues"]))
        return "\n".join(lines)

    def _page(
        message: str = "",
        *,
        root: str = "",
        key_file: str = "",
        suffix: str = "fscrypt",
        selections: str = "",
        progress: str = "",
    ) -> str:
        inventory = _inventory_text()
        notice = f'<pre class="notice">{escape(message)}</pre>' if message else ""
        progress_block = f'<pre class="progress">{escape(progress)}</pre>' if progress else ""
        return f"""<!doctype html>
<html lang="es"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>ASP-R · Recuperación</title>
<style>
body{{font:16px system-ui,sans-serif;max-width:900px;margin:2rem auto;padding:0 1rem;color:#20242a}}
label{{display:block;margin-top:1rem}}input,textarea{{box-sizing:border-box;width:100%;padding:.65rem;margin-top:.3rem}}
textarea{{min-height:7rem;font-family:ui-monospace,monospace}}button{{margin-top:1.2rem;padding:.7rem 1rem}}
.notice,.progress,.inventory{{white-space:pre-wrap;background:#f2f4f7;padding:1rem;overflow-wrap:anywhere}}
.progress{{background:#edf4fb}}fieldset{{margin-top:1.5rem;border:1px solid #bbb;padding:1rem}}
</style></head><body><h1>ASP-R · Recuperación</h1>
<p>La interfaz escucha únicamente en 127.0.0.1. La vista previa no modifica archivos.</p>
<h2>Volúmenes detectados</h2><pre class="inventory">{escape(inventory)}</pre>
<p>Para recuperación multiunidad, introduce una pareja por línea: <code>VOLUME_ID|ACCESS_POINT</code>.
El identificador y el punto de acceso se vuelven a validar antes de escanear.</p>
{notice}{progress_block}
<form method="post" action="/preview">
<input type="hidden" name="csrf" value="{csrf_token}">
<fieldset><legend>Alcance de recuperación</legend>
<label>Directorio único (opcional)<input name="root" value="{escape(root, quote=True)}"></label>
<label>Volúmenes seleccionados<textarea name="selections">{escape(selections)}</textarea></label>
<label>Archivo de clave Base64<input name="key_file" required value="{escape(key_file, quote=True)}"></label>
<label>Sufijo de formato<input name="suffix" value="{escape(suffix, quote=True)}"></label>
<button type="submit">Analizar y previsualizar</button></fieldset></form>
<form method="post" action="/recover">
<input type="hidden" name="csrf" value="{csrf_token}">
<input type="hidden" name="root" value="{escape(root, quote=True)}">
<input type="hidden" name="selections" value="{escape(selections, quote=True)}">
<input type="hidden" name="key_file" value="{escape(key_file, quote=True)}">
<input type="hidden" name="suffix" value="{escape(suffix, quote=True)}">
<label><input style="width:auto" type="checkbox" name="confirm" value="RECOVER" required>
Confirmo explícitamente que deseo recuperar los archivos autenticados.</label>
<button type="submit">Ejecutar recuperación</button></form></body></html>"""

    def _parse_selections(value: str) -> tuple[tuple[str, str], ...]:
        selected = []
        for line in value.splitlines():
            line = line.strip()
            if not line:
                continue
            if "|" not in line:
                raise ValueError("cada selección debe usar VOLUME_ID|ACCESS_POINT")
            volume_id, access_point = (part.strip() for part in line.split("|", 1))
            if not volume_id or not access_point:
                raise ValueError("cada selección requiere identificador y punto de acceso")
            selected.append((volume_id, access_point))
        if len(selected) > 8:
            raise ValueError("se permiten como máximo 8 volúmenes por ejecución")
        return tuple(selected)

    def _execute(root: str, selection_text: str, key_file: str, suffix: str, apply: bool):
        if bool(root.strip()) == bool(selection_text.strip()):
            raise ValueError("indica un directorio único o una selección multiunidad, no ambos")
        parameters = ExecutionParametersInterface.recovery(
            root=root.strip() or ".", key_file=key_file, suffix=suffix or None, apply=apply,
        )
        key = _load_key_file(parameters.key_file)
        events: list[str] = []
        def progress(phase: str, done: int, total: int, path: Path) -> None:
            events.append(f"[{phase}] {done}/{total} {path}")
        if selection_text.strip():
            selections = _parse_selections(selection_text)
            resolved = tuple(
                (volume_id, select_recovery_volume(volume_id, access_point))
                for volume_id, access_point in selections
            )
            report = recover_selected_volumes(
                resolved, key=key, suffix=parameters.suffix,
                apply=parameters.apply, progress_callback=progress,
            )
            lines = [
                f"Estado completo: {'sí' if report.complete else 'no'}",
                f"Inspeccionados: {report.scanned}",
                f"Candidatos autenticados: {len(report.candidates)}",
                f"Recuperados: {len(report.recovered)}",
                f"Omitidos: {report.skipped}",
                f"Límites de montaje: {report.mount_boundaries}",
                f"Errores: {len(report.errors)}",
            ]
            for volume in report.volumes:
                lines.append(
                    f"{volume.volume_id} ({volume.access_point}): escaneados={volume.scanned}, "
                    f"candidatos={volume.candidates}, recuperados={volume.recovered}, "
                    f"duplicados={volume.duplicate_files}, errores={len(volume.errors)}"
                )
        else:
            report = recover_directory(
                parameters.root, key=key, suffix=parameters.suffix,
                apply=parameters.apply,
                **({"progress_callback": progress} if progress else {}),
            )
            lines = [
                f"Estado completo: {'sí' if report.complete else 'no'}",
                f"Inspeccionados: {report.scanned}",
                f"Candidatos autenticados: {len(report.candidates)}",
                f"Recuperados: {len(report.recovered)}",
                f"Omitidos: {report.skipped}",
                f"Límites de montaje: {report.mount_boundaries}",
                f"Errores: {len(report.errors)}",
            ]
        for path, reason in report.errors:
            lines.append(f"ERROR {path}: {reason}")
        if not apply:
            lines.append("Vista previa: no se modificó ningún archivo.")
        return "\n".join(lines), "\n".join(events)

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
        suffix = str(form.get("suffix", "fscrypt"))
        selections = str(form.get("selections", ""))
        try:
            message, progress = _execute(root, selections, key_file, suffix, False)
            return HTMLResponse(_page(
                message, root=root, key_file=key_file, suffix=suffix,
                selections=selections, progress=progress,
            ))
        except Exception as exc:
            return HTMLResponse(_page(
                f"Error: {type(exc).__name__}: {exc}", root=root,
                key_file=key_file, suffix=suffix, selections=selections,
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
        suffix = str(form.get("suffix", "fscrypt"))
        selections = str(form.get("selections", ""))
        try:
            message, progress = _execute(root, selections, key_file, suffix, True)
            return HTMLResponse(_page(
                message, root=root, key_file=key_file, suffix=suffix,
                selections=selections, progress=progress,
            ))
        except Exception as exc:
            return HTMLResponse(_page(
                f"Error: {type(exc).__name__}: {exc}", root=root,
                key_file=key_file, suffix=suffix, selections=selections,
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
