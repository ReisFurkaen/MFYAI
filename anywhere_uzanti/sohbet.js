(() => {
  if (globalThis.mfyStop) {
    globalThis.mfyStop();
    return;
  }

  function snapshot() {
    const root = document.querySelector("#main");
    const header = root?.querySelector("header");
    const name = header?.querySelector("span[title]")?.title;
    const box = root?.querySelector('footer [contenteditable="true"][role="textbox"]');
    if (!name || !box || document.hidden) return null;
    const rows = [...root.querySelectorAll("[data-id]")].filter(
      el => /^(true|false)_/.test(el.dataset.id)
    ).slice(-6);
    const last = rows.at(-1);
    const match = last?.dataset.id.match(/^(true|false)_(\d{5,22}@(c\.us|s\.whatsapp\.net|lid))_/);
    if (!match || rows.some(el => el.dataset.id.split("_")[1] !== match[2])) return null;
    const jid = match[2];
    const text = el => el.querySelector(".copyable-text span.selectable-text")?.innerText?.trim() || "";
    return {
      header, name, box, jid, id: last.dataset.id, row: last,
      ids: rows.map(el => el.dataset.id),
      incoming: match[1] === "false" && !!(last.matches(".message-in") || last.querySelector(".message-in")) && !!text(last),
      context: rows.map(el => (el.dataset.id.startsWith("true_") ? "Ben: " : "Karşı taraf: ") +
        text(el).slice(0, 950)).join("\n")
    };
  }

  const first = snapshot();
  if (!first) {
    alert("MFYAI · Bireysel sohbet kimliği doğrulanamadı. Sohbeti açıp tekrar dene.");
    return;
  }
  const port = chrome.runtime.connect({name: "sohbet"});
  let deadline = Date.now() + 65000;
  let mode = null, pending = null, stopped = false;
  let anchor = first.id;
  const badge = document.createElement("button");
  badge.style.cssText = "position:fixed;right:22px;top:68px;z-index:2147483647;background:#13564a;color:white;border:0;border-radius:12px;padding:10px 16px;cursor:pointer";
  badge.textContent = "MFYAI · Onay bekleniyor · Durdur";
  document.body.append(badge);

  function stop() {
    if (stopped) return;
    stopped = true;
    clearInterval(timer);
    document.removeEventListener("visibilitychange", stop);
    window.removeEventListener("pagehide", stop);
    badge.remove();
    delete globalThis.mfyStop;
    port.disconnect();
  }

  function current() {
    const s = snapshot();
    if (stopped || Date.now() >= deadline || !s || s.header !== first.header ||
        s.name !== first.name || s.jid !== first.jid || s.box !== first.box ||
        !badge.isConnected) return null;
    return s;
  }

  function check() {
    const s = current();
    if (!s || (pending && (s.id !== pending.id || s.context !== pending.context))) return stop();
    if (anchor === s.id) return;
    if (!s.ids.includes(anchor)) return stop();
    anchor = s.id;
    if (mode === null || pending || !s.incoming || s.box.innerText.trim()) return;
    // Eski mesajların kaydırmayla tekrar görünmesini yeni mesaj sayma.
    const rect = s.row.getBoundingClientRect();
    if (!rect.height || rect.bottom > s.box.getBoundingClientRect().top + 10 ||
        rect.top < s.header.getBoundingClientRect().bottom) return stop();
    pending = s;
    port.postMessage({type: "message", jid: s.jid, text: s.context});
  }

  const timer = setInterval(check, 900);
  globalThis.mfyStop = stop;
  badge.onclick = stop;
  document.addEventListener("visibilitychange", stop);
  window.addEventListener("pagehide", stop);
  port.onDisconnect.addListener(stop);
  port.onMessage.addListener(msg => {
    if (stopped) return;
    if (msg.type === "ready") {
      mode = msg.mode;
      deadline = Date.now() + msg.minutes * 60000;
      badge.textContent = "MFYAI · " + ["Copilot", "Assisted", "Autopilot"][mode] + " · Durdur";
      return;
    }
    const s = current();
    if (msg.type !== "reply" || !pending || !s || s.id !== pending.id ||
        s.context !== pending.context || s.box.innerText.trim()) return stop();
    pending = null;
    if (mode === 0) {
      if (msg.last) stop();
      return;
    }
    if (![1, 2].includes(mode) || !msg.text?.trim()) return stop();
    s.box.focus();
    if (document.activeElement !== s.box || s.box.innerText.trim() ||
        !document.execCommand("insertText", false, msg.text)) return stop();
    setTimeout(() => {
      const fresh = current();
      if (!fresh || fresh.id !== s.id || fresh.context !== s.context ||
          fresh.box.innerText.trim() !== msg.text || !fresh.incoming) return stop();
      const button = document.querySelector('#main footer [data-icon="send"]')?.closest('button,[role="button"]');
      if (!button || button.disabled || !button.getClientRects().length) return stop();
      button.click();
      if (msg.last) stop();
    }, 250);
  });
  port.postMessage({type: "start", jid: first.jid, name: first.name});
})();
