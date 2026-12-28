// 同名任务按锚点区分。来源链接和日程仍由浏览器负责跳转、滚动和焦点。
(() => {
  const missions = new Map();
  for (const row of document.querySelectorAll("#flights .mission")) {
    missions.set(row.id, { row, button: row.querySelector(".mission-select"), craft: [] });
  }
  for (const craft of document.querySelectorAll("#spacecraft [data-source]")) {
    missions.get(craft.dataset.source)?.craft.push(craft);
  }

  let selected, current;
  function highlight(mission) {
    if (current === mission) return;
    for (const item of [current, mission]) {
      if (!item) continue;
      item.row.classList.toggle("is-linked", item === mission);
      for (const craft of item.craft) craft.classList.toggle("is-linked", item === mission);
    }
    current = mission;
  }

  function select(mission) {
    selected?.button.setAttribute("aria-pressed", "false");
    selected = mission;
    selected?.button.setAttribute("aria-pressed", "true");
    highlight(selected);
  }

  function followAnchor() {
    // 窄屏切换栏目时保留选择。
    if (location.hash === "#spacecraft" || location.hash === "#flights") return;
    select(missions.get(location.hash.slice(1)));
  }

  for (const mission of missions.values()) {
    const { row, button, craft } = mission;
    button.disabled = false;
    button.setAttribute("aria-pressed", "false");
    if (craft.length) button.setAttribute("aria-controls", craft.map(item => item.id).join(" "));
    button.addEventListener("click", () => {
      select(selected === mission ? null : mission);
      // 更新可分享的地址，不因选中或取消选中而滚动页面。
      const url = new URL(location.href);
      url.hash = selected?.row.id ?? "";
      history.replaceState(history.state, "", url);
    });
    for (const item of [row, ...craft]) {
      item.addEventListener("pointermove", event => {
        if (event.pointerType !== "touch") highlight(mission);
      });
      item.addEventListener("pointerleave", () => {
        if (current === mission) highlight(selected);
      });
      const control = item === row ? button : item.querySelector(".craft-details a");
      control.addEventListener("focus", () => {
        if (control.matches(":focus-visible")) highlight(mission);
      });
      control.addEventListener("blur", () => highlight(selected));
    }
  }
  window.addEventListener("hashchange", followAnchor);
  followAnchor();
})();
