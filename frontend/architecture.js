// Each workstation occupies one position on the same isometric street. Selecting
// a role moves the camera to its building, so neighboring machines stay in context.
const colors = ["#16e577", "#f3abed", "#8fbaf4", "#ffc775", "#bb95e3"];
const floors = [
  ["#d9facf", "#aff4ba"],
  ["#fbe6f6", "#f2cbed"],
  ["#e3f1ff", "#bfddf9"],
  ["#fff0d4", "#f8dcad"],
  ["#f0e4fb", "#dcc6f2"],
];
const dark = ["#203e28", "#573651", "#102e48", "#564018", "#301a48"];
const labels = ["MENTOR", "ROOKIE", "STUDIO", "EVIDENCE", "WATCH"];
const traces = [
  [
    "source: quickstart.md",
    "goal: first SDK response",
    "review: requested",
    "runtime: stock-sprite-v1",
    "approval: required",
  ],
  [
    "baseline: clean",
    "step: run quickstart",
    "observe: stdout",
    "check: expected output",
    "record: trace.json",
  ],
  [
    "plan: frozen",
    "workspace: independent",
    "restore: clean base",
    "replay: verified steps",
    "check: studio smoke",
  ],
  [
    "source: snapshot",
    "scope: owned fixture",
    "compare: clean replay",
    "review: public fields",
    "export: manifest",
  ],
  [
    "source: approved guide",
    "schedule: next check",
    "compare: source digest",
    "change: request review",
    "notify: owner",
  ],
];
const slope = 0.575;
const wrap = (n) => ((n % colors.length) + colors.length) % colors.length;

function shape(ctx, vertices, fill) {
  ctx.beginPath();
  vertices.forEach(([x, y], i) => (i ? ctx.lineTo(x, y) : ctx.moveTo(x, y)));
  ctx.closePath();
  ctx.fillStyle = fill;
  ctx.fill();
}

const gridSize = 5;

function bays(ctx, size, height, lit, color, pressure) {
  const width = size / gridSize,
    rowHeight = height / gridSize;
  for (let row = 0; row < gridSize; row++) {
    for (let col = 0; col < gridSize; col++) {
      const x = col * width + 2,
        y = row * rowHeight + 2,
        w = width - 4,
        h = rowHeight - 4;
      const open = (col + row * 2) % 5 === 1 || (col * 3 + row) % 7 === 2;
      if (!lit) {
        ctx.fillStyle = open ? "#0c0e10" : "#59595b";
        ctx.fillRect(x, y, w, h);
        continue;
      }
      const rest = open ? 0.54 : 0;
      const depth = rest + (1 - rest) * pressure[row * gridSize + col];
      ctx.fillStyle = "#f8fff6";
      ctx.fillRect(x, y, w, h);
      if (depth < 0.002) continue;
      // The rear surface recedes along the inward normal of the isometric face.
      // Its right wall and sill remain inside the square's original opening.
      const dx = w * 0.38 * depth,
        dy = h * 0.4 * depth;
      ctx.fillStyle = color;
      ctx.globalAlpha = Math.min(1, depth * 2);
      ctx.fillRect(x, y, w, h);
      ctx.fillStyle = "#102d20";
      ctx.globalAlpha = 0.85 * depth;
      ctx.fillRect(x, y, w - dx, h - dy);
      ctx.globalAlpha = 1;
      shape(
        ctx,
        [
          [x + w - dx, y],
          [x + w, y],
          [x + w, y + h],
          [x + w - dx, y + h - dy],
        ],
        "rgba(0,0,0," + 0.7 * depth + ")",
      );
      shape(
        ctx,
        [
          [x, y + h - dy],
          [x + w - dx, y + h - dy],
          [x + w, y + h],
          [x, y + h],
        ],
        "rgba(255,255,255," + 0.23 * depth + ")",
      );
    }
  }
}

function building(ctx, x, y, size, height, role, lit, time, pressure) {
  const rise = size * slope,
    color = colors[role];
  ctx.save();
  ctx.translate(x, y);
  shape(
    ctx,
    [
      [0, 0],
      [-size, -rise],
      [0, -2 * rise],
      [size, -rise],
    ],
    lit ? color : dark[role],
  );
  ctx.save();
  ctx.transform(1, slope, 0, 1, -size, -rise);
  ctx.fillStyle = lit ? "#08100c" : dark[role];
  ctx.fillRect(0, 0, size, height);
  if (lit) {
    ctx.strokeStyle = color;
    ctx.lineWidth = 0.7;
    ctx.strokeRect(7, 7, size - 14, height - 14);
    ctx.fillStyle = color;
    ctx.font = '8px "Geist Mono", monospace';
    ctx.fillText(labels[role] + " / PREVIEW", 14, 24);
    const text = traces[role],
      typed = Math.min(200, Math.floor((time % 6000) / 18));
    let consumed = 0;
    text.forEach((line, i) => {
      const visible = line.slice(0, Math.max(0, typed - consumed));
      ctx.fillText(visible, 14, 48 + i * 15);
      consumed += line.length;
    });
  } else bays(ctx, size, height, false, color, pressure);
  ctx.restore();
  ctx.save();
  ctx.transform(1, -slope, 0, 1, 0, 0);
  ctx.fillStyle = lit ? color : dark[role];
  ctx.fillRect(0, 0, size, height);
  if (lit) bays(ctx, size, height, true, color, pressure);
  else {
    ctx.fillStyle = "#0003";
    ctx.fillRect(0, 0, size, height);
  }
  ctx.restore();
  ctx.restore();
}

export function createArchitecture(canvas, reducedMotion, onSelect) {
  const ctx = canvas.getContext("2d");
  if (!ctx) return { select() {} };
  let width = 0,
    height = 0,
    selected = 0,
    camera = 0,
    from = 0,
    to = 0,
    started = -Infinity;
  let frame = 0,
    visible = false,
    clock = 0,
    previous = 0,
    hotspots = [];
  const pressure = new Float32Array(gridSize * gridSize);
  let pointedCell = -1;
  let touchRelease;
  function schedule() {
    if (!frame) frame = requestAnimationFrame(draw);
  }
  function draw(now) {
    frame = 0;
    if (!width || !height) return;
    const linear = reducedMotion.matches
      ? 1
      : Math.min(1, Math.max(0, (now - started) / 680));
    const ease = linear * linear * (3 - 2 * linear);
    camera = from + (to - from) * ease;
    const running = visible && !document.hidden && !reducedMotion.matches;
    const delta = previous ? Math.min(now - previous, 80) : 16;
    if (running) clock += delta;
    pressure.forEach((value, index) => {
      let target = 0;
      if (pointedCell >= 0) {
        const distance =
          Math.abs((index % gridSize) - (pointedCell % gridSize)) +
          Math.abs(
            Math.floor(index / gridSize) - Math.floor(pointedCell / gridSize),
          );
        target = distance === 0 ? 1 : distance === 1 ? 0.13 : 0;
      }
      const rate = reducedMotion.matches
        ? 1
        : 1 - Math.exp(-delta / (target > value ? 62 : 105));
      pressure[index] = value + (target - value) * rate;
    });
    previous = running ? now : 0;
    const size = Math.max(width * 0.127, height * 0.23),
      spacing = size * 1.5,
      tall = size * 1.14;
    const originX = width * 0.5,
      originY = height * 0.51,
      unit = size * 0.5,
      rowH = unit * slope;
    const shift = (camera * spacing) % (2 * unit);
    ctx.fillStyle = floors[selected][0];
    ctx.fillRect(0, 0, width, height);
    for (let row = -2; row < height / rowH + 3; row++) {
      for (let col = -2; col < width / (2 * unit) + 3; col++) {
        const x = (col * 2 + (row % 2)) * unit - shift,
          y = row * rowH + shift * slope;
        shape(
          ctx,
          [
            [x, y - rowH],
            [x + unit, y],
            [x, y + rowH],
            [x - unit, y],
          ],
          (col + Math.floor(row / 2)) % 4 === 0
            ? floors[selected][1]
            : floors[selected][0],
        );
        ctx.strokeStyle = "#ffffff66";
        ctx.lineWidth = 0.65;
        ctx.stroke();
      }
    }
    hotspots = [];
    for (let i = Math.ceil(camera) + 3; i >= Math.floor(camera) - 3; i--) {
      const offset = (i - camera) * spacing,
        x = originX + offset,
        y = originY - offset * slope;
      const role = wrap(i);
      building(
        ctx,
        x,
        y,
        size,
        tall,
        role,
        i === to,
        reducedMotion.matches ? 4000 : clock,
        pressure,
      );
      const roof = size * slope;
      const path = new Path2D();
      [
        [x - size, y - roof],
        [x, y - 2 * roof],
        [x + size, y - roof],
        [x + size, y - roof + tall],
        [x, y + tall],
        [x - size, y - roof + tall],
      ].forEach(([px, py], j) =>
        j ? path.lineTo(px, py) : path.moveTo(px, py),
      );
      path.closePath();
      hotspots.push({ role, path, x, y, size, tall, selected: i === to });
    }
    if (running) schedule();
  }
  function at(event) {
    const rect = canvas.getBoundingClientRect();
    const px = event.clientX - rect.left,
      py = event.clientY - rect.top;
    const solid = hotspots.findLast(({ path }) =>
      ctx.isPointInPath(
        path,
        (px * canvas.width) / width,
        (py * canvas.height) / height,
      ),
    );
    if (!solid) return null;
    const u = px - solid.x,
      v = py - solid.y + slope * u;
    const onGrid =
      solid.selected && u >= 0 && u < solid.size && v >= 0 && v < solid.tall;
    const cell = onGrid
      ? Math.floor((v / solid.tall) * gridSize) * gridSize +
        Math.floor((u / solid.size) * gridSize)
      : -1;
    return { role: solid.role, cell };
  }
  function point(cell) {
    if (pointedCell === cell) return;
    pointedCell = cell;
    schedule();
  }
  canvas.addEventListener("pointermove", (event) => {
    const hit = at(event);
    canvas.style.cursor =
      hit?.cell >= 0 ? "crosshair" : hit ? "pointer" : "default";
    if (event.pointerType !== "touch") point(hit?.cell ?? -1);
  });
  canvas.addEventListener("pointerleave", () => point(-1));
  canvas.addEventListener("pointercancel", () => point(-1));
  canvas.addEventListener("click", (event) => {
    const hit = at(event);
    if (!hit) return;
    if (hit.cell < 0) {
      onSelect(hit.role);
      return;
    }
    point(hit.cell);
    if (event.pointerType === "touch" || !matchMedia("(hover:hover)").matches) {
      clearTimeout(touchRelease);
      touchRelease = setTimeout(() => point(-1), 650);
    }
  });
  new ResizeObserver(([entry]) => {
    ({ width, height } = entry.contentRect);
    const dpr = Math.min(devicePixelRatio, 2);
    canvas.width = Math.round(width * dpr);
    canvas.height = Math.round(height * dpr);
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    schedule();
  }).observe(canvas);
  new IntersectionObserver(([entry]) => {
    visible = entry.isIntersecting;
    previous = 0;
    schedule();
  }).observe(canvas);
  document.addEventListener("visibilitychange", () => {
    previous = 0;
    schedule();
  });
  reducedMotion.addEventListener("change", schedule);
  return {
    select(index) {
      clearTimeout(touchRelease);
      pointedCell = -1;
      pressure.fill(0);
      from = camera;
      to = index + colors.length * Math.round((camera - index) / colors.length);
      selected = index;
      clock = 0;
      started = performance.now();
      schedule();
    },
  };
}
