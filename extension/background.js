// Talks to Inferni Discord Translator on this PC (Start Discord Translator.bat). Nothing goes anywhere else.
const BASE = "http://localhost:8779";

chrome.runtime.onMessage.addListener((msg, _sender, reply) => {
  const opts = msg.body
    ? {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(msg.body)}
    : {};
  fetch(BASE + msg.path, opts)
    .then(r => r.ok ? r.json() : Promise.reject(r.status))
    .then(data => reply({ok: true, data}))
    .catch(() => reply({ok: false}));
  return true; // answer arrives later
});
