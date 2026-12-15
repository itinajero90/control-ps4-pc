const $ = (id) => document.getElementById(id);
const clave = document.querySelector('meta[name="clave"]').content;
const teclas = [...document.querySelectorAll("#mando [data-b]")];
const toques = [...document.querySelectorAll("#toques circle")];

let canal = null;
let estado = null;
let pedido = null; // cambio pedido que el programa todavía no confirma
let elegido = null; // id del control que se muestra y se ajusta
let huellaLista = "";
let huellaPerfiles = "";

function poner(el, texto) {
  if (el.textContent !== texto) el.textContent = texto;
}

function fila(id, clase, texto) {
  const li = $(id);
  if (li.className !== clase) li.className = clase;
  poner(li.querySelector("div > span"), texto);
}

// Devuelve el código de respuesta. Si el programa no contesta, lo avisa.
async function enviar(ruta, valor) {
  try {
    const r = await fetch(ruta, { method: "POST", body: JSON.stringify({ clave, valor }) });
    if (r.status === 403 || r.status >= 500) throw new Error(r.status);
    return r.status;
  } catch {
    sinPrograma();
    return 0;
  }
}

function sinPrograma() {
  // Sin programa no hay a quién preguntar: la clave cambia al volver a abrirlo.
  canal?.close();
  canal = null;
  estado = null;
  $("mando").classList.add("apagado");
  poner($("titulo"), "El programa se detuvo");
  poner($("detalle"), "Cierra esta ventana y ábrelo otra vez desde el menú Inicio.");
  $("activar").disabled = $("salir").disabled = true;
}

const hex = (rgb) => "#" + rgb.map((n) => n.toString(16).padStart(2, "0")).join("");
const rgb = (h) => [1, 3, 5].map((n) => parseInt(h.slice(n, n + 2), 16));
const plural = (n, uno, varios) => `${n} ${n === 1 ? uno : varios}`;

// ---------- Textos ----------

function resumen(e, conectados) {
  if (e.atascado && !e.conectado && !e.cable) {
    return ["Windows no terminó de conectar tu control", "Apágalo (mantén PS 10 segundos) y enciéndelo. Si sigue igual, quítalo en Configuración > Bluetooth y emparéjalo otra vez."];
  }
  if (e.jugando && e.conectado) return ["Listo para jugar", `El juego ve ${plural(conectados, "control", "controles")} de PS4. Deja esta ventana abierta o minimizada mientras juegas.`];
  if (e.jugando) return ["Esperando tu control", "Pulsa el botón PS para encenderlo."];
  if (e.conectado) {
    return [conectados === 1 ? "Control conectado" : `${conectados} controles conectados`,
      "Activa el modo juego antes de abrir el juego: verá cada control como uno de PS4 por cable."];
  }
  if (e.cable) return ["Control conectado por cable", "Por cable no necesitas este programa: el juego recibe el control directamente."];
  return ["Enciende tu control", "Pulsa el botón PS. Debe estar emparejado por Bluetooth."];
}

function textoSteam(e) {
  if (!e.steam) return ["", "Cerrado"];
  return ["bien", "Abierto. Puede mostrar el control como Xbox en sus juegos"];
}

function textoControl(c) {
  if (!c.conectado) return c.jugando ? "Esperando que vuelva" : "Desconectado";
  const b = c.entrada ? ` · batería ${c.entrada.bateria} %${c.entrada.cargando ? " (cargando)" : ""}` : "";
  return `${c.perfil}${b}${c.jugando ? " · en el juego" : ""}`;
}

function mostrar(e) {
  estado = e;
  if (pedido === e.quiere || e.error) pedido = null;
  const conectados = e.controles.filter((c) => c.conectado).length;
  if (!e.controles.some((c) => c.id === elegido)) elegido = (e.controles.find((c) => c.conectado) ?? e.controles[0])?.id ?? null;
  const sel = e.controles.find((c) => c.id === elegido);

  const [titulo, detalle] = resumen(e, conectados);
  poner($("titulo"), titulo);
  poner($("detalle"), detalle);
  poner($("error"), e.error || e.aviso);

  // Solo se puede activar con un control conectado; desactivar se puede siempre.
  const cambiando = pedido !== null || e.quiere !== e.jugando;
  const boton = $("activar");
  boton.disabled = cambiando || (!e.jugando && !e.conectado);
  boton.classList.toggle("ocupado", cambiando);
  boton.setAttribute("aria-pressed", e.jugando);
  poner(boton, cambiando ? (e.jugando ? "Desactivando…" : "Activando…") : e.jugando ? "Desactivar" : "Activar para jugar");

  mostrarLista(e.controles);
  fila("e-juego", e.jugando ? "bien" : "", e.jugando ? `Activo: ${plural(e.controles.filter((c) => c.jugando).length, "control", "controles")} de PS4 para el juego` : "Inactivo");
  fila("e-steam", ...textoSteam(e));
  $("ayuda").hidden = e.conectado || e.cable;
  $("auto").checked = e.auto;
  mostrarPerfil(e, sel);
  poner($("version"), e.version.actual);
  poner($("v-actual"), e.version.actual);
  poner($("v-nueva"), e.version.nueva ?? "");
  $("nueva").hidden = !e.version.nueva;

  // Un color apagado o muy oscuro no se vería en la pantalla.
  const color = sel?.color ?? [47, 107, 255];
  const luz = Math.max(...color) < 40 ? [90, 105, 125] : color;
  document.documentElement.style.setProperty("--luz", `rgb(${luz.join(" ")})`);
  dibujar(sel?.conectado ? sel.entrada : null);
}

function mostrarLista(controles) {
  $("ninguno").hidden = controles.length > 0;
  // Se vuelve a dibujar solo si algo cambió, para no perder el foco del teclado.
  const huella = JSON.stringify([elegido, controles.map((c) => [c.id, c.numero, textoControl(c), c.conectado, c.color])]);
  if (huella === huellaLista) return;
  huellaLista = huella;
  const enfocado = document.activeElement?.dataset?.control;
  const items = controles.map((c) => {
    const li = document.createElement("li");
    const b = document.createElement("button");
    b.type = "button";
    b.className = "control" + (c.conectado ? " bien" : "");
    b.dataset.control = c.id;
    b.setAttribute("aria-pressed", c.id === elegido);
    const punto = document.createElement("span");
    punto.className = "punto";
    punto.style.setProperty("--c", `rgb(${c.color.join(" ")})`);
    const texto = document.createElement("div");
    const nombre = document.createElement("strong");
    nombre.textContent = `Control ${c.numero}`;
    const detalle = document.createElement("span");
    detalle.textContent = textoControl(c);
    texto.append(nombre, detalle);
    b.append(punto, texto);
    b.addEventListener("click", () => {
      elegido = c.id;
      cerrarCrear();
      mostrar(estado);
    });
    li.append(b);
    return li;
  });
  $("lista").replaceChildren(...items);
  if (enfocado) $("lista").querySelector(`[data-control="${enfocado}"]`)?.focus();
}

function perfilDe(sel) {
  return estado?.perfiles.find((p) => p.nombre === sel?.perfil) ?? estado?.perfiles[0];
}

function mostrarPerfil(e, sel) {
  $("ajustes").disabled = !sel;
  poner($("t-ajustes"), sel ? `Perfil del Control ${sel.numero}` : "Perfil del control");
  const lista = $("perfil");
  const huella = JSON.stringify(e.perfiles.map((p) => p.nombre));
  if (huella !== huellaPerfiles) {
    huellaPerfiles = huella;
    lista.replaceChildren(...e.perfiles.map((p) => new Option(p.nombre, p.nombre)));
  }
  const perfil = perfilDe(sel);
  if (!perfil) return;
  if (document.activeElement !== lista) lista.value = perfil.nombre;
  if (document.activeElement !== $("color") && !colorEnCurso) $("color").value = hex(perfil.color);
  for (const b of document.querySelectorAll("[data-fuerza]")) b.setAttribute("aria-pressed", Number(b.dataset.fuerza) === perfil.vibracion);
  $("borrar").disabled = e.perfiles.length < 2;
}

function avisoPerfil(texto) {
  poner($("aviso-perfil"), texto);
}
function dibujar(i) {
  $("mando").classList.toggle("apagado", !i);
  for (const t of teclas) t.classList.toggle("on", Boolean(i?.pulsados.includes(t.dataset.b)));
  const [lx, ly, rx, ry] = i?.palancas ?? [128, 128, 128, 128];
  const mover = (x, y) => `translate(${((x - 128) / 128) * 14}px, ${((y - 128) / 128) * 14}px)`;
  $("pi").style.transform = mover(lx, ly);
  $("pd").style.transform = mover(rx, ry);
  $("l2").style.transform = `scaleY(${(i?.gatillos[0] ?? 0) / 255})`;
  $("r2").style.transform = `scaleY(${(i?.gatillos[1] ?? 0) / 255})`;
  toques.forEach((c, n) => {
    const t = i?.toques[n];
    c.style.display = t ? "block" : "none";
    if (t) c.style.transform = `translate(${231 + (t[0] / 1920) * 178}px, ${117 + (t[1] / 942) * 86}px)`;
  });
}

// ---------- Conexión con el programa ----------

function escuchar() {
  // Minimizada no pide datos, para no gastar recursos mientras juegas.
  if (document.hidden) {
    canal?.close();
    canal = null;
  } else if (!canal) {
    canal = new EventSource(`/estado?clave=${clave}`);
    canal.onmessage = (m) => mostrar(JSON.parse(m.data));
    canal.onerror = sinPrograma;
  }
}

document.addEventListener("visibilitychange", escuchar);
// Cerrar la ventana no detiene el programa: sigue funcionando junto al reloj.
addEventListener("pagehide", () => navigator.sendBeacon("/oculta", JSON.stringify({ clave })));
$("salir").addEventListener("click", async () => {
  const jugando = estado?.jugando ? " El juego dejará de recibir tu control." : "";
  if (!confirm(`¿Cerrar Control PS4 del todo?${jugando}`)) return;
  await enviar("/salir");
  sinPrograma();
  poner($("titulo"), "Control PS4 está cerrado");
  poner($("detalle"), "Ya puedes cerrar esta ventana. Para volver a usarlo, ábrelo desde el menú Inicio.");
});

$("activar").addEventListener("click", () => {
  pedido = !estado.jugando;
  mostrar(estado);
  enviar("/activar", pedido);
});
$("actualizar").addEventListener("click", () => enviar("/actualizar"));
$("auto").addEventListener("change", (ev) => enviar("/auto", ev.target.checked));

// ---------- Perfiles ----------

$("perfil").addEventListener("change", async (ev) => {
  avisoPerfil("");
  if (elegido) await enviar("/perfil/usar", { control: elegido, nombre: ev.target.value });
});

// Mientras se mueve el selector, el control muestra cada color; al cerrarlo, se guarda en el perfil.
// Nunca hay más de un envío en curso: si llegan varios colores, solo importa el último.
let colorPendiente = null;
let colorEnCurso = false;

async function enviarColor(guardar) {
  const color = rgb($("color").value);
  const perfil = perfilDe(estado?.controles.find((c) => c.id === elegido));
  if (!elegido || !perfil) return;
  colorPendiente = guardar ? ["/perfil/cambiar", { nombre: perfil.nombre, color }] : ["/color", { control: elegido, color }];
  if (colorEnCurso) return;
  colorEnCurso = true;
  while (colorPendiente) {
    const envio = colorPendiente;
    colorPendiente = null;
    await enviar(...envio);
    await new Promise((listo) => setTimeout(listo, 30));
  }
  colorEnCurso = false;
}

$("color").addEventListener("input", () => enviarColor(false));
$("color").addEventListener("change", (ev) => {
  enviarColor(true);
  ev.target.blur();
});
for (const b of document.querySelectorAll("[data-fuerza]")) {
  b.addEventListener("click", () => {
    const perfil = perfilDe(estado?.controles.find((c) => c.id === elegido));
    if (perfil) enviar("/perfil/cambiar", { nombre: perfil.nombre, vibracion: Number(b.dataset.fuerza) });
  });
}
for (const b of document.querySelectorAll("[data-vibrar]")) {
  b.addEventListener("click", () => elegido && enviar("/vibrar", { control: elegido, fuerte: b.dataset.vibrar === "1" }));
}

function cerrarCrear() {
  $("crear").hidden = true;
  $("nuevo").hidden = $("borrar").hidden = false;
  $("nombre").value = "";
}

$("nuevo").addEventListener("click", () => {
  avisoPerfil("");
  $("crear").hidden = false;
  $("nuevo").hidden = $("borrar").hidden = true;
  $("nombre").focus();
});
$("cancelar").addEventListener("click", cerrarCrear);

async function crearPerfil() {
  const nombre = $("nombre").value.trim();
  if (!nombre) return avisoPerfil("Escribe un nombre para el perfil.");
  if (estado.perfiles.some((p) => p.nombre === nombre)) return avisoPerfil("Ya hay un perfil con ese nombre.");
  const r = await enviar("/perfil/crear", { control: elegido, nombre });
  if (r === 204) {
    cerrarCrear();
    avisoPerfil(`Perfil «${nombre}» guardado. Ahora cambia su color o su vibración.`);
  } else if (r === 409) avisoPerfil("No se pudo crear: ya existe o llegaste al máximo de 12 perfiles.");
  else if (r === 400) avisoPerfil("Usa un nombre de 1 a 24 letras o números.");
}

$("guardar").addEventListener("click", crearPerfil);
$("nombre").addEventListener("keydown", (ev) => {
  if (ev.key === "Enter") crearPerfil();
  if (ev.key === "Escape") cerrarCrear();
});

$("borrar").addEventListener("click", async () => {
  const perfil = perfilDe(estado?.controles.find((c) => c.id === elegido));
  if (!perfil || estado.perfiles.length < 2) return;
  const otro = estado.perfiles.find((p) => p.nombre !== perfil.nombre).nombre;
  if (!confirm(`¿Borrar el perfil «${perfil.nombre}»? Los controles que lo usan pasarán a «${otro}».`)) return;
  if ((await enviar("/perfil/borrar", perfil.nombre)) === 204) avisoPerfil(`Perfil «${perfil.nombre}» borrado.`);
});
escuchar();
