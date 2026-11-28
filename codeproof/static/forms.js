// Stops a form being sent twice: a second click on a slow check would start a second
// copy of the same check. The page's CSP blocks inline scripts, so this lives here.
document.querySelectorAll("form[data-busy]").forEach((form) => {
  form.addEventListener("submit", () => {
    const button = form.querySelector("button");
    button.disabled = true;
    button.textContent = form.dataset.busy;
  });
});
