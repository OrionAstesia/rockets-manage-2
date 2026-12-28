// 只记忆桌面侧栏的显示偏好。抽屉每次进入页面都从关闭状态开始。
(() => {
  const root = document.documentElement;
  const key = "ksp.sidebar";
  const desktop = matchMedia("(min-width: 992px)");
  let collapsed = false;
  try {
    collapsed = localStorage.getItem(key) === "collapsed";
  } catch {
    // 存储被禁用时默认展开。
  }
  root.classList.add("nav-ready");
  root.classList.toggle("nav-compact", collapsed);

  document.addEventListener("DOMContentLoaded", () => {
    const sidebar = document.getElementById("sidebar");
    const toggle = document.getElementById("sidebar-toggle");
    const drawer = document.getElementById("nav-drawer");
    const opener = document.getElementById("drawer-open");
    const closer = document.getElementById("drawer-close");

    function updateToggle() {
      toggle.setAttribute("aria-expanded", String(!collapsed));
      toggle.querySelector(".sidebar-label").textContent = collapsed ? "展开侧栏" : "收起侧栏";
    }
    updateToggle();
    toggle.addEventListener("click", () => {
      collapsed = !collapsed;
      root.classList.toggle("nav-compact", collapsed);
      updateToggle();
      try {
        localStorage.setItem(key, collapsed ? "collapsed" : "expanded");
      } catch {
        // 仍允许当前页面收起和展开。
      }
    });

    // 两种布局共用一份导航，showModal 负责限制焦点和 Esc 关闭。
    function placeSidebar() {
      const hadFocus = sidebar.contains(document.activeElement);
      if (desktop.matches) {
        if (drawer.open) drawer.close();
        if (drawer.contains(sidebar)) drawer.after(sidebar);
        if (hadFocus || document.activeElement === opener) toggle.focus();
      } else {
        drawer.append(sidebar);
        if (hadFocus) opener.focus();
      }
    }
    placeSidebar();
    desktop.addEventListener("change", placeSidebar);

    opener.addEventListener("click", () => {
      drawer.showModal();
      opener.setAttribute("aria-expanded", "true");
      closer.focus();
    });
    closer.addEventListener("click", () => drawer.close());
    drawer.addEventListener("click", event => {
      if (event.target === drawer) drawer.close();
    });
    drawer.addEventListener("close", () => {
      if (drawer.open) return;
      opener.setAttribute("aria-expanded", "false");
      if (!desktop.matches) opener.focus();
    });
    // 从浏览器前进/后退缓存恢复页面时，不让旧抽屉遮挡正文。
    window.addEventListener("pagehide", () => {
      if (drawer.open) drawer.close();
    });
  });
})();
