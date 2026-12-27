// Opens and closes the menu on small screens. Without JavaScript the links are simply always shown.
const button = document.querySelector(".menu-button");
const menu = document.getElementById("menu");
function show(open) {
  button.setAttribute("aria-expanded", String(open));
  menu.classList.toggle("open", open);
}
document.body.classList.add("js");
button.hidden = false;
button.addEventListener("click", () => show(button.getAttribute("aria-expanded") !== "true"));
menu.addEventListener("click", (event) => event.target.closest("a") && show(false));
document.addEventListener("keydown", (event) => {
  if (event.key === "Escape" && menu.classList.contains("open")) {
    show(false);
    button.focus();
  }
});
