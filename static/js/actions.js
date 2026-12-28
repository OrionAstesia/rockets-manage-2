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

  // 原生 popover 处理外部点击、Esc、Tab 顺序和按钮的展开状态。
  for (const trigger of document.querySelectorAll("[popovertarget]")) {
    const panel = trigger.popoverTargetElement;
    panel.addEventListener("toggle", () => {
      hideTip();
      if (panel.matches(":popover-open")) place(panel, trigger, false);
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
