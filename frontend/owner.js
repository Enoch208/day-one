import { readDraft, storageKey } from "./draft.js";

const find = (selector) => document.querySelector(selector);
const feedback = find("#action-status");
const requestView = find("#request");

async function api(path, {method = "POST", body, headers = {}} = {}) {
  const response = await fetch(path, {
    method, headers: {"Content-Type": "application/json", ...headers},
    body: body === undefined ? undefined : JSON.stringify(body), cache: "no-store",
  });
  if (response.status === 204) return null;
  const data = await response.json();
  if (!response.ok) {
    throw new Error(typeof data.detail === "string" ? data.detail : "Check the inputs and try again.");
  }
  return data;
}

function onAction(element, eventType, run) {
  if (!element) return;
  element.addEventListener(eventType, async (event) => {
    event.preventDefault();
    const control = event.submitter || element;
    if (control.disabled) return;
    control.disabled = true;
    feedback.textContent = "Working…";
    try {
      await run();
      if (feedback.textContent === "Working…") feedback.textContent = "";
    } catch (error) {
      feedback.textContent = error.message;
    } finally {
      control.disabled = false;
    }
  });
}

const login = find("#sign-in");
onAction(login, "submit", async () => {
  const input = find("#credential");
  try {
    await api("/api/session", {headers: {Authorization: "Bearer " + input.value}});
    if (readDraft()) location.assign("/app/requests/new");
    else location.reload();
  } finally {
    input.value = "";
  }
});
onAction(find("#sign-out"), "click", async () => {
  await api("/api/session", {method: "DELETE"});
  location.replace("/app");
});

const preflightForm = find("#preflight");
if (preflightForm) {
  let reviewed;
  const urlFields = find("#url-fields");
  const review = find("#review");
  const inputs = preflightForm.elements;

  function clearReview() {
    reviewed = null;
    review.hidden = true;
    const needsUrl = inputs.guide.value === "url";
    urlFields.hidden = !needsUrl;
    if (find("#seed-details")) find("#seed-details").hidden = inputs.guide.value !== "seed";
    inputs.source.required = needsUrl;
    inputs.goal.required = needsUrl;
  }
  const draft = inputs.guide.value === "url" ? readDraft() : null;
  const watchChoice = find("#review-watch");
  if (draft) {
    inputs.source.value = draft.source;
    inputs.goal.value = draft.goal;
  }
  clearReview();
  preflightForm.addEventListener("input", clearReview);
  function candidate() {
    if (inputs.guide.value === "seed") return {target_id: preflightForm.dataset.target};
    return inputs.guide.value === "url"
      ? {url: inputs.source.value, goal: inputs.goal.value}
      : {guide: inputs.guide.value};
  }

  function renderPlan(plan) {
    const fields = [
      ["Goal", plan.goal],
      ["Source", plan.source_url],
      ["Runtime", plan.profile],
      ["Steps", plan.steps?.join(" → ")],
      ["Execution", plan.assessment?.reason],
    ];
    const details = fields.filter(([, value]) => value).map(([label, value]) => {
      const row = document.createElement("div");
      const term = document.createElement("dt");
      const description = document.createElement("dd");
      term.textContent = label;
      description.textContent = value;
      row.append(term, description);
      return row;
    });
    find("#review-summary").replaceChildren(...details);
    find("#review-plan").textContent = JSON.stringify(plan, null, 2);
  }

  onAction(preflightForm, "submit", async () => {
    clearReview();
    const body = candidate();
    if (body.goal?.length > inputs.goal.maxLength) throw new Error(`Shorten your goal to ${inputs.goal.maxLength} characters before previewing it.`);
    const result = await api("/api/preflight", {body});
    if (JSON.stringify(body) !== JSON.stringify(candidate())) return;
    reviewed = {
      consent: result.review_id ? {revision: result.revision, review_id: result.review_id}
        : {revision: result.revision, guide: body.guide},
      key: crypto.randomUUID(),
    };
    renderPlan(result.plan);
    if (watchChoice) {
      find("#review-watch-label").hidden = !result.review_id;
      watchChoice.checked = Boolean(draft?.watch === true && body.url === draft.source && body.goal === draft.goal);
    }
    find("#reviewed-example").hidden = result.reviewed_example !== "pyyaml";
    find("#approve-request").textContent = result.plan.assessment?.execution === "BLOCKED"
      ? "Approve and save request" : "Approve and queue";
    review.hidden = false;
  });
  onAction(find("#approve-request"), "click", async () => {
    const snapshot = reviewed;
    if (!snapshot) return;
    const watchSource = Boolean(snapshot.consent.review_id && watchChoice?.checked);
    const submission = {idempotency_key: snapshot.key, watch_source: watchSource};
    const submittedDraft = draft && inputs.guide.value === "url" && draft.source === inputs.source.value
      && draft.goal === inputs.goal.value;
    const approved = await api("/api/approvals", {body: snapshot.consent});
    const job = await api("/api/requests", {body: {...submission, revision: approved.revision}});
    if (submittedDraft && JSON.stringify(readDraft()) === JSON.stringify(draft)) {
      try { localStorage.removeItem(storageKey); } catch { /* The request is already saved. */ }
    }
    location.assign("/app/requests/" + encodeURIComponent(job.request_id));
  });
}

if (requestView) {
  const key = encodeURIComponent(requestView.dataset.key);
  const base = "/api/requests/" + key;
  if (["QUEUED", "RUNNING"].includes(requestView.dataset.state)) {
    const stream = new EventSource("/api/runs/" + key + "/events");
    stream.addEventListener("run", (event) => {
      if (Number(event.lastEventId) <= Number(requestView.dataset.cursor)) return;
      requestView.dataset.cursor = event.lastEventId;
      const item = JSON.parse(event.data);
      const line = document.createElement("li");
      line.textContent = [item.kind, item.payload.step || item.payload.reason, item.occurred_at].filter(Boolean).join(" · ");
      find("#history").append(line);
      if (["finished", "blocked", "cancelled"].includes(item.kind)) {
        stream.close();
        location.reload();
      }
    });
    window.addEventListener("pagehide", () => stream.close(), {once: true});
  }
  let publication;
  let activeSlug;
  function showPublication(value) {
    const link = find("#public-link");
    activeSlug = value?.slug;
    link.replaceChildren();
    find("#revoke").hidden = !activeSlug;
    find("#publish").hidden = Boolean(activeSlug && value.digest === publication.digest);
    if (activeSlug) {
      const anchor = document.createElement("a");
      anchor.href = "/r/" + encodeURIComponent(activeSlug);
      anchor.textContent = "Open approved replay";
      link.append(anchor);
    }
  }

  for (const button of requestView.querySelectorAll("[data-action]")) {
    onAction(button, "click", async () => {
      const action = button.dataset.action;
      if (action === "preview") {
        publication = await api(base + "/publication-preview");
        find("#public-fields").textContent = JSON.stringify(publication.projection, null, 2);
        find("#publication").hidden = false;
        showPublication(publication.publication);
        return;
      }
      if (action === "claim" || action === "release") {
        const body = {generation: Number(button.dataset.generation)};
        if (action === "release") {
          if (!find("#release-confirm").checked) throw new Error("Confirm that your work is saved before release.");
          body.confirm_release = true;
        }
        const result = await api("/api/handoffs/" + key + "/" + action, {body});
        if (button.textContent === "Show workspace path") {
          const studio = result.receipt.studio;
          feedback.textContent = studio
            ? `Open ${studio.name} with sprite console -o ${studio.org} -s ${studio.name}, then cd ${result.workspace}`
            : result.workspace;
          return;
        }
      } else if (action === "watch") {
        await api(requestView.dataset.watchBase, {body: {revision: requestView.dataset.revision}});
      } else if (action === "pause-watch") {
        await api(requestView.dataset.watchBase + "/" + encodeURIComponent(button.dataset.watch), {method: "DELETE"});
      } else if (action === "experiment") {
        await api(base + "/experiment", {body: {allow_fixture_install: true, repair_mode: "fixture"}});
      } else {
        await api(base + "/" + action);
      }
      location.reload();
    });
  }
  onAction(find("#publish"), "click", async () => {
    const published = await api("/api/publications", {
      body: {preview_id: publication.preview_id, digest: publication.digest, approve_publication: true}
    });
    showPublication(published);
  });
  onAction(find("#revoke"), "click", async () => {
    await api("/api/publications/" + encodeURIComponent(activeSlug), {method: "DELETE"});
    find("#publication").hidden = true;
    publication = null;
    feedback.textContent = "Public access revoked.";
  });
}

const sourceApproval = find("#approve-monitoring");
onAction(sourceApproval, "click", async () => {
  const approved = await api("/api/approvals", {body: {
    review_id: Number(sourceApproval.dataset.review), revision: sourceApproval.dataset.revision,
    execution_hosts: [], effects: [], allow_reviewed_credential: false,
  }});
  if (!approved.current) throw new Error("The approved revision changed. Reload and review the latest source.");
  await api("/api/url-watch", {body: {revision: approved.revision}});
  location.reload();
});
