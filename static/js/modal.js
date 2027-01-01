// 主页按查询参数从服务端加载弹窗，其他列表直接打开页内的 dialog。
document.addEventListener("DOMContentLoaded", () => {
  // 页内弹窗和经 GET 加载的存档操作均会进入原生 dialog。
  for (const trigger of document.querySelectorAll('[data-open-dialog], main a[href^="?action="]')) {
    trigger.setAttribute("aria-haspopup", "dialog");
  }

  function findOpener(dialog) {
    const button = document.querySelector('[data-open-dialog="' + dialog.id + '"]');
    if (button || dialog.id !== "dlg-task") return button;
    const fields = dialog.querySelector("form").elements;
    return Array.from(document.querySelectorAll('main a[href^="?action="]')).find(link => {
      const params = new URL(link.href).searchParams;
      return ["action", "entity", "pk"].every(key =>
        params.get(key) === (fields.namedItem(key)?.value ?? null)
      );
    });
  }

  function openDialog(dialog, opener) {
    const menu = opener?.closest(".app-menu");
    if (menu?.hidePopover) {
      if (menu.matches(":popover-open")) menu.hidePopover();
      opener = document.querySelector('[popovertarget="' + menu.id + '"]');
    }
    dialog.addEventListener("close", () => {
      (opener || document.getElementById("main-content")).focus();
      // 关闭服务端打开的任务后，刷新页面也应停留在存档主页。
      if (dialog.id === "dlg-task") {
        const url = new URL(location.href);
        for (const key of ["action", "entity", "pk"]) url.searchParams.delete(key);
        history.replaceState(history.state, "", url);
      }
    }, { once: true });
    dialog.showModal();
    dialog.querySelector(".app-dialog-body").scrollTop = 0;
    // 定位到错误摘要或首个无效字段，保留 Django 已回填的输入。
    const error = dialog.querySelector('[role="alert"], [aria-invalid="true"]');
    if (error) {
      error.focus({ preventScroll: true });
      error.scrollIntoView({ block: "center", behavior: "instant" });
    }
  }

  document.body.addEventListener("click", event => {
    const opener = event.target.closest("[data-open-dialog]");
    if (opener) {
      const dialog = document.getElementById(opener.dataset.openDialog);
      if (dialog) {
        // 有脚本时沿用焦点和菜单管理，无脚本时由 commandfor 打开弹窗。
        event.preventDefault();
        openDialog(dialog, opener);
      }
      return;
    }
    const dialog = event.target.closest("dialog.app-dialog");
    // 表单内跳转只移动焦点，保留当前任务的 URL 锚点。
    const link = event.target.closest(".error-summary a");
    if (dialog && link) {
      const control = document.getElementById(link.hash.slice(1));
      if (control && dialog.contains(control)) {
        event.preventDefault();
        control.focus();
      }
    }
    if (dialog && (event.target === dialog || event.target.closest("[data-close-dialog]"))) {
      event.preventDefault();
      dialog.close();
    }
  });

  const toOpen = document.querySelector("dialog.app-dialog[data-open]");
  if (toOpen) openDialog(toOpen, findOpener(toOpen));

  // 停留阅读或键盘聚焦时暂停自动消失，移开后重新计时。
  document.querySelectorAll("[data-toast]").forEach(toast => {
    const life = toast.classList.contains("app-toast--error") ? 6000 : 3500;
    let timer;
    function leave() {
      clearTimeout(timer);
      if (toast.classList.contains("app-toast--leaving")) return;
      if (matchMedia("(prefers-reduced-motion: reduce)").matches) {
        toast.remove();
        return;
      }
      toast.classList.add("app-toast--leaving");
      toast.addEventListener("animationend", () => toast.remove(), { once: true });
      setTimeout(() => toast.remove(), 600);
    }
    function schedule() {
      clearTimeout(timer);
      if (!toast.matches(":hover, :focus-within")) timer = setTimeout(leave, life);
    }
    toast.addEventListener("click", leave);
    toast.addEventListener("pointerenter", () => clearTimeout(timer));
    toast.addEventListener("pointerleave", schedule);
    toast.addEventListener("focusin", () => clearTimeout(timer));
    toast.addEventListener("focusout", () => queueMicrotask(schedule));
    schedule();
  });
});
