# Gráficos para plugins de DevIAs Panel

En **Ajustes → Gráficos para video → Ver demostración gráfica** se abre Atlas pelágico. La primera toma ilustra una ruta en un mapa y la segunda combina barras de datos con una cámara orbital. El mapa es esquemático y los valores son simulados. La página se reproduce con `?play=1` y muestra un fotograma fijo con `?seed=1&t=4.8`.

## Elegir el perfil gráfico

En **Ajustes → Gráficos para video**, elige **Bajo**, **Medio** o **Alto** y pulsa **Guardar perfil**. La demo y los proyectos compatibles que heredan el ajuste usan el perfil guardado. El panel comienza en Medio. Recarga la vista previa o vuelve a grabar el video para aplicar los cambios.

Si después de actualizar el selector indica que el servidor todavía no lo ofrece, espera a que terminen los trabajos y reinicia el panel. En Windows, ejecuta `detener_devpanel.bat`, luego `iniciar_devpanel.bat` y vuelve a abrir Ajustes.

Para que un plugin habilite estos perfiles, crea `graficos.json` junto a `index.html` en la carpeta del video. Incluye el módulo que llama a `montarEscena` en la lista `pagina` de `plugin.json` para que el verificador reconozca sus ganchos. El constructor del plugin puede copiar el archivo desde su plantilla. El perfil se comparte entre vista previa, borrador y final. Omite `perfil` para heredar la selección de Ajustes. Inclúyelo solo si el video necesita un perfil específico.

```json
{
  "archivos": ["video.mjs", "video.css", "datos/ruta.json"]
}
```

| Perfil | Escena y efectos | Captura |
| --- | --- | --- |
| Bajo | Canvas 2D, 20 partículas | JPEG 95, un trabajador como máximo |
| Medio | WebGL2 al 70 % del lienzo 3D, antialias, 56 partículas | JPEG 97, hasta dos trabajadores |
| Alto | WebGL2 a tamaño completo, antialias, sombras de 1024 px, 96 partículas | PNG, hasta dos trabajadores |

La CPU puede codificar los tres perfiles con H.264. Si Chromium rechaza WebGL2 acelerado, Medio y Alto conservan los rótulos, los datos, la duración y el encuadre usando la alternativa 2D del plugin. El navegador elige la tarjeta disponible sin comprobar su marca. Una pérdida de contexto durante la grabación interrumpe la toma para evitar fotogramas vacíos. En equipos limitados usa Bajo. El tamaño de salida del proyecto sigue siendo 1080×1920 o 1920×1080 según su formato.

Incluye en `archivos` todos los recursos propios que cambian el aspecto, como imágenes, datos, módulos y estilos. El motor ya incluye `index.html`, `graficos.json`, `audiolibro/tiempos.json`, los archivos de la receta y la biblioteca local. Así invalida la grabación previa cuando cambia la composición o la voz colocada. Para estas escenas la acción de regrabar un tramo reconstruye el mudo completo, porque perfiles, fuentes o tiempos pueden afectar varias tomas. Los plugins sin `graficos.json` conservan los ganchos y la ruta de grabación anteriores.

## Contrato de la escena

Sirve la página con DevIAs Panel o con el grabador. Ambos publican los mismos módulos y fuentes bajo `/graficos/` en loopback. El grabador bloquea solicitudes a otros orígenes para escenas con `graficos.json`. Prepara los recursos locales antes de montar la escena y usa `textContent` para textos procedentes del guion.

```html
<link rel="stylesheet" href="/graficos/estilo.css">
<h1 id="titulo">La ruta de las corrientes</h1>
<script type="module" src="video.mjs"></script>
```

```js
import {
  cargarPerfil, entradaTexto, intervaloVoz, leerJSON, montarEscena
} from '/graficos/escena.mjs';

const perfil = await cargarPerfil('./graficos.json');
const tiempos = await leerJSON('./audiolibro/tiempos.json');
const [inicio] = intervaloVoz(tiempos, 'inicio');
const titulo = entradaTexto(document.querySelector('#titulo'), { desde: inicio });
console.info('Perfil gráfico', perfil.nombre);

await montarEscena({
  duracion: tiempos.dur,
  cues: [{ v: inicio, k: 'whoosh' }],
  pintar: titulo
});
```

- `montarEscena({duracion, pintar, cues, log})` espera las fuentes y expone `__ready`, `__seek(segundos)`, `__sim`, `__frame`, `__adv`, `__done`, `__cues` y `__log`. `pintar(t)` debe ser síncrona y poder saltar a cualquier segundo, incluso hacia atrás. El grabador invoca `__seek(n / fps)` para el fotograma `n`.
- `intervaloVoz(tiempos, clave)` da `[inicio, fin]` y usa `colocado` cuando el motor ha medido la voz en modo `json_manda`. En modo `libre` o en el borrador usa `tags`. Usar esos segundos tanto para los efectos como para las animaciones mantiene la alineación al regrabar con la voz real.
- `animacion(construir)` pasa una línea de tiempo GSAP pausada al constructor y devuelve una función evaluable por segundo. `entradaTexto(nodo, opciones)` anima opacidad y entrada. `progresion(duracion, curva)` devuelve un valor de 0 a 1 para animar cualquier propiedad.
- `secuencia([{nodo, inicio, fundido, pintar}, …])` empalma tomas superpuestas en orden. Cada toma dibuja en tiempo local. La toma que sale se congela en el punto de corte durante el fundido. La primera comienza en cero.
- `semilla(numero)` devuelve un generador reproducible. Úsalo al preparar geometría y partículas. Dibuja con el tiempo absoluto. Evita `Date.now()`, `Math.random()`, transiciones autónomas en CSS y relojes propios durante la captura.
- `mapa(svg, {regiones, ruta, duracion})` recibe polígonos y puntos normalizados entre 0 y 1. El plugin provee los contornos y su atribución. `barras(nodo, [{nombre, valor}], {maximo, unidad})` dibuja valores con rótulos reales legibles y barras escalonadas. Ambos devuelven una función de dibujo por segundo.
- `particulas(canvas, perfil, seed)` devuelve un campo con deriva que se puede buscar en cualquier instante. `camaraOrbital(camara, {radio, altura, velocidad, objetivo})` orienta una cámara de Three.js por segundo.
- `await escenario3D(canvas, perfil, construir, alternativa)` entrega `{modo, pintar, liberar?}`. El constructor recibe `{T, escena, camara, renderer, principal}` y devuelve `actualizar(t)`. Usa `perfil.segmentos` para limitar la geometría y marca los objetos que emiten o reciben sombras. Implementa `alternativa(t)` en otro lienzo o en HTML. Llama a `liberar()` al desmontar la escena. Los plugins liberan las texturas o recursos exclusivos que asignen.

La demo completa está en `static/graficos/demo/`. Para probar un segundo concreto abre el mismo tamaño de ventana que el lienzo de destino y añade `&t=SEGUNDOS`. Chromium, fuentes, perfil, semilla y recursos deben coincidir para reproducir los mismos píxeles. Entre GPU, controladores o versiones del navegador pueden variar la rasterización y el modo 2D/3D. Los MP4 tienen la compresión propia de cada perfil.

## Comprobar y renderizar

```bash
python -m unittest discover -s tests -v
python chequeo.py static/graficos/demo --js
python grabador/grabar_rapido.py static/graficos/demo 1 --tag _atlas
```

Ejecuta la suite de pruebas desde el repositorio. El MP4 de muestra queda en `static/graficos/demo/salida_mudo/`. Si usas Chromium de sistema para pruebas en Linux, indica su ruta con `GRAB_CHROMIUM`. En Windows el instalador sigue usando Chromium de Playwright. El ZIP del panel incluye la biblioteca, los avisos de licencia y la demostración. En ejecución no se instala npm ni se conecta a CDN.

## Dependencias distribuidas

| Dependencia | Versión | Licencia |
| --- | --- | --- |
| GSAP Core | 3.15.1 | Standard No Charge, permite este uso en una aplicación de código. Conserva los avisos y limita ciertos constructores visuales que compiten con Webflow. [Licencia oficial](https://gsap.com/standard-license/) |
| Three.js | 0.187.0 | MIT. [Paquete oficial](https://www.npmjs.com/package/three/v/0.187.0) |
| Barlow Latin, pesos 500, 700, 800 | Fontsource 5.3.0 | SIL Open Font License 1.1. [Paquete](https://www.npmjs.com/package/@fontsource/barlow/v/5.3.0) |

Los archivos de `static/graficos/vendor/` se extrajeron de las versiones exactas del registro npm. Para actualizarlos usa `npm pack gsap@VERSION three@VERSION @fontsource/barlow@VERSION`. Copia `dist/gsap.min.js`, los dos módulos WebGL de `build/`, las fuentes Latin en WOFF2 y las licencias aplicables. Repite la validación con y sin WebGL2.

## Auditoría y resultados

- El flujo existente conserva la receta del plugin y delega las etapas en `motor/pipeline.py` y `motor/video.py`. La voz produce los tiempos definitivos y `motor/mezcla.py` combina voz, música y efectos por escena. El panel conserva la revisión y los datos de publicación. Religión y el esqueleto se distribuyen en ZIP y se verificaron sin modificar sus archivos.
- La ruta rápida original de WebCodecs combina los canvas `#gl` y `#cv`. Los rótulos HTML y otros lienzos podían perderse. La ruta de página conserva la composición completa y usa las dimensiones configuradas. El respaldo de WebCodecs conserva los FPS solicitados y el límite de trabajadores elegido. El remux de WebCodecs asigna la cadencia al leer H.264 antes de generar el MP4.
- La grabación original avanzaba acumulando pasos y solo incluía ciertos tiempos en su huella. Las escenas nuevas buscan el tiempo exacto de cada fotograma. La huella incluye los tiempos colocados, el perfil efectivo y sus recursos, y los efectos se declaran por segundo para que cada trabajador devuelva los mismos eventos.
- El chequeo del repositorio apuntaba a la vista antigua y al puerto 8810. Ahora revisa `admin.html`, consulta el puerto configurado y puede cargar por sí mismo una escena de la biblioteca.

Medición en Linux con Chromium 156, FFmpeg/libx264 y **sin GPU física**. Cada ejecución produjo 8 segundos, 240 fotogramas H.264 BT.709 a 1080×1920 y 30 fps. Medio y Alto usaron el dibujo alternativo 2D.

| Perfil | Trabajadores | Tiempo total observado |
| --- | ---: | ---: |
| Bajo | 1 | 20,5 s |
| Medio | 2 | 22,2 s |
| Alto | 2 | 90,1 s |

Durante la primera medición, la captura PNG en Bajo tardó 112,4 s y en Medio 73,5 s. La captura JPEG de alta calidad reduce el costo de estos perfiles. Alto conserva PNG para evitar una compresión intermedia antes del codificador. Las cifras corresponden a esta escena y este entorno.

Las pruebas compararon fotogramas de vista previa y captura con la misma semilla, perfil y ventana. Se comprobó WebGL2, cámara y sombras con SwiftShader habilitado para esa prueba. En una mezcla de prueba con una señal WAV, la entrada de audio quedó a 4,000 s en vista previa y 4,011 s en el MP4 unido, frente a un corte gráfico a 4,000 s. Quedan por medir el perfil Alto en hardware dedicado, el instalador en Windows y el recorrido con motores de voz reales y publicación. Religión conserva sus fuentes externas heredadas, mientras que las escenas de esta biblioteca distribuyen las suyas.
