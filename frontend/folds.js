const palette = [
  "#cddbc6",
  "#a6dcb5",
  "#8cbcf1",
  "#ffca79",
  "#cfb3e8",
  "#f6c8ed",
];

// Each domino turns about the row's long axis. The delayed rotation travels along
// the row, exposing the narrow edge, colored end, and dark underside in sequence.
const faces = [
  { corners: [0, 1, 3, 2], shade: "#111510" },
  { corners: [4, 5, 7, 6], shade: "#eff4ec" },
  { corners: [0, 2, 6, 4], shade: "#192019" },
  { corners: [1, 3, 7, 5], shade: "#e2eadd" },
  { corners: [0, 1, 5, 4], shade: "#c6d3c0" },
  { corners: [2, 3, 7, 6], shade: null },
];

export function animateFolds(canvas, reducedMotion) {
  const ctx = canvas.getContext("2d");
  if (!ctx) return;
  const count = 18;
  let width = 0,
    height = 0,
    phase = 0,
    previous = 0,
    frame = 0,
    visible = false;

  function draw() {
    const scale = Math.min(width / 19.5, height / 4.2);
    ctx.clearRect(0, 0, width, height);
    for (let index = 0; index < count; index++) {
      const angle = phase - index * 0.19;
      const sn = Math.sin(angle),
        cs = Math.cos(angle);
      const x = (index - (count - 1) / 2) * 0.98;
      const points = Array.from({ length: 8 }, (_, corner) => {
        const dx = corner & 1 ? 0.24 : -0.24;
        const dy = corner & 2 ? 0.32 : -0.32;
        const dz = corner & 4 ? 1.65 : -1.65;
        const y = dy * cs - dz * sn,
          z = dy * sn + dz * cs;
        return {
          x: width / 2 + (x + dx + z * 0.52) * scale,
          y: height / 2 + (z * 0.45 - y) * scale,
          depth: z - dx * 0.52 + y * 0.45,
        };
      });
      const depth = (face) =>
        face.corners.reduce((sum, i) => sum + points[i].depth, 0);
      for (const face of [...faces].sort((a, b) => depth(a) - depth(b))) {
        ctx.beginPath();
        for (const [j, corner] of face.corners.entries()) {
          const point = points[corner];
          if (j === 0) ctx.moveTo(point.x, point.y);
          else ctx.lineTo(point.x, point.y);
        }
        ctx.closePath();
        ctx.fillStyle = face.shade ?? palette[index % palette.length];
        ctx.fill();
      }
    }
  }

  function tick(now) {
    if (previous) phase += Math.min(now - previous, 80) * 0.00072;
    previous = now;
    draw();
    frame = requestAnimationFrame(tick);
  }
  function sync() {
    cancelAnimationFrame(frame);
    previous = 0;
    if (!width || !height) return;
    draw();
    if (visible && !reducedMotion.matches && !document.hidden)
      frame = requestAnimationFrame(tick);
  }
  new ResizeObserver(([entry]) => {
    ({ width, height } = entry.contentRect);
    const density = Math.min(devicePixelRatio, 2);
    canvas.width = Math.round(width * density);
    canvas.height = Math.round(height * density);
    ctx.setTransform(density, 0, 0, density, 0, 0);
    sync();
  }).observe(canvas);
  new IntersectionObserver(([entry]) => {
    visible = entry.isIntersecting;
    sync();
  }).observe(canvas);
  reducedMotion.addEventListener("change", sync);
  document.addEventListener("visibilitychange", sync);
  canvas.parentElement.classList.add("folds-ready");
}
