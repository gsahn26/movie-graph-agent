"""3D 행성계 보기. 검색한 대상이 항성, 1단계는 공전 궤도의 행성, 2·3단계는 그 둘레의 위성이다.

외부 라이브러리 없이 canvas 에 직접 그린다.
"""
import json

from theme import COLORS, RELS, TYPES

PAGE = """<!doctype html><meta charset="utf-8"><style>
html,body{margin:0;background:transparent;font-family:system-ui,sans-serif;color:#dbeafe}
#wrap{position:relative;height:__H__px;border:1px solid #1e3a5f;border-radius:14px;overflow:hidden;box-sizing:border-box;
 background:radial-gradient(circle at 50% 50%,#121c45 0,#080c1d 45%,#020309 100%)}
canvas{display:block;width:100%;height:100%;cursor:grab;touch-action:none}
.box{position:absolute;background:#0a1124d9;border:1px solid #22d3ee55;border-radius:10px;padding:7px 11px;font-size:13px}
#legend{left:12px;top:12px;display:flex;gap:12px;flex-wrap:wrap;max-width:60%}
#legend i{display:inline-block;width:10px;height:10px;border-radius:50%;margin-right:5px}
#tools{right:12px;top:12px;display:flex;gap:6px;padding:5px}
#tools button{background:#0d1a36;color:#dbeafe;border:1px solid #22d3ee55;border-radius:7px;padding:4px 10px;cursor:pointer}
#info{left:12px;bottom:12px;max-width:min(460px,80%);max-height:40%;overflow:auto;line-height:1.6}
#info b{color:#22d3ee;font-size:15px}
</style>
<div id="wrap"><canvas id="c"></canvas><div id="legend" class="box"></div>
<div id="tools" class="box"><button id="play">⏸ 정지</button><button id="in">＋</button><button id="out">－</button>
<button id="reset">⟲ 처음</button></div>
<div id="info" class="box">끌어서 돌리고, 휠로 확대하고, 행성을 누르면 연결이 보입니다.</div></div>
<script>
const D = __DATA__;
const cv = document.getElementById("c"), g = cv.getContext("2d"), info = document.getElementById("info");
const byId = Object.fromEntries(D.nodes.map(n => [n.id, n]));
const links = Object.fromEntries(D.nodes.map(n => [n.id, new Set()]));
D.edges.forEach(e => { links[e.from].add(e.to); links[e.to].add(e.from); });

// 검색한 대상에서 가까운 순서로 부모를 정해 행성계를 만든다.
const root = byId[D.center] ? D.center : D.nodes[0].id;
const level = {[root]: 0}, parent = {}, kids = {}, order = [root];
for (let i = 0; i < order.length; i++) {
  const p = order[i];
  links[p].forEach(c => {
    if (!(c in level)) { level[c] = level[p] + 1; parent[c] = p; (kids[p] ||= []).push(c); order.push(c); }
  });
}
D.nodes.forEach(n => { if (!(n.id in level)) { level[n.id] = 1; parent[n.id] = root; (kids[root] ||= []).push(n.id); order.push(n.id); } });

const orbit = {}, rings = [];
const first = kids[root] || [], ringCount = Math.max(1, Math.ceil(first.length / 13));
for (let k = 0; k < ringCount; k++)
  rings.push({r: 170 + k * 85, tilt: (k % 2 ? 1 : -1) * (0.08 + 0.11 * k), yaw: k * 1.2, speed: 0.11 / (1 + k * 0.55)});
first.forEach((id, i) => {
  const k = i % ringCount, m = Math.ceil((first.length - k) / ringCount);
  orbit[id] = {...rings[k], a: Math.floor(i / ringCount) / m * 6.283 + k};
});
order.forEach(p => {
  if (p === root) return;
  (kids[p] || []).forEach((id, j, all) => {
    orbit[id] = {r: (level[id] === 2 ? 58 : 27) + (j % 3) * (level[id] === 2 ? 15 : 8), tilt: ((j * 37) % 11 - 5) / 9, yaw: j * 2.4,
                 speed: (0.42 - (j % 3) * 0.07), a: j / all.length * 6.283};
  });
});
const extent = 170 + (ringCount - 1) * 85 + 125;
const tiers = [1, 2, 3].map(k => order.filter(id => level[id] === k).length);
const HELP = "1단계 " + tiers[0] + " · 2단계 " + tiers[1] + " · 3단계 " + tiers[2] + " — 끌어서 돌리고, 행성을 누르면 연결이 보입니다.";

function turn(x, y, z, pitch, yaw) {
  const x1 = x * Math.cos(yaw) - z * Math.sin(yaw), z1 = x * Math.sin(yaw) + z * Math.cos(yaw);
  return [x1, y * Math.cos(pitch) - z1 * Math.sin(pitch), y * Math.sin(pitch) + z1 * Math.cos(pitch)];
}
function place(o, t) {
  const a = o.a + t * o.speed;
  return turn(o.r * Math.cos(a), 0, o.r * Math.sin(a), o.tilt, o.yaw);
}

let yaw = 0.3, pitch = -0.55, zoom = 1, t = 0, last = 0, playing = true, hover = null, picked = null, W = 0, H = 0;
const pos = {}, screen = {};
const stars = Array.from({length: 320}, (_, i) => {
  const u = Math.random() * 6.283, v = Math.acos(2 * Math.random() - 1);
  return {p: [Math.sin(v) * Math.cos(u), Math.cos(v), Math.sin(v) * Math.sin(u)], s: Math.random() * 1.4 + 0.3, i};
});

function project(p) {
  const [x, y, z] = turn(p[0], p[1], p[2], pitch, yaw);
  const near = 1100 / Math.max(300, 1100 + z), k = Math.min(W, H) / (2 * extent) * 1.12 * zoom;
  return {x: W / 2 + x * near * k, y: H / 2 + y * near * k, z, s: near * Math.sqrt(k)};
}

function ball(n, q, alpha) {
  const c = D.colors[n.type] || "#94a3b8", sun = n.id === root;
  const r = Math.max(2.5, (sun ? 26 : level[n.id] === 1 ? 10.5 : level[n.id] === 2 ? 7.5 : 6) * q.s);
  g.globalAlpha = alpha * 0.55;
  let halo = g.createRadialGradient(q.x, q.y, r * 0.6, q.x, q.y, r * (sun ? 3.6 + Math.sin(t * 2) * 0.3 : 2.3));
  halo.addColorStop(0, c); halo.addColorStop(1, c + "00");
  g.fillStyle = halo; g.beginPath(); g.arc(q.x, q.y, r * (sun ? 3.9 : 2.3), 0, 6.283); g.fill();
  g.globalAlpha = alpha;
  let body = g.createRadialGradient(q.x - r * 0.4, q.y - r * 0.4, r * 0.1, q.x, q.y, r);
  body.addColorStop(0, "#ffffff"); body.addColorStop(0.35, c); body.addColorStop(1, sun ? c : "#0b1020");
  g.fillStyle = body; g.beginPath(); g.arc(q.x, q.y, r, 0, 6.283); g.fill();
  if (n.type === "Film" && !sun && level[n.id] === 1) {  // 영화는 고리 있는 행성
    g.globalAlpha = alpha * 0.7; g.strokeStyle = c; g.lineWidth = 1.2;
    g.beginPath(); g.ellipse(q.x, q.y, r * 1.9, r * 0.55, -0.45, 0, 6.283); g.stroke();
  }
  q.r = r;
}

function draw() {
  g.clearRect(0, 0, W, H);
  stars.forEach(s => {
    const [x, y, z] = turn(s.p[0], s.p[1], s.p[2], pitch * 0.3, yaw * 0.3 + t * 0.004);
    if (z < 0) return;
    g.globalAlpha = 0.35 + 0.45 * Math.abs(Math.sin(t * 0.7 + s.i));
    g.fillStyle = "#dbeafe"; g.fillRect(W / 2 + x * W * 0.75, H / 2 + y * H * 0.75, s.s, s.s);
  });
  order.forEach(id => {
    if (id === root) { pos[id] = [0, 0, 0]; return; }
    const o = place(orbit[id], t), c = pos[parent[id]];
    pos[id] = [c[0] + o[0], c[1] + o[1], c[2] + o[2]];
  });
  order.forEach(id => screen[id] = project(pos[id]));
  g.lineWidth = 1; g.strokeStyle = "#3b82f6"; g.globalAlpha = picked ? 0.08 : 0.22;
  rings.forEach(o => {
    g.beginPath();
    for (let i = 0; i <= 90; i++) {
      const q = project(turn(o.r * Math.cos(i / 90 * 6.283), 0, o.r * Math.sin(i / 90 * 6.283), o.tilt, o.yaw));
      i ? g.lineTo(q.x, q.y) : g.moveTo(q.x, q.y);
    }
    g.stroke();
  });
  // 2·3단계가 누구의 둘레를 도는지 보이도록 작은 궤도를 그린다.
  g.strokeStyle = "#22d3ee"; g.globalAlpha = picked ? 0.04 : 0.17;
  order.forEach(p => {
    if (p === root || !kids[p]) return;
    const o = orbit[kids[p][0]], c = pos[p];
    g.beginPath();
    for (let i = 0; i <= 36; i++) {
      const v = turn(o.r * Math.cos(i / 36 * 6.283), 0, o.r * Math.sin(i / 36 * 6.283), o.tilt, o.yaw);
      const q = project([c[0] + v[0], c[1] + v[1], c[2] + v[2]]);
      i ? g.lineTo(q.x, q.y) : g.moveTo(q.x, q.y);
    }
    g.stroke();
  });
  const lit = picked ? new Set([picked, ...links[picked]]) : null;
  D.edges.forEach(e => {
    const a = screen[e.from], b = screen[e.to], on = picked && (e.from === picked || e.to === picked);
    const tree = parent[e.from] === e.to || parent[e.to] === e.from, together = e.r === "WORKED_WITH";
    g.globalAlpha = on ? 0.95 : picked ? 0.03 : tree ? 0.3 : 0.09;
    g.strokeStyle = together ? "#f472b6" : on ? "#67e8f9" : "#60a5fa";
    g.lineWidth = together ? 1 + Math.min(e.count || 1, 6) : on ? 1.8 : 1;
    g.beginPath(); g.moveTo(a.x, a.y); g.lineTo(b.x, b.y); g.stroke();
  });
  const back = [...order].sort((a, b) => screen[b].z - screen[a].z);
  back.forEach(id => ball(byId[id], screen[id], lit && !lit.has(id) ? 0.1 : 1));
  // 이름은 중요한 것부터 쓰고, 겹치면 건너뛴다.
  const rank = id => id === picked || id === hover ? 0 : lit && lit.has(id) ? 1 : id === root ? 2 : 2 + level[id];
  const used = [];
  [...order].sort((a, b) => rank(a) - rank(b) || screen[a].z - screen[b].z).forEach(id => {
    if (lit && !lit.has(id) && id !== hover) return;
    const q = screen[id], size = id === root ? 19 : rank(id) <= 1 ? 15 : 12.5;
    if (rank(id) > 4 && zoom < 1.4 && !lit) return;  // 3단계 이름은 확대하면 보인다
    g.font = (rank(id) <= 2 ? "600 " : "") + size + "px system-ui,sans-serif";
    const w = g.measureText(byId[id].name).width, box = [q.x - w / 2, q.y + q.r + 3, w, size + 3];
    if (rank(id) > 0 && used.some(u => box[0] < u[0] + u[2] && u[0] < box[0] + box[2] && box[1] < u[1] + u[3] && u[1] < box[1] + box[3])) return;
    used.push(box);
    g.globalAlpha = 1; g.textAlign = "center"; g.textBaseline = "top";
    g.lineWidth = 4; g.strokeStyle = "#02030c"; g.strokeText(byId[id].name, q.x, box[1]);
    g.fillStyle = "#eef6ff"; g.fillText(byId[id].name, q.x, box[1]);
  });
  g.globalAlpha = 1;
}

function frame(now) {
  const dt = Math.min(0.05, (now - last) / 1000 || 0); last = now;
  if (playing && !hover && !drag) { t += dt; yaw += dt * 0.045; }
  if (W && H) draw();
  requestAnimationFrame(frame);
}
function resize() {
  W = cv.clientWidth; H = cv.clientHeight;
  const d = Math.min(2, devicePixelRatio || 1);
  cv.width = W * d; cv.height = H * d; g.setTransform(d, 0, 0, d, 0, 0);
}
new ResizeObserver(resize).observe(cv);

function at(ev) {
  const r = cv.getBoundingClientRect(), x = ev.clientX - r.left, y = ev.clientY - r.top;
  return [...order].sort((a, b) => screen[a].z - screen[b].z)
    .find(id => Math.hypot(screen[id].x - x, screen[id].y - y) <= screen[id].r + 5) || null;
}
function choose(id) {
  picked = id;
  if (!id) { info.textContent = HELP; return; }
  const title = document.createElement("b"), body = document.createElement("div");
  title.textContent = byId[id].name + " · " + (D.types[byId[id].type] || "");
  body.textContent = [...links[id]].map(x => byId[x].name).join(", ");
  info.replaceChildren(title, body);
}
let drag = null;
cv.onpointerdown = ev => { drag = {x: ev.clientX, y: ev.clientY, moved: 0}; cv.setPointerCapture(ev.pointerId); };
cv.onpointermove = ev => {
  if (!drag) { hover = at(ev); cv.style.cursor = hover ? "pointer" : "grab"; return; }
  const dx = ev.clientX - drag.x, dy = ev.clientY - drag.y;
  drag.moved += Math.abs(dx) + Math.abs(dy); drag.x = ev.clientX; drag.y = ev.clientY;
  yaw -= dx * 0.006; pitch = Math.max(-1.45, Math.min(1.45, pitch - dy * 0.006));
};
cv.onpointerup = ev => { if (drag && drag.moved < 6) choose(at(ev)); drag = null; };
cv.onpointercancel = () => drag = null;
cv.onpointerleave = () => hover = null;
const scale = f => zoom = Math.max(0.5, Math.min(5, zoom * f));
cv.addEventListener("wheel", ev => { ev.preventDefault(); scale(ev.deltaY < 0 ? 1.1 : 1 / 1.1); }, {passive: false});
document.getElementById("in").onclick = () => scale(1.25);
document.getElementById("out").onclick = () => scale(0.8);
document.getElementById("play").onclick = ev => { playing = !playing; ev.target.textContent = playing ? "⏸ 정지" : "▶ 움직이기"; };
document.getElementById("reset").onclick = () => { yaw = 0.3; pitch = -0.55; zoom = 1; choose(null); };
const legend = document.getElementById("legend");
[...new Set(D.nodes.map(n => n.type))].forEach(type => {
  const s = document.createElement("span"), i = document.createElement("i");
  i.style.background = D.colors[type]; i.style.boxShadow = "0 0 8px " + D.colors[type];
  s.append(i, D.types[type] || type); legend.append(s);
});
info.textContent = HELP;
resize(); requestAnimationFrame(frame);
</script>"""


def space_html(data, center, height=720):
    payload = json.dumps({"nodes": data["nodes"], "edges": data["edges"], "center": center, "colors": COLORS,
                          "types": TYPES, "rels": RELS}, ensure_ascii=False).replace("<", "\\u003c")
    return PAGE.replace("__H__", str(height)).replace("__DATA__", payload)
