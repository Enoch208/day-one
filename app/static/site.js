const descriptions = {
  Mentor: "Mentor remembers your goals and approved plans.",
  Rookie: "Rookie tests the quickstart on a clean machine.",
  Studio: "Studio rebuilds the verified setup for handoff."
};

for (const button of document.querySelectorAll("[data-role]")) {
  button.addEventListener("click", () => {
    for (const option of document.querySelectorAll("[data-role]")) {
      option.setAttribute("aria-pressed", String(option === button));
    }
    for (const plate of document.querySelectorAll("[data-plate]")) {
      plate.classList.toggle("selected", plate.dataset.plate === button.dataset.role);
    }
    document.querySelector("#role-description").textContent = descriptions[button.dataset.role];
  });
}

const storageKey = "day-one.request-draft.v1";
const form = document.querySelector("#request-form");
const summary = document.querySelector("#draft-summary");

function readDraft() {
  try {
    const draft = JSON.parse(localStorage.getItem(storageKey));
    if (draft && typeof draft.goal === "string" && typeof draft.source === "string") return draft;
  } catch {
    // Storage can be disabled in a private browser session.
  }
  return null;
}

if (form) {
  const draft = readDraft();
  if (draft) {
    form.elements.goal.value = draft.goal;
    form.elements.source.value = draft.source;
    form.elements.watch.checked = draft.watch === true;
  }
  form.addEventListener("input", (event) => event.target.setCustomValidity(""));
  form.addEventListener("submit", (event) => {
    event.preventDefault();
    const {source, goal, watch, profile} = form.elements;
    const url = URL.canParse(source.value) ? new URL(source.value) : null;
    if (!url || url.protocol !== "https:" || url.username || url.password) {
      source.setCustomValidity("Enter a public HTTPS documentation URL without embedded credentials.");
      source.reportValidity();
      return;
    }
    if (!goal.value.trim()) {
      goal.setCustomValidity("Describe the result you want to verify.");
      goal.reportValidity();
      return;
    }
    try {
      localStorage.setItem(storageKey, JSON.stringify({
        source: url.href, goal: goal.value.trim(), profile: profile.value, watch: watch.checked
      }));
      location.assign("/app");
    } catch {
      document.querySelector("#form-status").textContent = "This browser could not save your draft. Your inputs are still available here.";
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
    settings.textContent = "Stock Sprite · " + (draft.watch ? "Watch requested" : "Watch off");
    summary.replaceChildren(title, source, settings);
    document.querySelector("#draft-actions").hidden = false;
  }
  document.querySelector("#discard").addEventListener("click", () => {
    try {
      localStorage.removeItem(storageKey);
      summary.textContent = "You have no saved draft in this browser.";
      document.querySelector("#draft-actions").hidden = true;
      document.querySelector("#workspace-status").textContent = "Draft discarded.";
      document.querySelector(".page-title .button").focus();
    } catch {
      document.querySelector("#workspace-status").textContent = "The browser could not discard this draft.";
    }
  });
}
