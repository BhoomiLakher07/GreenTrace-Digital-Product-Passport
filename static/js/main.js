document.addEventListener("DOMContentLoaded", () => {
  if (window.lucide) window.lucide.createIcons();
  const toggle = document.getElementById("menuToggle");
  const sidebar = document.getElementById("sidebar");
  if (toggle && sidebar) toggle.addEventListener("click", () => sidebar.classList.toggle("sidebar-open"));
  document.querySelectorAll("[data-confirm]").forEach(el => {
    el.addEventListener("click", event => {
      if (!confirm(el.dataset.confirm)) event.preventDefault();
    });
  });
});
