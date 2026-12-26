// 模拟结果由服务器计算。表单草稿与当前结果不同时，避免把旧载荷带入计划。
const inputs = document.getElementById("performance-inputs");
const planButton = document.querySelector('[data-open-dialog="dlg-plan"]');
if (inputs && planButton) {
  const notice = document.getElementById("performance-stale");
  const checkInputs = () => {
    const changed = Array.from(inputs.elements).some((field) => {
      if (field.tagName === "SELECT") {
        const initial = Array.from(field.options).findIndex((option) => option.defaultSelected);
        return field.selectedIndex !== Math.max(0, initial);
      }
      return field.tagName === "INPUT" && (field.value !== field.defaultValue || !field.validity.valid);
    });
    planButton.disabled = changed;
    notice.hidden = !changed;
  };
  inputs.addEventListener("input", checkInputs);
  window.addEventListener("pageshow", checkInputs);
}
