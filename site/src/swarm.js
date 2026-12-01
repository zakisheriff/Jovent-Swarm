// Pixel bee swarm: bees find job cards, stamp them "applied" and carry them to the hero.
export function startSwarm(canvas, hiveEl, onDeliver) {
  const ctx = canvas.getContext("2d");
  const reduce = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const PX = innerWidth < 640 ? 3 : 4; // sprite pixel size

  // 16x11 pixel bee, facing right. K outline, B body, D stripe, W/w wings, E eye, S stinger, L legs
  const BODY = [
    "..KKKKKKKKKKK...",
    ".KBBDDBBDDBBBK..",
    "SKBBDDBBDDBBEEK.",
    "SKBBDDBBDDBBEKK.",
    ".KBBDDBBDDBBBK..",
    "..KKKKKKKKKKK...",
    "...K..K...K.....",
  ];
  const WINGS_UP = ["....WWW.........", "...WWWWW........", "...WWWWWw.......", "....WWWw........"];
  const WINGS_DN = ["................", "................", "...WWWWWw.......", "..WWWWWWw......."];
  const PALETTES = [
    ["#f6c445", "#3a2410"], ["#ef6fa8", "#4a1430"], ["#5fb8f0", "#123049"],
    ["#7ee0a1", "#14402a"], ["#a78bfa", "#2a1d5c"], ["#f08a5d", "#4a1d0c"],
  ];
  const BASE = { K: "#0d0c0b", W: "#e4ebf2", w: "#9aa6b4", E: "#ffffff", S: "#0d0c0b", L: "#0d0c0b" };

  function sprite(rows, pal) {
    const c = document.createElement("canvas");
    c.width = 16 * PX; c.height = rows.length * PX;
    const g = c.getContext("2d");
    rows.forEach((row, y) => [...row].forEach((ch, x) => {
      if (ch === ".") return;
      g.fillStyle = ch === "B" ? pal[0] : ch === "D" ? pal[1] : BASE[ch];
      g.fillRect(x * PX, y * PX, PX, PX);
    }));
    return c;
  }
  const SPRITES = PALETTES.map(p => [sprite([...WINGS_UP, ...BODY], p), sprite([...WINGS_DN, ...BODY], p)]);
  const BW = 16 * PX, BH = 11 * PX;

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
    const r = hiveEl.getBoundingClientRect();
    hive = { x: r.left, y: r.top, w: r.width, h: r.height };
    const want = reduce ? 4 : (W < 640 ? 7 : W < 1100 ? 11 : 15);
    while (bees.length < want) bees.push(newBee());
    bees.splice(want).forEach(b => { if (b.card) { b.card.state = "open"; b.card.scale = 1; b.card.bee = null; } });
  }

  const rand = (a, b) => a + Math.random() * (b - a);
  const CW = () => (W < 640 ? 128 : 150), CH = () => (W < 640 ? 42 : 48);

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
      if (!insideHive(x, y, 30)) return { x, y };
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
    const w = CW(), h = CH(), p = freeSpot(w, h);
    if (!p) return;
    const [title, meta] = JOBS[jobIdx++ % JOBS.length];
    cards.push({ x: p.x, y: p.y, w, h, title, meta, logo: LOGO[jobIdx % LOGO.length],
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
    // pick work
    if (b.state === "wander") {
      const open = cards.filter(c => c.state === "open" && c.alpha > 0.6);
      if (open.length && Math.random() < 0.02) {
        const c = open.sort((p, q) => Math.hypot(p.x - b.x, p.y - b.y) - Math.hypot(q.x - b.x, q.y - b.y))[0];
        c.state = "claimed"; c.bee = b; b.card = c; b.state = "toCard";
      } else if (Math.hypot(b.t.x - b.x, b.t.y - b.y) < 30) b.t = wanderTarget();
    }
    let tx = b.t.x, ty = b.t.y, sp = b.speed;
    if (b.state === "toCard") {
      tx = b.card.x + b.card.w / 2; ty = b.card.y - 6; sp = b.speed * 1.35;
      if (Math.hypot(tx - b.x, ty - b.y) < 10) { b.state = "carry"; b.card.state = "carried"; b.from = { x: b.x, y: b.y }; b.dest = nearestHivePoint(b.x, b.y); }
    } else if (b.state === "carry") {
      tx = b.dest.x; ty = b.dest.y; sp = b.speed * 1.05;
      const total = Math.hypot(b.dest.x - b.from.x, b.dest.y - b.from.y) || 1;
      const left = Math.hypot(tx - b.x, ty - b.y);
      if (left / total < 0.5) b.card.applied = Math.min(1, b.card.applied + 0.06);
      if (left < 12) {
        burst(b.x, b.y + 10);
        b.card.state = "done"; b.card = null; b.state = "wander"; b.t = wanderTarget();
      }
    }
    // keep wandering bees off the text
    if (b.state !== "carry" && insideHive(b.x, b.y, 18)) {
      const cx = hive.x + hive.w / 2, cy = hive.y + hive.h / 2;
      const ox = b.x - cx, oy = b.y - cy, od = Math.hypot(ox, oy) || 1;
      b.vx += (ox / od) * 0.5; b.vy += (oy / od) * 0.5;
    }
    // steer
    const dx = tx - b.x, dy = ty - b.y, d = Math.hypot(dx, dy) || 1;
    b.vx += (dx / d * sp - b.vx) * 0.06;
    b.vy += (dy / d * sp - b.vy) * 0.06;
    b.x += b.vx; b.y += b.vy + Math.sin(now / 180 + b.phase) * 0.35;
    if (Math.abs(b.vx) > 0.15) b.face = b.vx > 0 ? 1 : -1;
    if (b.card && b.card.state === "carried") {
      b.card.x = b.x - b.card.w * 0.3; b.card.y = b.y + BH * 0.55; b.card.scale = 0.82;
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
    roundRect(0, 0, c.w, c.h, 8);
    ctx.fillStyle = "#17140f"; ctx.fill();
    ctx.lineWidth = 1.5;
    ctx.strokeStyle = c.applied > 0 ? `rgba(126,224,161,${0.35 + c.applied * 0.65})` : "rgba(244,239,230,0.16)";
    ctx.stroke();
    ctx.fillStyle = c.logo; ctx.fillRect(9, 10, 10, 10);
    ctx.fillStyle = "#0d0c0b"; ctx.fillRect(12, 13, 4, 4);
    ctx.font = `500 ${W < 640 ? 10.5 : 11.5}px "JetBrains Mono", monospace`;
    ctx.fillStyle = "#f4efe6"; ctx.textBaseline = "top";
    ctx.fillText(c.title, 25, 9);
    ctx.fillStyle = "#8f8778"; ctx.font = `${W < 640 ? 9.5 : 10.5}px "JetBrains Mono", monospace`;
    ctx.fillText(c.meta, 25, 9 + (W < 640 ? 15 : 17));
    if (c.applied > 0) {
      ctx.globalAlpha = c.alpha * c.applied;
      const bw = 58, bx = c.w - bw - 7, by = c.h - 17;
      roundRect(bx, by, bw, 12, 3); ctx.fillStyle = "#1d3a28"; ctx.fill();
      ctx.fillStyle = "#7ee0a1"; ctx.font = `9px "Silkscreen", monospace`;
      ctx.fillText("✓ APPLIED", bx + 5, by + 2);
    }
    ctx.restore();
    if (c.state === "open" && c.alpha > 0.9) { // "found" ping
      const p = ((now - c.born) % 1600) / 1600;
      ctx.save(); ctx.globalAlpha = (1 - p) * 0.35; ctx.strokeStyle = "#f6c445"; ctx.lineWidth = 1;
      roundRect(c.x - p * 8, c.y - p * 8, c.w + p * 16, c.h + p * 16, 10); ctx.stroke(); ctx.restore();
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
    const maxCards = W < 640 ? 3 : W < 1100 ? 5 : 7;
    if (cards.filter(c => c.state !== "done").length < maxCards && now - lastSpawn > (reduce ? 4000 : 1100)) spawnCard(now);
    for (let i = cards.length - 1; i >= 0; i--) {
      const c = cards[i];
      if (c.state === "done") { c.alpha -= dt / 120; c.scale *= 0.92; if (c.alpha <= 0) cards.splice(i, 1); continue; }
      if (c.alpha < 1) c.alpha = Math.min(1, c.alpha + dt / 500);
    }
    for (const b of bees) step(b, now);
    cards.filter(c => c.state !== "carried").forEach(c => drawCard(c, now));
    for (const b of bees) { drawBee(b, now); if (b.card && b.card.state === "carried") drawCard(b.card, now); }
    for (let i = bits.length - 1; i >= 0; i--) {
      const p = bits[i]; p.x += p.vx; p.y += p.vy; p.vy += 0.08; p.life -= dt / 700;
      if (p.life <= 0) { bits.splice(i, 1); continue; }
      ctx.globalAlpha = p.life; ctx.fillStyle = p.c; ctx.fillRect(Math.round(p.x), Math.round(p.y), 3, 3);
    }
    ctx.globalAlpha = 1;
    if (!stopped) raf = requestAnimationFrame(frame);
  }

  let raf = 0, stopped = false;
  addEventListener("resize", resize);
  (document.fonts ? document.fonts.ready : Promise.resolve()).then(() => { if (!stopped) { resize(); raf = requestAnimationFrame(frame); } });
  return () => { stopped = true; cancelAnimationFrame(raf); removeEventListener("resize", resize); };
}
