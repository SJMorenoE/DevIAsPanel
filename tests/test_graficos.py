"""Pruebas locales con Chromium. Ejecutar: python -m unittest discover -s tests -v."""
import io
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
import zipfile
from unittest.mock import patch

from PIL import Image
from playwright.sync_api import expect, sync_playwright

from grabador.comun import GRAFICOS, PANEL, lanzar_chromium, perfil_proyecto, servidor_proyecto
from motor import perfil_grafico
from motor.video import Proyecto

DEMO = GRAFICOS / "demo"


class GraficosTest(unittest.TestCase):
    def setUp(self):
        temporal = tempfile.TemporaryDirectory()
        self.addCleanup(temporal.cleanup)
        self.proyecto = pathlib.Path(temporal.name) / "demo"
        shutil.copytree(DEMO, self.proyecto, ignore=shutil.ignore_patterns("salida_mudo"))
        self.config = self.proyecto / "graficos.json"

    def test_mismo_fotograma_en_vista_y_captura(self):
        with servidor_proyecto(self.proyecto) as puerto, sync_playwright() as pw:
            br = lanzar_chromium(pw, ["--disable-gpu", "--disable-software-rasterizer"])
            for perfil in ("bajo", "medio", "alto"):
                with self.subTest(perfil=perfil):
                    self.config.write_text(json.dumps({"perfil": perfil}), encoding="utf-8")
                    self.assertGreater(perfil_proyecto(self.proyecto)["particulas"], 0)
                    base = f"http://127.0.0.1:{puerto}/index.html?seed=8"
                    opciones = {"viewport": {"width": 360, "height": 640}}
                    previa = br.new_page(**opciones)
                    captura = br.new_page(**opciones)
                    solicitudes = []
                    errores = []
                    for pagina in (previa, captura):
                        pagina.on("request", lambda r: solicitudes.append(r.url))
                        pagina.on("pageerror", lambda e: errores.append(str(e)))
                    captura.goto(base + "&captura=1")
                    captura.wait_for_function("window.__ready === true")
                    self.assertEqual(captura.locator("html").get_attribute("data-graficos"), "2d")
                    self.assertEqual(captura.evaluate("__cues"), [{"v": 4, "k": "whoosh"}])
                    for t in (6.3, 0.2, 4.23, 2.8, 6.3):
                        previa.goto(base + f"&t={t}")
                        previa.wait_for_function("window.__ready === true")
                        captura.evaluate("t => __seek(t)", t)
                        esperado = Image.open(io.BytesIO(previa.screenshot())).tobytes()
                        obtenido = Image.open(io.BytesIO(captura.screenshot())).tobytes()
                        self.assertEqual(esperado, obtenido, f"Fotograma a {t} s")
                    self.assertTrue(all(r.startswith(f"http://127.0.0.1:{puerto}/") for r in solicitudes))
                    self.assertFalse(errores)
                    previa.close()
                    captura.close()

    def test_ajustes_guarda_perfil_y_lo_comparte_con_la_demo_y_el_grabador(self):
        with patch.object(sys, "argv", ["servidor.py"]):
            import servidor as panel

        # La lectura de memoria del panel depende de Windows.
        ram = patch.object(panel, "_ram_libre", return_value=(4.0, 8.0))
        ram.start()
        self.addCleanup(ram.stop)

        preferencias = self.proyecto / "graficos_panel.json"
        (self.proyecto / "proyecto.json").write_text('{"id":"demo"}', encoding="utf-8")
        proyecto = Proyecto(self.proyecto, plugin_dir=self.proyecto)
        with patch.object(perfil_grafico, "PREFERENCIAS", preferencias), panel.S(("127.0.0.1", 0), panel.H) as servidor:
            hilo = threading.Thread(target=servidor.serve_forever, daemon=True)
            hilo.start()
            try:
                origen = f"http://127.0.0.1:{servidor.server_port}"
                huella_inicial = proyecto.huella(())
                with sync_playwright() as pw:
                    navegador = lanzar_chromium(pw, ["--disable-gpu", "--disable-software-rasterizer"])
                    pagina = navegador.new_page()
                    pagina.context.route("**/*", lambda ruta: ruta.continue_()
                                         if ruta.request.url.startswith(origen + "/") else ruta.abort())
                    ruta_graficos = origen + "/api/graficos"
                    pagina.context.route(ruta_graficos, lambda r: r.fulfill(
                        status=404, content_type="text/html", body="<h1>Not Found</h1>"
                    ))
                    pagina.goto(origen + "/")
                    ajustes = pagina.get_by_role("button", name="Ajustes", exact=True)
                    ajustes.click()
                    expect(pagina.get_by_text("El servidor del panel todavía no ofrece el selector.",
                                             exact=False)).to_be_visible()
                    with pagina.expect_popup() as demo_anterior:
                        pagina.get_by_role("link", name="Ver demostración gráfica").click()
                    expect(demo_anterior.value.locator("html")).to_have_attribute("data-perfil-grafico", "medio")
                    demo_anterior.value.close()

                    pagina.context.unroute(ruta_graficos)
                    pagina.get_by_role("button", name="Reintentar").click()
                    selector = pagina.get_by_label("Perfil predeterminado")
                    expect(selector).to_have_value("medio")
                    expect(pagina.locator("#ayudaGraficos li")).to_have_count(3)
                    selector.select_option("bajo")
                    with pagina.expect_response(lambda resp: resp.url.endswith("/api/graficos") and
                                                resp.request.method == "POST") as resultado:
                        pagina.get_by_role("button", name="Guardar perfil").click()
                    self.assertEqual(resultado.value.json(), {"ok": True, "perfil": "bajo"})
                    pagina.reload()
                    ajustes.click()
                    expect(selector).to_have_value("bajo")
                    invalido = pagina.request.post(origen + "/api/graficos", data={"perfil": []})
                    self.assertEqual(invalido.status, 400)
                    self.assertEqual(json.loads(preferencias.read_text(encoding="utf-8")), {"perfil": "bajo"})
                    with pagina.expect_popup() as popup:
                        pagina.get_by_role("link", name="Ver demostración gráfica").click()
                    expect(popup.value.locator("html")).to_have_attribute("data-perfil-grafico", "bajo")

                    # La grabación mantiene la preferencia con la que empezó.
                    with servidor_proyecto(self.proyecto) as puerto:
                        perfil_grafico.guardar_perfil("alto")
                        captura = navegador.new_page()
                        captura.goto(f"http://127.0.0.1:{puerto}/index.html?captura=1")
                        expect(captura.locator("html")).to_have_attribute("data-perfil-grafico", "bajo")
            finally:
                servidor.shutdown()
                hilo.join()

            self.assertEqual(perfil_proyecto(self.proyecto)["etiqueta"], "Alto")
            self.assertNotEqual(proyecto.huella(()), huella_inicial)
            self.config.write_text('{"perfil":"medio"}', encoding="utf-8")
            huella_fija = proyecto.huella(())
            perfil_grafico.guardar_perfil("bajo")
            self.assertEqual(perfil_proyecto(self.proyecto)["etiqueta"], "Medio")
            self.assertEqual(proyecto.huella(()), huella_fija)

    def test_huella_incluye_perfil_recursos_y_voz_colocada(self):
        (self.proyecto / "proyecto.json").write_text('{"id":"demo"}', encoding="utf-8")
        p = Proyecto(self.proyecto, plugin_dir=self.proyecto)
        inicial = p.huella(())
        self.config.write_text('{"perfil":"alto","archivos":["demo.mjs"]}', encoding="utf-8")
        configurada = p.huella(())
        self.assertNotEqual(inicial, configurada)
        recurso = self.proyecto / "demo.mjs"
        recurso.write_bytes(recurso.read_bytes() + b"\n")
        cambiada = p.huella(())
        self.assertNotEqual(configurada, cambiada)
        tiempos = self.proyecto / "audiolibro" / "tiempos.json"
        datos = json.loads(tiempos.read_text(encoding="utf-8"))
        datos["colocado"] = {"observaciones": [4.2, 7.3]}
        tiempos.write_text(json.dumps(datos), encoding="utf-8")
        self.assertNotEqual(cambiada, p.huella(()))

    def test_grabador_y_zip(self):
        env = dict(os.environ, GRAB_W="640", GRAB_H="360", GRAB_FPS="20", GRAB_WORKERS="2",
                   GRAB_PERFIL_PANEL="bajo")
        resultado = subprocess.run([sys.executable, str(PANEL / "grabador" / "grabar_rapido.py"),
                        str(self.proyecto), "3", "--hasta", ".35", "--tag", "_prueba"],
                                  env=env, check=True, timeout=90, stdout=subprocess.PIPE, text=True)
        self.assertIn("1 trabajador(es)", resultado.stdout)
        salida = self.proyecto / "salida_mudo" / "s3_prueba.mp4"
        self.assertGreater(salida.stat().st_size, 0)
        self.assertEqual(json.loads(salida.with_suffix(".json").read_text(encoding="utf-8"))["dur"], 0.35)
        # El argumento posicional del servidor se interpreta como puerto.
        with patch.object(sys, "argv", ["servidor.py"]):
            from servidor import devpanel_zip
        with zipfile.ZipFile(io.BytesIO(devpanel_zip())) as z:
            self.assertIsNone(z.testzip())
            self.assertIn("devpanel/motor/perfil_grafico.py", z.namelist())
            self.assertNotIn("devpanel/graficos_panel.json", z.namelist())
            for archivo in ("vendor/gsap.min.js", "vendor/three.module.js", "vendor/three.core.js",
                            "vendor/THREE-LICENSE.txt", "vendor/barlow-800.woff2",
                            "demo/index.html", "demo/audiolibro/tiempos.json"):
                self.assertTrue(z.getinfo("devpanel/static/graficos/" + archivo).file_size)


if __name__ == "__main__":
    unittest.main()
