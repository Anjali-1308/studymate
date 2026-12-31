// Counts up from the time the server saw, so a wrong clock on the device does not matter.
(() => {
  const timer = document.getElementById("study-timer");
  const minutes = document.getElementById("id_minutes");
  if (!timer) return;

  const elapsed = Number(timer.dataset.elapsed);
  const opened = performance.now();
  let changedByHand = false;
  minutes?.addEventListener("input", () => {
    changedByHand = true;
  });

  const show = () => {
    const seconds = Math.floor(elapsed + (performance.now() - opened) / 1000);
    const whole = Math.floor(seconds / 60);
    timer.textContent = `${whole}:${String(seconds % 60).padStart(2, "0")}`;
    if (minutes && !changedByHand) {
      minutes.value = Math.min(720, Math.max(1, whole));
    }
  };
  show();
  setInterval(show, 1000);
})();
