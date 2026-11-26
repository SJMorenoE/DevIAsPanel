import { cargarPerfil, entradaTexto, intervaloVoz, leerJSON, montarEscena, secuencia } from '/graficos/escena.mjs';
import { barras, camaraOrbital, escenario3D, mapa, particulas } from '/graficos/componentes.mjs';

const el = id => document.getElementById(id);
const [perfil, tiempos] = await Promise.all([
  cargarPerfil('./graficos.json'), leerJSON('./audiolibro/tiempos.json')
]);
const seed = Number(new URLSearchParams(location.search).get('seed') ?? 1);

const carta = mapa(el('carta'), {
  regiones: [
    [[.19,.21],[.24,.15],[.2,.06],[.32,.04],[.37,.16],[.34,.24],[.42,.33],[.39,.47],[.34,.47],[.28,.55],[.25,.43],[.17,.39],[.23,.3]],
    [[.44,.37],[.5,.28],[.55,.33],[.54,.42],[.61,.5],[.55,.56],[.53,.67],[.44,.65],[.48,.55],[.4,.48]],
    [[.62,.57],[.72,.47],[.77,.52],[.75,.62],[.85,.72],[.79,.81],[.71,.77],[.69,.88],[.56,.84],[.61,.74]],
    [[.28,.61],[.34,.57],[.38,.66],[.32,.73],[.27,.69]],
    [[.77,.32],[.81,.28],[.85,.36],[.8,.41]]
  ],
  ruta: [[.25,.24],[.44,.57],[.6,.44],[.77,.73]]
});
const lecturas = barras(el('lecturas'), [
  { nombre: 'Costa', valor: 38 }, { nombre: 'Canal', valor: 62 }, { nombre: 'Mar abierto', valor: 86 }
], { maximo: 100 });
const campo = particulas(el('particulas'), perfil, seed);

const canvas2d = el('alternativa');
const ctx = canvas2d.getContext('2d');
const halo = ctx.createRadialGradient(275, 225, 24, 320, 280, 160);
halo.addColorStop(0, '#307070');
halo.addColorStop(1, '#091b2d');
function esfera2D(t) {
  ctx.clearRect(0, 0, 640, 560);
  ctx.beginPath();
  ctx.arc(320, 280, 154, 0, Math.PI * 2);
  ctx.fillStyle = halo;
  ctx.fill();
  ctx.lineWidth = 2;
  ctx.strokeStyle = '#7ed5c1';
  ctx.stroke();
  ctx.save();
  ctx.clip();
  ctx.strokeStyle = '#63abac';
  for (let i = -2; i <= 2; i++) {
    const y = 280 + i * 51;
    ctx.beginPath();
    ctx.ellipse(320, y, Math.sqrt(154 ** 2 - (y - 280) ** 2), 9, 0, 0, Math.PI * 2);
    ctx.stroke();
  }
  for (let i = 0; i < 6; i++) {
    ctx.beginPath();
    ctx.ellipse(320, 280, 14 + 139 * Math.abs(Math.sin(i * Math.PI / 6 + t * .48)), 154, 0, 0, Math.PI * 2);
    ctx.stroke();
  }
  ctx.restore();
  ctx.beginPath();
  ctx.ellipse(320, 280, 245, 107, -0.44, 0, Math.PI * 2);
  ctx.strokeStyle = '#b1ffe7';
  ctx.stroke();
}

const modelo = await escenario3D(el('modelo'), perfil, ({ T, escena, camara }) => {
  const geo = new T.SphereGeometry(1, perfil.segmentos, perfil.segmentos / 2);
  const esfera = new T.Mesh(geo, new T.MeshStandardMaterial({ color: 0x267b82, roughness: .5, metalness: .2 }));
  const trama = new T.LineSegments(new T.WireframeGeometry(geo),
    new T.LineBasicMaterial({ color: 0x51c8c4, transparent: true, opacity: .19 }));
  trama.scale.setScalar(1.002);
  esfera.add(trama);
  esfera.castShadow = true;
  escena.add(esfera);
  const anillo = new T.Mesh(new T.TorusGeometry(1.48, .013, 8, perfil.segmentos * 2),
    new T.MeshStandardMaterial({ color: 0x8fffe3, emissive: 0x2ba28f, emissiveIntensity: .8 }));
  anillo.rotation.set(1.26, .2, -.27);
  escena.add(anillo);
  if (perfil.sombras) {
    const suelo = new T.Mesh(new T.PlaneGeometry(6, 6), new T.ShadowMaterial({ opacity: .32 }));
    suelo.rotation.x = -Math.PI / 2;
    suelo.position.y = -1.13;
    suelo.receiveShadow = true;
    escena.add(suelo);
  }
  const mover = camaraOrbital(camara, { radio: 5.1, altura: 1.25, velocidad: .21 });
  return t => {
    mover(t);
    esfera.rotation.y = t * .32;
    esfera.rotation.z = -.18;
  };
}, esfera2D);
el('modelo').hidden = modelo.modo !== '3d';
canvas2d.hidden = modelo.modo !== '2d';
document.documentElement.dataset.graficos = modelo.modo;
document.documentElement.dataset.perfilGrafico = perfil.nombre;
window.addEventListener('pagehide', e => { if (!e.persisted) modelo.liberar?.(); });

const animarTitulo = id => entradaTexto(el(id).querySelector('h1'), { desde: .12 });
const tituloMapa = animarTitulo('cartografia');
const tituloLecturas = animarTitulo('observaciones');
const [inicioLecturas] = intervaloVoz(tiempos, 'observaciones');
const pintar = secuencia([
  { nodo: el('cartografia'), inicio: 0, pintar(t) { tituloMapa(t); carta(t); } },
  { nodo: el('observaciones'), inicio: inicioLecturas, pintar(t) {
    tituloLecturas(t);
    lecturas(t - .28);
    modelo.pintar(t);
  } }
]);
await montarEscena({
  duracion: tiempos.dur,
  cues: [{ v: inicioLecturas, k: 'whoosh' }],
  pintar(t) {
    pintar(t);
    campo(t);
    el('progreso').style.transform = `scaleX(${t / tiempos.dur})`;
  }
});
