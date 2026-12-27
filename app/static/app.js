"use strict";
const $ = (id) => document.getElementById(id);

// All content is inserted as text, never as HTML, because it comes from
// uploaded files and from a model.
function el(tag, props = {}, ...children) {
  const node = Object.assign(document.createElement(tag), props);
  node.append(...children.filter((c) => c !== null));
  return node;
}

async function init() {
  const status = await (await fetch("/api/status")).json();
  const ready = Object.entries(status.engines).filter(([, engine]) => engine.ready);
  $("engine-status").textContent = ready.length ? `AI ready: ${ready.map(([, engine]) => engine.model).join(", ")}` : "No API key yet";
  $("key-hint").hidden = ready.length > 0;
  if (status.hosted) $("key-hint").textContent = "To use AI, add GEMINI_API_KEY (free tier) or ANTHROPIC_API_KEY in the hosting settings.";
  for (const [name, engine] of Object.entries(status.engines)) {
    document.querySelector(`[name=engine][value=${name}]`).disabled = !engine.ready;
  }
  document.querySelector(`[name=engine][value=${ready.length ? ready[0][0] : "offline"}]`).checked = true;
  for (const sample of status.samples) {
    $("samples").append(el("button", { type: "button", className: "link", textContent: sample.name, onclick: () => loadSample(sample) }));
  }
}

async function fetchFile(id, name, type) {
  const response = await fetch(`/api/samples/${id}`);
  if (!response.ok) throw new Error("The sample couldn't be loaded.");
  return new File([await response.blob()], name, { type });
}

function setFile(input, file) {
  const transfer = new DataTransfer();
  if (file) transfer.items.add(file);
  input.files = transfer.files;
}

async function loadSample(sample) {
  try {
    const file = await fetchFile(sample.id, sample.file, "");
    const isPdf = sample.file.endsWith(".pdf");
    $("text").value = isPdf ? "" : await file.text();
    setFile($("document"), isPdf ? file : null);
    setFile($("backlog"), await fetchFile("backlog", "backlog.json", "application/json"));
  } catch (error) { showError(error.message); }
}

// Only one document source at a time, so it's always clear what gets analyzed.
$("document").addEventListener("change", () => { if ($("document").files.length) $("text").value = ""; });
$("text").addEventListener("input", () => setFile($("document"), null));

function showError(message) {
  $("error").textContent = message;
  $("error").hidden = false;
}

function addStep(event) {
  $("steps").querySelector(".active")?.classList.remove("active");
  $("steps").append(el("li", { className: "active" }, el("time", { textContent: `${event.seconds.toFixed(1)}s` }), event.message));
}

function handle(event) {
  if (event.type === "step") addStep(event);
  else if (event.type === "error") showError(event.message);
  else if (event.type === "result") render(event.result);
}

$("form").addEventListener("submit", async (submitEvent) => {
  submitEvent.preventDefault();
  $("empty").hidden = $("error").hidden = $("result").hidden = true;
  $("steps").hidden = false;
  $("steps").replaceChildren();
  $("submit").disabled = true;
  $("submit").textContent = "Working…";

  const body = new FormData();
  body.append("engine", document.querySelector("[name=engine]:checked").value);
  body.append("text", $("text").value);
  for (const name of ["document", "backlog"]) if ($(name).files[0]) body.append(name, $(name).files[0]);

  try {
    const response = await fetch("/api/analyze", { method: "POST", body });
    if (!response.ok) {
      const detail = await response.json().catch(() => ({}));
      throw new Error(detail.error || `The server returned an error (${response.status}).`);
    }
    // Each line of the response is one JSON event.
    const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
    let buffer = "", finished = false;
    for (;;) {
      const { value, done } = await reader.read();
      if (done) break;
      const lines = (buffer + value).split("\n");
      buffer = lines.pop();
      for (const line of lines) {
        const event = JSON.parse(line);
        finished ||= event.type !== "step";
        handle(event);
      }
    }
    if (!finished) throw new Error("The connection closed before the analysis finished.");
  } catch (error) {
    showError(error instanceof TypeError ? "Couldn't reach the server. Is it still running?" : error.message);
  } finally {
    $("submit").disabled = false;
    $("submit").textContent = "Create stories";
  }
});

function jumpTo(id) {
  document.querySelectorAll(".target").forEach((n) => n.classList.remove("target"));
  const node = $(id);
  if (!node) return;
  node.classList.add("target");
  const reduced = matchMedia("(prefers-reduced-motion: reduce)").matches;
  node.scrollIntoView({ behavior: reduced ? "auto" : "smooth", block: "center" });
}
const jumpButton = (id) => el("button", { type: "button", className: "link", textContent: id, onclick: () => jumpTo(id) });

function download(name, content, type) {
  const url = URL.createObjectURL(new Blob([content], { type }));
  el("a", { href: url, download: name }).click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

function listSection(title, items) {
  if (!items.length) return [];
  return [el("h2", { textContent: title }), el("ul", {}, ...items.map((t) => el("li", { textContent: t })))];
}

function requirementRow(req) {
  const quote = req.verified
    ? el("mark", { textContent: req.source_quote })
    : el("span", { className: "unverified", textContent: `Not found in the document: ${req.source_quote}` });
  return el("li", { id: req.id }, el("strong", { textContent: req.id }),
    el("div", {}, el("p", { textContent: req.statement }), el("p", { className: "quote" }, quote)));
}

function storyCard(story) {
  const relation = story.backlog_relation === "new" ? "New work"
    : `${story.backlog_relation === "extends" ? "Extends" : "Duplicate of"} ${story.backlog_id}`;
  const row = (term, ...value) => [el("dt", { textContent: term }), el("dd", {}, ...value)];
  return el("article", { className: "story", id: story.id },
    el("header", {}, el("h3", { textContent: `${story.id}: ${story.title}` }),
      el("span", { className: `priority ${story.priority}`, textContent: `${story.priority[0].toUpperCase()}${story.priority.slice(1)} priority` })),
    el("p", { className: "sentence", textContent: `As a ${story.as_a}, I want ${story.i_want}, so that ${story.so_that}.` }),
    el("p", { className: "muted", textContent: story.description }),
    el("h4", { textContent: "Acceptance criteria" }),
    el("ul", {}, ...story.acceptance_criteria.map((c) => el("li", { textContent: `Given ${c.given}, when ${c.when}, then ${c.then}` }))),
    el("dl", { className: "meta" },
      ...row("Why this priority", story.priority_reason),
      ...row("Category", story.category.replace("_", " ")),
      ...row("Backlog", relation),
      ...row("From", ...story.requirement_ids.map(jumpButton))));
}

function render(result) {
  const copy = el("button", { type: "button", textContent: "Copy as Markdown" });
  copy.onclick = async () => {
    try { await navigator.clipboard.writeText(result.markdown); copy.textContent = "Copied"; }
    catch { copy.textContent = "Copy failed. Download instead."; }
    setTimeout(() => { copy.textContent = "Copy as Markdown"; }, 2000);
  };
  const { markdown, ...data } = result;
  const parts = [
    el("p", { className: "summary", textContent: result.summary }),
    el("div", { className: "actions" }, copy,
      el("button", { type: "button", textContent: "Download Markdown", onclick: () => download("backlog-plan.md", markdown, "text/markdown") }),
      el("button", { type: "button", textContent: "Download JSON", onclick: () => download("backlog-plan.json", JSON.stringify(data, null, 2), "application/json") })),
  ];
  if (result.checks.length) {
    parts.push(el("div", { className: "review" }, el("h2", { textContent: "Review these before using the stories" }),
      el("ul", {}, ...result.checks.map((c) => el("li", { textContent: c.message })))));
  }
  parts.push(el("h2", { textContent: "Key requirements" }));
  parts.push(result.requirements.length
    ? el("ul", { className: "requirements" }, ...result.requirements.map(requirementRow))
    : el("p", { textContent: "The document doesn't ask for anything specific enough to build. The open questions are the next step." }));
  if (result.stories.length) parts.push(el("h2", { textContent: "User stories" }), ...result.stories.map(storyCard));
  parts.push(...listSection("Open questions", result.open_questions));
  parts.push(...listSection("Out of scope", result.out_of_scope));
  parts.push(...listSection("Issues in the existing backlog",
    result.backlog_findings.map((f) => `${f.backlog_ids.join(", ")}: ${f.issue} ${f.suggestion}`)));
  $("result").replaceChildren(...parts);
  $("result").hidden = false;
}

init().catch(() => showError("Couldn't reach the server. Is it still running?"));
