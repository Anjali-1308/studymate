// Asks before leaving a page with text that is not saved.
(() => {
  const form = document.querySelector("[data-warn-unsaved]");
  if (!form) return;

  let isChanged = false;
  form.addEventListener("input", () => {
    isChanged = true;
  });
  form.addEventListener("submit", () => {
    isChanged = false;
  });
  window.addEventListener("beforeunload", (event) => {
    if (isChanged) event.preventDefault();
  });
})();
