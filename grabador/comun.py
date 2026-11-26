"""Servidor local y opciones compartidas por los grabadores."""
import functools
import http.server
import json
import os
import pathlib
import sys
import threading
import urllib.parse
from contextlib import contextmanager

if not __package__:
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from motor.perfil_grafico import GRAFICOS, PANEL, perfil_de_render, perfiles_graficos


def perfil_proyecto(raiz, predeterminado=None):
    archivo = pathlib.Path(raiz) / "graficos.json"
    if not archivo.is_file():
        return None
    config = json.loads(archivo.read_text(encoding="utf-8"))
    perfiles = perfiles_graficos()
    if not isinstance(config, dict):
        raise ValueError(f"{archivo}: se esperaba un objeto JSON")
    nombre = config.get("perfil", predeterminado or perfil_de_render())
    if not isinstance(nombre, str) or nombre not in perfiles:
        raise ValueError(f"{archivo}: perfil gráfico desconocido {nombre!r} (bajo, medio, alto)")
    return perfiles[nombre]


@contextmanager
def servidor_proyecto(raiz, predeterminado=None):
    perfil_captura = predeterminado or perfil_de_render()

    class Handler(http.server.SimpleHTTPRequestHandler):
        extensions_map = {**http.server.SimpleHTTPRequestHandler.extensions_map,
                          ".js": "text/javascript", ".mjs": "text/javascript"}

        def do_GET(self):
            if urllib.parse.urlsplit(self.path).path != "/api/graficos":
                return super().do_GET()
            contenido = json.dumps({"perfil": perfil_captura}).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(contenido)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(contenido)

        def translate_path(self, path):
            ruta = urllib.parse.unquote(urllib.parse.urlsplit(path).path)
            if ruta.startswith("/graficos/"):
                recurso = (GRAFICOS / ruta.removeprefix("/graficos/")).resolve()
                if recurso.is_relative_to(GRAFICOS):
                    return str(recurso / "index.html" if recurso.is_dir() else recurso)
                return str(GRAFICOS / "__no_existe__")
            return super().translate_path(path)

        def log_message(self, *args):
            pass

    with http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Handler, directory=raiz)) as srv:
        hilo = threading.Thread(target=srv.serve_forever, daemon=True)
        hilo.start()
        try:
            yield srv.server_port
        finally:
            srv.shutdown()
            hilo.join()


def lanzar_chromium(pw, args):
    ruta = os.environ.get("GRAB_CHROMIUM")
    opciones = {"executable_path": ruta} if ruta else {}
    return pw.chromium.launch(args=args, **opciones)
