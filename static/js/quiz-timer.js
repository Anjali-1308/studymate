// Counts down and sends the form at zero. The server decides whether an answer was in time.
(() => {
  const timer = document.getElementById("quiz-timer");
  const form = document.getElementById("quiz-form");
  if (!timer || !form) return;

  const seconds = Number(timer.dataset.seconds);
  const opened = performance.now();
  let isSent = false;
  form.addEventListener("submit", () => {
    isSent = true;
  });

  const show = () => {
    const left = Math.max(0, Math.ceil(seconds - (performance.now() - opened) / 1000));
    timer.textContent = String(left);
    if (left === 0 && !isSent) {
      isSent = true;
      // Unlike a click on the button, this also sends the form without an answer.
      form.submit();
    }
  };
  show();
  setInterval(show, 250);
})();
