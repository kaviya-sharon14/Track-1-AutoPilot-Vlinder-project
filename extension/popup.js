const backendInput = document.getElementById("backend-url");
const tokenInput = document.getElementById("secret-token");
const saveSettingsBtn = document.getElementById("save-settings");
const trackBtn = document.getElementById("track-btn");
const statusBox = document.getElementById("status-box");
const confirmBox = document.getElementById("confirm-box");
const previewText = document.getElementById("preview-text");
const confirmBtn = document.getElementById("confirm-btn");
const cancelBtn = document.getElementById("cancel-btn");

let currentQuestionId = null;

chrome.storage.local.get(["backendUrl", "secretToken"], (res) => {
  if (res.backendUrl) backendInput.value = res.backendUrl;
  if (res.secretToken) tokenInput.value = res.secretToken;
});

saveSettingsBtn.addEventListener("click", () => {
  chrome.storage.local.set(
    {
      backendUrl: backendInput.value.trim().replace(/\/$/, ""),
      secretToken: tokenInput.value.trim(),
    },
    () => showStatus("Settings saved.")
  );
});

function showStatus(msg) {
  statusBox.textContent = msg;
  statusBox.classList.remove("hidden");
}

async function getConfig() {
  return {
    backendUrl: (backendInput.value || "http://127.0.0.1:8000").trim().replace(/\/$/, ""),
    secretToken: tokenInput.value.trim(),
  };
}

trackBtn.addEventListener("click", async () => {
  confirmBox.classList.add("hidden");
  showStatus("Reading page...");

  try {
    const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
    const [{ result: pageText }] = await chrome.scripting.executeScript({
      target: { tabId: tab.id },
      func: () => (document.body ? document.body.innerText.slice(0, 4000) : ""),
    });

    const cfg = await getConfig();
    const resp = await fetch(`${cfg.backendUrl}/api/capture`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "X-Extension-Token": cfg.secretToken,
      },
      body: JSON.stringify({
        url: tab.url || "",
        title: tab.title || "",
        text: pageText || "",
      }),
    });

    const data = await resp.json();
    if (!resp.ok) {
      showStatus(`Error (${resp.status}): ${data.detail || "Capture failed"}`);
      return;
    }

    if (data.status === "pending_confirmation") {
      currentQuestionId = data.question_id;
      previewText.textContent = data.message;
      confirmBox.classList.remove("hidden");
      statusBox.classList.add("hidden");
    } else {
      showStatus(data.message);
    }
  } catch (err) {
    showStatus(`Failed to reach ApplyPilot backend: ${err.message}`);
  }
});

async function sendConfirmation(answer) {
  if (!currentQuestionId) return;
  const cfg = await getConfig();
  const resp = await fetch(`${cfg.backendUrl}/api/confirm`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      "X-Extension-Token": cfg.secretToken,
    },
    body: JSON.stringify({
      question_id: currentQuestionId,
      answer,
    }),
  });
  const data = await resp.json();
  confirmBox.classList.add("hidden");
  currentQuestionId = null;
  showStatus(data.message || "Done.");
}

confirmBtn.addEventListener("click", () => sendConfirmation("yes"));
cancelBtn.addEventListener("click", () => sendConfirmation("no"));
