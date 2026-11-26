"""Preferencias gráficas compartidas por el panel y el grabador."""
import json
import os
import pathlib
import tempfile

PANEL = pathlib.Path(__file__).resolve().parents[1]
GRAFICOS = PANEL / "static" / "graficos"
PREFERENCIAS = PANEL / "graficos_panel.json"
PERFIL_RENDER = "GRAB_PERFIL_PANEL"


def perfiles_graficos():
    return json.loads((GRAFICOS / "perfiles.json").read_text(encoding="utf-8"))


def perfil_predeterminado():
    try:
        perfil = json.loads(PREFERENCIAS.read_text(encoding="utf-8")).get("perfil")
    except (OSError, ValueError, AttributeError):
        return "medio"
    return perfil if isinstance(perfil, str) and perfil in perfiles_graficos() else "medio"


def guardar_perfil(perfil):
    if not isinstance(perfil, str) or perfil not in perfiles_graficos():
        raise ValueError("Elige Bajo, Medio o Alto.")
    # Al reemplazar el archivo completo, los grabadores nunca leen un ajuste a medio escribir.
    fd, nombre = tempfile.mkstemp(dir=PREFERENCIAS.parent, prefix="graficos_panel.", suffix=".tmp")
    temporal = pathlib.Path(nombre)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump({"perfil": perfil}, f)
        temporal.replace(PREFERENCIAS)
    finally:
        temporal.unlink(missing_ok=True)


def perfil_de_render():
    return os.environ.get(PERFIL_RENDER) or perfil_predeterminado()
