// 让菜单和图标提示位于表格滚动区之外，靠近触发按钮且避开视口边缘。
(() => {
  if (!HTMLElement.prototype.showPopover) return;

  function place(panel, trigger, above) {
    const rect = trigger.getBoundingClientRect();
    const gap = 8;
    const width = panel.offsetWidth;
    const height = panel.offsetHeight;
    const left = above ? rect.left + (rect.width - width) / 2 : rect.right - width;
    const fitsAbove = rect.top >= height + gap * 2;
    const useTop = fitsAbove && (above || rect.bottom + height + gap * 2 > innerHeight);
    const top = useTop ? rect.top - height - gap : rect.bottom + gap;
    panel.style.left = Math.max(gap, Math.min(left, innerWidth - width - gap)) + "px";
    panel.style.top = Math.max(gap, Math.min(top, innerHeight - height - gap)) + "px";
  }

  // 提示文字与按钮的可访问名称相同，读屏只读一次。
  const tip = document.createElement("div");
  tip.className = "app-tip";
  tip.popover = "manual";
  tip.setAttribute("aria-hidden", "true");
  document.body.append(tip);
  let pending;

  function hideTip() {
    cancelAnimationFrame(pending);
    if (tip.matches(":popover-open")) tip.hidePopover();
  }

  function showTip(event) {
    const target = event.target.closest("[data-tip]");
    if (!target || target.disabled || event.pointerType === "touch") return;
    if (event.type === "focusin" && !target.matches(":focus-visible")) return;
    // 等当前的焦点转移、菜单或弹窗打开完成，避免在其显示过程中嵌套打开提示。
    cancelAnimationFrame(pending);
    pending = requestAnimationFrame(() => {
      if (!target.isConnected || !target.getClientRects().length) return;
      if (target.popoverTargetElement?.matches(":popover-open")) return;
      tip.textContent = target.getAttribute("aria-label") || target.dataset.tip;
      if (!tip.matches(":popover-open")) tip.showPopover();
      place(tip, target, true);
    });
  }
  document.addEventListener("pointerover", showTip);
  document.addEventListener("focusin", event => {
    // Tab 离开菜单后立即让出视线，避免遮住下一个控件。
    const menu = document.querySelector(".app-menu:popover-open");
    if (menu && !menu.contains(event.target) && event.target.popoverTargetElement !== menu) {
      menu.hidePopover();
    }
    showTip(event);
  });
  document.addEventListener("pointerout", hideTip);
  document.addEventListener("focusout", hideTip);
  document.addEventListener("pointerdown", hideTip);
  document.addEventListener("keydown", event => {
    if (event.key === "Escape") hideTip();
  });

  // 原生 popover 处理外部点击、Esc 与 Tab 顺序。方向键可在可用操作之间移动。
  for (const trigger of document.querySelectorAll("[popovertarget]")) {
    const panel = trigger.popoverTargetElement;
    const items = () => [...panel.querySelectorAll(":scope > :is(a[href], button:enabled)")];
    trigger.addEventListener("keydown", event => {
      if (event.key !== "ArrowDown") return;
      event.preventDefault();
      if (!panel.matches(":popover-open")) trigger.click();
      items()[0]?.focus({ preventScroll: true });
    });
    panel.addEventListener("keydown", event => {
      if (!["ArrowUp", "ArrowDown", "Home", "End"].includes(event.key)) return;
      event.preventDefault();
      const list = items();
      if (!list.length) return;
      let index = list.indexOf(document.activeElement);
      if (event.key === "Home") index = 0;
      if (event.key === "End") index = list.length - 1;
      if (event.key === "ArrowUp") index = (index + list.length - 1) % list.length;
      if (event.key === "ArrowDown") index = (index + 1) % list.length;
      list[index].focus();
    });
    panel.addEventListener("toggle", () => {
      hideTip();
      if (!panel.matches(":popover-open")) return;
      place(panel, trigger, false);
      if (trigger.matches(":focus-visible")) items()[0]?.focus({ preventScroll: true });
    });
  }

  function reposition() {
    hideTip();
    const menu = document.querySelector(".app-menu:popover-open");
    if (!menu) return;
    const trigger = document.querySelector('[popovertarget="' + menu.id + '"]');
    place(menu, trigger, false);
  }
  window.addEventListener("resize", reposition);
  document.addEventListener("scroll", reposition, true);
})();
