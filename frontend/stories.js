export function enableStories(section, reducedMotion) {
  const nav = section.querySelector(".stories-rail nav");
  const links = [...nav.querySelectorAll("a")];
  const panels = links.map((link) =>
    document.getElementById(link.hash.slice(1)),
  );
  nav.setAttribute("role", "tablist");
  function show(index, animate) {
    links.forEach((link, i) => {
      const active = i === index;
      link.setAttribute("aria-selected", String(active));
      link.tabIndex = active ? 0 : -1;
      panels[i].hidden = !active;
    });
    if (animate && !reducedMotion.matches)
      panels[index].animate([{ opacity: 0.35 }, { opacity: 1 }], {
        duration: 300,
        easing: "ease-out",
      });
  }
  links.forEach((link, i) => {
    link.id = "tab-" + panels[i].id;
    link.setAttribute("role", "tab");
    link.setAttribute("aria-controls", panels[i].id);
    panels[i].setAttribute("role", "tabpanel");
    panels[i].setAttribute("aria-labelledby", link.id);
    panels[i].tabIndex = 0;
    link.addEventListener("click", (event) => {
      if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey)
        return;
      event.preventDefault();
      event.stopPropagation();
      show(i, true);
    });
    link.addEventListener("keydown", (event) => {
      const keys = {
        ArrowLeft: i - 1,
        ArrowRight: i + 1,
        ArrowUp: i - 1,
        ArrowDown: i + 1,
        Home: 0,
        End: links.length - 1,
      };
      if (!(event.key in keys)) return;
      event.preventDefault();
      const index = (keys[event.key] + links.length) % links.length;
      show(index, true);
      links[index].focus();
    });
  });
  function matchHash() {
    const index = links.findIndex((link) => link.hash === location.hash);
    if (index >= 0) show(index, false);
  }
  show(0, false);
  matchHash();
  window.addEventListener("hashchange", matchHash);
}
