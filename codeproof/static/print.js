// Print buttons (the certificate, and the report's "Download as PDF"). The page's CSP
// blocks inline handlers, so they are wired up here. Folded technical details open for
// printing, so the PDF carries them.
document.querySelectorAll("[data-print]").forEach((button) => {
  button.addEventListener("click", () => window.print());
});
window.addEventListener("beforeprint", () => {
  document.querySelectorAll("details.tech").forEach((details) => { details.open = true; });
});
