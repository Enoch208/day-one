import { readDraft, storageKey } from "./draft.js";
import { createArchitecture } from "./architecture.js";
import { createScene } from "./scene.js";
import { stages } from "./stages.js";

import Lenis from "lenis";
import { enableStories } from "./stories.js";
import { animateFolds } from "./folds.js";
import { prepareReadingSection } from "./statement.js";
import { rotatePreview } from "./rotation.js";

const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)");
if (document.body.classList.contains("observatory-page")) {
  const paceReading = prepareReadingSection(
    document.querySelector(".reading-track"),
    reducedMotion,
  );
  new Lenis({ autoRaf: true, anchors: true, virtualScroll: paceReading });
  animateFolds(document.querySelector(".folds canvas"), reducedMotion);
  enableStories(document.querySelector(".run-stories"), reducedMotion);
}

for (const control of document.querySelectorAll("[data-stage-control]")) {
  const scene = document.querySelector(
    `canvas[data-scene="${control.dataset.stageControl}"]`,
  );
  const overview = control.dataset.stageControl === "overview";
  const machine = overview
    ? createScene(scene, (index, replay) => {
        manual?.();
        machine.replay();
        if (index !== current) select(index);
        const description = control.querySelector("[data-copy]");
        if (description)
          description.textContent = replay
            ? stages[index].copy
            : stages[index].detail;
      })
    : createArchitecture(scene, reducedMotion, (index) => select(index));
  const buttons = [...control.querySelectorAll("[data-stage]")];
  const copy = control.querySelector(".readout, .workflow-detail");
  let current = 0;
  function select(index) {
    current = index;
    buttons.forEach((button, i) =>
      button.setAttribute("aria-pressed", String(i === index)),
    );
    for (const [field, value] of Object.entries(stages[index])) {
      const element = control.querySelector(`[data-${field}]`);
      if (element) element.textContent = value;
    }
    if (!reducedMotion.matches)
      copy.animate([{ opacity: 0.35 }, { opacity: 1 }], {
        duration: 300,
        easing: "ease-out",
      });
    machine.select(index);
  }
  const manual =
    control.dataset.stageControl === "overview"
      ? rotatePreview(
          control,
          () => select((current + 1) % buttons.length),
          reducedMotion,
          machine.pause,
        )
      : null;
  buttons.forEach((button, index) =>
    button.addEventListener("click", () => {
      manual?.();
      if (index !== current) select(index);
    }),
  );
}

for (const tile of document.querySelectorAll("[data-open-target]")) {
  tile.addEventListener("click", () => {
    document.getElementById(tile.dataset.openTarget).open = true;
  });
}

const menu = document.querySelector(".menu");
const header = document.querySelector(".masthead");
let lastScroll = window.scrollY;
window.addEventListener(
  "scroll",
  () => {
    const y = Math.max(0, window.scrollY);
    if (Math.abs(y - lastScroll) < 8) return;
    header.classList.toggle(
      "is-away",
      y > header.offsetHeight && y > lastScroll && !menu.open,
    );
    lastScroll = y;
  },
  { passive: true },
);

document.addEventListener("keydown", (event) => {
  if (event.key === "Escape" && menu.open) {
    menu.open = false;
    menu.querySelector("summary").focus();
  }
});
document.addEventListener("click", (event) => {
  if (menu.open && (!menu.contains(event.target) || event.target.closest("a")))
    menu.open = false;
});
const form = document.querySelector("#request-form");
const summary = document.querySelector("#draft-summary");

if (form) {
  const draft = form.dataset.target ? null : readDraft();
  if (draft) {
    form.elements.goal.value = draft.goal;
    form.elements.source.value = draft.source;
    form.elements.watch.checked = draft.watch === true;
  }
  form.addEventListener("input", (event) => event.target.setCustomValidity(""));
  form.addEventListener("submit", (event) => {
    event.preventDefault();
    const { source, goal, watch, profile } = form.elements;
    const url = URL.canParse(source.value) ? new URL(source.value) : null;
    if (!url || url.protocol !== "https:" || url.username || url.password) {
      source.setCustomValidity(
        "Enter a public HTTPS documentation URL without embedded credentials.",
      );
      source.reportValidity();
      return;
    }
    if (!goal.value.trim()) {
      goal.setCustomValidity("Describe the result you want to verify.");
      goal.reportValidity();
      return;
    }
    try {
      localStorage.setItem(
        storageKey,
        JSON.stringify({
          source: url.href,
          goal: goal.value.trim(),
          profile: profile.value,
          watch: watch.checked,
        }),
      );
      location.assign("/app");
    } catch {
      document.querySelector("#form-status").textContent =
        "This browser could not save your draft. Your inputs are still available here.";
    }
  });
}

if (summary) {
  const draft = readDraft();
  if (draft) {
    const title = document.createElement("strong");
    title.textContent = draft.goal;
    const source = document.createElement("p");
    source.textContent = draft.source;
    const settings = document.createElement("p");
    settings.textContent =
      "Stock Sprite · " + (draft.watch ? "Watch requested" : "Watch off");
    summary.replaceChildren(title, source, settings);
    document.querySelector("#draft-actions").hidden = false;
  }
  document.querySelector("#discard").addEventListener("click", () => {
    try {
      localStorage.removeItem(storageKey);
      summary.textContent = "You have no saved draft in this browser.";
      document.querySelector("#draft-actions").hidden = true;
      document.querySelector("#workspace-status").textContent =
        "Draft discarded.";
      document.querySelector("#credential")?.focus();
    } catch {
      document.querySelector("#workspace-status").textContent =
        "The browser could not discard this draft.";
    }
  });
}
