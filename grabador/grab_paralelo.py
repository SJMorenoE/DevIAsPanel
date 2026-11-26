"""Captura la composición completa por fotogramas y codifica H.264 con FFmpeg."""
import argparse
import json
import math
import multiprocessing
import os
import pathlib
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ProcessPoolExecutor

import imageio_ffmpeg

from comun import PANEL, lanzar_chromium, perfil_de_render, perfil_proyecto, servidor_proyecto

FF = imageio_ffmpeg.get_ffmpeg_exe()
ARGS = ["--force-device-scale-factor=1", "--disable-dev-shm-usage", "--disable-extensions",
        "--js-flags=--max-old-space-size=700"]
if sys.platform == "win32":
    ARGS += ["--use-angle=d3d11", "--enable-gpu-rasterization"]


def abrir(br, port, seed, ancho, alto, perfil):
    pg = br.new_page(viewport={"width": ancho, "height": alto}, device_scale_factor=1)
    errores = []
    pg.on("pageerror", lambda e: errores.append(str(e)))
    origen = f"http://127.0.0.1:{port}"
    if perfil:
        pg.route("**/*", lambda route: route.continue_() if route.request.url.startswith(origen + "/") else route.abort())
        pg.add_init_script("""window.addEventListener('error', e => {
            window.__errorEscena = e.message || e.target?.src || e.target?.href || 'Recurso inválido';
        }, true);""")
    modo = "&captura=1" if perfil else ""
    respuesta = pg.goto(f"{origen}/index.html?seed={seed}&cta=99,99{modo}")
    if not respuesta.ok:
        raise RuntimeError(f"No se pudo abrir index.html (HTTP {respuesta.status})")
    pg.wait_for_function("window.__ready === true || window.__errorEscena", timeout=90000)
    error = pg.evaluate("window.__errorEscena")
    if error:
        raise RuntimeError(f"Error de carga en la escena: {error}")
    pg.evaluate("document.fonts.ready")
    if perfil and pg.evaluate("typeof window.__seek !== 'function'"):
        raise RuntimeError("graficos.json requiere el método __seek(segundo)")
    return pg, errores


def trabajador(i, port, seed, f0, f1, fps, q, tmp, ancho, alto, perfil):
    from playwright.sync_api import sync_playwright

    out = pathlib.Path(tmp) / f"p{i}.mp4"
    prog = pathlib.Path(tmp) / f"p{i}.n"
    crf = perfil["crf"] if perfil else 14
    calidad_jpeg = perfil["jpeg"] if perfil else q
    foto = {"type": "png"} if calidad_jpeg is None else {"type": "jpeg", "quality": calidad_jpeg}
    cmd = [FF, "-y", "-loglevel", "error", "-f", "image2pipe", "-framerate", str(fps), "-i", "-",
           "-vf", f"scale={ancho}:{alto}:flags=lanczos:out_color_matrix=bt709:out_range=tv,format=yuv420p",
           "-c:v", "libx264", "-preset", "veryfast", "-crf", str(crf), "-tune", "animation",
           "-threads", "2", "-filter_threads", "1", "-colorspace", "bt709",
           "-color_primaries", "bt709", "-color_trc", "bt709", str(out)]
    with sync_playwright() as pw:
        br = lanzar_chromium(pw, ARGS)
        pg, errores = abrir(br, port, seed, ancho, alto, perfil)
        if f0 and not perfil:
            pg.evaluate("n => __adv(n)", f0 * 30 / fps)
        enc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
        try:
            for n in range(f0, f1):
                if perfil:
                    pg.evaluate("t => __seek(t)", n / fps)
                    if errores:
                        raise RuntimeError(errores[0])
                else:
                    pg.evaluate("dt => __frame(dt)", 1 / fps)
                enc.stdin.write(pg.screenshot(**foto))
                if (n - f0) % 10 == 0:
                    prog.write_text(str(n - f0 + 1))
            enc.stdin.close()
            if enc.wait():
                raise RuntimeError(f"FFmpeg falló en el trozo {i}")
        finally:
            if enc.poll() is None:
                enc.kill()
                enc.wait()
        prog.write_text(str(f1 - f0))
        if errores:
            print("ERROR pagina:", *errores[:3], flush=True)
        return i, out, pg.evaluate("window.__cues"), pg.evaluate("window.__log")


def main():
    from playwright.sync_api import sync_playwright

    ap = argparse.ArgumentParser()
    ap.add_argument("carpeta")
    ap.add_argument("seed", type=int)
    ap.add_argument("--tag", default="")
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--desde", type=float, default=0)
    ap.add_argument("--hasta", type=float, default=0)
    ap.add_argument("--fps", type=int, default=30)
    ap.add_argument("--q", type=int, default=94)
    a = ap.parse_args()
    root = pathlib.Path(a.carpeta).resolve()
    predeterminado = perfil_de_render()
    try:
        perfil = perfil_proyecto(root, predeterminado)
    except ValueError as e:
        ap.error(str(e))
    ancho, alto = int(os.environ.get("GRAB_W", 1080)), int(os.environ.get("GRAB_H", 1920))
    if min(ancho, alto, a.fps) <= 0 or ancho % 2 or alto % 2 or a.desde < 0:
        ap.error("Se requieren dimensiones pares positivas, FPS positivo y comienzo no negativo.")
    outdir = root / "salida_mudo"
    outdir.mkdir(exist_ok=True)
    temp = pathlib.Path(os.environ.get("DEVPANEL_TMP") or PANEL / "_tmp")
    temp.mkdir(parents=True, exist_ok=True)
    with servidor_proyecto(root, predeterminado) as port, tempfile.TemporaryDirectory(prefix="par_", dir=temp) as temporal:
        tmp = pathlib.Path(temporal)
        with sync_playwright() as pw:
            br = lanzar_chromium(pw, ARGS)
            pg, _ = abrir(br, port, a.seed, ancho, alto, perfil)
            sim = pg.evaluate("async seed => (await __sim(seed, 400)).V ?? null", a.seed)
        if sim is None and a.hasta <= 0 and not perfil:
            print("Este juego no informa su duración: uso el grabador clásico.", flush=True)
            cta = (root / "cta.txt").read_text().strip() if (root / "cta.txt").exists() else ""
            return subprocess.call([sys.executable, "-u", str(root / "tools" / "grab_short.py"),
                                    str(a.seed), "--cta", cta or "11,17", "--port", str(port),
                                    "--tag", a.tag], cwd=root)
        total = float(sim if sim is not None else a.hasta)
        fin = min(a.hasta, total) if a.hasta > 0 else total
        if not math.isfinite(total) or fin <= a.desde:
            ap.error("La escena no informa una duración válida para el intervalo solicitado.")
        inicio = round(a.desde * a.fps)
        ultimo = math.ceil(fin * a.fps - 1e-8) if perfil else round(fin * a.fps)
        cuadros = ultimo - inicio
        if cuadros <= 0:
            ap.error("El intervalo no contiene fotogramas.")
        n = max(1, min(a.workers, cuadros, perfil["trabajadores"] if perfil else a.workers))
        cortes = [inicio + round(cuadros * k / n) for k in range(n + 1)]
        print(f"Grabando {cuadros} fotogramas a {a.fps} fps, {ancho}x{alto}, {n} trabajador(es)", flush=True)
        t0 = time.monotonic()
        with ProcessPoolExecutor(max_workers=n, mp_context=multiprocessing.get_context("spawn")) as ex:
            futuros = [ex.submit(trabajador, i, port, a.seed, cortes[i], cortes[i + 1],
                                 a.fps, a.q, tmp, ancho, alto, perfil) for i in range(n)]
            while not all(f.done() for f in futuros):
                hechos = 0
                for f in tmp.glob("p*.n"):
                    try:
                        hechos += int(f.read_text())
                    except (ValueError, OSError):
                        pass
                print(f"  {hechos / a.fps:5.1f}s ({time.monotonic() - t0:.0f}s)", flush=True)
                time.sleep(2)
            res = sorted(f.result() for f in futuros)
        lista = tmp / "lista.txt"
        lista.write_text("".join(f"file '{parte.name}'\n" for _, parte, _, _ in res), encoding="utf-8")
        out = outdir / f"s{a.seed}{a.tag}.mp4"
        # El archivo publicado solo se reemplaza después de una codificación completa.
        with tempfile.TemporaryDirectory(prefix="video_", dir=outdir) as pendiente:
            nuevo = pathlib.Path(pendiente) / "video.mp4"
            if len(res) == 1:
                comando = ["-i", str(res[0][1])]
            else:
                comando = ["-f", "concat", "-safe", "1", "-i", str(lista)]
            subprocess.run([FF, "-y", "-loglevel", "error", *comando, "-c", "copy",
                            "-movflags", "+faststart", str(nuevo)], check=True)
            _, _, cues, log = res[-1]
            nuevo_meta = nuevo.with_suffix(".json")
            nuevo_meta.write_text(json.dumps({"cues": cues, "log": log, "dur": ultimo / a.fps,
                                               "seed": a.seed}, ensure_ascii=False, indent=1), encoding="utf-8")
            nuevo.replace(out)
            nuevo_meta.replace(out.with_suffix(".json"))
        print(f"LISTO {out} ({time.monotonic() - t0:.2f}s)", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
