// 主页按查询参数从服务端加载弹窗，其他列表直接打开页内的 dialog。
document.addEventListener("DOMContentLoaded", () => {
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
    dialog.addEventListener("close", () => opener?.focus(), { once: true });
    dialog.showModal();
    // 定位到错误摘要或首个无效字段，保留 Django 已回填的输入。
    const error = dialog.querySelector('[role="alert"], [aria-invalid="true"]');
    if (error) {
      error.focus();
      error.scrollIntoView({ block: "center" });
    }
  }

  document.body.addEventListener("click", event => {
    const opener = event.target.closest("[data-open-dialog]");
    if (opener) {
      const dialog = document.getElementById(opener.dataset.openDialog);
      if (dialog) openDialog(dialog, opener);
      return;
    }
    const dialog = event.target.closest("dialog.app-dialog");
    if (dialog && (event.target === dialog || event.target.closest("[data-close-dialog]"))) {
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
