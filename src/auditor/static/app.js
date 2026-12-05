const fileInput = document.getElementById("file-input");
const uploadBtn = document.getElementById("upload-btn");
const clearBtn = document.getElementById("clear-btn");
const dropZone = document.getElementById("drop-zone");
const feedbackEl = document.getElementById("upload-feedback");

function escapeHtml(text) {
  const div = document.createElement("div");
  div.textContent = text == null ? "" : String(text);
  return div.innerHTML;
}

function showFeedback(message, isError = false) {
  feedbackEl.textContent = message;
  feedbackEl.className = `feedback ${isError ? "error" : "info"}`;
}

function renderDashboard(data) {
  const c = data.counts || {};
  document.getElementById("stat-total-calls").textContent = c.total_calls ?? 0;
  document.getElementById("stat-total-audits").textContent = c.total_audits ?? 0;
  document.getElementById("stat-pass").textContent = c.PASS ?? 0;
  document.getElementById("stat-flag").textContent = c.FLAG ?? 0;
  document.getElementById("stat-review").textContent = c.NEEDS_REVIEW ?? 0;
  document.getElementById("stat-pending").textContent = c.pending ?? 0;

  const rulesTbody = document.getElementById("rules-tbody");
  const rules = data.by_rule_severity || [];
  if (rules.length === 0) {
    rulesTbody.innerHTML = '<tr><td colspan="3" class="empty">No violations recorded.</td></tr>';
  } else {
    rulesTbody.innerHTML = rules
      .map(
        (r) =>
          `<tr><td>${escapeHtml(r.rule)}</td><td>${escapeHtml(r.severity)}</td><td>${escapeHtml(r.count)}</td></tr>`
      )
      .join("");
  }

  const reviewTbody = document.getElementById("review-tbody");
  const reviews = data.review_items || [];
  if (reviews.length === 0) {
    reviewTbody.innerHTML = '<tr><td colspan="4" class="empty">No CRITICAL or NEEDS_REVIEW calls.</td></tr>';
  } else {
    reviewTbody.innerHTML = reviews
      .map((item) => {
        const quotes =
          (item.quotes || []).length > 0
            ? `<ul>${item.quotes.map((q) => `<li>${escapeHtml(q)}</li>`).join("")}</ul>`
            : `<em>${escapeHtml(item.summary)}</em>`;
        return `<tr>
          <td><code>${escapeHtml(item.call_id)}</code></td>
          <td><span class="badge badge-${escapeHtml(item.verdict)}">${escapeHtml(item.verdict)}</span></td>
          <td>${escapeHtml(item.summary)}</td>
          <td>${quotes}</td>
        </tr>`;
      })
      .join("");
  }

  const auditsTbody = document.getElementById("audits-tbody");
  const audits = data.recent_audits || [];
  if (audits.length === 0) {
    auditsTbody.innerHTML = '<tr><td colspan="5" class="empty">No audits yet. Upload a JSON file above.</td></tr>';
  } else {
    auditsTbody.innerHTML = audits
      .map(
        (a) => `<tr>
          <td><code>${escapeHtml(a.call_id)}</code></td>
          <td><span class="badge badge-${escapeHtml(a.verdict)}">${escapeHtml(a.verdict)}</span></td>
          <td>${escapeHtml(a.model)}</td>
          <td>${Number(a.latency_ms || 0).toFixed(0)} ms</td>
          <td>${escapeHtml(a.summary)}</td>
        </tr>`
      )
      .join("");
  }
}

async function fetchDashboard() {
  try {
    const resp = await fetch("/api/dashboard");
    if (!resp.ok) return;
    const data = await resp.json();
    renderDashboard(data);
  } catch (_err) {
    // Ignore transient polling errors
  }
}

async function uploadFile(file) {
  if (!file) {
    showFeedback("Please select a .json call transcript file first.", true);
    return;
  }

  uploadBtn.disabled = true;
  showFeedback(`Uploading and auditing ${file.name}...`);

  try {
    const form = new FormData();
    form.append("file", file);

    const resp = await fetch("/api/upload", {
      method: "POST",
      body: form,
    });
    const payload = await resp.json();

    if (payload.dashboard) {
      renderDashboard(payload.dashboard);
    }

    if (!resp.ok) {
      showFeedback(payload.detail || "Upload failed.", true);
    } else if (payload.status === "duplicate") {
      showFeedback(`Duplicate call_id '${payload.call_id}' ignored (already audited).`);
    } else if (payload.status === "rejected") {
      showFeedback(`Invalid file '${file.name}' recorded as NEEDS_REVIEW: ${payload.reason}`, true);
    } else {
      const a = payload.audit || {};
      showFeedback(`Audited ${a.call_id}: ${a.verdict} (${Number(a.latency_ms || 0).toFixed(0)} ms)`);
    }
  } catch (err) {
    showFeedback(`Error uploading file: ${err.message}`, true);
  } finally {
    uploadBtn.disabled = false;
    fileInput.value = "";
  }
}

uploadBtn.addEventListener("click", () => uploadFile(fileInput.files[0]));

dropZone.addEventListener("dragover", (e) => {
  e.preventDefault();
  dropZone.classList.add("dragover");
});

dropZone.addEventListener("dragleave", () => {
  dropZone.classList.remove("dragover");
});

dropZone.addEventListener("drop", (e) => {
  e.preventDefault();
  dropZone.classList.remove("dragover");
  const file = e.dataTransfer.files[0];
  if (file) {
    uploadFile(file);
  }
});

clearBtn.addEventListener("click", async () => {
  const resp = await fetch("/api/audits", { method: "DELETE" });
  if (resp.ok) {
    const data = await resp.json();
    renderDashboard(data.dashboard);
    showFeedback("Cleared all recorded calls and audits.");
  }
});

fetchDashboard();
setInterval(fetchDashboard, 3000);
