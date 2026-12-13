// CiberContratación abierta. Sin dependencias: lee datos/*.json y pinta la página.
// Todo texto que viene de los datos pasa por esc() o textContent: procede de fuentes externas.
"use strict";

// Enlace a Licitante. Vacío: el bloque se muestra sin enlace.
const LICITANTE_URL = "https://licitante.st4rtup.com/";

const POR_PAGINA = 25;
const FUENTE = { ted: "TED", placsp: "PLACSP", agregadas: "PLACSP (plataforma autonómica)" };
const est = { datos: [], meta: {}, medida: "n", pagina: 0, filtradas: [] };

const $ = (s, r = document) => r.querySelector(s);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const nf = new Intl.NumberFormat("es-ES");
const MESES = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"];

function euros(v, corto = true) {
  if (v == null) return "sin importe";
  if (!corto) return nf.format(Math.round(v)) + " €";
  if (v >= 1e8) return Math.round(v / 1e6).toLocaleString("es-ES", { useGrouping: "always" }) + " M€";
  if (v >= 1e6) return (v / 1e6).toLocaleString("es-ES", { maximumFractionDigits: 1 }) + " M€";
  if (v >= 1e3) return Math.round(v / 1e3).toLocaleString("es-ES") + " mil €";
  return nf.format(Math.round(v)) + " €";
}
const fechaDe = (f) => (f.publicado || (f.actualizado || "").slice(0, 10) || "");
function fechaLarga(iso) {
  if (!iso) return "";
  const [a, m, d] = iso.slice(0, 10).split("-");
  return `${+d} ${MESES[+m - 1]} ${a}`;
}
function enlaceSeguro(u) {
  try { const x = new URL(u); return x.protocol === "https:" ? x.href : null; } catch { return null; }
}
function iso8(s) { return s && s.length === 8 ? `${s.slice(0, 4)}-${s.slice(4, 6)}-${s.slice(6)}` : s; }
function sinTildes(s) { return String(s || "").normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase(); }

async function cargar() {
  try {
    const [d, m] = await Promise.all([
      fetch("datos/licitaciones.json", { cache: "no-cache" }).then((r) => (r.ok ? r.json() : [])),
      fetch("datos/meta.json", { cache: "no-cache" }).then((r) => (r.ok ? r.json() : {})),
    ]);
    est.datos = d.map((f) => ({ ...f, _f: fechaDe(f), _t: sinTildes([f.titulo, f.organo, f.expediente, ...(f.lotes || []), ...(f.empresas || []).map((e) => e.nombre)].join(" ")) }));
    est.meta = m;
  } catch (e) {
    est.datos = []; est.meta = {};
  }
  iniciar();
}

function iniciar() {
  const { datos, meta } = est;
  const sello = $("#sello");
  if (!datos.length) {
    sello.textContent = "Todavía no hay datos publicados. La primera descarga está en marcha.";
  } else {
    const fechas = datos.map((f) => f._f).filter(Boolean).sort();
    sello.textContent = `Datos del ${fechaLarga(fechas[0])} al ${fechaLarga(fechas.at(-1))} · actualizado el ${fechaLarga(meta.actualizado)}`;
  }
  cifras();
  opcionesFiltros();
  leerURL();
  pintarGraficos();
  filtrar();
  rankings();
  metodo();
  const li = $("#licitante-enlace");
  if (LICITANTE_URL) li.innerHTML = `<a href="${esc(LICITANTE_URL)}">Conocer Licitante ↗</a>`;
  else li.remove();

  document.querySelectorAll(".interruptor button").forEach((b) => b.addEventListener("click", () => {
    est.medida = b.dataset.medida;
    document.querySelectorAll(".interruptor button").forEach((x) => x.setAttribute("aria-pressed", String(x === b)));
    pintarGraficos();
  }));
  $("#filtros").addEventListener("input", () => { est.pagina = 0; filtrar(); });
  $("#csv").addEventListener("click", csv);
}

function cifras() {
  const d = est.datos;
  const org = new Set(d.map((f) => f.organo).filter(Boolean));
  const emp = new Set(d.flatMap((f) => (f.empresas || []).map((e) => e.nif || e.nombre)));
  const imp = d.reduce((s, f) => s + (f.estado === "ANUL" ? 0 : f.importe || 0), 0);
  const v = { total: nf.format(d.length), importe: euros(imp), organos: nf.format(org.size), empresas: nf.format(emp.size) };
  document.querySelectorAll("[data-cifra]").forEach((el) => (el.textContent = d.length ? v[el.dataset.cifra] : "·"));
}

function opcionesFiltros() {
  const f = $("#filtros");
  const cats = est.meta.categorias || {};
  const llenar = (sel, pares) => pares.forEach(([v, t]) => sel.add(new Option(t, v)));
  const contar = (k) => est.datos.reduce((m, x) => (x[k] ? m.set(x[k], (m.get(x[k]) || 0) + 1) : m), new Map());
  const cc = contar("categoria");
  llenar(f.categoria, Object.entries(cats).filter(([k]) => cc.has(k)).map(([k, t]) => [k, `${t} (${cc.get(k)})`]));
  const ce = contar("estado");
  llenar(f.estado, Object.entries(est.meta.estados || {}).filter(([k]) => ce.has(k)).map(([k, t]) => [k, `${t} (${ce.get(k)})`]));
  const cca = contar("ccaa");
  llenar(f.ccaa, [...cca.keys()].sort((a, b) => a.localeCompare(b, "es")).map((k) => [k, `${k} (${cca.get(k)})`]));
  const anios = [...new Set(est.datos.map((x) => x._f.slice(0, 4)).filter(Boolean))].sort().reverse();
  llenar(f.anio, anios.map((a) => [a, a]));
}

function leerURL() {
  const p = new URLSearchParams(location.search);
  const f = $("#filtros");
  for (const k of ["q", "categoria", "estado", "ccaa", "anio", "orden"]) if (p.has(k)) f[k].value = p.get(k);
}
function escribirURL() {
  const f = $("#filtros");
  const p = new URLSearchParams();
  for (const k of ["q", "categoria", "estado", "ccaa", "anio"]) if (f[k].value) p.set(k, f[k].value);
  if (f.orden.value !== "fecha") p.set("orden", f.orden.value);
  const s = p.toString();
  history.replaceState(null, "", s ? "?" + s + location.hash : location.pathname + location.hash);
}

function filtrar() {
  const f = $("#filtros");
  const q = sinTildes(f.q.value.trim()).split(/\s+/).filter(Boolean);
  let r = est.datos.filter((x) =>
    (!f.categoria.value || x.categoria === f.categoria.value) &&
    (!f.estado.value || x.estado === f.estado.value) &&
    (!f.ccaa.value || x.ccaa === f.ccaa.value) &&
    (!f.anio.value || x._f.startsWith(f.anio.value)) &&
    q.every((t) => x._t.includes(t)));
  r = f.orden.value === "importe" ? r.sort((a, b) => (b.importe || 0) - (a.importe || 0)) : r.sort((a, b) => b._f.localeCompare(a._f));
  est.filtradas = r;
  escribirURL();
  lista();
}

function lista() {
  const r = est.filtradas;
  const paginas = Math.max(1, Math.ceil(r.length / POR_PAGINA));
  est.pagina = Math.min(est.pagina, paginas - 1);
  const trozo = r.slice(est.pagina * POR_PAGINA, (est.pagina + 1) * POR_PAGINA);
  const total = r.reduce((s, x) => s + (x.estado === "ANUL" ? 0 : x.importe || 0), 0);
  $("#recuento").textContent = est.datos.length
    ? `${nf.format(r.length)} licitaciones · ${euros(total)} licitados sin IVA (sin contar las anuladas)`
    : "";
  const cats = est.meta.categorias || {}, estados = est.meta.estados || {}, tipos = est.meta.tipos || {};
  $("#lista").innerHTML = trozo.length ? trozo.map((x) => {
    const url = enlaceSeguro(x.url);
    const titulo = url ? `<a href="${esc(url)}" rel="noopener">${esc(x.titulo)}</a>` : esc(x.titulo);
    const emp = (x.empresas || []).map((e) => esc(e.nombre)).join(", ");
    const pf = x.personas_fisicas ? `${x.personas_fisicas} persona${x.personas_fisicas > 1 ? "s" : ""} física${x.personas_fisicas > 1 ? "s" : ""}` : "";
    const gana = [emp, pf].filter(Boolean).join(" y ");
    return `<li class="lic">
      <div><h3>${titulo}</h3><p class="organo">${esc(x.organo || "Organismo no indicado")}</p></div>
      <p class="dinero">${esc(euros(x.importe))}${x.adjudicado ? `<small>adjudicado ${esc(euros(x.adjudicado))}</small>` : ""}</p>
      <p class="meta">
        <span class="etiqueta">${esc(cats[x.categoria] || x.categoria)}</span>
        <span class="estado-${esc(x.estado)}">${esc(estados[x.estado] || x.estado || "Estado no indicado")}</span>
        ${x.tipo ? `<span>${esc(tipos[x.tipo] || "Tipo " + x.tipo)}</span>` : ""}
        <span>${esc(fechaLarga(x._f))}</span>
        ${x.ccaa ? `<span>${esc(x.ccaa)}</span>` : ""}
        ${gana ? `<span>Gana: ${gana}</span>` : ""}
        <span>Fuente: ${esc(FUENTE[x.fuente] || x.fuente)}${x.url_ted && enlaceSeguro(x.url_ted) ? ` · <a href="${esc(enlaceSeguro(x.url_ted))}" rel="noopener">también en TED</a>` : ""}</span>
        <span class="motivo" title="Regla que la clasificó como ciberseguridad">Por ${esc(x.motivo)}</span>
      </p></li>`;
  }).join("") : `<li class="vacio">${est.datos.length ? "Ninguna licitación cumple esos filtros." : "Sin datos todavía."}</li>`;
  const p = $("#paginas");
  p.innerHTML = paginas > 1
    ? `<button type="button" data-p="-1" ${est.pagina === 0 ? "disabled" : ""}>← Anteriores</button>
       <span>Página ${est.pagina + 1} de ${paginas}</span>
       <button type="button" data-p="1" ${est.pagina >= paginas - 1 ? "disabled" : ""}>Siguientes →</button>`
    : "";
  p.querySelectorAll("button").forEach((b) => b.addEventListener("click", () => {
    est.pagina += +b.dataset.p;
    lista();
    $("#explorador").scrollIntoView();
  }));
}

function filtrarPor(campo, valor) {
  const f = $("#filtros");
  for (const k of ["q", "categoria", "estado", "ccaa", "anio"]) f[k].value = "";
  f[campo].value = valor;
  est.pagina = 0;
  filtrar();
  $("#explorador").scrollIntoView();
}

// Gráficos
function agregaMeses() {
  const m = new Map();
  for (const x of est.datos) {
    if (!x._f || x.estado === "ANUL") continue;
    const k = x._f.slice(0, 7);
    const v = m.get(k) || { n: 0, importe: 0 };
    v.n += 1; v.importe += x.importe || 0;
    m.set(k, v);
  }
  const claves = [...m.keys()].sort();
  if (!claves.length) return [];
  const out = [];
  let [a, mm] = claves[0].split("-").map(Number);
  const [af, mf] = claves.at(-1).split("-").map(Number);
  while (a < af || (a === af && mm <= mf)) {
    const k = `${a}-${String(mm).padStart(2, "0")}`;
    out.push({ k, ...(m.get(k) || { n: 0, importe: 0 }) });
    if (++mm > 12) { mm = 1; a++; }
  }
  return out;
}

function pintarGraficos() {
  const med = est.medida;
  const fmt = (v) => (med === "n" ? nf.format(v) : euros(v));
  // Meses: barras verticales en SVG.
  const meses = agregaMeses();
  const g = $("#g-meses");
  if (!meses.length) { g.innerHTML = '<p class="vacio">Sin datos todavía.</p>'; }
  else {
    const W = 960, H = 240, mi = 44, mb = 28, mt = 8;
    const max = Math.max(...meses.map((x) => x[med])) || 1;
    const paso = (W - mi) / meses.length;
    const ancho = Math.max(1, paso * 0.72);
    const y = (v) => mt + (H - mt - mb) * (1 - v / max);
    const marcas = [0, 0.5, 1].map((t) => max * t);
    let s = `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="Licitaciones de ciberseguridad por mes de publicación">`;
    s += marcas.map((v) => `<line class="rejilla" x1="${mi}" x2="${W}" y1="${y(v)}" y2="${y(v)}"/><text x="${mi - 6}" y="${y(v) + 4}" text-anchor="end">${esc(med === "n" ? nf.format(Math.round(v)) : euros(v))}</text>`).join("");
    meses.forEach((x, i) => {
      const bx = mi + i * paso + (paso - ancho) / 2;
      s += `<rect class="barra" x="${bx}" y="${y(x[med])}" width="${ancho}" height="${Math.max(0, H - mb - y(x[med]))}" data-i="${i}"><title>${esc(fechaMes(x.k))}: ${esc(fmt(x[med]))}</title></rect>`;
      const [a, m] = x.k.split("-");
      if (m === "01" || i === 0) s += `<text x="${bx}" y="${H - 8}">${esc(m === "01" ? a : MESES[+m - 1] + " " + a)}</text>`;
    });
    s += "</svg>";
    g.innerHTML = s + '<p class="consejo mono" id="consejo-meses">Pasa por una barra para ver el mes.</p>';
    const c = $("#consejo-meses");
    g.querySelectorAll(".barra").forEach((r) => {
      const x = meses[+r.dataset.i];
      const ver = () => (c.textContent = `${fechaMes(x.k)}: ${nf.format(x.n)} licitaciones · ${euros(x.importe)}`);
      r.addEventListener("mouseenter", ver);
      r.addEventListener("focus", ver);
    });
  }
  // Categorías y comunidades: barras horizontales que filtran el explorador.
  const cats = est.meta.categorias || {};
  barrasH("#g-categorias", agrupa("categoria"), (k) => cats[k] || k, "categoria", fmt);
  barrasH("#g-ccaa", agrupa("ccaa").slice(0, 12), (k) => k, "ccaa", fmt);
}
function fechaMes(k) { const [a, m] = k.split("-"); return `${MESES[+m - 1]} ${a}`; }

function agrupa(campo) {
  const m = new Map();
  for (const x of est.datos) {
    if (!x[campo] || x.estado === "ANUL") continue;
    const v = m.get(x[campo]) || { n: 0, importe: 0 };
    v.n += 1; v.importe += x.importe || 0;
    m.set(x[campo], v);
  }
  return [...m.entries()].map(([k, v]) => ({ k, ...v })).sort((a, b) => b[est.medida] - a[est.medida]);
}

function barrasH(sel, filas, etiqueta, campo, fmt) {
  const el = $(sel);
  if (!filas.length) { el.innerHTML = '<p class="vacio">Sin datos todavía.</p>'; return; }
  const max = Math.max(...filas.map((f) => f[est.medida])) || 1;
  el.innerHTML = `<div class="barras-h">${filas.map((f) => `
    <button type="button" class="fila" data-k="${esc(f.k)}" aria-label="${esc(etiqueta(f.k))}: ${esc(fmt(f[est.medida]))}. Ver en el explorador">
      <span>${esc(etiqueta(f.k))}</span>
      <span class="pista"><span class="relleno" style="width:${(100 * f[est.medida]) / max}%"></span></span>
      <span class="valor">${esc(fmt(f[est.medida]))}</span>
    </button>`).join("")}</div>`;
  el.querySelectorAll("button").forEach((b) => b.addEventListener("click", () => filtrarPor(campo, b.dataset.k)));
}

function rankings() {
  const org = new Map();
  for (const x of est.datos) {
    if (!x.organo || x.estado === "ANUL") continue;
    const v = org.get(x.organo) || { n: 0, importe: 0 };
    v.n += 1; v.importe += x.importe || 0;
    org.set(x.organo, v);
  }
  const top = [...org.entries()].sort((a, b) => b[1].importe - a[1].importe).slice(0, 15);
  $("#t-organismos").innerHTML = top.length ? `<table><thead><tr><th></th><th>Organismo</th><th class="n">Licitaciones</th><th class="n">Presupuesto</th></tr></thead><tbody>${
    top.map(([k, v], i) => `<tr><td class="pos">${i + 1}</td><td><button type="button" class="enlace" data-q="${esc(k)}">${esc(k)}</button></td><td class="n">${nf.format(v.n)}</td><td class="n">${esc(euros(v.importe))}</td></tr>`).join("")
  }</tbody></table>` : '<p class="vacio">Sin datos todavía.</p>';

  const emp = new Map();
  let personas = 0;
  for (const x of est.datos) {
    personas += x.personas_fisicas || 0;
    const es = x.empresas || [];
    for (const e of es) {
      const k = e.nif || e.nombre;
      const v = emp.get(k) || { nombre: e.nombre, n: 0, importe: 0 };
      v.n += 1;
      // El importe adjudicado del expediente se reparte a partes iguales si hay varias empresas.
      v.importe += (x.adjudicado || 0) / Math.max(1, es.length + (x.personas_fisicas || 0));
      emp.set(k, v);
    }
  }
  const topE = [...emp.values()].sort((a, b) => b.importe - a.importe || b.n - a.n).slice(0, 15);
  $("#t-empresas").innerHTML = topE.length ? `<table><thead><tr><th></th><th>Empresa</th><th class="n">Contratos</th><th class="n">Adjudicado</th></tr></thead><tbody>${
    topE.map((v, i) => `<tr><td class="pos">${i + 1}</td><td><button type="button" class="enlace" data-q="${esc(v.nombre)}">${esc(v.nombre)}</button></td><td class="n">${nf.format(v.n)}</td><td class="n">${esc(euros(v.importe))}</td></tr>`).join("")
  }</tbody></table>` : '<p class="vacio">Sin datos todavía.</p>';
  $("#nota-personas").textContent = personas
    ? `Si un expediente tiene varios adjudicatarios, su importe se reparte a partes iguales. Además hay ${nf.format(personas)} adjudicaciones a personas físicas, que no se nombran.`
    : "Si un expediente tiene varios adjudicatarios, su importe se reparte a partes iguales.";
  document.querySelectorAll(".ranking button.enlace").forEach((b) => b.addEventListener("click", () => filtrarPor("q", b.dataset.q)));
}

function metodo() {
  const m = est.meta;
  const conDatos = new Set((m.cobertura || []).filter((c) => c.estado === "ok").map((c) => c.fuente));
  $("#fuentes").innerHTML = Object.entries(m.fuentes || {}).map(([k, t]) =>
    `<li>${esc(t)}${conDatos.has(k) ? "" : " <em>(aún sin datos cargados)</em>"}</li>`).join("") ||
    "<li>Perfiles del contratante alojados en PLACSP</li><li>Plataformas autonómicas agregadas a PLACSP</li>";
  const cob = m.cobertura || [];
  const periodo = (c) => (c.periodo === "acumulado" ? `${fechaLarga(iso8(c.desde))} a ${fechaLarga(iso8(c.hasta))}` : c.periodo);
  $("#cobertura").innerHTML = cob.length ? `<table><thead><tr><th>Fuente</th><th>Periodo</th><th class="n">Anuncios leídos</th><th class="n">Ciber</th><th>Revisado</th></tr></thead><tbody>${
    cob.map((c) => `<tr><td>${esc(FUENTE[c.fuente] || c.fuente)}</td><td>${esc(periodo(c))}</td>${
      c.estado === "ok"
        ? `<td class="n">${nf.format(c.entradas_leidas || 0)}</td><td class="n">${nf.format(c.ciber || 0)}</td>`
        : `<td colspan="2" class="error">${esc(c.estado)}${c.error ? ": " + esc(c.error) : ""}</td>`
    }<td>${esc(c.revisado || "")}</td></tr>`).join("")
  }</tbody></table>` : "<p>Sin descargas todavía.</p>";
  const r = m.reglas;
  if (!r) return;
  const cats = m.categorias || {};
  $("#reglas").innerHTML = `<h3>CPV propios de seguridad (bastan solos)</h3><dl>${
    Object.entries(r.cpv_nucleo).map(([k, v]) => `<dt>${esc(k)}</dt><dd>${esc(v)}</dd>`).join("")
  }</dl><h3>Expresiones por tipo de servicio</h3><dl>${
    Object.entries(r.expresiones).map(([k, v]) => `<dt>${esc(cats[k] || k)}</dt><dd>Bastan solas: ${esc(v.fuertes.join(", "))}${v.apoyo.length ? `<br>Con CPV de apoyo: ${esc(v.apoyo.join(", "))}` : ""}</dd>`).join("")
  }</dl><p>CPV de apoyo: los que empiezan por ${esc(r.cpv_apoyo_prefijos.join(", "))}.</p>`;
}

function csv() {
  const cab = ["publicado", "titulo", "organo", "estado", "categoria", "importe_sin_iva", "adjudicado_sin_iva", "empresas", "comunidad", "expediente", "enlace"];
  // Una celda que empieza por = + - @ se abre como fórmula en una hoja de cálculo: se neutraliza.
  const q = (v) => { let t = String(v ?? ""); if (/^[=+\-@]/.test(t)) t = "'" + t; return `"${t.replace(/"/g, '""')}"`; };
  const filas = est.filtradas.map((x) => [x._f, x.titulo, x.organo, x.estado, x.categoria, x.importe, x.adjudicado,
    (x.empresas || []).map((e) => e.nombre).join(" | "), x.ccaa, x.expediente, x.url].map(q).join(";"));
  const blob = new Blob(["﻿" + [cab.join(";"), ...filas].join("\r\n")], { type: "text/csv;charset=utf-8" });
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = "cibercontratacion.csv";
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}

cargar();
