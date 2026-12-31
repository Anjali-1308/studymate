// Shows that a slow form is working, and stops a second click.
(() => {
  const forms = document.querySelectorAll("form[data-busy]");
  let sent = false;

  forms.forEach((form) => {
    form.addEventListener("submit", (event) => {
      if (sent) {
        event.preventDefault();
        return;
      }
      sent = true;
      document.getElementById(form.dataset.busy).hidden = false;
      // Later, because a disabled button would not send its value.
      setTimeout(() => {
        forms.forEach((item) => item.querySelectorAll("button[type=submit]")
          .forEach((button) => { button.disabled = true; }));
      });
    });
  });

  // After "back" the browser may show the page as it was left.
  window.addEventListener("pageshow", (event) => {
    if (event.persisted) window.location.reload();
  });

  const auto = document.querySelector("form[data-auto]");
  if (auto) auto.requestSubmit(auto.querySelector("button[type=submit]"));
})();
