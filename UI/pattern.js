/* Guilloche "financial security" background.
   - a lattice of fine curved lines that flows on its own and bends around the cursor
   - one large glass-like rosette and several small ones, drawn once and animated by CSS
   Everything lives inside .backdrop-art, which sits behind the interface and ignores the mouse. */
(() => {
  const layer = document.querySelector('.guilloche');
  if (!layer) return;
  const lattice = layer.querySelector('.g-lattice');
  const flower = layer.querySelector('.g-flower canvas');
  const still = window.matchMedia('(prefers-reduced-motion: reduce)');
  const TAU = Math.PI * 2;

  // Small rosettes: [left %, top %, size relative to the screen, glow colour]
  const BLOOMS = [
    [24, 15, 0.24, 'saffron'], [87, 13, 0.22, 'violet'],
    [6, 55, 0.19, 'green'], [94, 57, 0.25, 'saffron'],
    [27, 90, 0.23, 'violet'], [76, 89, 0.2, 'green'],
  ];
  const blooms = BLOOMS.map(([x, y, , colour], i) => {
    const element = document.createElement('div');
    element.className = `g-bloom g-${colour}`;
    element.style.cssText = `left:${x}%;top:${y}%;--delay:${-i * 2.3}s;--turn:${150 + i * 22}s`;
    element.appendChild(document.createElement('canvas'));
    layer.appendChild(element);
    return element;
  });

  let width = 0;
  let height = 0;
  let colours = {};
  const pointer = { x: -999, y: -999, tx: -999, ty: -999, force: 0, target: 0 };

  function readColours() {
    const css = getComputedStyle(document.documentElement);
    const get = (name) => css.getPropertyValue(name).trim();
    colours = { line: get('--g-line'), ink: get('--g-ink'), glass: get('--g-glass'), shine: get('--g-shine') };
  }

  // A crisp square canvas centred on its own origin.
  function square(canvas, size) {
    const ratio = Math.min(window.devicePixelRatio || 1, 2);
    canvas.width = canvas.height = Math.round(size * ratio);
    canvas.style.width = canvas.style.height = `${size}px`;
    const ctx = canvas.getContext('2d');
    ctx.setTransform(ratio, 0, 0, ratio, (size * ratio) / 2, (size * ratio) / 2);
    return ctx;
  }

  function petalPath(ctx, length, half) {
    ctx.beginPath();
    ctx.moveTo(0, 0);
    ctx.bezierCurveTo(length * 0.3, -half * 0.55, length * 0.97, -half * 1.35, length, 0);
    ctx.bezierCurveTo(length * 0.97, half * 1.35, length * 0.3, half * 0.55, 0, 0);
  }

  // A ring of petals, each filled with nested curves and a faint pane of "glass".
  function ring(ctx, count, length, half, strands, turn) {
    for (let p = 0; p < count; p += 1) {
      ctx.save();
      ctx.rotate((p / count) * TAU + turn);
      const pane = ctx.createLinearGradient(0, -half, length, half);
      pane.addColorStop(0, 'transparent');
      pane.addColorStop(1, colours.glass);
      petalPath(ctx, length, half);
      ctx.fillStyle = pane;
      ctx.fill();
      ctx.strokeStyle = colours.ink;
      ctx.lineWidth = 0.55;
      for (let s = 1; s <= strands; s += 1) {
        petalPath(ctx, length * (0.8 + 0.2 * (s / strands)), half * (s / strands));
        ctx.stroke();
      }
      // highlight along the outer edge
      ctx.strokeStyle = colours.shine;
      ctx.lineWidth = 1.2;
      ctx.beginPath();
      ctx.moveTo(length * 0.62, -half * 0.8);
      ctx.quadraticCurveTo(length * 0.95, -half * 0.8, length * 0.975, -half * 0.05);
      ctx.stroke();
      ctx.restore();
    }
  }

  function drawFlower() {
    const size = Math.round(Math.min(Math.max(width, 420) * 0.86, height * 0.94, 860));
    const ctx = square(flower, size);
    const r = size / 2 - 4;
    ring(ctx, 14, r, r * 0.19, 15, 0);
    ring(ctx, 14, r * 0.66, r * 0.085, 9, TAU / 28);
    ring(ctx, 10, r * 0.44, r * 0.12, 11, 0);
    ring(ctx, 8, r * 0.24, r * 0.08, 7, TAU / 16);
    ctx.strokeStyle = colours.ink;
    [0.02, 0.035].forEach((k) => { ctx.beginPath(); ctx.arc(0, 0, r * k, 0, TAU); ctx.stroke(); });
  }

  // Overlapping circles make the small spirograph flowers.
  function drawBlooms() {
    blooms.forEach((element, i) => {
      const size = Math.round(Math.max(110, Math.min(width, 1500) * BLOOMS[i][2] * 0.82));
      element.style.width = element.style.height = `${size}px`;
      const ctx = square(element.firstChild, size);
      const r = size / 2 - 2;
      ctx.strokeStyle = colours.ink;
      ctx.lineWidth = 0.5;
      [[30, 0.5], [18, 0.34], [12, 0.18]].forEach(([count, k]) => {
        for (let n = 0; n < count; n += 1) {
          const a = (n / count) * TAU;
          ctx.beginPath();
          ctx.arc(Math.cos(a) * r * k, Math.sin(a) * r * k, r * k, 0, TAU);
          ctx.stroke();
        }
      });
    });
  }

  function sizeLattice() {
    const ratio = Math.min(window.devicePixelRatio || 1, 1.5);
    lattice.width = Math.round(width * ratio);
    lattice.height = Math.round(height * ratio);
    lattice.getContext('2d').setTransform(ratio, 0, 0, ratio, 0, 0);
  }

  // Where a lattice point ends up: pulled gently toward the cursor, with a ripple spreading out.
  const REACH = 190;
  function bend(x, y, t) {
    const dx = pointer.x - x;
    const dy = pointer.y - y;
    const distance = Math.hypot(dx, dy);
    if (pointer.force < 0.01 || distance > REACH || distance < 0.001) return [x, y];
    const near = (1 - distance / REACH) ** 2;
    const shift = pointer.force * near * (22 + Math.sin(distance * 0.085 - t * 3.2) * 11);
    return [x + (dx / distance) * Math.min(shift, distance * 0.6), y + (dy / distance) * Math.min(shift, distance * 0.6)];
  }

  function drawLattice(t) {
    const ctx = lattice.getContext('2d');
    const gap = width < 600 ? 22 : 26;
    const step = 16;
    ctx.clearRect(0, 0, width, height);
    ctx.strokeStyle = colours.line;
    ctx.lineWidth = 0.7;
    ctx.beginPath();
    for (let i = -1, x = -gap; x <= width + gap; x += gap, i += 1) {
      for (let y = -step; y <= height + step; y += step) {
        const [px, py] = bend(x + Math.sin(y * 0.022 + t * 0.55 + i * 0.7) * 7, y, t);
        if (y === -step) ctx.moveTo(px, py);
        else ctx.lineTo(px, py);
      }
    }
    for (let j = -1, y = -gap; y <= height + gap; y += gap, j += 1) {
      for (let x = -step; x <= width + step; x += step) {
        const [px, py] = bend(x, y + Math.sin(x * 0.019 - t * 0.45 + j * 0.62) * 7, t);
        if (x === -step) ctx.moveTo(px, py);
        else ctx.lineTo(px, py);
      }
    }
    ctx.stroke();
  }

  // About 30 frames a second is plenty for movement this slow. Hidden tabs pause automatically.
  let frame = 0;
  let last = 0;
  function loop(now) {
    frame = requestAnimationFrame(loop);
    if (now - last < 32) return;
    last = now;
    pointer.x += (pointer.tx - pointer.x) * 0.16;
    pointer.y += (pointer.ty - pointer.y) * 0.16;
    pointer.force += (pointer.target - pointer.force) * 0.08;
    drawLattice(now / 1000);
  }

  function run() {
    cancelAnimationFrame(frame);
    if (still.matches) {
      pointer.force = pointer.target = 0;
      drawLattice(0);
    } else {
      drawLattice(performance.now() / 1000);
      frame = requestAnimationFrame(loop);
    }
  }

  function redraw() {
    width = window.innerWidth;
    height = window.innerHeight;
    readColours();
    sizeLattice();
    drawFlower();
    drawBlooms();
    run();
  }

  // The layer ignores the mouse, so the cursor is read from the window.
  window.addEventListener('pointermove', (event) => {
    if (pointer.force < 0.05) { pointer.x = event.clientX; pointer.y = event.clientY; }
    pointer.tx = event.clientX;
    pointer.ty = event.clientY;
    pointer.target = 1;
  }, { passive: true });
  const release = () => { pointer.target = 0; };
  document.documentElement.addEventListener('pointerleave', release);
  window.addEventListener('blur', release);
  window.addEventListener('pointerup', (event) => { if (event.pointerType === 'touch') release(); });
  window.addEventListener('pointercancel', release);

  let resizing = 0;
  window.addEventListener('resize', () => { clearTimeout(resizing); resizing = setTimeout(redraw, 180); });
  still.addEventListener('change', run);
  new MutationObserver(() => { readColours(); drawFlower(); drawBlooms(); drawLattice(performance.now() / 1000); })
    .observe(document.documentElement, { attributes: true, attributeFilter: ['data-theme'] });

  redraw();
})();
