const $ = (id) => document.getElementById(id);
const clave = document.querySelector('meta[name="clave"]').content;
const teclas = [...document.querySelectorAll("#mando [data-b]")];
const toques = [...document.querySelectorAll("#toques circle")];

let canal = null;
let estado = null;
let pedido = null; // cambio pedido que el programa todavía no confirma

function poner(el, texto) {
  if (el.textContent !== texto) el.textContent = texto;
}

function fila(id, clase, texto) {
  const li = $(id);
  if (li.className !== clase) li.className = clase;
  poner(li.querySelector("div > span"), texto);
}

async function enviar(ruta, valor) {
  try {
    const r = await fetch(ruta, { method: "POST", body: JSON.stringify({ clave, valor }) });
    if (!r.ok) throw new Error(r.status);
  } catch {
    sinPrograma();
  }
}

function sinPrograma() {
  estado = null;
  $("mando").classList.add("apagado");
  poner($("titulo"), "El programa se detuvo");
  poner($("detalle"), "Cierra esta ventana y ábrelo otra vez desde el menú Inicio.");
  $("activar").disabled = true;
}

// ---------- Textos ----------

function resumen(e) {
  if (e.atascado && !e.conectado && !e.cable) {
    return ["Windows no terminó de conectar tu control", "Apágalo (mantén PS 10 segundos) y enciéndelo. Si sigue igual, quítalo en Configuración > Bluetooth y emparéjalo otra vez."];
  }
  if (e.jugando && e.conectado) return ["Listo para jugar", "Deja esta ventana abierta o minimizada mientras juegas."];
  if (e.jugando) return ["Esperando tu control", "Pulsa el botón PS para encenderlo."];
  if (e.conectado) return ["Control conectado", "Actívalo antes de abrir el juego."];
  if (e.cable) return ["Control conectado por cable", "Por cable no necesitas este programa: el juego recibe el control directamente."];
  return ["Enciende tu control", "Pulsa el botón PS. Debe estar emparejado por Bluetooth."];
}

function textoSteam(e) {
  if (!e.steam) return ["", "Cerrado"];
  return ["bien", "Abierto. Puede mostrar el control como Xbox en sus juegos"];
}

function mostrar(e) {
  estado = e;
  if (pedido === e.quiere || e.error) pedido = null;
  const [titulo, detalle] = resumen(e);
  poner($("titulo"), titulo);
  poner($("detalle"), detalle);
  poner($("error"), e.error || e.aviso);

  const cambiando = pedido !== null || e.quiere !== e.jugando;
  const boton = $("activar");
  boton.disabled = cambiando;
  boton.setAttribute("aria-pressed", e.jugando);
  poner(boton, cambiando ? (e.jugando ? "Desactivando…" : "Activando…") : e.jugando ? "Desactivar" : "Activar para jugar");

  const bateria = e.entrada ? `, batería ${e.entrada.bateria} %${e.entrada.cargando ? " (cargando)" : ""}` : "";
  fila("e-control", e.conectado ? "bien" : "", e.conectado ? `Bluetooth${bateria}` : e.cable ? "Por cable" : e.atascado ? "Conectado con error en Windows" : "No conectado");
  fila("e-juego", e.jugando ? "bien" : "", e.jugando ? "Activo, se ve como control de PS4" : "Inactivo");
  fila("e-steam", ...textoSteam(e));
  $("ayuda").hidden = e.conectado || e.cable;
  $("ajustes").disabled = !e.conectado;
  if (document.activeElement !== $("color") && !enviandoColor) $("color").value = "#" + e.color.map((n) => n.toString(16).padStart(2, "0")).join("");
  $("auto").checked = e.auto;
  // Un color apagado o muy oscuro no se vería en la pantalla.
  const luz = Math.max(...e.color) < 40 ? [90, 105, 125] : e.color;
  document.documentElement.style.setProperty("--luz", `rgb(${luz.join(" ")})`);
  dibujar(e.entrada);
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
addEventListener("pagehide", () => navigator.sendBeacon("/salir", JSON.stringify({ clave })));
addEventListener("beforeunload", (ev) => { if (estado?.jugando) ev.preventDefault(); });

$("activar").addEventListener("click", () => {
  pedido = !estado.jugando;
  mostrar(estado);
  enviar("/activar", pedido);
});
$("auto").addEventListener("change", (ev) => enviar("/auto", ev.target.checked));

// Mientras se mueve el selector, el control muestra cada color; al cerrarlo, se guarda.
// Nunca hay más de un envío en curso: si llegan varios colores, solo importa el último.
let colorPendiente = null;
let enviandoColor = false;

async function enviarColor(ruta) {
  const hex = $("color").value;
  colorPendiente = [ruta, [1, 3, 5].map((n) => parseInt(hex.slice(n, n + 2), 16))];
  if (enviandoColor) return;
  enviandoColor = true;
  while (colorPendiente) {
    const envio = colorPendiente;
    colorPendiente = null;
    await enviar(...envio);
    await new Promise((listo) => setTimeout(listo, 30));
  }
  enviandoColor = false;
}

$("color").addEventListener("input", () => enviarColor("/color"));
$("color").addEventListener("change", (ev) => {
  enviarColor("/guardar-color");
  ev.target.blur();
});
for (const b of document.querySelectorAll("[data-vibrar]")) {
  b.addEventListener("click", () => enviar("/vibrar", b.dataset.vibrar === "1"));
}
escuchar();
