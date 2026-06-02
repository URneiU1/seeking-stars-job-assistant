// ==UserScript==
// @name         Job Assistant BOSS Local Connector
// @namespace    job-assistant-local
// @version      1.0.0
// @description  Export visible BOSS jobs and send one explicitly confirmed local draft.
// @match        https://www.zhipin.com/job_detail/*.html*
// @match        https://www.zhipin.com/web/geek/job*
// @match        https://www.zhipin.com/web/geek/chat*
// @grant        none
// ==/UserScript==

(function (root) {
  "use strict";

  const PANEL_ID = "job-assistant-local-panel";
  const DETAIL_SELECTORS = {
    title: [".job-title", ".job-name", '[class*="job-title"]'],
    company: [".sider-company .company-info a", ".company-name", '[class*="company-name"]'],
    location: [".location-address", ".job-address-desc", ".company-location", '[class*="location"]'],
    salary: [".salary", ".badge", '[class*="salary"]'],
    description: [".job-sec-text", ".job-detail", '[class*="job-description"]'],
  };

  function cleanText(value) {
    return String(value || "").replace(/\s+/g, " ").trim();
  }

  function firstText(doc, selectors) {
    for (const selector of selectors) {
      const element = doc.querySelector(selector);
      const text = cleanText(element && element.textContent);
      if (text) return text;
    }
    return "";
  }

  function absoluteUrl(value, baseUrl) {
    if (!value) return baseUrl || "";
    try {
      return new URL(value, baseUrl).href;
    } catch (_error) {
      return value;
    }
  }

  function extractJobDetail(doc, href) {
    return {
      title: firstText(doc, DETAIL_SELECTORS.title),
      company: firstText(doc, DETAIL_SELECTORS.company),
      location: firstText(doc, DETAIL_SELECTORS.location),
      salary: firstText(doc, DETAIL_SELECTORS.salary),
      url: href || "",
      description: firstText(doc, DETAIL_SELECTORS.description),
      source: "boss-browser-connector",
    };
  }

  function extractJobCard(card, href) {
    const link = card.querySelector('a[href*="/job_detail/"]');
    return {
      title: firstText(card, [".job-name", ".job-title", '[class*="job-name"]']),
      company: firstText(card, [".company-name", '[class*="company-name"]']),
      location: firstText(card, [".job-address-desc", ".company-location", '[class*="location"]']),
      salary: firstText(card, [".salary", '[class*="salary"]']),
      url: absoluteUrl(link && link.getAttribute("href"), href),
      description: "",
      source: "boss-browser-connector",
    };
  }

  function extractVisibleJobs(doc, href) {
    const cards = Array.from(
      doc.querySelectorAll('li.job-card-box, .job-card-box, [data-jobid]')
    );
    const seen = new Set();
    return cards
      .map((card) => extractJobCard(card, href))
      .filter((job) => {
        const key = job.url || `${job.title}|${job.company}`;
        if (!job.title || !job.company || seen.has(key)) return false;
        seen.add(key);
        return true;
      });
  }

  function loadConfirmedTask(value) {
    const task = typeof value === "string" ? JSON.parse(value) : value;
    if (!task || task.status !== "confirmed") {
      throw new Error("Only a CLI-exported confirmed task can be loaded.");
    }
    if (!Number.isInteger(task.outreach_id) || !cleanText(task.greeting_text)) {
      throw new Error("Confirmed task is missing outreach_id or greeting_text.");
    }
    return {
      outreach_id: task.outreach_id,
      status: task.status,
      job_id: task.job_id,
      title: cleanText(task.title),
      company: cleanText(task.company),
      url: cleanText(task.url),
      greeting_text: cleanText(task.greeting_text),
    };
  }

  function dispatchInput(element, doc) {
    const EventConstructor = (doc.defaultView && doc.defaultView.Event) || root.Event;
    if (EventConstructor && element.dispatchEvent) {
      element.dispatchEvent(new EventConstructor("input", { bubbles: true }));
    }
  }

  function sendConfirmedTask(taskValue, doc, confirmAction) {
    const task = loadConfirmedTask(taskValue);
    const input = doc.querySelector(
      '#chat-input, [contenteditable="true"][role="textbox"], .chat-input [contenteditable="true"]'
    );
    if (!input) throw new Error("BOSS chat input was not found.");
    const sendButton = doc.querySelector(
      '.btn-send, button[class*="btn-send"], button[data-action="send"]'
    );
    if (!sendButton || sendButton.disabled) throw new Error("BOSS send button is unavailable.");
    const confirmed = confirmAction(
      `确认发送给 ${task.company || "目标公司"} 的 ${task.title || "目标岗位"}？\n\n${task.greeting_text}`
    );
    if (!confirmed) return { sent: false, outreach_id: task.outreach_id };
    input.focus();
    input.textContent = "";
    const inserted =
      typeof doc.execCommand === "function" &&
      doc.execCommand("insertText", false, task.greeting_text);
    if (!inserted) input.textContent = task.greeting_text;
    dispatchInput(input, doc);
    sendButton.click();
    return { sent: true, outreach_id: task.outreach_id };
  }

  function downloadJson(doc, filename, payload) {
    const blob = new root.Blob([JSON.stringify(payload, null, 2)], {
      type: "application/json;charset=utf-8",
    });
    const link = doc.createElement("a");
    link.href = root.URL.createObjectURL(blob);
    link.download = filename;
    link.click();
    root.URL.revokeObjectURL(link.href);
  }

  function timestamp() {
    return new Date().toISOString().replace(/[:.]/g, "-");
  }

  function createPanel(doc) {
    if (!doc.body || doc.getElementById(PANEL_ID)) return;
    const panel = doc.createElement("aside");
    panel.id = PANEL_ID;
    panel.style.cssText = [
      "position:fixed",
      "right:16px",
      "bottom:16px",
      "z-index:99999",
      "width:320px",
      "padding:14px",
      "border:1px solid #d9e2ef",
      "border-radius:12px",
      "background:#fff",
      "box-shadow:0 8px 28px rgba(15,23,42,.18)",
      "font:13px/1.5 -apple-system,BlinkMacSystemFont,Segoe UI,sans-serif",
      "color:#172033",
    ].join(";");
    panel.innerHTML = `
      <strong>Job Assistant 本地连接器</strong>
      <p style="margin:6px 0;color:#64748b">不联网同步，不读取简历，不保存 API Key。</p>
      <div style="display:flex;gap:6px;flex-wrap:wrap">
        <button type="button" data-action="detail">导出当前岗位</button>
        <button type="button" data-action="visible">导出当前页岗位</button>
      </div>
      <hr style="border:0;border-top:1px solid #e2e8f0;margin:10px 0">
      <label>加载 CLI 导出的 confirmed JSON</label>
      <input type="file" accept="application/json,.json" data-action="task-file">
      <pre data-role="task" style="white-space:pre-wrap;max-height:110px;overflow:auto;background:#f8fafc;padding:6px"></pre>
      <button type="button" data-action="send" disabled>发送当前已确认话术</button>
      <p data-role="status" style="margin:8px 0 0;color:#475569"></p>
    `;
    doc.body.appendChild(panel);
    const status = panel.querySelector('[data-role="status"]');
    const preview = panel.querySelector('[data-role="task"]');
    const sendButton = panel.querySelector('[data-action="send"]');
    let loadedTask = null;

    function show(message) {
      status.textContent = message;
    }

    panel.querySelector('[data-action="detail"]').addEventListener("click", () => {
      const job = extractJobDetail(doc, root.location.href);
      if (!job.title || !job.company) return show("未识别到完整岗位详情。");
      downloadJson(doc, `job-assistant-detail-${timestamp()}.json`, job);
      show("已导出当前岗位 JSON。");
    });
    panel.querySelector('[data-action="visible"]').addEventListener("click", () => {
      const jobs = extractVisibleJobs(doc, root.location.href);
      if (!jobs.length) return show("当前页面未识别到岗位卡片。");
      downloadJson(doc, `job-assistant-visible-${timestamp()}.json`, jobs);
      show(`已导出 ${jobs.length} 个岗位。`);
    });
    panel.querySelector('[data-action="task-file"]').addEventListener("change", async (event) => {
      try {
        loadedTask = loadConfirmedTask(JSON.parse(await event.target.files[0].text()));
        preview.textContent = JSON.stringify(loadedTask, null, 2);
        sendButton.disabled = false;
        show("任务已加载。发送前仍会再次确认。");
      } catch (error) {
        loadedTask = null;
        sendButton.disabled = true;
        show(error.message);
      }
    });
    sendButton.addEventListener("click", () => {
      try {
        const result = sendConfirmedTask(loadedTask, doc, root.confirm);
        if (result.sent) {
          loadedTask = null;
          sendButton.disabled = true;
        }
        show(
          result.sent
            ? `已点击发送。请在 CLI 记录：outreach-mark --outreach-id ${result.outreach_id} --status sent`
            : "已取消发送。"
        );
      } catch (error) {
        show(error.message);
      }
    });
  }

  const api = {
    cleanText,
    extractJobDetail,
    extractVisibleJobs,
    loadConfirmedTask,
    sendConfirmedTask,
    createPanel,
  };
  root.JobAssistantBoss = api;
  if (typeof module !== "undefined" && module.exports) module.exports = api;

  if (typeof document !== "undefined") {
    if (document.readyState === "loading") {
      document.addEventListener("DOMContentLoaded", () => createPanel(document));
    } else {
      createPanel(document);
    }
  }
})(typeof window !== "undefined" ? window : globalThis);
