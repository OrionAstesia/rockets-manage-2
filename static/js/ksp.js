// 浏览器留存本次选择的文件。确认时重传，只提交签名和用户的决定。
(() => {
  const dialog = document.getElementById("dlg-ksp");
  const form = dialog.querySelector("form");
  const picker = document.getElementById("ksp-picker");
  const file = document.getElementById("ksp-file");
  const result = document.getElementById("ksp-result");
  const error = document.getElementById("ksp-error");
  const again = document.getElementById("ksp-again");
  const submit = form.querySelector('[type="submit"]');
  const selection = document.getElementById("ksp-selection");
  const countLabel = document.getElementById("ksp-count");
  const hint = document.getElementById("ksp-blocked");
  let request;
  let saving = false;

  function updateControls() {
    const choices = result.querySelectorAll('[name="selected"]');
    const count = result.querySelectorAll('[name="selected"]:checked').length;
    const blocked = result.querySelector('[name="acknowledged"]:not(:checked)');
    submit.disabled = !!request || (picker.hidden && (!count || !!blocked));
    if (request) submit.textContent = saving ? "正在同步…" : "正在读取…";
    else submit.textContent = picker.hidden ? "确认同步" : "预览差异";
    selection.hidden = !picker.hidden;
    countLabel.textContent = "已选 " + count + " 艘";
    if (!choices.length) hint.textContent = "没有可写入的变更";
    else if (!count) hint.textContent = "请勾选要同步的航天器";
    else if (blocked) hint.textContent = "请先确认风险提示";
    else hint.textContent = "将写入目标存档";
    picker.disabled = !!request;
    result.disabled = again.disabled = saving;
    for (const button of dialog.querySelectorAll("[data-close-dialog]")) button.disabled = saving;
  }

  function clearPreview() {
    result.replaceChildren();
    result.hidden = again.hidden = true;
    picker.hidden = false;
  }

  function reset() {
    request?.abort();
    request = null;
    form.reset();
    clearPreview();
    error.replaceChildren();
    error.removeAttribute("role");
    error.hidden = true;
    updateControls();
  }

  function showError(message) {
    clearPreview();
    error.textContent = message;
    error.setAttribute("role", "alert");
    error.hidden = false;
    error.focus();
  }

  // 确认发出后无法靠中止浏览器请求撤销写入，等服务端返回结果。
  dialog.addEventListener("cancel", event => {
    if (saving) event.preventDefault();
  });
  dialog.addEventListener("click", event => {
    if (saving && event.target === dialog) event.stopPropagation();
  });
  dialog.addEventListener("close", reset);
  result.addEventListener("change", updateControls);
  again.addEventListener("click", () => {
    reset();
    file.focus();
  });
  form.addEventListener("submit", async event => {
    event.preventDefault();
    if (request || submit.disabled) return;
    if (file.files[0].size > 64 * 1024 * 1024) {
      showError("文件超过 64 MiB，请重新选择较小的存档。");
      return;
    }
    const body = new FormData(form);
    const controller = new AbortController();
    request = controller;
    saving = picker.hidden;
    error.hidden = true;
    error.removeAttribute("role");
    updateControls();
    try {
      const response = await fetch(saving ? form.dataset.confirm : form.action, {
        method: "POST", body, signal: controller.signal, redirect: "error",
      });
      if (!response.ok) {
        const message = response.status === 400 && response.headers.get("Content-Type")?.startsWith("text/plain")
          ? await response.text() : "请求失败，请刷新页面后重试。";
        if (!controller.signal.aborted) showError(message);
        return;
      }
      if (saving) {
        const { url } = await response.json();
        // 路径相同时仅修改锚点不会重新请求清单。
        const target = new URL(url, location.href);
        if (location.pathname === target.pathname && !location.search) {
          history.replaceState(history.state, "", target);
          location.reload();
        } else {
          location.assign(target);
        }
        return;
      }
      const html = await response.text();
      if (controller.signal.aborted) return;
      result.innerHTML = html;
      result.hidden = again.hidden = false;
      picker.hidden = true;
      result.focus({ preventScroll: true });
      dialog.querySelector(".app-dialog-body").scrollTop = 0;
    } catch (err) {
      if (!controller.signal.aborted) {
        showError(saving ? "未收到同步结果，请刷新清单后重新预览。" : "读取失败，请检查连接后重试。");
      }
    } finally {
      if (request === controller) {
        request = null;
        saving = false;
        updateControls();
      }
    }
  });
})();
