// Keep whole words together while the reading edge advances through individual letters.
export function prepareReadingSection(track, reducedMotion) {
  const paragraph = track.querySelector("p");
  const visual = paragraph.querySelector('[aria-hidden="true"]');
  const words = visual.textContent.trim().split(/\s+/);
  const letters = [];
  const fragment = document.createDocumentFragment();
  for (const word of words) {
    if (fragment.childNodes.length) fragment.append(" ");
    const group = document.createElement("span");
    group.className = "reveal-word";
    for (const character of word) {
      const letter = document.createElement("span");
      letter.textContent = character;
      letters.push(letter);
      group.append(letter);
    }
    fragment.append(group);
  }
  visual.replaceChildren(fragment);

  const feather = 11;
  let complete = false;
  let frame = 0;
  let travel = 1;
  let start = 0;
  let progress = -1;

  function measure() {
    const height = paragraph.getBoundingClientRect().height;
    const viewport = window.innerHeight;
    const inset = Math.min(viewport * 0.22, (viewport - height) / 2);
    const hold = inset >= 72 && !reducedMotion.matches;
    track.toggleAttribute("data-held", hold);
    track.style.setProperty("--reading-top", inset + "px");
    start = viewport * 0.85;
    travel = hold
      ? start - inset + track.clientHeight - height
      : viewport * 0.5 + height;
    schedule();
  }
  function paint() {
    frame = 0;
    progress = (start - track.getBoundingClientRect().top) / travel;
    if (progress >= 1) complete = true;
    const edge =
      (complete || reducedMotion.matches ? 1 : progress) *
      (letters.length + feather);
    letters.forEach((letter, i) => {
      const opacity = (
        0.3 +
        0.7 * Math.min(1, Math.max(0, (edge - i) / feather))
      ).toFixed(3);
      if (Number(letter.style.opacity) !== Number(opacity))
        letter.style.opacity = opacity;
    });
  }
  function schedule() {
    if (!frame) frame = requestAnimationFrame(paint);
  }
  new IntersectionObserver(([entry]) => {
    if (entry.isIntersecting)
      window.addEventListener("scroll", schedule, { passive: true });
    else window.removeEventListener("scroll", schedule);
    schedule();
  }).observe(track);
  new ResizeObserver(measure).observe(paragraph);
  window.addEventListener("resize", measure);
  reducedMotion.addEventListener("change", measure);
  measure();
  paint();

  // Only scale wheel travel while reading. Native touch, keys, and anchor links
  // move through the same sticky section using the browser's own scrolling.
  return (input) => {
    if (reducedMotion.matches || complete || input.event.type !== "wheel")
      return true;
    const ramp = Math.max(0, Math.min(1, progress / 0.2, (1 - progress) / 0.2));
    const ease = ramp * ramp * (3 - 2 * ramp);
    input.deltaY *= 1 - 0.45 * ease;
    return true;
  };
}
