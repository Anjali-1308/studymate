// Reads notes aloud and turns speech into text. Both are parts of the browser itself.
(() => {
  const LANGUAGES = { hi: "hi-IN", en: "en-IN" };
  const languageOf = (element) => LANGUAGES[(element.closest("[lang]") || document.documentElement).lang] || "en-IN";

  // --- Speaker ---------------------------------------------------------------------

  // Some browsers stop in the middle of a long text, so it is spoken in short pieces.
  function pieces(text) {
    const parts = [];
    for (const sentence of text.replace(/\s+/g, " ").split(/(?<=[.!?।])\s+/)) {
      let rest = sentence.trim();
      while (rest.length > 180) {
        const space = rest.lastIndexOf(" ", 180);
        const end = space > 0 ? space : 180;
        parts.push(rest.slice(0, end));
        rest = rest.slice(end).trim();
      }
      if (rest) parts.push(rest);
    }
    return parts;
  }

  function findVoice(language) {
    const voices = speechSynthesis.getVoices();
    const same = (voice) => voice.lang.replace("_", "-");
    return voices.find((voice) => same(voice) === language)
      || voices.find((voice) => same(voice).startsWith(language.slice(0, 2)));
  }

  let current = null;
  // Without a reference, Chrome may forget the speech and never report its end.
  let speech = null;

  function setUpSpeaker(box) {
    const target = document.getElementById(box.dataset.speaker);
    const part = (name) => box.querySelector(`[data-speak=${name}]`);
    const play = part("play");
    const stop = part("stop");
    const speed = part("speed");
    const status = part("status");
    const label = play.textContent;
    let queue = [];
    let position = 0;
    // Counts the starts, so that the end of an old piece does not move a new reading on.
    let run = 0;

    function reset() {
      run += 1;
      position = 0;
      play.textContent = label;
      stop.disabled = true;
      if (current === reset) current = null;
    }

    function next() {
      if (position >= queue.length) {
        reset();
        return;
      }
      const language = languageOf(target);
      speech = new SpeechSynthesisUtterance(queue[position]);
      const thisRun = run;
      speech.lang = language;
      speech.voice = findVoice(language) || null;
      speech.rate = Number(speed.value);
      const goOn = () => {
        if (thisRun !== run) return;
        position += 1;
        next();
      };
      speech.onend = goOn;
      speech.onerror = (event) => {
        if (thisRun === run && !["canceled", "interrupted"].includes(event.error)) reset();
      };
      speechSynthesis.speak(speech);
    }

    play.addEventListener("click", () => {
      if (current === reset) {
        if (speechSynthesis.paused) {
          speechSynthesis.resume();
          play.textContent = play.dataset.pause;
        } else {
          speechSynthesis.pause();
          play.textContent = play.dataset.resume;
        }
        return;
      }
      if (current) current();
      speechSynthesis.cancel();
      speechSynthesis.resume();
      const missing = speechSynthesis.getVoices().length > 0 && !findVoice(languageOf(target));
      status.textContent = missing ? status.dataset.noVoice : "";
      if (missing) return;
      queue = [...target.querySelectorAll("[data-read]")].flatMap((item) =>
        (item.matches("div") ? [...item.querySelectorAll("p, li")] : [item])
          .flatMap((line) => pieces(line.textContent)));
      run += 1;
      position = 0;
      current = reset;
      play.textContent = play.dataset.pause;
      stop.disabled = false;
      next();
    });

    stop.addEventListener("click", () => {
      reset();
      speechSynthesis.cancel();
    });

    // A new speed starts with the sentence that is being read.
    speed.addEventListener("change", () => {
      if (current !== reset) return;
      run += 1;
      speechSynthesis.cancel();
      speechSynthesis.resume();
      play.textContent = play.dataset.pause;
      next();
    });

    box.hidden = false;
  }

  if ("speechSynthesis" in window) {
    // The first call only starts loading the list of voices.
    speechSynthesis.getVoices();
    document.querySelectorAll("[data-speaker]").forEach(setUpSpeaker);
    window.addEventListener("pagehide", () => speechSynthesis.cancel());
  }

  // --- Microphone ------------------------------------------------------------------

  const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition;

  function setUpMicrophone(button) {
    const field = document.getElementById(button.dataset.mic);
    const status = document.getElementById(`${button.dataset.mic}-status`);
    let recognition = null;

    button.addEventListener("click", () => {
      if (recognition) {
        recognition.stop();
        return;
      }
      if (current) {
        current();
        speechSynthesis.cancel();
      }
      const before = field.tagName === "TEXTAREA" && field.value ? `${field.value.trim()} ` : "";
      let message = "";
      let heard = false;
      recognition = new Recognition();
      recognition.lang = languageOf(document.documentElement);
      recognition.interimResults = true;
      recognition.onresult = (event) => {
        heard = true;
        const text = [...event.results].map((result) => result[0].transcript).join(" ");
        field.value = (before + text).slice(0, field.maxLength > 0 ? field.maxLength : undefined);
      };
      recognition.onerror = (event) => {
        const denied = ["not-allowed", "service-not-allowed"].includes(event.error);
        message = denied ? button.dataset.denied : button.dataset.failed;
      };
      recognition.onend = () => {
        recognition = null;
        button.classList.remove("btn-danger");
        button.classList.add("btn-light");
        status.textContent = message || (heard ? "" : button.dataset.failed);
        field.focus();
      };
      button.classList.remove("btn-light");
      button.classList.add("btn-danger");
      status.textContent = button.dataset.listening;
      recognition.start();
    });
    button.hidden = false;
  }

  if (Recognition) document.querySelectorAll("[data-mic]").forEach(setUpMicrophone);
})();
