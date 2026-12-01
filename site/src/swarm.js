// Pixel bee swarm: bees find job cards, stamp them "applied" and carry them to the hero.
export function startSwarm(canvas, hiveEl, onDeliver) {
  const ctx = canvas.getContext("2d");
  const reduce = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const PX = innerWidth < 640 ? 2 : 3; // sprite pixel size

  // 22x17 chubby pixel bee, head on the right. Two wing frames for flapping.
  // K outline, L/B/S body light/base/shade, D/X stripe/stripe shade, E eye, H eye glint,
  // C cheek, A antenna tip, W/w/g wing light/mid/shadow.
  const BODY = [
    "....KKKDDLLDDLLLKK....",
    "...KLLLDDLLDDLLLLLK...",
    "..KLLLLDDLLDDLLLLLLK..",
    ".KBBBBBDDBBDDBBBBBBBK.",
    ".KBBBBBDDBBDDBBBEHBBK.",
    ".KBBBBBDDBBDDBBBEEBBK.",
    "KKBBBBBDDBBDDBBBBBCCK.",
    ".KBBBBBDDBBDDBBBBBBBK.",
    "..KSSSSXXSSXXSSSSSSK..",
    "...KSSSXXSSXXSSSSSK...",
    "....KKKXXSSXXSSKKK....",
    ".......KKKKKKKK.......",
  ];
  const WINGS_UP = [
    "........gWWw.wWw......",
    ".......gWWWWWwWWWw....",
    "......gWWWWWWWWWWw..A.",
    "......ggWWWWWWWWww.K..",
    ".......ggwwwWWwwwgK...",
  ];
  const WINGS_DN = [
    "....................A.",
    "...................K..",
    "........gWWWwWWWw.K...",
    ".....ggWWWWWWWWWWwK...",
    "......gggwwwwwwwwgK...",
  ];
  const PALETTES = [
    { B: "#f6c445", L: "#ffe27a", S: "#d69628", D: "#462a10", X: "#321e0a" }, // honey
    { B: "#e85aa8", L: "#f78cc6", S: "#b83c84", D: "#4a1436", X: "#360e28" }, // pink
    { B: "#4fb0ec", L: "#86cdf6", S: "#2f86c4", D: "#123049", X: "#0c2236" }, // blue
    { B: "#6fd99a", L: "#a2ecc0", S: "#45b071", D: "#14402a", X: "#0d2e1e" }, // mint
    { B: "#a07cf6", L: "#c3a8fb", S: "#7a55d6", D: "#2a1d5c", X: "#1e1444" }, // violet
    { B: "#f08a5d", L: "#f8b08e", S: "#c9663c", D: "#4a1d0c", X: "#361408" }, // coral
  ];
  const BASE = { K: "#1a140e", E: "#14100c", H: "#ffffff", C: "#ff8c96", A: "#1a140e",
                 W: "#ecf2f8", w: "#becad8", g: "#96a2b2" };

  function sprite(rows, pal) {
    const c = document.createElement("canvas");
    c.width = 22 * PX; c.height = rows.length * PX;
    const g = c.getContext("2d");
    rows.forEach((row, y) => [...row].forEach((ch, x) => {
      const col = pal[ch] || BASE[ch];
      if (!col) return;
      g.fillStyle = col;
      g.fillRect(x * PX, y * PX, PX, PX);
    }));
    return c;
  }
  const SPRITES = PALETTES.map(p => [sprite([...WINGS_UP, ...BODY], p), sprite([...WINGS_DN, ...BODY], p)]);
  const BW = 22 * PX, BH = 17 * PX;

  const JOBS = [
    ["Frontend Engineer", "Remote · $5.2k/mo"], ["Data Analyst", "Dubai · Hybrid"], ["ML Engineer", "London · Remote"],
    ["Product Designer", "Berlin · Hybrid"], ["Backend Developer", "Remote · $70k/yr"], ["DevOps Engineer", "Singapore"],
    ["iOS Developer", "Remote · Contract"], ["QA Engineer", "Toronto · Remote"], ["Full Stack Dev", "Remote · $4.5k/mo"],
    ["Data Scientist", "Amsterdam"], ["UX Researcher", "Remote · EU"], ["Support Engineer", "Kuwait · Onsite"],
    ["React Developer", "Remote · APAC"], ["Cloud Architect", "Sydney · Hybrid"], ["Python Developer", "Remote · $60/hr"],
  ];
  const LOGO = ["#f6c445", "#ef6fa8", "#5fb8f0", "#7ee0a1", "#a78bfa", "#f08a5d"];

  let W = 0, H = 0, dpr = 1, hive = { x: 0, y: 0, w: 0, h: 0 };
  const bees = [], cards = [], bits = [];
  let jobIdx = Math.floor(Math.random() * JOBS.length), lastSpawn = 0;

  function resize() {
    dpr = Math.min(window.devicePixelRatio || 1, 2);
    W = innerWidth; H = innerHeight;
    canvas.width = W * dpr; canvas.height = H * dpr;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.imageSmoothingEnabled = false;
    for (const c of cards) {  // keep existing cards on screen after a resize
      c.x = Math.max(6, Math.min(W - c.w - 6, c.x));
      c.y = Math.max(6, Math.min(H - c.h - 6, c.y));
    }
    const r = hiveEl.getBoundingClientRect();
    hive = { x: r.left, y: r.top, w: r.width, h: r.height };
    const want = reduce ? 4 : (W < 640 ? 7 : W < 1100 ? 11 : 15);
    while (bees.length < want) bees.push(newBee());
    bees.splice(want).forEach(b => { if (b.card) { b.card.state = "open"; b.card.scale = 1; b.card.bee = null; } });
  }

  const rand = (a, b) => a + Math.random() * (b - a);
  // Card layout metrics (desktop / mobile)
  const L = () => W < 640
    ? { pad: 11, icon: 10, gap: 8, title: 11, meta: 10, row: 16, badge: 8, radius: 14 }
    : { pad: 13, icon: 12, gap: 9, title: 12.5, meta: 11, row: 18, badge: 9, radius: 16 };
  const fTitle = (l) => `500 ${l.title}px "JetBrains Mono", monospace`;
  const fMeta = (l) => `${l.meta}px "JetBrains Mono", monospace`;
  const fBadge = (l) => `${l.badge}px "Silkscreen", monospace`;
  const BADGE = "\u2713 APPLIED";
  function measureCard(title, meta) {
    const l = L();
    ctx.font = fTitle(l); const tw = ctx.measureText(title).width;
    ctx.font = fMeta(l); const mw = ctx.measureText(meta).width;
    ctx.font = fBadge(l); const bw = ctx.measureText(BADGE).width + 10;
    const textX = l.pad + l.icon + l.gap;
    const w = Math.ceil(textX + Math.max(tw, mw + 8 + bw) + l.pad);       // with badge
    const wBase = Math.ceil(textX + Math.max(tw, mw) + l.pad + 4);        // before applying
    const h = Math.ceil(l.pad * 2 + l.row + l.meta + 2);
    return { w, wBase, h, l, textX, mw, bw };
  }

  function insideHive(x, y, pad) {
    return x > hive.x - pad && x < hive.x + hive.w + pad && y > hive.y - pad && y < hive.y + hive.h + pad;
  }
  function freeSpot(w, h) {
    for (let i = 0; i < 60; i++) {
      const x = rand(12, W - w - 12), y = rand(12, H - h - 12);
      const cx = x + w / 2, cy = y + h / 2;
      if (insideHive(cx, cy, Math.max(w, h) * 0.75)) continue;
      if (cards.some(c => Math.abs(c.x - x) < w + 14 && Math.abs(c.y - y) < h + 14)) continue;
      return { x, y };
    }
    return null;
  }
  function wanderTarget() {
    for (let i = 0; i < 30; i++) {
      const x = rand(20, W - 20), y = rand(20, H - 20);
      if (!insideHive(x, y, 70)) return { x, y };
    }
    return { x: rand(20, W - 20), y: rand(20, 60) };
  }
  function newBee() {
    const p = wanderTarget();
    return { x: p.x, y: p.y, vx: 0, vy: 0, t: wanderTarget(), state: "wander", card: null,
             pal: Math.floor(Math.random() * SPRITES.length), phase: Math.random() * 6, face: 1,
             speed: rand(1.6, 2.4) };
  }
  function spawnCard(now) {
    const [title, meta] = JOBS[jobIdx % JOBS.length];
    const m = measureCard(title, meta), p = freeSpot(m.w, m.h);
    if (!p) return;
    jobIdx++;
    cards.push({ x: p.x, y: p.y, w: m.w, h: m.h, m, title, meta, logo: LOGO[jobIdx % LOGO.length],
                 born: now, state: "open", applied: 0, alpha: 0, bee: null, scale: 1 });
    lastSpawn = now;
  }

  function nearestHivePoint(x, y) {
    const cx = Math.max(hive.x + 14, Math.min(x, hive.x + hive.w - 14));
    const cy = Math.max(hive.y + 14, Math.min(y, hive.y + hive.h - 14));
    const dl = cx - hive.x, dr = hive.x + hive.w - cx, dt = cy - hive.y, db = hive.y + hive.h - cy;
    const m = Math.min(dl, dr, dt, db);
    if (m === dl) return { x: hive.x, y: cy };
    if (m === dr) return { x: hive.x + hive.w, y: cy };
    if (m === dt) return { x: cx, y: hive.y };
    return { x: cx, y: hive.y + hive.h };
  }

  function burst(x, y) {
    for (let i = 0; i < 18; i++) {
      const a = rand(0, Math.PI * 2), s = rand(1, 3.6);
      bits.push({ x, y, vx: Math.cos(a) * s, vy: Math.sin(a) * s - 1, life: 1, c: Math.random() < .5 ? "#7ee0a1" : "#f6c445" });
    }
    onDeliver && onDeliver();
  }

  function step(b, now) {
    // pick work, or a new wander target when arrived / bored (no hovering in place)
    if (b.state === "wander") {
      const open = cards.filter(c => c.state === "open" && c.alpha > 0.6);
      if (open.length && Math.random() < 0.02) {
        const c = open.sort((p, q) => Math.hypot(p.x - b.x, p.y - b.y) - Math.hypot(q.x - b.x, q.y - b.y))[0];
        c.state = "claimed"; c.bee = b; b.card = c; b.state = "toCard"; b.since = now;
      } else if (Math.hypot(b.t.x - b.x, b.t.y - b.y) < 40 || now - (b.since || 0) > 7000) {
        b.t = wanderTarget(); b.since = now;
      }
    }
    let tx = b.t.x, ty = b.t.y, sp = b.speed;
    if (b.state === "toCard") {
      tx = b.card.x + b.card.w / 2; ty = b.card.y - BH / 2; sp = b.speed * 1.35;
      if (Math.hypot(tx - b.x, ty - b.y) < 18) {
        b.state = "carry"; b.card.state = "carried"; b.from = { x: b.x, y: b.y }; b.dest = nearestHivePoint(b.x, b.y);
      } else if (now - b.since > 9000) {  // give up instead of circling forever
        b.card.state = "open"; b.card.bee = null; b.card = null; b.state = "wander"; b.t = wanderTarget(); b.since = now;
        tx = b.t.x; ty = b.t.y;
      }
    } else if (b.state === "carry") {
      tx = b.dest.x; ty = b.dest.y; sp = b.speed * 1.05;
      const total = Math.hypot(b.dest.x - b.from.x, b.dest.y - b.from.y) || 1;
      const left = Math.hypot(tx - b.x, ty - b.y);
      if (left / total < 0.5) b.card.applied = Math.min(1, b.card.applied + 0.06);
      if (left < 16) {
        burst(b.x, b.y + 10);
        b.card.state = "done"; b.card = null; b.state = "wander"; b.t = wanderTarget(); b.since = now;
      }
    }
    // keep wandering bees off the text
    if (b.state === "wander" && insideHive(b.x, b.y, 18)) {
      const cx = hive.x + hive.w / 2, cy = hive.y + hive.h / 2;
      const ox = b.x - cx, oy = b.y - cy, od = Math.hypot(ox, oy) || 1;
      b.vx += (ox / od) * 0.35; b.vy += (oy / od) * 0.35;
    }
    // steer with arrival: slow down near the target so bees land instead of orbiting
    const dx = tx - b.x, dy = ty - b.y, d = Math.hypot(dx, dy) || 1;
    const arrive = Math.max(0.35, Math.min(1, d / 90));
    b.vx += (dx / d * sp * arrive - b.vx) * 0.06;
    b.vy += (dy / d * sp * arrive - b.vy) * 0.06;
    b.x += b.vx; b.y += b.vy + Math.sin(now / 180 + b.phase) * 0.3;
    // face the travel direction with hysteresis + cooldown, so bees don't flicker left/right
    if (now - (b.flip || 0) > 400) {
      if (b.vx > 0.5 && b.face < 0) { b.face = 1; b.flip = now; }
      else if (b.vx < -0.5 && b.face > 0) { b.face = -1; b.flip = now; }
    }
    if (b.card && b.card.state === "carried") {
      const sc = 0.82, cw = b.card.w * sc, ch = b.card.h * sc;
      b.card.scale = sc;
      b.card.x = Math.max(6, Math.min(W - cw - 6, b.x - cw * 0.35));
      b.card.y = Math.max(6, Math.min(H - ch - 6, b.y + BH / 2 + 3));
    }
  }

  function roundRect(x, y, w, h, r) {
    ctx.beginPath(); ctx.moveTo(x + r, y); ctx.arcTo(x + w, y, x + w, y + h, r); ctx.arcTo(x + w, y + h, x, y + h, r);
    ctx.arcTo(x, y + h, x, y, r); ctx.arcTo(x, y, x + w, y, r); ctx.closePath();
  }

  function drawCard(c, now) {
    ctx.save();
    ctx.globalAlpha = c.alpha;
    const s = c.scale, w = c.w * s, h = c.h * s;
    ctx.translate(c.x, c.y);
    if (c.state === "open") ctx.translate(0, Math.sin(now / 600 + c.born) * 1.5);
    ctx.scale(s, s);
    const m = c.m, l = m.l;
    const t = c.applied, ease = t * t * (3 - 2 * t);
    const cw = m.wBase + (m.w - m.wBase) * ease;  // card widens as the APPLIED badge appears
    roundRect(0, 0, cw, c.h, l.radius);
    ctx.fillStyle = "#000000"; ctx.fill();
    ctx.lineWidth = 1.5;
    ctx.strokeStyle = c.applied > 0 ? `rgba(126,224,161,${0.35 + c.applied * 0.65})` : "rgba(255,255,255,0.16)";
    ctx.stroke();
    // row 1: icon centred on the title line
    const r1 = l.pad + l.row / 2, r2 = r1 + l.row;
    const ix = l.pad, iy = Math.round(r1 - l.icon / 2), inner = Math.round(l.icon * 0.4);
    roundRect(ix, iy, l.icon, l.icon, 2.5); ctx.fillStyle = c.logo; ctx.fill();
    ctx.fillStyle = "#0d0c0b";
    ctx.fillRect(ix + (l.icon - inner) / 2, iy + (l.icon - inner) / 2, inner, inner);
    ctx.textBaseline = "middle";
    ctx.font = fTitle(l); ctx.fillStyle = "#f4efe6";
    ctx.fillText(c.title, m.textX, r1 + 0.5);
    // row 2: meta, then the APPLIED badge in its own reserved space
    ctx.font = fMeta(l); ctx.fillStyle = "#8f8778";
    ctx.fillText(c.meta, m.textX, r2 + 0.5);
    if (c.applied > 0) {
      ctx.globalAlpha = c.alpha * c.applied;
      const bh = l.badge + 6, bx = m.textX + m.mw + 8, by = Math.round(r2 - bh / 2);
      roundRect(bx, by, m.bw, bh, bh / 2); ctx.fillStyle = "#1d3a28"; ctx.fill();
      ctx.font = fBadge(l); ctx.fillStyle = "#7ee0a1";
      ctx.fillText(BADGE, bx + 5, r2 + 0.5);
    }
    ctx.restore();
    if (c.state === "open" && c.alpha > 0.9) { // "found" ping
      const p = ((now - c.born) % 1600) / 1600;
      ctx.save(); ctx.globalAlpha = (1 - p) * 0.35; ctx.strokeStyle = "#f6c445"; ctx.lineWidth = 1;
      roundRect(c.x - p * 8, c.y - p * 8, c.m.wBase + p * 16, c.h + p * 16, c.m.l.radius + p * 8); ctx.stroke(); ctx.restore();
    }
  }

  function drawBee(b, now) {
    const frame = Math.floor(now / 70 + b.phase * 10) % 2;
    const img = SPRITES[b.pal][frame];
    ctx.save();
    ctx.translate(Math.round(b.x), Math.round(b.y));
    ctx.scale(b.face, 1);
    ctx.drawImage(img, -BW / 2, -BH / 2);
    ctx.restore();
  }

  let last = performance.now();
  function frame(now) {
    const dt = Math.min(48, now - last); last = now;
    ctx.clearRect(0, 0, W, H);
    if (DEBUG) {
      let y = 16;
      JOBS.slice(0, 8).forEach(([title, meta], i) => {
        const m = measureCard(title, meta);
        const c = { x: 16 + (i % 2) * 300, y, w: m.w, h: m.h, m, title, meta, logo: LOGO[i % LOGO.length],
                    born: 0, state: "carried", applied: i % 2, alpha: 1, scale: 1 };
        drawCard(c, now);
        if (i % 2) y += m.h + 16;
      });
      if (!stopped) raf = requestAnimationFrame(frame);
      return;
    }
    const maxCards = W < 640 ? 3 : W < 1100 ? 5 : 7;
    if (cards.filter(c => c.state !== "done").length < maxCards && now - lastSpawn > (reduce ? 4000 : 1100)) spawnCard(now);
    for (let i = cards.length - 1; i >= 0; i--) {
      const c = cards[i];
      if (c.state === "done") { c.alpha -= dt / 120; c.scale *= 0.92; if (c.alpha <= 0) cards.splice(i, 1); continue; }
      if (c.alpha < 1) c.alpha = Math.min(1, c.alpha + dt / 500);
    }
    for (const b of bees) step(b, now);
    cards.filter(c => c.state !== "carried").forEach(c => drawCard(c, now));
    for (const b of bees) { if (b.card && b.card.state === "carried") drawCard(b.card, now); drawBee(b, now); }
    for (let i = bits.length - 1; i >= 0; i--) {
      const p = bits[i]; p.x += p.vx; p.y += p.vy; p.vy += 0.08; p.life -= dt / 700;
      if (p.life <= 0) { bits.splice(i, 1); continue; }
      ctx.globalAlpha = p.life; ctx.fillStyle = p.c; ctx.fillRect(Math.round(p.x), Math.round(p.y), 3, 3);
    }
    ctx.globalAlpha = 1;
    if (!stopped) raf = requestAnimationFrame(frame);
  }

  const DEBUG = location.search.includes("cards");
  if (location.search.includes("probe")) window.__bees = bees;  // ?probe: motion QA  // ?cards: static card sheet for visual QA
  let raf = 0, stopped = false;
  addEventListener("resize", resize);
  (document.fonts ? document.fonts.ready : Promise.resolve()).then(() => { if (!stopped) { resize(); raf = requestAnimationFrame(frame); } });
  return () => { stopped = true; cancelAnimationFrame(raf); removeEventListener("resize", resize); };
}
