import { consoleAction, drawInstrument } from "./instruments.js";
// The ground and all three faces use the same isometric axes.
const slope = 0.58;
const themes = [
  {
    cap: "#a0f9ad",
    side: "#12e478",
    front: "#079e51",
    ink: "#ddffd9",
    floor: "#d6f7dd",
    path: "#99eca9",
  },
  {
    cap: "#fbddfa",
    side: "#f8aff9",
    front: "#a66fae",
    ink: "#ffecff",
    floor: "#fbe5fa",
    path: "#f8c6f7",
  },
  {
    cap: "#f2ceff",
    side: "#c794ed",
    front: "#8552b6",
    ink: "#fff0ff",
    floor: "#efe2f7",
    path: "#d5b6eb",
  },
];
const machines = ["Mentor", "Rookie", "Studio"];
const captions = ["PLAN REVIEW", "CLEAN BASELINE", "STUDIO REBUILD"];
const accents = [
  "#ffd5a3",
  "#ffe9d1",
  "#94bbef",
  "#d8e6fb",
  "#ffd1f4",
  "#d8c3ec",
];

function polygon(ctx, points, fill, stroke) {
  ctx.beginPath();
  ctx.moveTo(...points[0]);
  for (const point of points.slice(1)) ctx.lineTo(...point);
  ctx.closePath();
  ctx.fillStyle = fill;
  ctx.fill();
  if (stroke) {
    ctx.strokeStyle = stroke;
    ctx.lineWidth = 0.8;
    ctx.stroke();
  }
}

function floorColor(row, col, stage) {
  const lane = (((row + 6) % 13) + 13) % 13;
  const beat = (((col + row * 3) % 9) + 9) % 9;
  if (lane > 3 && lane < 9 && beat < 7)
    return beat % 3 === 0 ? themes[stage].path : themes[stage].floor;
  if ((lane + beat) % 5 === 0) return accents[(beat + lane) % accents.length];
  return "#f0f4ef";
}

function ground(ctx, width, height, stage) {
  const unit = 61,
    dx = 2 * unit,
    dy = dx * slope;
  const rowCount = Math.ceil(height / dy + width / dx) + 5;
  for (let row = -rowCount; row < rowCount; row++) {
    for (let col = -rowCount; col < rowCount; col++) {
      const x = (col * 2 + row) * unit + width / 2;
      const y = (row - col * 2) * unit * slope + height / 2;
      if (x < -dx - unit || x > width + unit || y < -dy || y > height + dy)
        continue;
      polygon(
        ctx,
        [
          [x, y],
          [x + dx, y - dy],
          [x + dx + unit, y - dy + unit * slope],
          [x + unit, y + unit * slope],
        ],
        floorColor(row, col, stage),
        "#b5c2b7",
      );
    }
  }
}

function drawModule(ctx, { x, y, w, d, h, kind }, theme, stage, time) {
  // x,y is the bottom near corner. The front face doubles as a tiny instrument panel.
  const top = y - h;
  polygon(
    ctx,
    [
      [x, y],
      [x - d, y - d * slope],
      [x - d, top - d * slope],
      [x, top],
    ],
    theme.side,
  );
  polygon(
    ctx,
    [
      [x, top],
      [x - d, top - d * slope],
      [x + w - d, top - (w + d) * slope],
      [x + w, top - w * slope],
    ],
    theme.cap,
  );
  // Print the machine label on the sloped lid and its identifier on the left edge.
  ctx.save();
  ctx.transform(1, -slope, 0.86, 0.5, x - d, top - d * slope);
  ctx.fillStyle = theme.front;
  ctx.font = "11px Arial, sans-serif";
  ctx.fillText(
    kind === 1 ? machines[stage] + " / " + captions[stage] : captions[kind % 3],
    6,
    15,
  );
  ctx.restore();
  if (kind === 1 && h > 30) {
    ctx.save();
    ctx.transform(1, slope, 0, 1, x - d, top - d * slope);
    ctx.fillStyle = theme.front;
    ctx.fillRect(6, 7, 24, 24);
    ctx.fillStyle = theme.cap;
    ctx.fillRect(11, 12, 14, 14);
    ctx.fillStyle = theme.front;
    ctx.fillRect(15, 16, 6, 6);
    ctx.restore();
  }
  ctx.save();
  ctx.transform(1, -slope, 0, 1, x, top);
  ctx.fillStyle = theme.front;
  ctx.fillRect(0, 0, w, h);
  ctx.beginPath();
  ctx.rect(0, 0, w, h);
  ctx.clip();
  ctx.strokeStyle = theme.ink;
  ctx.fillStyle = theme.ink;
  drawInstrument(ctx, kind, stage, w, h, time, theme);
  ctx.restore();
}

const overview = [
  { x: -190, y: -65, w: 134, d: 40, h: 84, kind: 0 },
  { x: 175, y: -55, w: 123, d: 41, h: 68, kind: 2 },
  { x: 30, y: 105, w: 141, d: 45, h: 153, kind: 1 },
  { x: 188, y: 126, w: 136, d: 43, h: 48, kind: 3 },
];

function sceneScale(width, height, detail) {
  if (detail) return Math.max(width / 965, height / 480);
  if (width < 650) return Math.max(width / 1000, height / 900);
  return Math.max(width / 1390, height / 540);
}

function layout(width, height, detail) {
  const scale = sceneScale(width, height, detail);
  return {
    scale,
    zoom: detail ? 1.55 : 1,
    x: width * (detail || width < 650 ? 0.43 : 0.51),
    y: height * (detail ? 0.65 : 0.56),
  };
}

const rolesByModule = [0, 1, null, 2];

function interactiveMap(canvas, onSelect, onHighlight) {
  const root = canvas.parentElement;
  const tip = root.querySelector(".scene-tooltip");
  let stage = 0;
  const buttons = overview.map((module, i) => {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "scene-machine";
    root.append(button);
    const role = () => rolesByModule[i] ?? stage;
    function highlight() {
      onHighlight(i);
      tip.textContent =
        module.kind === 0
          ? consoleAction(stage) + " / Replay preview"
          : machines[role()] + " / " + captions[role()];
      tip.style.left = button.style.getPropertyValue("--center");
      tip.style.top = button.style.top;
      tip.hidden = false;
    }
    function clear() {
      tip.hidden = true;
      onHighlight(-1);
    }
    button.addEventListener("pointerenter", highlight);
    button.addEventListener("pointerleave", clear);
    button.addEventListener("focus", highlight);
    button.addEventListener("blur", clear);
    button.addEventListener("click", () => {
      onSelect(module.kind === 0 ? stage : role(), module.kind === 0);
      highlight();
    });
    return button;
  });
  return (view, selected) => {
    stage = selected;
    const size = view.scale * view.zoom;
    buttons.forEach((button, i) => {
      const { x, y, w, h, d, kind } = overview[i];
      const left = view.x + (x - d) * size;
      const top = view.y + (y - h - (w + d) * slope) * size;
      const height = h + (w + d) * slope;
      // The silhouette follows the top, front and left faces of the drawn solid.
      const corners = [
        [0, w * slope],
        [w, 0],
        [w + d, d * slope],
        [w + d, h + d * slope],
        [d, height],
        [0, height - d * slope],
      ];
      button.style.clipPath =
        "polygon(" +
        corners
          .map(
            ([px, py]) =>
              (100 * px) / (w + d) + "% " + (100 * py) / height + "%",
          )
          .join(",") +
        ")";
      Object.assign(button.style, {
        left: left + "px",
        top: top + "px",
        width: (w + d) * size + "px",
        height: height * size + "px",
      });
      button.style.setProperty("--center", left + ((w + d) * size) / 2 + "px");
      button.setAttribute(
        "aria-label",
        kind === 0
          ? "Replay " + machines[stage] + " console"
          : "Inspect " +
              machines[rolesByModule[i] ?? stage] +
              (i === 2 ? " readout" : " machine"),
      );
    });
  };
}

function paint(
  ctx,
  width,
  height,
  stage,
  progress,
  floor,
  view,
  highlight,
  pointer,
  time,
) {
  ctx.drawImage(floor, 0, 0, width, height);
  if (pointer) {
    // Invert the ground projection so the exact tile beneath the pointer lights up.
    const unit = 61 * view.scale;
    const px = (pointer.x - width / 2) / unit;
    const py = (pointer.y - height / 2) / (slope * unit);
    const row = Math.floor((px + py) / 2),
      col = Math.floor((px - py) / 4);
    const x = (2 * col + row) * unit + width / 2;
    const y = (row - 2 * col) * unit * slope + height / 2;
    polygon(
      ctx,
      [
        [x, y],
        [x + 2 * unit, y - 2 * unit * slope],
        [x + 3 * unit, y - unit * slope],
        [x + unit, y + unit * slope],
      ],
      "#ffffff8c",
      themes[stage].front,
    );
  }
  ctx.save();
  ctx.translate(view.x, view.y);
  ctx.scale(view.scale * view.zoom, view.scale * view.zoom);
  overview.forEach((module, index) => {
    const rise = Math.min(1, Math.max(0, progress * 1.35 - index * 0.09));
    const eased = 1 - (1 - rise) ** 3;
    const h = Math.max(1, module.h * eased) + (index === highlight ? 7 : 0);
    drawModule(ctx, { ...module, h }, themes[stage], stage, time);
  });
  ctx.restore();
}

export function createScene(canvas, onSelect) {
  const ctx = canvas.getContext("2d");
  if (!ctx) return { select() {}, pause() {}, replay() {} };
  const motion = window.matchMedia("(prefers-reduced-motion: reduce)");
  const detail = canvas.dataset.scene === "workflow";
  const floor = document.createElement("canvas");
  let width = 0,
    height = 0,
    stage = 0,
    frame = 0,
    highlight = -1;
  let view, outgoing, pointer;
  let start = -Infinity;
  let elapsed = 0,
    previous = 0,
    visible = false,
    paused = false,
    nextPaint = 0;
  function resume() {
    previous = 0;
    schedule();
  }
  function schedule() {
    if (!frame) frame = requestAnimationFrame(tick);
  }
  function tick(now) {
    frame = 0;
    if (!view) return;
    const running = visible && !document.hidden && !paused && !motion.matches;
    if (running && previous) elapsed += Math.min(now - previous, 80);
    previous = running ? now : 0;
    const progress = motion.matches
      ? 1
      : Math.min(1, Math.max(0, (now - start) / 840));
    // The console instruments need fewer redraws than an entering solid.
    if (progress === 1 && running && now < nextPaint) {
      schedule();
      return;
    }
    nextPaint = now + 32;
    ctx.clearRect(0, 0, width, height);
    paint(
      ctx,
      width,
      height,
      stage,
      progress,
      floor,
      view,
      highlight,
      pointer,
      motion.matches ? 7100 : elapsed,
    );
    if (outgoing && progress < 0.35) {
      ctx.save();
      ctx.globalAlpha = 1 - progress / 0.35;
      ctx.drawImage(outgoing, 0, 0, width, height);
      ctx.restore();
    } else {
      outgoing = null;
    }
    if (running || (visible && progress < 1)) schedule();
  }
  const updateMap = detail
    ? null
    : interactiveMap(canvas, onSelect, (index) => {
        highlight = index;
        schedule();
      });
  if (updateMap) {
    const root = canvas.parentElement;
    root.addEventListener("pointermove", (event) => {
      if (event.pointerType === "touch") return;
      const box = canvas.getBoundingClientRect();
      pointer = { x: event.clientX - box.left, y: event.clientY - box.top };
      schedule();
    });
    root.addEventListener("pointerleave", () => {
      pointer = null;
      schedule();
    });
  }
  function prepare() {
    if (!width || !height) return;
    view = layout(width, height, detail);
    floor.width = canvas.width;
    floor.height = canvas.height;
    const surface = floor.getContext("2d");
    surface.scale(
      (floor.width / width) * view.scale,
      (floor.height / height) * view.scale,
    );
    ground(surface, width / view.scale, height / view.scale, stage);
    updateMap?.(view, stage);
    schedule();
  }
  new ResizeObserver(([entry]) => {
    const initial = width === 0;
    ({ width, height } = entry.contentRect);
    const ratio = Math.min(window.devicePixelRatio || 1, 2);
    canvas.width = Math.round(width * ratio);
    canvas.height = Math.round(height * ratio);
    ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
    start = initial ? performance.now() : -Infinity;
    outgoing = null;
    prepare();
  }).observe(canvas);
  new IntersectionObserver(([entry]) => {
    visible = entry.isIntersecting;
    resume();
  }).observe(canvas);
  document.addEventListener("visibilitychange", resume);
  motion.addEventListener("change", resume);
  return {
    pause(value) {
      paused = value;
      resume();
    },
    replay() {
      elapsed = 0;
      paused = false;
      resume();
    },
    select(index) {
      elapsed = 0;
      previous = 0;
      if (view && !motion.matches) {
        outgoing = document.createElement("canvas");
        outgoing.width = canvas.width;
        outgoing.height = canvas.height;
        outgoing.getContext("2d").drawImage(canvas, 0, 0);
      }
      stage = index;
      start = performance.now();
      prepare();
    },
  };
}
