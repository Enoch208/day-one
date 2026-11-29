export const storageKey = "day-one.request-draft.v1";

export function readDraft() {
  try {
    const draft = JSON.parse(localStorage.getItem(storageKey));
    if (
      draft &&
      typeof draft.goal === "string" &&
      typeof draft.source === "string"
    )
      return draft;
  } catch {
    // Storage can be disabled in a private browser session.
  }
  return null;
}
