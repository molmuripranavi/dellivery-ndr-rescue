// HTMX sends these forms. Before it is ready, the browser would reload the page instead and put
// the form's text in the address, so the buttons start disabled.
document.addEventListener("DOMContentLoaded", () => {
  document.querySelectorAll("button[data-ready]").forEach((button) => (button.disabled = false));
});
