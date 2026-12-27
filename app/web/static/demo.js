// Small helpers for the home page chat. HTMX does the rest.
document.addEventListener("htmx:afterSwap", () => {
  const thread = document.querySelector("#demo .thread");
  if (thread) thread.scrollTop = thread.scrollHeight;
  if (matchMedia("(hover: hover)").matches) document.getElementById("demo-message")?.focus({ preventScroll: true });
});

function explain() {
  const demo = document.getElementById("demo");
  let notice = demo.querySelector("[role=alert]");
  if (!notice) {
    notice = document.createElement("p");
    notice.className = "notice serious";
    notice.setAttribute("role", "alert");
    demo.append(notice);
  }
  notice.textContent = "That did not go through. The site may be waking up: wait a minute, then try again.";
}
document.addEventListener("htmx:responseError", explain);
document.addEventListener("htmx:sendError", explain);
