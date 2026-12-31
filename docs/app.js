"use strict";

const byId = (id) => document.getElementById(id);
const labels = {
  start: ["Ready", "◈"],
  event: ["Event", "◇"],
  rejected: ["Rejected", "!"],
  accepted: ["Accepted", "✓"],
  finish: ["Result", "✓"],
};
const engineLabels = { baseline: "Original", reference: "Reference" };
const roomLabels = {
  closed: "Closed", occupied: "Occupied", ready: "Ready", dirty: "Dirty",
  cleaning: "Cleaning", repair: "Repair",
};
const view = { scenario: null, engine: "baseline", index: 0, timer: null };

function run() {
  return view.scenario.runs[view.engine];
}

function button(label, onClick) {
  const element = document.createElement("button");
  element.type = "button";
  element.textContent = label;
  element.addEventListener("click", onClick);
  return element;
}

function toggleGroup(group, value) {
  for (const child of group.children) {
    child.setAttribute("aria-pressed", String(child.value === value));
  }
}

function comparisonMode() {
  return view.scenario.id === "bad-shift";
}

function lastStep() {
  return comparisonMode() ? run().duration : run().trace.length - 1;
}

function element(tag, className, content) {
  const node = document.createElement(tag);
  node.className = className;
  if (content !== undefined) node.textContent = content;
  return node;
}

function renderComparison() {
  const minute = view.index;
  const panels = Object.entries(view.scenario.runs).map(([key, result]) => {
    const panel = element("section", "runner-panel");
    const heading = element("div", "runner-heading");
    const score = element("span", "runner-score", `${result.passed}/${result.checks.length} final`);
    score.dataset.failed = String(result.passed !== result.checks.length);
    heading.append(element("h4", "", engineLabels[key]), score);
    const list = element("ul", "guest-list");
    for (const stay of result.stays) {
      const assigned = stay.completed !== null && stay.completed <= minute;
      const row = element("li", "guest-row");
      row.dataset.assigned = String(assigned);
      const outcome = assigned
        ? `Room ${stay.room} · ${stay.wait} min`
        : `${minute >= stay.deadline ? "Waiting" : "In queue"} · ${minute - stay.start} min`;
      row.append(element("span", "", stay.guest), element("strong", "", outcome));
      list.append(row);
    }
    const actions = result.trace.filter((entry) => entry.minute === minute &&
      (entry.action || entry.event_type === "cleaning.finished"));
    const journal = element("ul", "minute-actions");
    for (const action of actions) {
      const details = action.reason ? ` · ${action.reason}` : "";
      const item = element("li", "", action.title + details);
      item.dataset.rejected = String(action.kind === "rejected");
      journal.append(item);
    }
    if (actions.length === 0) journal.append(element("li", "", "No API actions"));
    panel.append(heading, list, element("h5", "", "Activity this minute"), journal);
    return panel;
  });
  byId("comparison").replaceChildren(...panels);
  // Both runners receive the same scenario clock even when one is idle.
  const start = run().trace[0].time.split(":").map(Number);
  const total = start[0] * 60 + start[1] + minute;
  const time = [Math.floor(total / 60), total % 60].map((part) => String(part).padStart(2, "0")).join(":");
  byId("clock").textContent = time;
  const scrub = byId("scrub");
  scrub.max = lastStep();
  scrub.value = minute;
  scrub.setAttribute("aria-valuetext", `${time} — minute ${minute}`);
  byId("steps").textContent = `+${minute} min`;
}

function renderFrame() {
  if (comparisonMode()) {
    renderComparison();
    return;
  }
  const entry = run().trace[view.index];
  const [label, symbol] = labels[entry.kind];
  byId("clock").textContent = entry.time;
  byId("frame").dataset.kind = entry.kind;
  byId("frame-title").textContent = entry.title;
  byId("frame-detail").textContent = entry.detail;
  byId("frame-kind").textContent = label;
  byId("frame-symbol").textContent = symbol;
  byId("room-count").textContent = `${entry.rooms.length} rooms in scenario`;
  byId("rooms").replaceChildren(...entry.rooms.map((room) => {
    const element = document.createElement("div");
    const number = document.createElement("b");
    const status = document.createElement("small");
    element.classList.add("room", `room-${room.state}`);
    number.textContent = room.number;
    status.textContent = roomLabels[room.state];
    if (room.guest) element.title = `Room ${room.number} · Guest ${room.guest}`;
    element.append(number, status);
    return element;
  }));
  const scrub = byId("scrub");
  scrub.max = run().trace.length - 1;
  scrub.value = view.index;
  scrub.setAttribute("aria-valuetext", `${entry.time} — ${entry.title}`);
  byId("steps").textContent = `${view.index + 1} / ${run().trace.length}`;
}

function checkRows(result) {
  return result.checks.map((check) => {
    const item = document.createElement("li");
    const status = element("strong", "", check.passed ? "PASS" : "FAIL");
    status.dataset.passed = String(check.passed);
    item.append(status, element("span", "", check.label), element("small", "", check.evidence));
    return item;
  });
}

function renderChecks() {
  const result = run();
  const verdict = byId("verdict");
  verdict.textContent = `${result.passed} / ${result.checks.length} checks passed`;
  verdict.dataset.failed = String(result.passed !== result.checks.length);
  byId("checks").replaceChildren(...checkRows(result));
  byId("checks").hidden = comparisonMode();
  const groups = byId("comparison-checks");
  groups.hidden = !comparisonMode();
  groups.replaceChildren();
  if (comparisonMode()) {
    for (const [key, policy] of Object.entries(view.scenario.runs)) {
      const section = element("section", "check-group");
      const rows = element("ul", "check-list");
      rows.append(...checkRows(policy));
      section.append(element("h4", "", engineLabels[key]), rows);
      groups.append(section);
    }
  }
}

function stop() {
  clearInterval(view.timer);
  view.timer = null;
  byId("play").textContent = "▶";
  byId("play").setAttribute("aria-label", "Play timeline");
}

function start(fromStart = false) {
  const last = lastStep();
  if (fromStart || view.index === last) view.index = 0;
  renderFrame();
  byId("play").textContent = "Ⅱ";
  byId("play").setAttribute("aria-label", "Pause timeline");
  view.timer = setInterval(() => {
    view.index += 1;
    renderFrame();
    if (view.index >= last) stop();
  }, 850);
}

function selectRun() {
  stop();
  toggleGroup(byId("scenarios"), view.scenario.id);
  toggleGroup(byId("engines"), view.engine);
  byId("category").textContent = view.scenario.category;
  byId("scenario-title").textContent = view.scenario.title;
  byId("scenario-summary").textContent = view.scenario.summary;
  byId("comparison").hidden = !comparisonMode();
  byId("single-trace").hidden = comparisonMode();
  byId("single-score").hidden = comparisonMode();
  const firstRejection = run().trace.findIndex((entry) => entry.kind === "rejected");
  view.index = comparisonMode() ? 0 : firstRejection < 0 ? lastStep() : firstRejection;
  renderFrame();
  renderChecks();
}

async function init() {
  try {
    const response = await fetch("./runs.json");
    if (!response.ok) throw new Error("Could not load simulation report");
    const { schema, scenarios } = await response.json();
    if (schema !== 1 || !scenarios?.length) throw new Error("Unrecognized simulation report");
    const scenarioGroup = byId("scenarios");
    for (const scenario of scenarios) {
      const control = button(scenario.title, () => {
        view.scenario = scenario;
        selectRun();
      });
      control.value = scenario.id;
      scenarioGroup.append(control);
    }
    const engineGroup = byId("engines");
    for (const [engine, label] of Object.entries(engineLabels)) {
      const control = button(label, () => {
        view.engine = engine;
        selectRun();
      });
      control.value = engine;
      engineGroup.append(control);
    }
    view.scenario = scenarios[0];
    selectRun();
    byId("scrub").addEventListener("input", (event) => {
      stop();
      view.index = Number(event.target.value);
      renderFrame();
    });
    byId("play").addEventListener("click", () => {
      if (view.timer === null) start();
      else stop();
    });
    byId("launch").addEventListener("click", () => {
      stop();
      byId("demo").focus();
      start(true);
    });
    byId("loading").hidden = true;
    byId("player").hidden = false;
    byId("launch").disabled = false;
  } catch (error) {
    byId("loading").textContent = "Could not load the demo. Open the site through a local web server or GitHub Pages.";
    console.error(error);
  }
}

byId("copy").addEventListener("click", async () => {
  try {
    await navigator.clipboard.writeText(byId("command").textContent);
    byId("copy").textContent = "Copied";
  } catch {
    const selection = window.getSelection();
    const range = document.createRange();
    range.selectNodeContents(byId("command"));
    selection.removeAllRanges();
    selection.addRange(range);
    byId("copy").textContent = "Commands selected";
  }
});
init();
