// Use the progress animation as the clock so the indicator and the slide stay in sync.
export function rotatePreview(control, advance, reducedMotion, pauseScene) {
  const bar = control.querySelector(".stage-progress");
  const toggle = control.querySelector("[data-playback]");
  const readout = control.querySelector(".readout");
  let paused = false;
  let explicitPlay = false;
  let visible = false;
  let clock;

  function sync() {
    const manual = paused || reducedMotion.matches;
    toggle.hidden = reducedMotion.matches;
    toggle.setAttribute(
      "aria-label",
      paused ? "Play machine preview" : "Pause machine preview",
    );
    toggle.setAttribute("aria-pressed", String(paused));
    readout.setAttribute("aria-live", manual ? "polite" : "off");
    if (
      manual ||
      !visible ||
      document.hidden ||
      (!explicitPlay && control.matches(":hover, :focus-within"))
    ) {
      clock.pause();
    } else {
      clock.play();
    }
  }

  function start() {
    clock?.cancel();
    clock = bar.animate(
      [{ transform: "scaleX(0)" }, { transform: "scaleX(1)" }],
      {
        duration: 8000,
        fill: "both",
      },
    );
    clock.onfinish = () => {
      advance();
      start();
    };
    sync();
  }

  toggle.addEventListener("click", () => {
    paused = !paused;
    explicitPlay = !paused;
    pauseScene(paused);
    sync();
  });
  for (const event of ["pointerenter", "pointerleave", "focusin"])
    control.addEventListener(event, sync);
  control.addEventListener("focusout", () => queueMicrotask(sync));
  reducedMotion.addEventListener("change", sync);
  document.addEventListener("visibilitychange", sync);
  new IntersectionObserver(([entry]) => {
    visible = entry.isIntersecting;
    sync();
  }).observe(control.closest(".hero-grid"));
  start();
  return () => {
    paused = true;
    explicitPlay = false;
    start();
  };
}
