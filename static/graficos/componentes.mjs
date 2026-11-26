import { progresion, semilla } from './escena.mjs';

const SVG = 'http://www.w3.org/2000/svg';
function nodoSVG(nombre, atributos) {
  const nodo = document.createElementNS(SVG, nombre);
  for (const [clave, valor] of Object.entries(atributos)) nodo.setAttribute(clave, valor);
  return nodo;
}

// Las coordenadas del mapa son proporciones dentro de sus límites geográficos.
export function mapa(svg, { regiones, ruta = [], duracion = 2 }) {
  svg.setAttribute('viewBox', '0 0 1000 650');
  const punto = ([x, y]) => [x * 1000, y * 650];
  for (const region of regiones) {
    svg.append(nodoSVG('polygon', { points: region.map(punto).join(' '), class: 'gfx-region' }));
  }
  const linea = nodoSVG('polyline', {
    points: ruta.map(punto).join(' '), class: 'gfx-ruta', pathLength: 1, 'stroke-dasharray': '1 1'
  });
  svg.append(linea);
  for (const [x, y] of ruta.map(punto)) {
    svg.append(nodoSVG('circle', { cx: x, cy: y, r: 9, class: 'gfx-pin' }));
  }
  const avance = progresion(duracion);
  return t => linea.setAttribute('stroke-dashoffset', 1 - avance(t));
}

export function barras(contenedor, datos, { maximo = Math.max(...datos.map(d => d.valor)), unidad = '' } = {}) {
  if (!(maximo > 0) || !Number.isFinite(maximo) || datos.some(d => !Number.isFinite(d.valor) || d.valor < 0 || d.valor > maximo)) {
    throw new Error('El gráfico requiere valores entre 0 y un máximo positivo');
  }
  const formato = new Intl.NumberFormat('es', { maximumFractionDigits: 1 });
  const filas = datos.map(({ nombre, valor }, i) => {
    const fila = document.createElement('div');
    fila.className = 'gfx-fila';
    const etiqueta = document.createElement('span');
    etiqueta.textContent = nombre;
    const cifra = document.createElement('strong');
    cifra.textContent = formato.format(valor) + unidad;
    const pista = document.createElement('div');
    pista.className = 'gfx-pista';
    pista.setAttribute('aria-hidden', 'true');
    const relleno = document.createElement('div');
    pista.append(relleno);
    fila.append(etiqueta, cifra, pista);
    contenedor.append(fila);
    return { relleno, proporcion: valor / maximo, inicio: i * 0.14 };
  });
  const avance = progresion(0.9, 'power3.out');
  return t => {
    for (const { relleno, proporcion, inicio } of filas) {
      relleno.style.transform = `scaleX(${proporcion * avance(t - inicio)})`;
    }
  };
}

export function particulas(canvas, perfil, seed) {
  const ctx = canvas.getContext('2d');
  const azar = semilla(seed);
  const puntos = Array.from({ length: perfil.particulas }, () => ({
    x: azar(), y: azar(), radio: 0.6 + 2.9 * azar(), deriva: 5 + azar() * 18, alfa: 0.22 + azar() * 0.6
  }));
  const { width: ancho, height: alto } = canvas;
  return t => {
    ctx.clearRect(0, 0, ancho, alto);
    ctx.fillStyle = '#9af6ed';
    for (const p of puntos) {
      const y = ((p.y * alto - t * p.deriva) % alto + alto) % alto;
      ctx.globalAlpha = p.alfa;
      ctx.beginPath();
      ctx.arc(p.x * ancho, y, p.radio * ancho / 700, 0, 2 * Math.PI);
      ctx.fill();
    }
    ctx.globalAlpha = 1;
  };
}

export function camaraOrbital(camara, { radio, altura, velocidad, objetivo = [0, 0, 0] }) {
  return t => {
    const angulo = t * velocidad;
    camara.position.set(objetivo[0] + Math.sin(angulo) * radio, objetivo[1] + altura,
      objetivo[2] + Math.cos(angulo) * radio);
    camara.lookAt(...objetivo);
  };
}

export async function escenario3D(canvas, perfil, construir, alternativa) {
  if (!perfil.escala3d) return { modo: '2d', pintar: alternativa };
  const gl = canvas.getContext('webgl2', {
    antialias: perfil.antialias, failIfMajorPerformanceCaveat: true, alpha: true
  });
  if (!gl) return { modo: '2d', pintar: alternativa };

  const T = await import('./vendor/three.module.js');
  const renderer = new T.WebGLRenderer({ canvas, context: gl, antialias: perfil.antialias, alpha: true });
  renderer.setSize(Math.max(1, Math.round(canvas.width * perfil.escala3d)),
    Math.max(1, Math.round(canvas.height * perfil.escala3d)), false);
  renderer.setClearColor(0, 0);
  renderer.shadowMap.enabled = perfil.sombras > 0;
  renderer.toneMapping = T.ACESFilmicToneMapping;
  const escena = new T.Scene();
  const camara = new T.PerspectiveCamera(37, canvas.width / canvas.height, 0.1, 100);
  const principal = new T.DirectionalLight(0xe3faff, 3);
  principal.position.set(-3, 5, 4);
  principal.castShadow = perfil.sombras > 0;
  if (principal.castShadow) principal.shadow.mapSize.set(perfil.sombras, perfil.sombras);
  const relleno = new T.DirectionalLight(0x5f9fff, 2);
  relleno.position.set(3, 1, -3);
  escena.add(principal, relleno, new T.HemisphereLight(0xc3e6ff, 0x17323b, 1.55));
  const actualizar = construir({ T, escena, camara, renderer, principal });
  return {
    modo: '3d',
    pintar(t) {
      if (gl.isContextLost()) throw new Error('Se perdió el contexto WebGL. Vuelve a grabar con el perfil Bajo.');
      actualizar(t);
      renderer.render(escena, camara);
    },
    liberar() {
      const recursos = new Set();
      escena.traverse(objeto => {
        recursos.add(objeto.geometry);
        for (const material of [objeto.material].flat()) recursos.add(material);
      });
      for (const recurso of recursos) recurso?.dispose();
      principal.shadow.dispose();
      renderer.dispose();
    }
  };
}
