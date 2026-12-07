// SAMU-SMA — lógica do painel: busca o estado da simulação, desenha o mapa e as listas.
const COR_G = {vermelho:"#ef4444", amarelo:"#f59e0b", verde:"#22c55e"};
const NOME_G = {vermelho:"Grave", amarelo:"Moderada", verde:"Leve"};
const COR_P = {"request":"#60a5fa","agree":"#4ade80","refuse":"#f87171","inform":"#a1a1aa","failure":"#f87171",
  "query-ref":"#22d3ee","subscribe":"#22d3ee","cfp":"#facc15","propose":"#e879f9",
  "accept-proposal":"#4ade80","reject-proposal":"#71717a"};
const VERBO = {"request":"pediu a", "agree":"aceitou o pedido de", "refuse":"recusou o pedido de",
  "cfp":"pediu propostas a", "propose":"enviou proposta a", "accept-proposal":"aceitou a proposta de",
  "reject-proposal":"recusou a proposta de", "inform":"informou", "failure":"informou falha a",
  "subscribe":"assinou o serviço de", "query-ref":"consultou"};
const ONT = {registro:"registro", chamado:"novo chamado", despacho:"escolha da ambulância",
  leito:"reserva de leito", missao:"andamento da missão"};
const ESPEC = {geral:"Clínica geral", trauma:"Trauma", cardio:"Cardiologia"};
// velocidades: rótulo -> segundos reais por minuto simulado
const VELS = [["0,5×",1.0],["1×",0.5],["2×",0.25],["4×",0.125],["8×",0.06],["16×",0.03]];
let velIdx = 1;

const cv = document.getElementById("mapa"), ctx = cv.getContext("2d");
const $ = id => document.getElementById(id);
const esc = s => String(s ?? "").replace(/[&<>"]/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));
let rotHosp = {};
function setHTML(el, html) { if (el._h !== html) { el.innerHTML = html; el._h = html; } }
// nomes legíveis: usa1 -> "USA 1", hosp_central -> "Hospital Central"
function nome(id) {
  if (!id) return "";
  const m = /^(us[ab])(\d+)$/.exec(id); if (m) return `${m[1].toUpperCase()} ${m[2]}`;
  if (rotHosp[id]) return rotHosp[id];
  return {triagem:"Triagem", regulador:"Regulador", df:"DF", monitor:"Monitor", ambiente:"Ambiente"}[id] || id;
}
function fmtMin(m) { if (m == null) return "–"; const h = Math.floor(m / 60), r = m % 60; return h ? `${h}h ${String(r).padStart(2, "0")}min` : `${r} min`; }
function fmt(v, suf = "") { return v === null || v === undefined ? "–" : v + suf; }

let hist = {}, ultimoTick = -1, verTick = null, atual = null, ctrl = {}, simulando = false;
let hMsgs = [], hAcoes = [], hDm = 0, hDa = 0;
let cats = {chamado: true, negociacao: true, acao: true, ambiente: true};
let anim = {}, tUlt = performance.now(), abertas = new Set();
let focoAgente = "", focoChamado = "";
let previa = null;      // cidade vazia mostrada antes de iniciar
let pulsos = [], animMsgs = true;                     // mensagens viajando no mapa
let escolhendoLocal = false, localLig = null;         // ligação feita pelo painel
let cmpRodando = false, cmpTimer = null;              // comparação de estratégias
const estadoAtual = () => verTick !== null ? hist[verTick] : (atual || previa);
async function carregarPrevia() {
  try { const m = await (await fetch("/api/cenario?cidade=" + $("cidade").value)).json();
        previa = {mundo: m, chamados: [], metricas: null, duracao: +$("duracao").value}; anim = {}; renderTudo(); } catch (e) {}
}

// ======================================================= mapa
// O mapa ocupa a altura disponível: a mesma da coluna da direita (sem sobrar espaço vazio),
// limitado pela largura do quadro.
function ajustarCanvas() {
  const card = $("cardMapa");
  const larg = card.clientWidth - (window.innerWidth > 1150 ? 2 * 198 + 20 : 38);   // laterais com cidade, números e tempo
  const umaColuna = window.innerWidth <= 1150;
  let alvo;
  if (umaColuna) alvo = window.innerHeight - 120;
  else {
    // o card inteiro (título, indicadores, mapa e controles) deve terminar dentro da janela
    const fimCard = card.getBoundingClientRect().bottom + window.scrollY;
    alvo = cv.height - (fimCard - window.innerHeight + 16);
  }
  const lado = Math.round(Math.max(280, Math.min(larg, alvo, 2400)));
  if (Math.abs(cv.width - lado) > 2) cv.width = cv.height = lado;
  document.querySelector(".lateral").style.maxHeight = umaColuna ? "" : card.offsetHeight + "px";
}
window.addEventListener("resize", ajustarCanvas); ajustarCanvas();
setInterval(ajustarCanvas, 1000);

let alvos = [], rotulos = true;
// etiqueta pequena com fundo, centrada em (cx, y)
function etiqueta(txt, cx, y, cor, px) {
  ctx.font = `500 ${px}px Inter, "Segoe UI", sans-serif`;
  const w = ctx.measureText(txt).width + 8, h = px + 5;
  ctx.fillStyle = "rgba(9,9,11,.85)"; ctx.beginPath(); ctx.roundRect(cx - w/2, y, w, h, 4); ctx.fill();
  ctx.fillStyle = cor; ctx.textAlign = "center"; ctx.fillText(txt, cx, y + px); ctx.textAlign = "left";
}
function resumoAmb(v, porId, chamados) {
  const c = v.paciente ? porId[v.paciente] : chamados.find(c => c.ambulancia === v.nome && ["a caminho","no local"].includes(c.status));
  switch (v.status) {
    case "LIVRE": return "na base";
    case "RETORNANDO": return "voltando à base";
    case "A_CAMINHO": return c ? `→ chamado #${c.id}` : "a caminho";
    case "NO_LOCAL": return c ? `atendendo #${c.id}` : "no local";
    case "AGUARDANDO_LEITO": return "esperando leito";
    case "TRANSPORTANDO": return c && c.hospital ? `→ ${nome(c.hospital).replace("Hospital ", "H. ")}` : "ao hospital";
  }
  return "";
}
function resumoPac(c, tick) {
  if (!c) return "";
  if (c.status === "fila") return `esperando ${tick - c.aberto} min`;
  if (c.status === "a caminho") return `${nome(c.ambulancia)} a caminho`;
  if (c.status === "no local") return "em atendimento";
  return c.status;
}

function desenhar(m, chamados, dt) {
  const n = m.largura, s = cv.width / n;
  alvos = [];
  const porId = {}; for (const c of chamados) porId[c.id] = c;
  const grav = {}; for (const c of chamados) grav[c.id] = c.gravidade;
  const px = Math.min(11, Math.max(9, s*0.36));
  const fonte = (p, w = 600) => `${w} ${Math.round(p)}px Inter, "Segoe UI", sans-serif`;
  const ocupado = [];          // retângulos já usados (objetos e textos)
  const textos = [];           // textos a posicionar depois, por prioridade

  // ---------- fundo, trânsito e grade
  ctx.fillStyle = "#0c0c0f"; ctx.fillRect(0, 0, cv.width, cv.height);
  for (const [x, y, f] of m.transito) {
    ctx.fillStyle = f >= 3 ? "rgba(239,68,68,.22)" : "rgba(245,158,11,.15)";
    ctx.fillRect(x*s, y*s, s, s);
  }
  ctx.strokeStyle = "#1c1c21"; ctx.lineWidth = 1;
  for (let i = 0; i <= n; i++) { ctx.beginPath(); ctx.moveTo(i*s+.5,0); ctx.lineTo(i*s+.5,cv.height); ctx.stroke();
                                 ctx.beginPath(); ctx.moveTo(0,i*s+.5); ctx.lineTo(cv.width,i*s+.5); ctx.stroke(); }

  // ---------- bases (o rótulo só aparece se a ambulância não estiver nela)
  for (const v of m.veiculos) {
    const [bx, by] = v.base, cor = v.tipo === "USA" ? "#3b82f6" : "#8b5cf6";
    ctx.strokeStyle = cor; ctx.globalAlpha = .55; ctx.setLineDash([3, 3]); ctx.lineWidth = 1.5;
    ctx.strokeRect(bx*s+2, by*s+2, s-4, s-4); ctx.setLineDash([]); ctx.lineWidth = 1; ctx.globalAlpha = 1;
    const naBase = v.pos[0] === bx && v.pos[1] === by;
    if (!naBase) textos.push({pri:4, txt:"base " + nome(v.nome), cor:"#71717a", ancora:{x:bx*s, y:by*s, w:s, h:s}, simples:true});
  }

  // ---------- hospitais
  for (const h of m.hospitais) {
    const [x, y] = h.pos, r = s * 0.95, cx = x*s+s/2, cy = y*s+s/2;
    const rect = {x:cx-r/2, y:cy-r/2, w:r, h:r};
    alvos.push({tipo:"hosp", ref:h.nome, ...rect}); ocupado.push(rect);
    ctx.fillStyle = "#fafafa"; ctx.beginPath(); ctx.roundRect(rect.x, rect.y, r, r, 4); ctx.fill();
    ctx.fillStyle = "#dc2626"; const b = r*0.2, l = r*0.62;
    ctx.fillRect(cx-b/2, cy-l/2, b, l); ctx.fillRect(cx-l/2, cy-b/2, l, b);
    const livres = Math.max(0, h.total - h.internados - h.reservas);
    textos.push({pri:1, txt:`${h.rotulo} · ${livres ? livres + " livres" : "lotado"}`, cor: livres ? "#e4e4e7" : "#fca5a5",
                 ancora:rect, forte:true, ordem:["cima","baixo","dir","esq"]});
  }

  // ---------- vítimas
  const pulso = 1 + 0.18 * Math.sin(performance.now() / 200);
  for (const p of m.pacientes) {
    const [x, y] = p.pos, cor = COR_G[grav[p.id]] || "#a1a1aa", cx = x*s+s/2, cy = y*s+s/2;
    ctx.fillStyle = cor; ctx.globalAlpha = .18;
    ctx.beginPath(); ctx.arc(cx, cy, s*0.8*pulso, 0, 7); ctx.fill(); ctx.globalAlpha = 1;
    ctx.beginPath(); ctx.arc(cx, cy, s*0.44, 0, 7); ctx.fill();
    ctx.fillStyle = "#09090b"; ctx.font = fonte(s*0.42, 700); ctx.textAlign = "center";
    ctx.fillText(p.id, cx, cy + s*0.15); ctx.textAlign = "left";
    const rect = {x:cx-s*0.48, y:cy-s*0.48, w:s*0.96, h:s*0.96};
    alvos.push({tipo:"pac", ref:p.id, ...rect}); ocupado.push(rect);
    if (rotulos) textos.push({pri:2, txt:resumoPac(porId[p.id], m.tick), cor, ancora:rect});
  }

  // ---------- ambulâncias: posição suave e separação de quem está na mesma quadra
  const k = Math.min(1, dt / (1000 * Math.max(0.03, (ctrl.tick_seg || .5)) * 0.85));
  ctx.font = fonte(Math.min(11, Math.max(9, s*0.38)), 700);
  const hB = Math.min(18, Math.max(14, s*0.7));
  const amb = m.veiculos.map(v => {
    let a = anim[v.nome];
    if (!a || verTick !== null) a = anim[v.nome] = {x: v.pos[0], y: v.pos[1]};
    a.x += (v.pos[0] - a.x) * k; a.y += (v.pos[1] - a.y) * k;
    return {v, cx:a.x*s+s/2, cy:a.y*s+s/2, w:ctx.measureText(nome(v.nome)).width + 10};
  });
  const grupos = {};
  for (const b of amb) (grupos[Math.round(b.cx/s) + "," + Math.round(b.cy/s)] ||= []).push(b);
  for (const g of Object.values(grupos)) if (g.length > 1) {
    const total = g.reduce((t, b) => t + b.w + 4, -4); let x0 = g[0].cx - total/2;
    for (const b of g) { b.cx = x0 + b.w/2; x0 += b.w + 4; }
  }
  // rotas primeiro (por baixo de tudo)
  for (const {v, cx, cy} of amb) if (v.alvo && v.status !== "LIVRE") {
    const volta = v.status === "RETORNANDO", cor = v.tipo === "USA" ? "#3b82f6" : "#8b5cf6";
    ctx.setLineDash(volta ? [2, 6] : [4, 5]); ctx.strokeStyle = volta ? "#71717a" : cor;
    ctx.globalAlpha = volta ? .6 : .85; ctx.lineWidth = 1.5; ctx.beginPath();
    ctx.moveTo(cx, cy); ctx.lineTo(v.alvo[0]*s+s/2, v.alvo[1]*s+s/2); ctx.stroke();
    ctx.setLineDash([]); ctx.lineWidth = 1; ctx.globalAlpha = 1;
  }
  for (const {v, cx, cy, w} of amb) {
    const cor = v.tipo === "USA" ? "#3b82f6" : "#8b5cf6", rect = {x:cx-w/2, y:cy-hB/2, w, h:hB};
    ctx.fillStyle = cor; ctx.beginPath(); ctx.roundRect(rect.x, rect.y, w, hB, 5); ctx.fill();
    ctx.fillStyle = "#fff"; ctx.font = fonte(Math.min(11, Math.max(9, s*0.38)), 700); ctx.textAlign = "center";
    ctx.fillText(nome(v.nome), cx, cy + 4); ctx.textAlign = "left";
    if (v.paciente) { ctx.fillStyle = COR_G[grav[v.paciente]] || "#fff"; ctx.strokeStyle = "#09090b"; ctx.lineWidth = 2;
      ctx.beginPath(); ctx.arc(cx+w/2, cy-hB/2, Math.max(4, s*0.22), 0, 7); ctx.fill(); ctx.stroke(); ctx.lineWidth = 1; }
    alvos.push({tipo:"amb", ref:v.nome, x:rect.x-3, y:rect.y-3, w:w+6, h:hB+6}); ocupado.push(rect);
    if (rotulos) textos.push({pri:3, txt:resumoAmb(v, porId, chamados), cor:"#d4d4d8", ancora:rect});
  }

  // ---------- textos: cada um procura uma posição livre ao redor do seu objeto
  const colide = r => r.x < 0 || r.y < 0 || r.x + r.w > cv.width || r.y + r.h > cv.height ||
    ocupado.some(o => r.x < o.x + o.w + 2 && r.x + r.w + 2 > o.x && r.y < o.y + o.h + 2 && r.y + r.h + 2 > o.y);
  textos.sort((a, b) => a.pri - b.pri);
  for (const t of textos) {
    const p = t.forte ? Math.min(12, Math.max(10, s*0.4)) : t.simples ? Math.min(10, Math.max(8, s*0.32)) : px;
    ctx.font = fonte(p, t.forte ? 500 : 500);
    const w = ctx.measureText(t.txt).width + (t.simples ? 4 : 10), h = p + (t.forte ? 7 : 5), A = t.ancora, cx = A.x + A.w/2, cy = A.y + A.h/2;
    const pos = {
      baixo: {x:cx-w/2, y:A.y+A.h+3}, cima: {x:cx-w/2, y:A.y-h-3},
      dir: {x:A.x+A.w+4, y:cy-h/2}, esq: {x:A.x-w-4, y:cy-h/2},
      baixo2: {x:cx-w/2, y:A.y+A.h+h+6}, cima2: {x:cx-w/2, y:A.y-2*h-6}};
    const ordem = t.ordem || ["baixo","dir","esq","cima","baixo2","cima2"];
    let lugar = null;
    for (const o of ordem) { const r = {...pos[o], w, h}; if (!colide(r)) { lugar = r; break; } }
    if (!lugar) { if (!t.forte) continue; lugar = {...pos[ordem[0]], w, h}; }   // nome do hospital sempre aparece
    ocupado.push(lugar);
    if (!t.simples) {
      ctx.fillStyle = t.forte ? "rgba(24,24,27,.94)" : "rgba(9,9,11,.85)";
      ctx.beginPath(); ctx.roundRect(lugar.x, lugar.y, w, h, t.forte ? 5 : 4); ctx.fill();
      if (t.forte) { ctx.strokeStyle = "#3f3f46"; ctx.stroke(); }
    }
    ctx.fillStyle = t.cor; ctx.textAlign = "center";
    ctx.fillText(t.txt, lugar.x + w/2, lugar.y + h/2 + p*0.36); ctx.textAlign = "left";
  }
}
// ---------- mini-cartão ao passar o mouse
let mouse = null;
cv.addEventListener("mousemove", e => { const r = cv.getBoundingClientRect(); mouse = {x: e.clientX - r.left, y: e.clientY - r.top};
  cv.classList.toggle("mira", escolhendoLocal); });
cv.addEventListener("mouseleave", () => { mouse = null; $("tip").style.display = "none"; cv.classList.remove("hover"); });
cv.addEventListener("click", () => {
  if (escolhendoLocal) { escolherLocal(); return; }
  const a = acharAlvo(); if (!a) return;
  if (a.tipo === "pac") { focoChamado = String(a.ref); focoAgente = ""; $("fChamado").value = focoChamado; $("fAgente").value = ""; }
  else { focoAgente = a.ref; focoChamado = ""; atualizaSelAgentes(); $("fAgente").value = a.ref; $("fChamado").value = ""; }
  abrirAba("hist"); renderTudo(); document.querySelector(".central").scrollIntoView({behavior: "smooth"}); });
function acharAlvo() {
  if (!mouse) return null;
  for (let i = alvos.length - 1; i >= 0; i--) { const a = alvos[i];
    if (mouse.x >= a.x && mouse.x <= a.x + a.w && mouse.y >= a.y && mouse.y <= a.y + a.h) return a; }
  return null;
}
const lin = (k, v) => `<div class="r"><span>${k}</span><span>${v}</span></div>`;
function conteudoTip(a, d) {
  const m = d.mundo, porId = {}; for (const c of d.chamados) porId[c.id] = c;
  if (a.tipo === "central") {
    const fila = d.chamados.filter(c => c.status === "fila").length;
    return `<div class="h"><i class="sw q" style="background:#facc15"></i><b>Central 192</b></div>
      <div class="d">Onde ficam a Triagem e o Regulador. Eles não ocupam um lugar na cidade: as mensagens deles saem e chegam aqui.</div>
      ${lin("Chamados na fila", fila)}`;
  }
  if (a.tipo === "amb") {
    const v = m.veiculos.find(v => v.nome === a.ref); if (!v) return "";
    const [st, cls] = STATUS[v.status] || [v.status, ""];
    const c = v.paciente ? porId[v.paciente] : d.chamados.find(c => c.ambulancia === v.nome && ["a caminho","no local"].includes(c.status));
    return `<div class="h"><i class="sw q" style="background:${v.tipo === "USA" ? "var(--blue)" : "var(--violet)"}"></i><b>${nome(v.nome)}</b><span class="badge ${cls}">${st}</span></div>
      <div class="d">${atividade(v, c)}</div>
      ${lin("Tipo", v.tipo === "USA" ? "Suporte avançado (médico)" : "Suporte básico")}
      ${lin("Posição", `quadra ${v.pos[0]}, ${v.pos[1]}`)}
      ${c ? lin("Chamado", `#${c.id} · ${NOME_G[c.gravidade]}`) : ""}
      ${c && c.hospital ? lin("Destino", nome(c.hospital)) : ""}
      ${v.paciente ? lin("Paciente a bordo", "sim") : ""}
      ${lin("Distância rodada", `${v.km} quadras`)}`;
  }
  if (a.tipo === "pac") {
    const c = porId[a.ref]; if (!c) return "";
    return `<div class="h"><i class="sw" style="background:${COR_G[c.gravidade]}"></i><b>Chamado #${c.id}</b><span class="badge">${NOME_G[c.gravidade]}</span></div>
      <div class="d">${esc(c.texto)}</div>
      ${lin("Especialidade", ESPEC[c.especialidade] || c.especialidade)}
      ${lin("Situação", c.status === "fila" ? "esperando ambulância" : c.status)}
      ${lin("Chamado aberto há", `${m.tick - c.aberto} min`)}
      ${lin("Meta de chegada", `até ${d.metricas.por_gravidade[c.gravidade].meta} min`)}
      ${lin("Ambulância", c.ambulancia ? nome(c.ambulancia) + (c.eta != null ? ` · previsão ${c.eta} min` : "") : "ainda não definida")}`;
  }
  const h = m.hospitais.find(h => h.nome === a.ref); if (!h) return "";
  const livres = Math.max(0, h.total - h.internados - h.reservas);
  const chegando = d.chamados.filter(c => c.hospital === h.nome && c.status === "transporte");
  return `<div class="h"><i class="sw q" style="background:#fafafa"></i><b>${h.rotulo}</b>${livres ? `<span class="badge">${livres} de ${h.total} livres</span>` : `<span class="badge b-loc">Lotado</span>`}</div>
    <div class="d">Atende ${h.especialidades.map(e => ESPEC[e] || e).join(", ").toLowerCase()}.</div>
    ${lin("Internados", h.internados)}${lin("Leitos reservados", h.reservas)}
    ${lin("Chegando", chegando.length ? chegando.map(c => `${nome(c.ambulancia)} com #${c.id}`).join(", ") : "nenhuma ambulância")}
    ${lin("Pacientes internados", (h.internados_ids || []).length ? h.internados_ids.map(i => "#" + i).join(", ") : "nenhum")}
    ${(h.reservas_ids || []).length ? lin("Leitos reservados para", h.reservas_ids.map(i => "#" + i).join(", ")) : ""}
    ${lin("Vagas zero recebidas", h.vaga_zero)}`;
}
let ultimoTip = "";
function atualizarTip(d) {
  const a = acharAlvo(), tip = $("tip");
  cv.classList.toggle("hover", !!a);
  if (!a || !d) { tip.style.display = "none"; return; }
  const html = conteudoTip(a, d);
  if (html !== ultimoTip) { tip.innerHTML = html; ultimoTip = html; }
  tip.style.display = "block";
  const off = cv.offsetLeft, wrapW = cv.parentElement.clientWidth;
  let x = off + a.x + a.w + 10, y = cv.offsetTop + a.y - 4;
  if (x + 280 > wrapW) x = off + a.x - 280;
  y = Math.min(y, cv.offsetTop + cv.height - tip.offsetHeight - 4);
  tip.style.left = Math.max(0, x) + "px"; tip.style.top = Math.max(cv.offsetTop, y) + "px";
}
$("bRotulos").onclick = () => { rotulos = !rotulos; $("bRotulos").textContent = "Resumos: " + (rotulos ? "ligados" : "desligados"); };

function quadro(t) {
  const dt = t - tUlt; tUlt = t;
  const d = estadoAtual();
  if (d && d.mundo) { desenhar(d.mundo, d.chamados, dt); desenharPulsos(d.mundo, t); desenharLocalLig(d.mundo); }
  atualizarTip(d);
  requestAnimationFrame(quadro);
}
requestAnimationFrame(quadro);

// ======================================================= quadro e lateral
const STATUS = {
  LIVRE:["Disponível","b-livre"], RETORNANDO:["Retornando","b-livre"], A_CAMINHO:["A caminho","b-cam"],
  NO_LOCAL:["No local","b-loc"], AGUARDANDO_LEITO:["Aguardando leito","b-esp"], TRANSPORTANDO:["Transportando","b-trn"]};
function atividade(v, c) {
  const ch = c ? `chamado #${c.id} (${NOME_G[c.gravidade].toLowerCase()})` : "";
  switch (v.status) {
    case "LIVRE": return "Na base, pronta para um novo chamado.";
    case "RETORNANDO": return "Voltando para a base. Já pode receber chamados.";
    case "A_CAMINHO": return c ? `Indo até a vítima do ${ch}: ${esc(c.texto)}.` : "Indo até a vítima.";
    case "NO_LOCAL": return c ? `Atendendo a vítima no local, ${ch}.` : "Atendendo a vítima no local.";
    case "AGUARDANDO_LEITO": return c ? `Paciente a bordo (${ch}), esperando o regulador definir o hospital.` : "Paciente a bordo, esperando leito.";
    case "TRANSPORTANDO": return c ? `Levando o paciente do ${ch} para o ${nome(c.hospital) || "hospital"}.` : "Levando o paciente ao hospital.";
  }
  return v.status;
}
function renderQuadro(d) {
  const m = d.mundo, k = d.metricas || {total:0, na_fila:0, em_atendimento:0, concluidos:0}, dur = d.duracao || m.tick || 1;
  for (const h of m.hospitais) rotHosp[h.nome] = h.rotulo;
  $("tempoVal").innerHTML = `${fmtMin(m.tick)} <small>de ${fmtMin(dur)}</small>`;
  $("tempoBar").style.width = Math.min(100, 100 * m.tick / dur) + "%";
  $("tamCidade").textContent = `${m.largura} × ${m.altura} quadras · cada quadra ≈ 500 m · ${m.veiculos.length} ambulâncias · ${m.hospitais.length} hospitais`;
  $("sTotal").textContent = k.total; $("sFila").textContent = k.na_fila;
  $("sAtend").textContent = k.em_atendimento; $("sConc").textContent = k.concluidos;
}
function renderLateral(d) {
  const m = d.mundo, porId = {}; for (const c of d.chamados) porId[c.id] = c;
  const porIdH = porId;
  setHTML($("frota"), m.veiculos.map(v => {
    const [st, cls] = STATUS[v.status] || [v.status, ""];
    const c = v.paciente ? porId[v.paciente] : d.chamados.find(c => c.ambulancia === v.nome && ["a caminho","no local"].includes(c.status));
    const cor = v.tipo === "USA" ? "var(--blue)" : "var(--violet)";
    return `<div class="ent ${focoAgente === v.nome ? "sel" : ""}" data-ag="${v.nome}">
      <div class="l1"><i class="sw q" style="background:${cor}"></i><span class="nm">${nome(v.nome)}</span>
        <span class="tp">${v.tipo === "USA" ? "Suporte avançado · médico a bordo" : "Suporte básico"}</span>
        <span class="badge ${cls}">${st}</span></div>
      <div class="act" title="${atividade(v, c).replace(/<[^>]+>/g, "")}">${atividade(v, c)}</div></div>`;
  }).join(""));
  setHTML($("hosp"), m.hospitais.map(h => {
    let blocos = "";
    for (let i = 0; i < Math.max(h.total, h.internados + h.reservas); i++) {
      const cls = i < h.internados ? "int" : i < h.internados + h.reservas ? "res" : "";
      blocos += `<span class="leito ${cls} ${i >= h.total ? "extra" : ""}"></span>`;
    }
    const livres = Math.max(0, h.total - h.internados - h.reservas);
    const chegando = d.chamados.filter(c => c.hospital === h.nome && c.status === "transporte");
    let act = `Atende ${h.especialidades.map(e => ESPEC[e] || e).join(", ").toLowerCase()}.`;
    act += h.vaga_zero ? ` Recebeu ${h.vaga_zero} vaga${h.vaga_zero > 1 ? "s" : ""} zero.` : "";
    const pac = id => { const c = porIdH[id]; return c ? `<span class="pac"><i class="dot" style="background:${COR_G[c.gravidade]}"></i>#${id}</span>` : `#${id}`; };
    const linhaCheg = chegando.length
      ? chegando.map(c => `<b>${nome(c.ambulancia)}</b> trazendo ${pac(c.id)}`).join(" · ")
      : `<span class="muted">nenhuma ambulância a caminho</span>`;
    const ids = h.internados_ids || [], res = h.reservas_ids || [];
    const linhaPac = (ids.length ? `Internados: ${ids.map(pac).join(" ")}` : `<span class="muted">nenhum internado</span>`)
      + (res.length ? ` · Reservado: ${res.map(pac).join(" ")}` : "");
    const badge = livres === 0 ? `<span class="badge b-loc">Lotado</span>` : `<span class="badge">${livres} de ${h.total} livres</span>`;
    return `<div class="ent ${focoAgente === h.nome ? "sel" : ""}" data-ag="${h.nome}">
      <div class="l1"><i class="sw q" style="background:#fafafa"></i><span class="nm">${h.rotulo}</span>${badge}</div>
      <div class="act" title="${act}">${act}</div>
      <div class="hrow"><span class="hl">Chegando</span><span class="hv">${linhaCheg}</span></div>
      <div class="hrow"><span class="hl">Pacientes</span><span class="hv">${linhaPac}</span></div>
      <div class="leitos">${blocos}</div></div>`;
  }).join(""));
}
function renderChamados(d) {
  setHTML($("chamados"), "<tr><th>#</th><th>Gravidade</th><th>Ocorrência</th><th>Especialidade</th><th>Situação</th><th>Ambulância</th><th>Hospital</th><th>Tempo até a chegada</th></tr>" +
    d.chamados.map(c => `<tr class="clic" data-ch="${c.id}"><td class="tnum">${c.id}</td>
      <td><span class="dot" style="background:${COR_G[c.gravidade]}"></span>${NOME_G[c.gravidade]}</td>
      <td>${esc(c.texto)}</td><td>${ESPEC[c.especialidade] || c.especialidade}</td><td>${c.status}${c.preemptado ? " (desviado)" : ""}</td>
      <td>${c.ambulancia ? nome(c.ambulancia) : "–"}</td><td>${c.hospital ? nome(c.hospital) : "–"}</td>
      <td class="tnum">${c.chegada != null ? (c.chegada - c.aberto) + " min" : "–"}</td></tr>`).join(""));
  const sel = $("fChamado");
  for (const c of [...d.chamados].reverse()) if (![...sel.options].some(o => o.value == c.id))
    sel.add(new Option(`#${c.id} · ${NOME_G[c.gravidade]} · ${c.texto.slice(0, 32)}`, c.id));
}
function renderIndicadores(d) {
  const k = d.metricas;
  setHTML($("kpis"), [[k.total, "Chamados"], [k.concluidos, "Concluídos"], [fmt(k.espera_fila_media, " min"), "Espera média na fila"],
    [fmt(k.erro_eta_medio, " min"), "Erro médio da previsão de chegada"], [fmt(k.vermelho_com_usa_pct, "%"), "Graves atendidos por USA"],
    [k.vagas_zero, "Vagas zero"], [k.preempcoes, "Desvios para casos graves"],
    [k.mensagens - (k.mensagens_monitor || 0), "Mensagens entre agentes"], [k.mensagens_monitor ?? "–", "Avisos ao Monitor"]]
    .map(([v, t]) => `<div class="kpi"><div class="n tnum">${v}</div><div class="l">${t}</div></div>`).join(""));
  setHTML($("tabgrav"), "<tr><th>Gravidade</th><th>Meta de chegada</th><th>Atendidos</th><th>Tempo médio</th><th>Pior caso</th><th>Dentro da meta</th></tr>" +
    Object.entries(k.por_gravidade).map(([g, x]) => `<tr><td><span class="dot" style="background:${COR_G[g]}"></span>${NOME_G[g]}</td><td>até ${x.meta} min</td>
      <td class="tnum">${x.atendidos} de ${x.chamados}</td><td class="tnum">${fmt(x.resposta_media, " min")}</td><td class="tnum">${fmt(x.resposta_max, " min")}</td><td class="tnum">${fmt(x.dentro_meta_pct, "%")}</td></tr>`).join(""));
  $("msgsPerf").textContent = "Mensagens por performativa: " + Object.entries(k.mensagens_por_performativa || {}).map(([p, n]) => `${p} ${n}`).join(" · ");
}

// ======================================================= histórico
function categoria(x) {
  if (x.a) return x.a.tipo === "evento" ? "ambiente" : (x.a.agente === "triagem" ? "chamado" : "acao");
  return x.m.ont === "chamado" ? "chamado" : "negociacao";
}
function kv(c) {
  if (!c || typeof c !== "object") return "";
  return Object.entries(c).map(([k, v]) => {
    let t = typeof v === "object" ? JSON.stringify(v) : String(v);
    if (t.length > 140) t = t.slice(0, 139) + "…";
    return `<span><b>${esc(k)}</b> ${esc(t)}</span>`;
  }).join("");
}
// Frases do histórico: o que cada performativa significa, do ponto de vista de quem envia.
const FRASE = {
  "request": (m) => m.ont === "chamado" ? "pediu atendimento para um novo chamado" : m.ont === "missao" ? "pediu um leito para o paciente" : "pediu registro",
  "agree": (m) => m.ont === "chamado" ? "aceitou o chamado e colocou na fila" : m.ont === "leito" ? "aceitou receber o paciente (vaga zero)" : "confirmou o pedido",
  "refuse": (m) => `recusou${m.conteudo && m.conteudo.motivo ? `: ${m.conteudo.motivo}` : ""}`,
  "cfp": (m) => m.ont === "leito" ? "pediu propostas de leito" : "pediu propostas para atender o chamado",
  "propose": (m) => m.ont === "leito" ? `ofereceu leito (${m.conteudo?.livres ?? "?"} livres, distância ${m.conteudo?.distancia ?? "?"})`
                                       : `se ofereceu: chega em ${m.conteudo?.eta ?? "?"} min`,
  "accept-proposal": (m) => m.ont === "leito" ? "aceitou a oferta de leito" : "escolheu esta ambulância",
  "reject-proposal": () => "recusou a proposta",
  "inform": (m) => {
    const c = m.conteudo || {};
    if (m.ont === "registro") return "enviou a lista de serviços disponíveis";
    if (c.hospital) return `informou o hospital de destino: ${nome(c.hospital)}`;
    if (c.reservado) return "confirmou a reserva do leito";
    if (c.internado) return `confirmou a internação (alta prevista no minuto ${c.alta_prevista})`;
    if (c.entrega) return "avisou que entregou o paciente";
    if (c.situacao) return `informou a situação: ${String(c.situacao).replace("_", " ")}`;
    return "enviou uma informação";
  },
  "failure": (m) => `informou falha${m.conteudo?.motivo ? `: ${m.conteudo.motivo}` : ""}`,
  "subscribe": () => "assinou o aviso de novos serviços",
  "query-ref": () => "consultou os serviços",
};
function linhaHTML(x) {
  const id = x.m ? "m" + x.m.n : "a" + x.a.n, ab = abertas.has(id) ? "aberta" : "";
  if (x.a) {
    const a = x.a;
    const [cls, rot] = a.tipo === "sensor" ? (a.agente === "triagem" ? ["k-cha","Chamado"] : ["k-sen","Sensor"])
                     : a.tipo === "atuador" ? ["k-atu","Atuador"] : ["k-amb","Ambiente"];
    const quem = a.agente === "ambiente" ? `<span class="quem vazio-q">—</span>` : `<span class="quem">${esc(nome(a.agente))}</span>`;
    const ch = a.chamado != null && a.tipo !== "evento" ? `<span class="chip-ch">#${a.chamado}</span>` : "";
    return `<div class="linha" data-id="${id}"><span class="kind ${cls}">${rot}</span>${quem}<span class="quem para vazio-q">—</span>
      <span class="desc">${esc(a.texto)}${ch}</span></div>`;
  }
  const m = x.m, cor = COR_P[m.perf] || "#a1a1aa";
  let dir = "";
  if (focoAgente && m.para === focoAgente) dir = `<span class="dirb">recebeu</span>`;
  if (focoAgente && m.de === focoAgente) dir = `<span class="dirb">enviou</span>`;
  const kind = m.ont === "chamado" ? `<span class="kind k-cha">Chamado</span>` : `<span class="kind k-msg">Mensagem</span>`;
  const frase = (FRASE[m.perf] || (() => m.perf))(m);
  const ch = m.chamado != null ? `<span class="chip-ch">#${m.chamado}</span>` : "";
  return `<div class="linha clic ${ab}" data-id="${id}">${kind}<span class="quem">${esc(nome(m.de))}</span><span class="quem para">${esc(nome(m.para))}</span>
    <span class="desc">${dir}<span class="perf" style="color:${cor}">${m.perf.toUpperCase()}</span>${esc(frase)}${ch}</span>
    <div class="dados">${kv(m.conteudo)}</div></div>`;
}
let ordemFeed = "asc", feedSujo = true, ultimoFeed = "";
const marcarFeed = () => { feedSujo = true; };
function renderFeed() {
  if (!feedSujo) return; feedSujo = false;
  const t = verTick ?? Infinity, ag = focoAgente, ch = focoChamado;
  let itens = [];
  for (const m of hMsgs) if (m.tick <= t) itens.push({t: m.tick, ts: m.ts || m.n, m});
  for (const a of hAcoes) if (a.tick <= t) itens.push({t: a.tick, ts: a.ts || a.n, a});
  itens = itens.filter(x => cats[categoria(x)]);
  if (ag) itens = itens.filter(x => x.m ? (x.m.de === ag || x.m.para === ag) : x.a.agente === ag);
  if (ch) itens = itens.filter(x => String(x.m ? x.m.chamado : x.a.chamado) === ch);
  itens.sort((a, b) => a.t - b.t || a.ts - b.ts);
  if (ordemFeed === "desc") itens.reverse();
  $("hConta").textContent = `${itens.length} registro${itens.length === 1 ? "" : "s"}`;
  $("limpar").style.display = ag || ch ? "" : "none";
  // agrupa por minuto
  let html = "", minAtual = null;
  const porMin = {}; for (const x of itens) porMin[x.t] = (porMin[x.t] || 0) + 1;
  for (const x of itens) {
    if (x.t !== minAtual) { minAtual = x.t; html += `<div class="minuto">Minuto ${x.t}<span>${porMin[x.t]} registro${porMin[x.t] === 1 ? "" : "s"}</span></div>`; }
    html += linhaHTML(x);
  }
  if (!html) html = `<div class="vazio" style="padding:14px">${hMsgs.length ? "Nenhum registro com esses filtros." : "Nenhum registro ainda. Inicie a simulação."}</div>`;
  if (html === ultimoFeed) return;
  const box = $("feedBox"), noFim = box.scrollTop + box.clientHeight >= box.scrollHeight - 40, topo = box.scrollTop;
  $("feed").innerHTML = html; ultimoFeed = html;
  // ao vivo: em ordem cronológica acompanha o fim da lista, como um chat; senão mantém a posição
  if (ordemFeed === "asc" && noFim && verTick === null) box.scrollTop = box.scrollHeight; else box.scrollTop = topo;
}
$("hOrdem").onclick = e => { const b = e.target.closest("button"); if (!b) return; ordemFeed = b.dataset.o;
  $("hOrdem").querySelectorAll("button").forEach(x => x.classList.toggle("on", x === b)); marcarFeed(); renderFeed();
  $("feedBox").scrollTop = ordemFeed === "asc" ? 0 : 0; };
document.querySelectorAll(".tg[data-cat]").forEach(c => c.onclick = () => {
  cats[c.dataset.cat] = !cats[c.dataset.cat]; c.classList.toggle("off", !cats[c.dataset.cat]); marcarFeed(); renderFeed(); });
$("fAgente").onchange = e => { focoAgente = e.target.value; renderTudo(); };
$("fChamado").onchange = e => { focoChamado = e.target.value; renderTudo(); };
$("limpar").onclick = () => { focoAgente = focoChamado = ""; $("fAgente").value = $("fChamado").value = ""; renderTudo(); };
function atualizaSelAgentes() {
  const sel = $("fAgente"), todos = new Set([...hMsgs.flatMap(m => [m.de, m.para]), ...hAcoes.map(a => a.agente)]);
  for (const a of [...todos].sort()) if (!["monitor", "ambiente"].includes(a) && ![...sel.options].some(o => o.value === a)) sel.add(new Option(nome(a), a));
}
let buscando = false;
async function buscarHistorico() {
  if (!simulando || buscando) return;          // uma busca por vez: evita registros duplicados
  buscando = true;
  try {
    const r = await (await fetch(`/api/historico?dm=${hDm}&da=${hDa}`)).json();
    const novasM = (r.mensagens || []).filter(m => m.n > hDm), novasA = (r.acoes || []).filter(a => a.n > hDa);
    if (novasM.length && verTick === null) enfileirarPulsos(novasM);
    if (novasM.length) { hMsgs.push(...novasM); hDm = Math.max(hDm, ...novasM.map(m => m.n)); marcarFeed(); }
    if (novasA.length) { hAcoes.push(...novasA); hDa = Math.max(hDa, ...novasA.map(a => a.n)); marcarFeed(); }
    atualizaSelAgentes();
  } catch (e) {} finally { buscando = false; }
  renderFeed();
}

// ======================================================= aba agentes
const AGENTES = [
 {id:"triagem", cor:"#60a5fa", nome:"Triagem", qtd:"1 agente", tipo:"Reativo simples (regras condição → ação)",
  resumo:"Atendente da central 192. Ouve cada ligação e transforma o relato em um chamado classificado.",
  objetivo:"Classificar toda ligação por gravidade e especialidade, sem deixar ninguém esperando na linha.",
  prioridades:["Gravidade inspirada no Protocolo de Manchester: grave, moderada ou leve", "Na dúvida, classifica como moderada (lado seguro)",
               "Especialidade por palavras-chave: cardiologia, trauma ou clínica geral"],
  sensores:["Linha telefônica (fila de ligações)"], atuadores:["Envio de mensagens"],
  comps:[["OuvirLinha","Periodic","atende a próxima ligação a cada meio minuto e aplica as regras"],
         ["ReceberRespostas","Cyclic","recebe a confirmação (AGREE) do Regulador"]],
  recebe:"AGREE do Regulador", envia:"REQUEST ao Regulador com o novo chamado"},
 {id:"regulador", cor:"#facc15", nome:"Regulador", qtd:"1 agente · coordenador", tipo:"Baseado em utilidade",
  resumo:"Médico regulador. Decide qual ambulância atende cada chamado e garante um leito para o paciente.",
  objetivo:"Dar ambulância e leito a todo chamado, atendendo primeiro os mais graves, com o menor custo.",
  prioridades:["Fila de prioridade: grave → moderada → leve; em empate, quem ligou antes",
               "Custo = tempo de chegada + 5 min se enviar USB a caso grave + 4 min se usar USA em caso leve + 3 min se desviar uma ambulância",
               "Caso grave pode desviar uma ambulância que ia para um caso leve",
               "Sem leito em nenhum hospital: aciona a vaga zero (hospital apto mais próximo é obrigado a receber)"],
  sensores:["Nenhum sensor físico: conhece o mundo apenas pelas mensagens"], atuadores:["Envio de mensagens (CFP, ACCEPT, REJECT, INFORM)"],
  comps:[["AssinarDF","OneShot","assina o DF para saber quando ambulâncias e hospitais entram no sistema"],
         ["AtualizarDiretorio","Cyclic","mantém a lista de ambulâncias e hospitais disponíveis"],
         ["ReceberChamados","Cyclic","aceita o pedido da Triagem e coloca na fila de prioridade"],
         ["Despacho","Cyclic","Contract Net com as ambulâncias; escolhe a proposta de menor custo"],
         ["AcompanharMissoes","Cyclic","acompanha cada missão e inicia a busca de leito"],
         ["AlocarLeito","OneShot","Contract Net com os hospitais ou vaga zero"]],
  recebe:"REQUEST da Triagem · PROPOSE e REFUSE das ambulâncias e hospitais · INFORM de andamento · INFORM do DF",
  envia:"AGREE à Triagem · CFP, ACCEPT e REJECT às ambulâncias e hospitais · INFORM com o hospital de destino"},
 {id:"ambulancia", foco:"usa1", cor:"#3b82f6", nome:"Ambulância (USA e USB)", qtd:"4 + 1 de reforço (6 + 1 na cidade grande)", tipo:"Baseado em objetivos (máquina de estados)",
  resumo:"Cada ambulância é um agente. A USA tem médico a bordo (suporte avançado); a USB é de suporte básico.",
  objetivo:"Chegar rápido à vítima, atender no local, levar ao hospital indicado e voltar à base.",
  prioridades:["Só faz proposta se estiver livre ou voltando à base", "Estima o tempo de chegada considerando o trânsito que enxerga",
               "Aceita ser desviada de um caso leve para um grave, se o Regulador permitir", "Escolhe o caminho menos congestionado"],
  sensores:["GPS (posição própria)", "Trânsito local (raio de 2 quadras)"],
  atuadores:["Mover-se", "Sinalizar estado", "Embarcar vítima", "Desembarcar vítima", "Envio de mensagens"],
  comps:[["Registrar","OneShot","anuncia no DF o serviço de ambulância"],
         ["ResponderCFP","Cyclic","responde aos pedidos de proposta com PROPOSE (tempo estimado) ou REFUSE"],
         ["ReceberOrdens","Cyclic","recebe do Regulador o hospital de destino"],
         ["CicloMissao","FSM","Disponível → A caminho → No local → Aguardando leito → Transportando → Disponível"]],
  recebe:"CFP, ACCEPT, REJECT e INFORM (hospital de destino) do Regulador",
  envia:"PROPOSE, REFUSE e INFORM ao Regulador · pedido de leito · aviso de entrega ao Hospital"},
 {id:"hospital", foco:"hosp_central", cor:"#fafafa", nome:"Hospital", qtd:"3 agentes (4 na cidade grande)", tipo:"Reativo baseado em modelo",
  resumo:"Cada hospital controla os próprios leitos e decide se pode receber o paciente.",
  objetivo:"Receber pacientes compatíveis com suas especialidades sem ultrapassar a capacidade.",
  prioridades:["Recusa se não tiver a especialidade necessária", "Recusa se estiver lotado", "Na vaga zero é obrigado a aceitar, mesmo lotado"],
  sensores:["Ocupação dos próprios leitos (internados e reservas)"],
  atuadores:["Reservar leito", "Internar paciente", "Dar alta", "Envio de mensagens"],
  comps:[["Registrar","OneShot","anuncia no DF o serviço de hospital"],
         ["ResponderLeito","Cyclic","responde aos pedidos de leito com PROPOSE (leitos livres) ou REFUSE"],
         ["ReceberPacientes","Cyclic","interna o paciente quando a ambulância faz a entrega"],
         ["Altas","Periodic","a cada minuto dá alta a quem cumpriu a internação e libera o leito"]],
  recebe:"CFP, ACCEPT e REQUEST (vaga zero) do Regulador · aviso de entrega da Ambulância",
  envia:"PROPOSE, REFUSE, INFORM (leito reservado) e AGREE (vaga zero) ao Regulador"},
 {id:"df", cor:"#8b5cf6", nome:"DF — páginas amarelas", qtd:"1 agente", tipo:"Reativo",
  resumo:"Catálogo de serviços, como o DF do JADE. Nenhum agente precisa conhecer endereços fixos.",
  objetivo:"Permitir que os agentes se encontrem, inclusive os que entram no meio da simulação.",
  prioridades:["Avisar na hora quem assinou quando um serviço muda (por exemplo, a ambulância de reforço)"],
  sensores:["Nenhum: apenas mensagens"], atuadores:["Envio de mensagens"],
  comps:[["Atender","Cyclic","registra serviços, responde consultas e avisa os assinantes"]],
  recebe:"REQUEST de registro (ambulâncias e hospitais) · SUBSCRIBE do Regulador", envia:"AGREE · INFORM com a lista de provedores"},
 {id:"monitor", cor:"#22c55e", nome:"Monitor", qtd:"1 agente", tipo:"Observador",
  resumo:"Observa o sistema sem interferir. Mede o desempenho e publica este painel.",
  objetivo:"Medir tempos de resposta, metas atingidas, filas e mensagens trocadas.",
  prioridades:["Nunca toma decisões: apenas observa e mede"],
  sensores:["Avisos de monitoramento enviados pelos agentes"], atuadores:["Painel web", "Relatório final (JSON)"],
  comps:[["Coletar","Cyclic","recebe os avisos de monitoramento e atualiza os indicadores"]],
  recebe:"INFORM de monitoramento de todos os agentes", envia:"Nada: apenas publica o painel"},
];
const PROPS_AMB = [["Parcialmente observável","cada ambulância vê o trânsito só a 2 quadras; o Regulador não vê nada diretamente"],
  ["Estocástico","ligações e trânsito são aleatórios"], ["Sequencial","cada decisão afeta as seguintes (ambulância ocupada, leito reservado)"],
  ["Dinâmico","o mundo muda enquanto os agentes decidem"], ["Discreto","grade de quadras e tempo em minutos"],
  ["Multiagente cooperativo","todos trabalham pelo mesmo objetivo"]];
function contaMsgs(ag) {
  const eh = n => ag.id === "ambulancia" ? /^us[ab]\d/.test(n) : ag.id === "hospital" ? n.startsWith("hosp_") : n === ag.id;
  let rec = 0, env = 0, acoes = 0;
  for (const m of hMsgs) { if (eh(m.para)) rec++; if (eh(m.de)) env++; }
  for (const a of hAcoes) if (eh(a.agente)) acoes++;
  return {rec, env, acoes};
}
function renderAgentes() {
  if (!$("aba-ags").classList.contains("sel")) return;
  const no = (id, txt, cor) => `<span class="no" data-ag="${id}"><i style="background:${cor}"></i>${txt}</span>`;
  const ar = t => `<span class="ar">${t}<br>⟷</span>`;
  const fl = `${no("triagem","Triagem","#60a5fa")}${ar("REQUEST")}${no("regulador","Regulador","#facc15")}${ar("Contract Net")}
    ${no("usa1","Ambulâncias","#3b82f6")}${ar("entrega")}${no("hosp_central","Hospitais","#fafafa")}
    <span class="rod">O Regulador também negocia leitos com os Hospitais (Contract Net). Todos se registram no ${no("df","DF","#8b5cf6")} e avisam o ${no("monitor","Monitor","#22c55e")}.</span>`;
  if ($("fluxo").dataset.h !== fl) { $("fluxo").innerHTML = fl; $("fluxo").dataset.h = fl; }
  const lst = a => `<ul>${a.map(x => `<li>${x}</li>`).join("")}</ul>`;
  const html = AGENTES.map(a => {
    const c = contaMsgs(a);
    return `<div class="ag">
      <div class="cab"><i style="background:${a.cor}"></i><div><h3>${a.nome}</h3><div class="tipo">${a.qtd} · ${a.tipo}</div></div>
        <div class="vivo">Nesta execução<br><b>${c.rec}</b> recebidas · <b>${c.env}</b> enviadas<br><b>${c.acoes}</b> ações</div></div>
      <div class="resumo">${a.resumo}</div>
      <div class="sec"><div class="tit">Objetivo</div><p>${a.objetivo}</p></div>
      <div class="sec"><div class="tit">Prioridades</div>${lst(a.prioridades)}</div>
      <div class="sec"><div class="tit">Sensores e atuadores</div><div class="tags">
        ${a.sensores.map(x => `<span class="tag sen">Sensor · ${x}</span>`).join("")}${a.atuadores.map(x => `<span class="tag atu">Atuador · ${x}</span>`).join("")}</div></div>
      <div class="sec"><div class="tit">Comportamentos</div><ul>${a.comps.map(([n,t,d]) => `<li><b>${n}</b> <span class="tag k">${t}</span> ${d}</li>`).join("")}</ul></div>
      <div class="sec"><div class="tit">Comunicação FIPA-ACL</div><div class="com"><div><b>Recebe</b>${a.recebe}</div><div><b>Envia</b>${a.envia}</div></div></div>
      <button class="btn sm" data-ag="${a.foco || a.id}">Ver no histórico</button></div>`;
  }).join("") + `<div class="ag">
      <div class="cab"><i style="background:#a1a1aa"></i><div><h3>Ambiente — a cidade</h3><div class="tipo">Grade 20×20 ou 30×30 · 1 passo = 1 minuto</div></div></div>
      <div class="resumo">Onde os agentes atuam: ruas, trânsito, vítimas e hospitais. Eventos fixos: acidente com 3 vítimas no minuto 35 e ambulância de reforço no minuto 70.</div>
      <div class="sec"><div class="tit">Propriedades</div><ul>${PROPS_AMB.map(([p,d]) => `<li><b>${p}</b> — ${d}</li>`).join("")}</ul></div></div>`;
  if ($("ags").dataset.h !== html) { $("ags").innerHTML = html; $("ags").dataset.h = html; }
}

// ======================================================= abas e cliques
document.querySelectorAll(".tab").forEach(a => a.onclick = () => abrirAba(a.dataset.aba));
function abrirAba(n) {
  document.querySelectorAll(".tab").forEach(x => x.classList.toggle("sel", x.dataset.aba === n));
  document.querySelectorAll(".aba-c").forEach(x => x.classList.toggle("sel", x.id === "aba-" + n));
  renderAgentes();
}
document.body.addEventListener("click", e => {
  const ag = e.target.closest("[data-ag]"), ch = e.target.closest("[data-ch]"), ln = e.target.closest(".linha");
  if (ag) { focoAgente = focoAgente === ag.dataset.ag ? "" : ag.dataset.ag; focoChamado = "";
    atualizaSelAgentes(); $("fAgente").value = focoAgente; $("fChamado").value = ""; abrirAba("hist"); renderTudo();
    if (!ag.closest(".lateral")) document.querySelector(".central").scrollIntoView({behavior: "smooth"}); }
  else if (ch) { focoChamado = ch.dataset.ch; focoAgente = ""; $("fChamado").value = focoChamado; $("fAgente").value = "";
    abrirAba("hist"); renderTudo(); document.querySelector(".central").scrollIntoView({behavior: "smooth"}); }
  else if (ln && ln.classList.contains("clic")) { const id = ln.dataset.id; abertas.has(id) ? abertas.delete(id) : abertas.add(id); ln.classList.toggle("aberta"); ultimoFeed = ""; }
});

// ======================================================= estado, linha do tempo e controles
function renderTudo() {
  if (focoAgente !== renderTudo.ag || focoChamado !== renderTudo.ch || verTick !== renderTudo.vt) {
    renderTudo.ag = focoAgente; renderTudo.ch = focoChamado; renderTudo.vt = verTick; marcarFeed(); }
  const d = estadoAtual();
  if (d && d.mundo) { renderQuadro(d); renderLateral(d); if (d.metricas) { renderChamados(d); renderIndicadores(d); } }
  const ticks = Object.keys(hist).map(Number), max = ticks.length ? Math.max(...ticks) : 0;
  $("linha").max = max; $("linha").value = verTick ?? max;
  $("tempoTxt").textContent = verTick !== null ? `Revendo o minuto ${verTick} de ${max}` : (max ? "Ao vivo" : "—");
  let b = "pronto";
  if (verTick !== null) b = "passado";
  else if (simulando && ctrl.pausado) b = "pausado";
  else if (simulando && ctrl.fase !== "finalizado") b = "rodando";
  else if (atual) b = "finalizado";
  $("status").className = "status " + b;
  $("statusTxt").textContent = {pronto:"Pronto", passado:"Revendo o passado", pausado:"Pausado", rodando:"Em execução", finalizado:"Concluído"}[b];
  $("bPausa").disabled = !simulando || ctrl.fase === "finalizado";
  $("bPausa").textContent = ctrl.pausado ? "Continuar" : "Pausar";
  $("bParar").disabled = !simulando || ctrl.fase === "finalizado";
  $("bAoVivo").disabled = verTick === null;
  for (const id of ["bVoltar10", "bVoltar1", "bAvancar1"]) $(id).disabled = !max;
  const podeLigar = simulando && ctrl.fase !== "finalizado" && verTick === null;
  $("bLigar").disabled = !podeLigar || $("ligTexto").value.trim().length < 3;
  $("ligTexto").disabled = !podeLigar; $("bLigLocal").disabled = !podeLigar;
  if (!podeLigar && escolhendoLocal) { escolhendoLocal = false; $("bLigLocal").textContent = "Local: sorteado"; }
  $("bRodar").disabled = $("bRecomecar").disabled = cmpRodando;
  renderFeed(); renderAgentes();
}
function irPara(t) {
  const ticks = Object.keys(hist).map(Number);
  if (!ticks.length) return;
  const max = Math.max(...ticks);
  t = Math.max(Math.min(...ticks), Math.min(max, t));
  while (!hist[t] && t < max) t++;
  verTick = (t >= max && !(simulando && ctrl.pausado)) ? null : t;
  if (verTick !== null && simulando && !ctrl.pausado) controle({acao: "pausar"});
  renderTudo();
}
$("linha").oninput = e => irPara(+e.target.value);
$("bVoltar10").onclick = () => irPara((verTick ?? ultimoTick) - 10);
$("bVoltar1").onclick = () => irPara((verTick ?? ultimoTick) - 1);
$("bAvancar1").onclick = () => irPara((verTick ?? ultimoTick) + 1);
$("bAoVivo").onclick = () => { verTick = null; if (simulando && ctrl.pausado) controle({acao: "continuar"}); renderTudo(); };
$("bConfig").onclick = () => $("config").classList.toggle("aberto");
$("cidade").onchange = () => { if (!simulando) { atual = null; hist = {}; carregarPrevia(); } };
$("duracao").onchange = () => { if (previa) previa.duracao = +$("duracao").value; if (!simulando) renderTudo(); };

function renderVel() {
  $("vel").innerHTML = VELS.map(([r], i) => `<button class="${i === velIdx ? "on" : ""}" data-v="${i}">${r}</button>`).join("");
}
$("vel").onclick = e => { const b = e.target.closest("button"); if (!b) return; velIdx = +b.dataset.v; renderVel();
  if (simulando) controle({tick_seg: VELS[velIdx][1]}); };
renderVel();

async function controle(corpo) {
  try { const r = await (await fetch("/api/controle", {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(corpo)})).json();
        if (r.pausado !== undefined) { ctrl.pausado = r.pausado; ctrl.tick_seg = r.tick_seg; } } catch (e) {}
  renderTudo();
}
async function rodar() {
  hist = {}; ultimoTick = -1; verTick = null; atual = null; anim = {}; abertas.clear();
  hMsgs = []; hAcoes = []; hDm = 0; hDa = 0; focoAgente = focoChamado = ""; ultimoFeed = ""; marcarFeed();
  $("fAgente").innerHTML = '<option value="">Todos</option>'; $("fChamado").innerHTML = '<option value="">Todos</option>';
  $("config").classList.remove("aberto");
  $("overlay").className = "overlay"; $("overlay").dataset.fim = "";
  $("overlay").innerHTML = "<h3>Iniciando agentes…</h3><p>Ligando o servidor de mensagens e registrando os agentes no DF.</p>";
  await fetch("/api/rodar", {method: "POST", headers: {"Content-Type": "application/json"},
    body: JSON.stringify({tick: VELS[velIdx][1], estrategia: $("estrategia").value, seed: +$("seed").value,
                          duracao: +$("duracao").value, cidade: $("cidade").value})});
  simulando = true; localLig = null; $("ligMsg").textContent = ""; renderTudo();
}
$("bRodar").onclick = rodar;
$("bRecomecar").onclick = rodar;
$("bPausa").onclick = () => controle({acao: ctrl.pausado ? "continuar" : "pausar"});
$("bParar").onclick = async () => { await fetch("/api/parar", {method: "POST"}); simulando = false; renderTudo(); };

let nPoll = 0;
async function atualizar() {
  let d; try { d = await (await fetch("/api/estado")).json(); } catch (e) { return; }
  simulando = !!d.simulando;
  if (d.ocioso) { renderTudo(); return; }
  atual = d; ctrl = d.controle || {};
  hist[d.mundo.tick] = d; ultimoTick = Math.max(ultimoTick, d.mundo.tick);
  if (ctrl.fase === "finalizado" || !simulando) {
    const k = d.metricas, pg = k.por_gravidade;
    if ($("overlay").dataset.fim !== "1" && verTick === null) {
      $("overlay").className = "overlay"; $("overlay").dataset.fim = "1";
      $("overlay").innerHTML = `<h3>Simulação concluída</h3>
        <p>${k.total} chamados · ${k.concluidos} concluídos · ${k.mensagens - (k.mensagens_monitor || 0)} mensagens trocadas entre os agentes.</p>
        <p>Dentro da meta de chegada: graves ${fmt(pg.vermelho.dentro_meta_pct, "%")} · moderados ${fmt(pg.amarelo.dentro_meta_pct, "%")} · leves ${fmt(pg.verde.dentro_meta_pct, "%")}.</p>
        <p>Use a linha do tempo para rever qualquer minuto.</p>
        <div class="row"><button class="btn" onclick="this.closest('.overlay').className='overlay oculto'">Ver mapa</button>
        <button class="btn primary" onclick="rodar()">Reiniciar simulação</button></div>`;
    }
  } else if (d.mundo.tick > 0 || ctrl.fase === "rodando") { $("overlay").className = "overlay oculto"; }
  if (verTick === null) renderTudo(); else $("linha").max = ultimoTick;
  if (++nPoll % 3 === 0) buscarHistorico();
}
setInterval(atualizar, 200); atualizar(); carregarPrevia();


// ======================================================= mensagens viajando no mapa
// Cada mensagem ACL vira um ponto que sai de quem enviou e chega em quem recebeu.
// Regulador e Triagem não têm lugar na cidade: ficam na "Central 192", no canto do mapa.

const CENTRAL = new Set(["regulador", "triagem"]);
const PULSO_MS = 1100;
function enfileirarPulsos(msgs) {
  if (!animMsgs) return;
  const agora = performance.now();
  const ordem = [...msgs].sort((a, b) => a.n - b.n).slice(-40);        // no máximo 40 por busca
  ordem.forEach((m, i) => pulsos.push({de: m.de, para: m.para, perf: m.perf, t0: agora + i * 45}));
  if (pulsos.length > 120) pulsos = pulsos.slice(-120);
}
function posCentral(m) { return {x: 0.15, y: 0.15}; }
function posAgente(nomeAg, m) {
  if (CENTRAL.has(nomeAg)) return posCentral(m);
  const a = anim[nomeAg]; if (a) return {x: a.x, y: a.y};
  const v = (m.veiculos || []).find(v => v.nome === nomeAg); if (v) return {x: v.pos[0], y: v.pos[1]};
  const h = (m.hospitais || []).find(h => h.nome === nomeAg); if (h) return {x: h.pos[0], y: h.pos[1]};
  return null;
}
function desenharPulsos(m, t) {
  const s = cv.width / m.largura;
  if (simulando || atual) {                       // marcador da Central 192
    const c = posCentral(m), cx = c.x * s + s / 2, cy = c.y * s + s / 2;
    ctx.fillStyle = "rgba(9,9,11,.9)"; ctx.strokeStyle = "#facc15"; ctx.lineWidth = 1.5;
    ctx.beginPath(); ctx.roundRect(cx - s * .45, cy - s * .45, s * .9, s * .9, 5); ctx.fill(); ctx.stroke();
    ctx.fillStyle = "#facc15"; ctx.font = `700 ${Math.max(8, Math.round(s * .3))}px Inter, "Segoe UI", sans-serif`;
    ctx.textAlign = "center"; ctx.fillText("192", cx, cy + s * .11); ctx.textAlign = "left";
    alvos.push({x: cx - s * .45, y: cy - s * .45, w: s * .9, h: s * .9, tipo: "central", ref: "regulador"});
  }
  if (!animMsgs || verTick !== null) { pulsos = []; return; }
  const vel = Math.max(0.35, Math.min(1.6, (ctrl.tick_seg || 0.5) / 0.5));   // acompanha a velocidade escolhida
  const dur = PULSO_MS * vel;
  pulsos = pulsos.filter(p => t - p.t0 < dur);
  for (const p of pulsos) {
    const k = (t - p.t0) / dur; if (k < 0) continue;
    const a = posAgente(p.de, m), b = posAgente(p.para, m); if (!a || !b) continue;
    const ax = a.x * s + s / 2, ay = a.y * s + s / 2, bx = b.x * s + s / 2, by = b.y * s + s / 2;
    const e = k < .5 ? 2 * k * k : 1 - Math.pow(-2 * k + 2, 2) / 2;          // suaviza início e fim
    const x = ax + (bx - ax) * e, y = ay + (by - ay) * e, cor = COR_P[p.perf] || "#a1a1aa";
    ctx.globalAlpha = 0.18 * (1 - k); ctx.strokeStyle = cor; ctx.lineWidth = 1;
    ctx.beginPath(); ctx.moveTo(ax, ay); ctx.lineTo(bx, by); ctx.stroke();
    ctx.globalAlpha = 1 - k * 0.3; ctx.fillStyle = cor;
    ctx.beginPath(); ctx.arc(x, y, Math.max(2.5, s * 0.11), 0, Math.PI * 2); ctx.fill();
    ctx.globalAlpha = 1;
  }
}
$("bMsgs").onclick = () => { animMsgs = !animMsgs; pulsos = [];
  $("bMsgs").textContent = "Mensagens no mapa: " + (animMsgs ? "ligadas" : "desligadas"); };

// ======================================================= ligação feita pelo painel

$("ligTexto").oninput = () => renderTudo();
$("ligTexto").onkeydown = e => { if (e.key === "Enter" && !$("bLigar").disabled) ligar(); };
$("bLigLocal").onclick = () => {
  if (localLig && !escolhendoLocal) { localLig = null; $("bLigLocal").textContent = "Local: sorteado"; return; }
  escolhendoLocal = !escolhendoLocal;
  $("bLigLocal").textContent = escolhendoLocal ? "Clique no mapa…" : "Local: sorteado";
};
function escolherLocal() {
  const d = estadoAtual(); if (!d || !d.mundo || !mouse) return;
  const s = cv.width / d.mundo.largura;
  localLig = [Math.floor(mouse.x / s), Math.floor(mouse.y / s)];
  escolhendoLocal = false; cv.classList.remove("mira");
  $("bLigLocal").textContent = `Local: quadra ${localLig[0]}, ${localLig[1]} (limpar)`;
}
function desenharLocalLig(m) {
  if (!localLig || verTick !== null) return;
  const s = cv.width / m.largura, cx = localLig[0] * s + s / 2, cy = localLig[1] * s + s / 2;
  ctx.strokeStyle = "#fafafa"; ctx.lineWidth = 1.5; ctx.setLineDash([3, 3]);
  ctx.beginPath(); ctx.arc(cx, cy, s * .42, 0, Math.PI * 2); ctx.stroke(); ctx.setLineDash([]);
}
async function ligar() {
  const texto = $("ligTexto").value.trim(); if (texto.length < 3) return;
  $("bLigar").disabled = true; $("ligMsg").className = "lig-msg"; $("ligMsg").textContent = "Ligando…";
  try {
    const r = await fetch("/api/ligacao", {method: "POST", headers: {"Content-Type": "application/json"},
                                          body: JSON.stringify({texto, pos: localLig})});
    const j = await r.json();
    if (!j.ok) throw new Error(j.erro || "Não foi possível fazer a ligação.");
    $("ligTexto").value = ""; localLig = null; $("bLigLocal").textContent = "Local: sorteado";
    $("ligMsg").className = "lig-msg ok";
    $("ligMsg").innerHTML = `Chamado <b>#${j.id}</b> na linha. <a href="#" data-ver="${j.id}">Acompanhar no histórico</a>`;
  } catch (e) { $("ligMsg").className = "lig-msg erro"; $("ligMsg").textContent = e.message; }
  renderTudo();
}
$("bLigar").onclick = ligar;
$("ligMsg").onclick = e => { const a = e.target.closest("[data-ver]"); if (!a) return; e.preventDefault();
  focoChamado = a.dataset.ver; focoAgente = ""; abrirAba("hist");
  setTimeout(() => { $("fChamado").value = focoChamado; renderTudo(); }, 50);
  document.querySelector(".central").scrollIntoView({behavior: "smooth"}); };

// ======================================================= comparar estratégias

const CMP_LINHAS = [
  ["Graves atendidos dentro da meta", m => m.por_gravidade.vermelho.dentro_meta_pct, "%", "maior"],
  ["Graves atendidos por USA (com médico)", m => m.vermelho_com_usa_pct, "%", "maior"],
  ["Tempo médio até a vítima: graves", m => m.por_gravidade.vermelho.resposta_media, " min", "menor"],
  ["Tempo médio até a vítima: moderados", m => m.por_gravidade.amarelo.resposta_media, " min", "menor"],
  ["Tempo médio até a vítima: leves", m => m.por_gravidade.verde.resposta_media, " min", "menor"],
  ["Espera média na fila do regulador", m => m.espera_fila_media, " min", "menor"],
  ["Chamados concluídos", m => m.concluidos, "", "maior"],
  ["Renegociações (ambulância desviada para um grave)", m => m.preempcoes, "", "info"],
];
const mediaDe = v => { v = v.filter(x => x !== null && x !== undefined); return v.length ? Math.round(10 * v.reduce((a, b) => a + b, 0) / v.length) / 10 : null; };
// quem foi melhor num indicador: "u", "s" ou "" (empate: diferença menor que 5%)
function vencedor(a, b, melhor) {
  if (a === null || b === null || melhor === "info") return "";
  if (Math.abs(a - b) <= 0.05 * Math.max(Math.abs(a), Math.abs(b), 1)) return "";
  return (melhor === "maior") === (b > a) ? "u" : "s";
}
async function comparar() {
  const seeds = $("cmpSeeds").value.split(/[ ,;]+/).map(Number).filter(n => Number.isInteger(n)).slice(0, 5);
  if (!seeds.length) { $("cmpInfo").textContent = "Informe pelo menos uma semente."; return; }
  if (simulando && !confirm("A simulação em andamento será encerrada para rodar a comparação. Continuar?")) return;
  await fetch("/api/comparar", {method: "POST", headers: {"Content-Type": "application/json"},
    body: JSON.stringify({seeds, duracao: +$("duracao").value, cidade: $("cidade").value})});
  simulando = false; acompanharComparacao();
}
async function acompanharComparacao() {
  let c; try { c = await (await fetch("/api/comparar")).json(); } catch (e) { return; }
  cmpRodando = c.fase === "rodando";
  $("bComparar").disabled = cmpRodando;
  $("cmpProg").style.display = cmpRodando ? "block" : "none";
  if (cmpRodando) {
    $("cmpBar").style.width = Math.round(100 * (c.feitos || 0) / (c.total || 1)) + "%";
    $("cmpInfo").textContent = `Execução ${Math.min((c.feitos || 0) + 1, c.total)} de ${c.total} · ${c.atual || ""}`;
    clearTimeout(cmpTimer); cmpTimer = setTimeout(acompanharComparacao, 700);
  } else if (c.fase === "pronta") { $("cmpInfo").textContent = ""; renderComparacao(c); }
  else if (c.fase === "erro") { $("cmpInfo").textContent = "A comparação falhou: " + c.erro; }
  renderTudo();
}
function renderComparacao(c) {
  const r = c.resultado, n = c.seeds.length;
  const linhas = CMP_LINHAS.map(([rot, f, un, melhor]) => {
    const a = mediaDe(r.simples.map(f)), b = mediaDe(r.utilidade.map(f));
    const max = Math.max(a || 0, b || 0, un === "%" ? 100 : 0) || 1;
    const vence = vencedor(a, b, melhor);
    const barra = (v, cls, ganhou) => `<div class="cb-l"><span class="cb-n">${cls === "s" ? "Simples" : "Utilidade"}</span>
      <div class="cb-t"><div class="cb-b ${cls}${ganhou ? " vence" : ""}" style="width:${v === null ? 0 : Math.max(2, 100 * v / max)}%"></div></div>
      <span class="cb-v tnum">${v === null ? "—" : String(v).replace(".", ",") + un}</span></div>`;
    return `<div class="cb"><div class="cb-h">${rot}${melhor === "info" ? "" : `<span class="muted"> · ${melhor === "maior" ? "maior é melhor" : "menor é melhor"}</span>`}</div>
      ${barra(a, "s", vence === "s")}${barra(b, "u", vence === "u")}</div>`;
  }).join("");
  const ganhos = CMP_LINHAS.filter(l => l[3] !== "info").map(([, f, , melhor]) => {
    const a = mediaDe(r.simples.map(f)), b = mediaDe(r.utilidade.map(f));
    return vencedor(a, b, melhor); });
  const u = ganhos.filter(x => x === "u").length, s = ganhos.filter(x => x === "s").length;
  $("cmpRes").innerHTML = `<p class="cmp-resumo">Média de ${n} execuç${n > 1 ? "ões" : "ão"} por estratégia (sementes ${c.seeds.join(", ")} · ${c.duracao} min · cidade ${c.cidade === "grande" ? "grande" : "padrão"}).
    A estratégia <b>utilidade</b> foi melhor em <b>${u}</b> de ${ganhos.length} indicadores, a <b>simples</b> em <b>${s}</b>
    e houve empate (diferença menor que 5%) em <b>${ganhos.length - u - s}</b>. Barra verde = melhor resultado.</p>
    <div class="cmp-grid">${linhas}</div>`;
}
$("bComparar").onclick = comparar;
acompanharComparacao();
