// 在加载样式前执行，刷新页面时直接使用已保存的主题。
(() => {
  const root = document.documentElement;
  const key = "ksp.theme";
  try {
    if (localStorage.getItem(key) === "light") root.dataset.bsTheme = "light";
  } catch {
    // 禁用本地存储时沿用 HTML 的深色默认值。
  }

  document.addEventListener("DOMContentLoaded", () => {
    const button = document.getElementById("theme-toggle");
    button.addEventListener("click", () => {
      const theme = root.dataset.bsTheme === "dark" ? "light" : "dark";
      root.dataset.bsTheme = theme;
      try {
        localStorage.setItem(key, theme);
      } catch {
        // 当前页仍可切换。
      }
    });
    button.hidden = false;
  });
})();
