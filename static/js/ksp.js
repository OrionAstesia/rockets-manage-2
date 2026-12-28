// 弹窗关闭时清空存档内容，丢弃尚未返回的预览。
(() => {
  const dialog = document.getElementById("dlg-ksp");
  const form = dialog.querySelector("form");
  const picker = document.getElementById("ksp-picker");
  const file = document.getElementById("ksp-file");
  const result = document.getElementById("ksp-result");
  const error = document.getElementById("ksp-error");
  const again = document.getElementById("ksp-again");
  const submit = form.querySelector('[type="submit"]');
  let request;

  function busy(value) {
    picker.disabled = value || picker.hidden;
    submit.disabled = value;
    submit.textContent = value ? "正在读取…" : "预览航天器";
  }

  function reset() {
    request?.abort();
    request = null;
    form.reset();
    result.replaceChildren();
    error.replaceChildren();
    error.removeAttribute("role");
    result.hidden = again.hidden = error.hidden = true;
    picker.hidden = submit.hidden = false;
    busy(false);
  }

  function showError(message) {
    error.textContent = message;
    error.setAttribute("role", "alert");
    error.hidden = false;
    error.focus();
  }

  dialog.addEventListener("close", reset);
  again.addEventListener("click", () => {
    reset();
    file.focus();
  });
  form.addEventListener("submit", async event => {
    event.preventDefault();
    if (request || picker.hidden) return;
    if (file.files[0].size > 64 * 1024 * 1024) {
      showError("文件超过 64 MiB，请重新选择较小的存档。");
      return;
    }
    const body = new FormData(form);
    const controller = new AbortController();
    request = controller;
    error.hidden = true;
    error.removeAttribute("role");
    busy(true);
    try {
      const response = await fetch(form.action, {
        method: "POST", body, signal: controller.signal, redirect: "error",
      });
      const html = await response.text();
      if (controller.signal.aborted) return;
      if (!response.ok) {
        showError(response.status === 400 && response.headers.get("Content-Type")?.startsWith("text/plain")
          ? html : "无法预览，请刷新页面后重试。");
        return;
      }
      // 仅插入由 Django 模板转义的预览片段。
      result.innerHTML = html;
      result.hidden = again.hidden = false;
      picker.hidden = submit.hidden = true;
      file.value = "";
      result.focus({ preventScroll: true });
      dialog.querySelector(".app-dialog-body").scrollTop = 0;
    } catch (err) {
      if (!controller.signal.aborted) showError("读取失败，请检查连接后重试。");
    } finally {
      if (request === controller) {
        request = null;
        busy(false);
      }
    }
  });
})();
