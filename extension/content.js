// Inferni Discord Translator for Discord in the browser.
// T on:  messages in other languages get their English right under them. English messages are left alone.
// T off: Discord is exactly as normal.
// It only reads messages on your screen; it never sends, edits or clicks anything in Discord.
// To reply in Italian, type English and press Ctrl+Shift+T (the hotkeys from Start Discord Translator.bat).
(() => {
  const alive = () => { try { return !!chrome.runtime?.id; } catch { return false; } };
  const ask = (path, body) => new Promise(res => {
    if (!alive()) return res(null);
    try { chrome.runtime.sendMessage({path, body}, r => res(r && r.ok ? r.data : null)); }
    catch { res(null); }
  });

  let on = true;
  const done = new Map();   // message id -> {language, english} or "skip"
  const queue = [];
  let running = 0, offline = false;

  // Plain English needs no AI: skip it straight away. Only words that aren't also German, Dutch, Italian...
  // Anything unsure goes to the translator on this PC, which knows more words.
  const EN = /\b(the|and|you|is|are|it's|i'm|that|this|what|how|with|have|but|thanks|please|yes|just|your|not|can|they|there|good|would|should|don't)\b/gi;
  function looksEnglish(text) {
    if (!/\p{L}/u.test(text)) return true; // emoji or numbers only
    if (/[^\x00-\x7F]/.test(text.replace(/[^\p{L}]/gu, ""))) return false;
    const words = (text.match(/[a-z']+/gi) || []).length;
    const english = (text.match(EN) || []).length;
    return words > 2 && english >= 2 && english >= words * 0.3;
  }

  // The message text, without the "(edited)" tag or the bits of reply previews.
  const textOf = node => (node.innerText ?? node.textContent ?? "").replace(/\s*\((edited|bearbeitet|modificato)\)\s*$/i, "").trim();

  function label(node, data, key) {
    let lab = node.nextElementSibling;
    const mark = data === "wait" ? key + ":wait" : key;
    if (lab && lab.classList.contains("inferni-en") && lab.dataset.k === mark) return; // already right: touch nothing
    if (!lab || !lab.classList.contains("inferni-en")) {
      lab = document.createElement("div");
      lab.className = "inferni-en";
      node.after(lab);
    }
    if (data === "wait") {
      lab.className = "inferni-en wait"; lab.textContent = "Translating…";
    } else {
      lab.className = "inferni-en";
      lab.textContent = "";
      const tag = document.createElement("small");
      tag.textContent = (data.language || "?") + " → English";
      lab.append(tag, document.createTextNode(data.english));
    }
    lab.dataset.k = mark;
  }

  function clearLabels() { document.querySelectorAll(".inferni-en").forEach(e => e.remove()); }

  async function pump() {
    while (running < 2 && queue.length) {
      const {id, node, text, context} = queue.shift();
      running++;
      ask("/incoming", {text, context}).then(r => {
        running--;
        if (!r || r.resting) {
          done.delete(id); setOffline(true);
          const lab = node.nextElementSibling;
          if (lab && lab.classList.contains("inferni-en")) lab.remove();
        } else {
          setOffline(false);
          const result = r.skip || !r.english ? "skip" : {language: r.language, english: r.english};
          done.set(id, result);
          scan();
        }
        pump();
      });
    }
  }

  function visible(node) {
    const r = node.getBoundingClientRect();
    return r.height > 0 && r.bottom > -200 && r.top < innerHeight + 400;
  }

  function scan() {
    if (!on) return;
    const before = []; // the messages above, so the AI knows what "it" or "she" means
    for (const node of document.querySelectorAll('[id^="message-content-"]')) {
      if (node.closest('[class*="repliedMessage"]')) continue; // the little quote of the message being replied to
      const id = node.id.slice("message-content-".length);
      const text = textOf(node);
      const context = before.slice(-5);
      if (text) before.push(text.slice(0, 200));
      const key = id + ":" + text.length; // re-translate if the message was edited
      const result = done.get(key);
      if (result === "skip") {
        const lab = node.nextElementSibling;
        if (lab && lab.classList.contains("inferni-en")) lab.remove(); // it said "Translating…"
        continue;
      }
      if (result) { label(node, result, key); continue; }
      if (!text || looksEnglish(text)) { done.set(key, "skip"); continue; }
      if (offline || !visible(node)) continue;
      done.set(key, "wait");
      label(node, "wait", key);
      queue.push({id: key, node, text: text.slice(0, 2000), context});
    }
    pump();
  }

  // ---------------------------------------------------------------- the T switch
  const btn = document.createElement("button");
  btn.id = "inferni-toggle"; btn.textContent = "T";
  const paint = () => {
    btn.className = on ? (offline ? "on off-ai" : "on") : "";
    btn.title = !on ? "Inferni translation is off. Click to turn on."
      : offline ? "Can't reach the translator. Is Start Discord Translator.bat running?"
      : "Inferni translation is on. Click to turn off.";
  };
  function setOffline(v) { if (offline !== v) { offline = v; paint(); } }
  btn.addEventListener("click", () => {
    on = !on; paint();
    if (alive()) chrome.storage.local.set({on});
    if (on) scan(); else clearLabels();
  });
  document.body.append(btn);

  chrome.storage.local.get({on: true}, s => { on = s.on; paint(); scan(); });

  // Discord redraws messages all the time; look again shortly after anything changes, and on scroll.
  let timer = 0;
  const later = () => { clearTimeout(timer); timer = setTimeout(scan, 250); };
  new MutationObserver(later).observe(document.body, {childList: true, subtree: true, characterData: true});
  addEventListener("scroll", later, true);
  setInterval(() => { if (offline) ask("/health").then(h => { if (h) { setOffline(false); scan(); } }); }, 15000);
})();
