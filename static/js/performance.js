// 模拟结果由服务器计算。表单草稿与当前结果不同时，避免把旧载荷带入计划。
const inputs = document.getElementById("performance-inputs");
const planButton = document.querySelector('[data-open-dialog="dlg-plan"]');
const notice = document.getElementById("performance-stale");
// 无效的 GET 参数也要把键盘用户带回首个出错的输入框。
inputs?.querySelector('[aria-invalid="true"]')?.focus();
if (inputs && notice) {
  const checkInputs = () => {
    const changed = Array.from(inputs.elements).some((field) => {
      if (field.tagName === "SELECT") {
        const initial = Array.from(field.options).findIndex((option) => option.defaultSelected);
        return field.selectedIndex !== Math.max(0, initial);
      }
      return field.tagName === "INPUT" && (field.value !== field.defaultValue || !field.validity.valid);
    });
    if (planButton) planButton.disabled = changed;
    notice.hidden = !changed;
  };
  inputs.addEventListener("input", checkInputs);
  inputs.addEventListener("change", checkInputs);
  window.addEventListener("pageshow", checkInputs);
}
