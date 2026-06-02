#!/usr/bin/env node
"use strict";

const assert = require("node:assert");
const connector = require("../assets/job-assistant-boss.user.js");

function element(text, attributes = {}) {
  return {
    textContent: text,
    getAttribute(name) {
      return attributes[name] || "";
    },
  };
}

function documentWith(selectors, lists = {}) {
  return {
    defaultView: { Event },
    querySelector(selector) {
      for (const option of selector.split(",").map((item) => item.trim())) {
        if (selectors[option]) return selectors[option];
      }
      return null;
    },
    querySelectorAll(selector) {
      return lists[selector] || [];
    },
  };
}

const detail = connector.extractJobDetail(
  documentWith({
    ".job-title": element(" Backend Engineer "),
    ".sider-company .company-info a": element(" Example Tech "),
    ".location-address": element(" Kuala Lumpur "),
    ".salary": element(" RM 8k-12k "),
    ".job-sec-text": element(" Build Python APIs. "),
  }),
  "https://www.zhipin.com/job_detail/example.html"
);
assert.deepStrictEqual(detail, {
  title: "Backend Engineer",
  company: "Example Tech",
  location: "Kuala Lumpur",
  salary: "RM 8k-12k",
  url: "https://www.zhipin.com/job_detail/example.html",
  description: "Build Python APIs.",
  source: "boss-browser-connector",
});

function card(title, company, href) {
  return documentWith({
    ".job-name": element(title),
    ".company-name": element(company),
    'a[href*="/job_detail/"]': element("", { href }),
  });
}

const visible = connector.extractVisibleJobs(
  documentWith(
    {},
    {
      'li.job-card-box, .job-card-box, [data-jobid]': [
        card("Backend Engineer", "Example Tech", "/job_detail/a.html"),
        card("Backend Engineer", "Example Tech", "/job_detail/a.html"),
        card("Designer", "Design Studio", "/job_detail/b.html"),
      ],
    }
  ),
  "https://www.zhipin.com/web/geek/job"
);
assert.strictEqual(visible.length, 2);
assert.strictEqual(visible[0].url, "https://www.zhipin.com/job_detail/a.html");

assert.throws(
  () => connector.loadConfirmedTask({ status: "queued", outreach_id: 1, greeting_text: "Hi" }),
  /confirmed task/
);

let clicked = 0;
let dispatched = 0;
const input = {
  textContent: "",
  focus() {},
  dispatchEvent() {
    dispatched += 1;
  },
};
const sendButton = {
  disabled: false,
  click() {
    clicked += 1;
  },
};
const chatDocument = documentWith({
  "#chat-input": input,
  ".btn-send": sendButton,
});
const confirmedTask = {
  outreach_id: 7,
  status: "confirmed",
  title: "Backend Engineer",
  company: "Example Tech",
  greeting_text: "Hello from Job Assistant",
};
assert.deepStrictEqual(
  connector.sendConfirmedTask(confirmedTask, chatDocument, () => false),
  { sent: false, outreach_id: 7 }
);
assert.strictEqual(clicked, 0);
assert.deepStrictEqual(
  connector.sendConfirmedTask(confirmedTask, chatDocument, () => true),
  { sent: true, outreach_id: 7 }
);
assert.strictEqual(input.textContent, "Hello from Job Assistant");
assert.strictEqual(dispatched, 1);
assert.strictEqual(clicked, 1);

console.log("boss connector e2e: ok");
