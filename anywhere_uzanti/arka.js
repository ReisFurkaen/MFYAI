const host = "com.mfyai.anywhere";
const actions = ["MFYAI'a sor", "Bunu açıkla", "Türkçeye çevir", "Özetle",
                 "Cevap hazırla", "Yazımı düzelt", "Profesyonel yaz"];

chrome.runtime.onInstalled.addListener(() => {
  chrome.contextMenus.removeAll(() => {
    for (const title of actions) {
      chrome.contextMenus.create({ id: title, title, contexts: ["selection"] });
    }
  });
});

function status(tabId, text, title) {
  chrome.action.setBadgeText({ tabId, text }).catch(() => {});
  chrome.action.setTitle({ tabId, title }).catch(() => {});
}

chrome.contextMenus.onClicked.addListener(async (info, tab) => {
  if (!actions.includes(info.menuItemId) || !info.selectionText) return;
  try {
    await chrome.runtime.sendNativeMessage(host, {
      type: "selection", text: info.selectionText.slice(0, 12001), action: info.menuItemId
    });
    status(tab.id, "", "MFYAI Anywhere");
  } catch {
    status(tab.id, "!", "MFYAI ve yerel köprü açık mı? Kurulumu kontrol et.");
  }
});

chrome.action.onClicked.addListener(async tab => {
  if (!tab.url?.startsWith("https://web.whatsapp.com/")) {
    status(tab.id, "?", "Devralmak için WhatsApp Web'de bireysel sohbet aç.");
    return;
  }
  await chrome.scripting.executeScript({target: {tabId: tab.id}, files: ["sohbet.js"]});
});

chrome.runtime.onConnect.addListener(port => {
  if (port.name !== "sohbet" || !port.sender.url?.startsWith("https://web.whatsapp.com/")) return;
  const id = port.sender.tab.id;
  const native = chrome.runtime.connectNative(host);
  port.onMessage.addListener(msg => native.postMessage(msg));
  native.onMessage.addListener(msg => {
    if (msg.type === "ready") status(id, "ON", "Devralma açık · durdurmak için tıkla");
    port.postMessage(msg);
  });
  port.onDisconnect.addListener(() => {
    native.disconnect();
    status(id, "", "MFYAI · Sohbeti devral");
  });
  native.onDisconnect.addListener(() => {
    const error = chrome.runtime.lastError;
    port.disconnect();
    status(id, error ? "!" : "", error?.message || "Devralma kapalı");
  });
});
