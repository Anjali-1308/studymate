// Shows new notifications on the computer while a page of this site is open.
(() => {
  if (!("Notification" in window)) return;
  const script = document.currentScript;
  const EVERY = 60000;
  const KEY = `last-notification-${script.dataset.user}`;

  // Storage can be switched off in the browser. Then only this page remembers.
  let memory = null;
  const read = () => {
    try { return localStorage.getItem(KEY) ?? memory; } catch { return memory; }
  };
  const write = (value) => {
    memory = String(value);
    try { localStorage.setItem(KEY, memory); } catch { /* memory is enough */ }
  };

  async function check() {
    if (Notification.permission !== "granted") return;
    try {
      const response = await fetch(script.dataset.url, { headers: { Accept: "application/json" } });
      if (!response.ok) return;
      const { items } = await response.json();
      const last = read();
      const newest = Math.max(0, ...items.map((item) => item.id));
      // The first time, old messages are not shown again.
      if (last !== null) {
        items.filter((item) => !item.is_read && item.id > Number(last)).slice(0, 3)
          .forEach((item) => {
            const shown = new Notification(item.title, { body: item.text, tag: `n${item.id}` });
            shown.onclick = () => { window.focus(); window.location.assign(item.path); };
          });
      }
      if (last === null || newest > Number(last)) write(newest);
    } catch { /* No connection. The next check tries again. */ }
  }

  document.querySelectorAll("[data-allow-reminders]").forEach((box) => {
    box.hidden = Notification.permission !== "default";
    box.querySelector("button").addEventListener("click", async () => {
      await Notification.requestPermission();
      box.hidden = Notification.permission !== "default";
      check();
    });
  });
  check();
  setInterval(check, EVERY);
})();
