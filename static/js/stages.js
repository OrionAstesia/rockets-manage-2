// 只保存固定选择。重算、移动和重新编号后，从新表格读取服务端已经格式化的值。
(() => {
  const section = document.getElementById("stage-analysis");
  const key = "rocket.stage." + section.dataset.rocket;
  const readout = section.querySelector(".stage-readout");
  const figure = section.querySelector(".stage-figure");
  const canvas = section.querySelector(".stage-canvas");
  const nodes = new Map(Array.from(section.querySelectorAll(".stage-node"), node => [node.dataset.stage, node]));
  const stages = new Map();
  for (const row of section.querySelectorAll("tr[data-stage]")) {
    const id = row.dataset.stage;
    stages.set(id, { id, row, node: nodes.get(id), button: row.querySelector(".stage-select") });
  }

  let selected;
  try {
    selected = stages.get(sessionStorage.getItem(key));
    if (!selected) sessionStorage.removeItem(key);
  } catch { /* 禁用存储时仍可在本页选级。 */ }
  if (!stages.size) return;
  // 表格自上而下，默认显示最底一级，包括旧编号。
  selected ??= stages.get(section.querySelector("tbody tr:last-child").dataset.stage);
  let current;

  function mark(stage, pressed) {
    stage.button.setAttribute("aria-pressed", pressed);
    stage.node?.setAttribute("aria-pressed", pressed);
  }

  function show(stage, reveal = true) {
    if (current !== stage) {
      current?.row.classList.remove("is-current");
      current?.node?.classList.remove("is-current");
      current = stage;
      stage.row.classList.add("is-current");
      stage.node?.classList.add("is-current");
      for (const output of readout.querySelectorAll("[data-output]")) {
        output.textContent = stage.row.querySelector('[data-value="' + output.dataset.output + '"]').textContent.trim();
      }
    }
    readout.querySelector("small").textContent = stage === selected ? "已选中" : "预览";
    // 仅滚动图纸内部，避免悬停或切换焦点时带动整个页面。
    if (reveal && stage.node && figure.open && canvas.scrollHeight > canvas.clientHeight) {
      const { top, bottom } = stage.node.getBoundingClientRect();
      const frame = canvas.getBoundingClientRect();
      if (top < frame.top) canvas.scrollTop += top - frame.top;
      else if (bottom > frame.bottom) canvas.scrollTop += bottom - frame.bottom;
    }
  }

  for (const stage of stages.values()) {
    mark(stage, stage === selected);
    for (const element of [stage.node, stage.row]) {
      if (!element) continue;
      const button = element === stage.row ? stage.button : stage.node;
      button.disabled = false;
      button.addEventListener("click", () => {
        mark(selected, false);
        selected = stage;
        mark(selected, true);
        show(selected);
        try { sessionStorage.setItem(key, stage.id); } catch { /* 仅保留本页选择。 */ }
      });
      element.addEventListener("pointerenter", event => {
        if (event.pointerType !== "touch") show(stage, element === stage.row);
      });
      element.addEventListener("pointerleave", () => {
        if (current === stage) show(selected, element === stage.row);
      });
      element.addEventListener("focusin", event => {
        if (event.target.matches(":focus-visible")) show(stage);
      });
      element.addEventListener("focusout", event => {
        if (current === stage && !element.contains(event.relatedTarget)) show(selected);
      });
    }
  }
  readout.hidden = false;
  figure?.addEventListener("toggle", () => show(current));
  show(selected);
})();
