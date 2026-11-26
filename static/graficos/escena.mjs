const gsapLocal = new URL('./vendor/gsap.min.js', import.meta.url);
await new Promise((resolve, reject) => {
  const script = document.createElement('script');
  script.src = gsapLocal.href;
  script.onload = resolve;
  script.onerror = () => reject(new Error('No se pudo cargar GSAP local'));
  document.head.append(script);
});

const gsap = globalThis.gsap;
const limitar = (n, min, max) => Math.max(min, Math.min(n, max));

export async function leerJSON(url, siNoExiste = undefined) {
  const respuesta = await fetch(url, { cache: 'no-store' });
  if (respuesta.status === 404 && siNoExiste !== undefined) return siNoExiste;
  if (!respuesta.ok) throw new Error(`${url}: HTTP ${respuesta.status}`);
  return respuesta.json();
}

export async function cargarPerfil(config) {
  const [proyecto, perfiles] = await Promise.all([
    leerJSON(config), leerJSON(new URL('./perfiles.json', import.meta.url))
  ]);
  const nombre = Object.hasOwn(proyecto, 'perfil') ? proyecto.perfil : (await leerJSON('/api/graficos', { perfil: 'medio' })).perfil;
  if (!Object.hasOwn(perfiles, nombre)) throw new Error(`Perfil gráfico desconocido: ${nombre}`);
  return { nombre, ...perfiles[nombre] };
}

export function animacion(construir) {
  const linea = gsap.timeline({ paused: true });
  construir(linea);
  return segundos => linea.totalTime(limitar(segundos, 0, linea.totalDuration()), true);
}

export function entradaTexto(elemento, { desde = 0, duracion = 0.72, desplazamiento = 28 } = {}) {
  return animacion(linea => linea.fromTo(elemento,
    { opacity: 0, y: desplazamiento },
    { opacity: 1, y: 0, duration: duracion, ease: 'power3.out', immediateRender: true },
    desde
  ));
}

export function progresion(duracion, curva = 'power2.inOut') {
  const estado = { valor: 0 };
  const pintar = animacion(linea => linea.to(estado, { valor: 1, duration: duracion, ease: curva }));
  return tiempo => {
    pintar(tiempo);
    return estado.valor;
  };
}

export function secuencia(tomas) {
  if (!tomas.length) throw new Error('La secuencia necesita al menos una toma');
  let anterior = 0;
  const cortes = tomas.map(({ nodo, inicio, pintar, fundido = 0.4 }, i) => {
    if (!Number.isFinite(inicio) || (i === 0 ? inicio !== 0 : inicio <= anterior)) {
      throw new Error('Las tomas deben empezar en cero y ordenarse por tiempo creciente');
    }
    if (!Number.isFinite(fundido) || fundido < 0) throw new Error('Fundido inválido');
    anterior = inicio;
    return { nodo, inicio, pintar, fundido, avance: fundido > 0 ? progresion(fundido) : () => 1 };
  });
  return segundo => {
    const actual = cortes.findLastIndex(toma => segundo >= toma.inicio);
    const ahora = cortes[actual];
    const local = segundo - ahora.inicio;
    const mezcla = actual === 0 ? 1 : ahora.avance(local);
    cortes.forEach((toma, i) => {
      const saliente = i === actual - 1 && mezcla < 1;
      toma.nodo.hidden = i !== actual && !saliente;
      if (saliente) {
        toma.nodo.style.opacity = '1';
        toma.pintar(ahora.inicio - toma.inicio);
      }
      if (i === actual) {
        toma.nodo.style.opacity = mezcla;
        toma.pintar(local);
      }
    });
  };
}

export function intervaloVoz(tiempos, clave) {
  const valor = tiempos.colocado?.[clave] ?? tiempos.tags?.[clave];
  if (!Array.isArray(valor) || valor.length !== 2 || !valor.every(Number.isFinite) ||
      valor[0] < 0 || valor[1] < valor[0]) throw new Error(`Intervalo de voz inválido: ${clave}`);
  return valor;
}

export function semilla(semillaInicial) {
  let estado = semillaInicial >>> 0;
  return () => {
    estado = (estado + 0x6D2B79F5) >>> 0;
    let n = Math.imul(estado ^ (estado >>> 15), estado | 1);
    n ^= n + Math.imul(n ^ (n >>> 7), n | 61);
    return ((n ^ (n >>> 14)) >>> 0) / 4294967296;
  };
}

// Monta el mismo reloj para el reproductor, el grabador y el verificador del panel.
export async function montarEscena({ duracion, pintar, cues = [], log = [] }) {
  if (!Number.isFinite(duracion) || duracion <= 0) throw new Error('Duración inválida');
  const q = new URLSearchParams(location.search);
  const seed = Number(q.get('seed') ?? 1);
  let segundo = 0;
  const seek = t => {
    if (!Number.isFinite(t)) throw new Error('Tiempo de escena inválido');
    segundo = limitar(t, 0, duracion);
    pintar(segundo);
  };
  await document.fonts.ready;
  seek(q.has('t') ? Number(q.get('t')) : 0);
  Object.assign(window, {
    __seek: seek,
    __frame: dt => seek(segundo + dt),
    __adv: pasos => { segundo = limitar(segundo + pasos / 30, 0, duracion); },
    __sim: () => ({ V: duracion, seed }),
    __done: () => segundo >= duracion,
    __cues: cues,
    __log: log,
    __ready: true
  });
  if (q.get('play') === '1' && !q.has('captura') && !q.has('t')) {
    let inicio;
    const reproducir = ahora => {
      inicio ??= ahora;
      const t = (ahora - inicio) / 1000;
      seek(t);
      if (t < duracion) requestAnimationFrame(reproducir);
    };
    requestAnimationFrame(reproducir);
  }
}
