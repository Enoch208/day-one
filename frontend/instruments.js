// An illustrated run repeats on the machine faces. These values describe the
// preview sequence, never a measurement from a visitor's private workspace.
const instruments = [
  {
    console: "GUIDE INSPECTOR",
    command: "review quickstart.md",
    action: "PLAN",
    replies: ["Source captured", "Goal and hosts scoped", "Ready for approval"],
    count: 6,
    unit: "steps reviewed",
    check: "POLICY CHECKS",
    names: ["source", "hosts", "scope", "goal"],
    output: "PLAN REVISION",
    artifact: "plan.json",
  },
  {
    console: "PLAYGROUND",
    command: "python example.py",
    action: "RUN",
    replies: ["Starting clean worker", "Executing example", "Result verified"],
    count: 12,
    unit: "checks replayed",
    check: "CLEAN BASELINE",
    names: ["reset", "setup", "run", "check"],
    output: "REPLAY OUTPUT",
    artifact: "trace.json",
  },
  {
    console: "STUDIO CONSOLE",
    command: "rebuild starter",
    action: "BUILD",
    replies: ["Reading frozen plan", "Replaying setup", "Starter ready"],
    count: 8,
    unit: "files restored",
    check: "HANDOFF CHECKS",
    names: ["plan", "files", "smoke", "seal"],
    output: "STARTER KIT",
    artifact: "starter.tar",
  },
];

export function consoleAction(stage) {
  return instruments[stage].action;
}

const trace = [
  0.08, 0.14, 0.12, 0.27, 0.3, 0.45, 0.47, 0.44, 0.62, 0.66, 0.67, 0.86, 0.91,
  0.94,
];
const clamp = (value) => Math.max(0, Math.min(1, value));

export function drawInstrument(ctx, kind, stage, w, h, time, theme) {
  const model = instruments[stage];
  const elapsed = time % 7600;
  const progress = clamp((elapsed - 2300) / 4150);
  const px = 7;
  const color = theme.ink;
  function text(value, x, y, size = 7, mono = true) {
    ctx.fillStyle = color;
    ctx.font = mono
      ? size + 'px "Geist Mono", monospace'
      : size + 'px "DM Sans", sans-serif';
    ctx.fillText(value, x, y);
  }
  function line(x, y, toX, toY, alpha = 0.35) {
    ctx.globalAlpha = alpha;
    ctx.strokeStyle = color;
    ctx.lineWidth = 0.65;
    ctx.beginPath();
    ctx.moveTo(x, y);
    ctx.lineTo(toX, toY);
    ctx.stroke();
    ctx.globalAlpha = 1;
  }
  ctx.fillStyle = color;
  ctx.strokeStyle = color;
  if (kind === 0) {
    text(model.console, px, 14, 9);
    const inputY = 20;
    ctx.globalAlpha = 0.48;
    ctx.strokeRect(px, inputY, w - px * 2, 22);
    ctx.globalAlpha = 1;
    const typed = model.command.slice(
      0,
      Math.floor(clamp((elapsed - 200) / 1650) * model.command.length),
    );
    text(
      typed +
        (elapsed < 2100 && Math.floor(elapsed / 190) % 2 === 0 ? "▍" : ""),
      px + 3,
      inputY + 13,
      6.8,
    );
    const pressed = elapsed >= 1900 && elapsed < 2380;
    ctx.fillStyle = pressed ? color : theme.side;
    ctx.fillRect(w - 39, 46, 32, 13);
    ctx.fillStyle = pressed ? theme.front : color;
    ctx.font = '7px "Geist Mono", monospace';
    ctx.fillText(model.action + " ▸", w - 36, 55);
    const reply =
      elapsed < 2300
        ? "Waiting for input"
        : model.replies[Math.min(2, Math.floor(progress * 3))];
    text(reply, px, Math.max(72, h - 8), 7);
  } else if (kind === 1) {
    text("DAY ONE / " + ["MENTOR", "ROOKIE", "STUDIO"][stage], px, 14, 7.4);
    text(
      String(Math.round(progress * model.count)).padStart(2, "0") +
        " / " +
        model.count,
      px,
      55,
      27,
      false,
    );
    text(model.unit, px, 68, 8);
    const left = px,
      right = w - px,
      top = 83,
      bottom = h - 12;
    if (bottom <= top) return;
    for (let i = 0; i < 4; i++)
      line(
        left,
        top + (i * (bottom - top)) / 3,
        right,
        top + (i * (bottom - top)) / 3,
        0.24,
      );
    const pos = progress * (trace.length - 1);
    const point = (i) => [
      left + ((right - left) * i) / (trace.length - 1),
      bottom - (bottom - top) * trace[i],
    ];
    ctx.beginPath();
    ctx.moveTo(...point(0));
    for (let i = 1; i <= Math.floor(pos); i++) ctx.lineTo(...point(i));
    const a = point(Math.floor(pos)),
      b = point(Math.ceil(pos)),
      f = pos % 1;
    const x = a[0] + (b[0] - a[0]) * f,
      y = a[1] + (b[1] - a[1]) * f;
    ctx.lineTo(x, y);
    ctx.strokeStyle = color;
    ctx.lineWidth = 1.35;
    ctx.stroke();
    ctx.fillStyle = color;
    ctx.fillRect(x - 1.4, y - 1.4, 2.8, 2.8);
  } else if (kind === 2) {
    text(model.check, px, 13, 8);
    for (let i = 0; i < 4; i++) {
      const block = (w - 2 * px) / 4,
        x = px + i * block;
      const bar = clamp(progress * 4.5 - i),
        barHeight = Math.max(0, h - 35);
      ctx.globalAlpha = 0.45;
      ctx.strokeRect(x, 20, block - 4, barHeight);
      ctx.globalAlpha = 1;
      ctx.fillStyle = color;
      ctx.fillRect(x, 20 + barHeight * (1 - bar), block - 4, barHeight * bar);
      text(model.names[i], x, h - 5, 5.8);
    }
  } else {
    text(model.output, px, 12, 7);
    text(
      progress === 1 ? model.artifact : Math.round(progress * 100) + "%",
      px,
      h - 10,
      14,
      false,
    );
    line(px, h - 4, w - px, h - 4, 0.3);
    ctx.fillRect(px, h - 5, (w - 2 * px) * progress, 1.6);
  }
}
