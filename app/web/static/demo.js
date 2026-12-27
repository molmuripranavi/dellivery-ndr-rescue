// Small helpers for the demo chat. HTMX does the rest.
const thread = () => document.querySelector("#demo .thread");
const toEnd = () => thread()?.scrollTo(0, thread().scrollHeight);

function bubble(sender, text) {
  const item = document.createElement("li");
  item.className = `${sender} pending`;
  const body = document.createElement("p");
  body.textContent = text;
  item.append(body);
  thread().append(item);
  return body;
}

// Show the visitor's own message at once, with dots while the server is really working on it.
document.addEventListener("htmx:beforeRequest", (event) => {
  const text = event.detail.requestConfig.parameters.text;
  if (!thread() || !text) return;
  bubble("customer", text);
  const dots = bubble("agent", "");
  dots.className = "dots";
  dots.setAttribute("aria-label", "The agent is replying");
  dots.append(...[1, 2, 3].map(() => document.createElement("i")));
  toEnd();
});

document.addEventListener("htmx:afterSwap", (event) => {
  if (event.detail.target.id !== "demo") return;
  toEnd();
  if (matchMedia("(hover: hover)").matches) {
    document.getElementById("demo-message")?.focus({ preventScroll: true });
  } else if (event.detail.requestConfig.path === "/demo") {
    document.getElementById("demo").scrollIntoView({ block: "start" });
  }
});

function explain() {
  document.querySelectorAll("#demo .pending").forEach((item) => item.remove());
  const place = document.querySelector("#demo .chat-foot, #demo .chat-empty");
  let notice = place.querySelector("[role=alert]");
  if (!notice) {
    notice = document.createElement("p");
    notice.className = "notice serious";
    notice.setAttribute("role", "alert");
    place.prepend(notice);
  }
  notice.textContent = "That did not go through. The site may be waking up: wait a minute, then try again.";
}
document.addEventListener("htmx:responseError", explain);
document.addEventListener("htmx:sendError", explain);
