const backendInput = document.getElementById("backend-url");
const tokenInput = document.getElementById("secret-token");
const saveSettingsBtn = document.getElementById("save-settings");
const trackBtn = document.getElementById("track-btn");
const retryBtn = document.getElementById("retry-btn");
const statusBox = document.getElementById("status-box");
const savedBox = document.getElementById("saved-box");
const savedText = document.getElementById("saved-text");
const editForm = document.getElementById("edit-form");
const editCompany = document.getElementById("edit-company");
const editRole = document.getElementById("edit-role");
const saveEditBtn = document.getElementById("save-edit-btn");
const editToggleBtn = document.getElementById("edit-toggle-btn");
const undoBtn = document.getElementById("undo-btn");
const confirmBox = document.getElementById("confirm-box");
const previewText = document.getElementById("preview-text");
const confirmBtn = document.getElementById("confirm-btn");
const cancelBtn = document.getElementById("cancel-btn");

let currentQuestionId = null;
let lastSavedOpp = null;

chrome.storage.local.get(["backendUrl", "secretToken", "pendingCaptures"], (res) => {
  if (res.backendUrl) backendInput.value = res.backendUrl;
  if (res.secretToken) tokenInput.value = res.secretToken;
  if (res.pendingCaptures && res.pendingCaptures.length > 0) {
    retryBtn.classList.remove("hidden");
    retryBtn.textContent = `Retry Pending Capture (${res.pendingCaptures.length})`;
  }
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

function getConfig() {
  return {
    backendUrl: (backendInput.value || "http://127.0.0.1:8000").trim().replace(/\/$/, ""),
    secretToken: tokenInput.value.trim(),
  };
}

function queueOfflineCapture(payload) {
  chrome.storage.local.get(["pendingCaptures"], (res) => {
    const queue = res.pendingCaptures || [];
    queue.push(payload);
    chrome.storage.local.set({ pendingCaptures: queue }, () => {
      retryBtn.classList.remove("hidden");
      retryBtn.textContent = `Retry Pending Capture (${queue.length})`;
    });
  });
}

async function sendCapturePayload(payload, isRetry = false) {
  const cfg = getConfig();
  try {
    const resp = await fetch(`${cfg.backendUrl}/api/capture`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "X-Extension-Token": cfg.secretToken,
      },
      body: JSON.stringify(payload),
    });

    const data = await resp.json();
    if (!resp.ok) {
      showStatus(`Error (${resp.status}): ${data.detail || "Capture failed"}`);
      return false;
    }

    if ((data.status === "saved" || data.status === "updated") && data.opportunity) {
      lastSavedOpp = data.opportunity;
      savedText.textContent = data.message;
      editCompany.value = data.opportunity.company || "";
      editRole.value = data.opportunity.role || "";
      editForm.classList.add("hidden");
      savedBox.classList.remove("hidden");
      statusBox.classList.add("hidden");
    } else if (data.status === "pending_confirmation") {
      currentQuestionId = data.question_id;
      previewText.textContent = data.message;
      confirmBox.classList.remove("hidden");
      statusBox.classList.add("hidden");
    } else {
      showStatus(data.message);
    }
    return true;
  } catch (err) {
    if (!isRetry) {
      queueOfflineCapture(payload);
    }
    showStatus(`Backend unreachable (${err.message}). Capture saved locally to retry.`);
    return false;
  }
}

trackBtn.addEventListener("click", async () => {
  confirmBox.classList.add("hidden");
  savedBox.classList.add("hidden");
  showStatus("Tracking page...");

  const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
  const [{ result: pageText }] = await chrome.scripting.executeScript({
    target: { tabId: tab.id },
    func: () => (document.body ? document.body.innerText.slice(0, 15000) : ""),
  });

  await sendCapturePayload({
    url: tab.url || "",
    title: tab.title || "",
    text: pageText || "",
  });
});

retryBtn.addEventListener("click", async () => {
  chrome.storage.local.get(["pendingCaptures"], async (res) => {
    const queue = res.pendingCaptures || [];
    if (!queue.length) {
      retryBtn.classList.add("hidden");
      return;
    }
    const remaining = [];
    for (const item of queue) {
      const ok = await sendCapturePayload(item, true);
      if (!ok) remaining.push(item);
    }
    chrome.storage.local.set({ pendingCaptures: remaining }, () => {
      if (remaining.length === 0) {
        retryBtn.classList.add("hidden");
      } else {
        retryBtn.textContent = `Retry Pending Capture (${remaining.length})`;
      }
    });
  });
});

editToggleBtn.addEventListener("click", () => {
  editForm.classList.toggle("hidden");
});

saveEditBtn.addEventListener("click", async () => {
  if (!lastSavedOpp) return;
  const cfg = getConfig();
  const resp = await fetch(`${cfg.backendUrl}/api/opportunities/${lastSavedOpp.id}`, {
    method: "PATCH",
    headers: {
      "Content-Type": "application/json",
      "X-Extension-Token": cfg.secretToken,
    },
    body: JSON.stringify({
      company: editCompany.value.trim(),
      role: editRole.value.trim(),
    }),
  });
  if (resp.ok) {
    const data = await resp.json();
    lastSavedOpp = data.opportunity;
    savedText.textContent = `Saved: ${lastSavedOpp.company} - ${lastSavedOpp.role}`;
    editForm.classList.add("hidden");
  }
});

undoBtn.addEventListener("click", async () => {
  if (!lastSavedOpp) return;
  const cfg = getConfig();
  const resp = await fetch(`${cfg.backendUrl}/api/opportunities/${lastSavedOpp.id}`, {
    method: "DELETE",
    headers: {
      "X-Extension-Token": cfg.secretToken,
    },
  });
  if (resp.ok) {
    savedBox.classList.add("hidden");
    lastSavedOpp = null;
    showStatus("Undone and removed.");
  }
});

async function sendConfirmation(answer) {
  if (!currentQuestionId) return;
  const cfg = getConfig();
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
