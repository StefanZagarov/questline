document.addEventListener("click", (event) => {
  document.querySelectorAll(".ql-card-menu[open]").forEach((menu) => {
    if (!menu.contains(event.target)) menu.removeAttribute("open");
  });
});
