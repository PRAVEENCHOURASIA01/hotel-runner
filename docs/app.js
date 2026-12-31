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

function renderFrame() {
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

function renderChecks() {
  const result = run();
  const verdict = byId("verdict");
  verdict.textContent = `${result.passed} / ${result.checks.length} checks passed`;
  verdict.dataset.failed = String(result.passed !== result.checks.length);
  byId("checks").replaceChildren(...result.checks.map((check) => {
    const item = document.createElement("li");
    const status = document.createElement("strong");
    const label = document.createElement("span");
    const evidence = document.createElement("small");
    status.textContent = check.passed ? "PASS" : "FAIL";
    status.dataset.passed = String(check.passed);
    label.textContent = check.label;
    evidence.textContent = check.evidence;
    item.append(status, label, evidence);
    return item;
  }));
}

function stop() {
  clearInterval(view.timer);
  view.timer = null;
  byId("play").textContent = "▶";
  byId("play").setAttribute("aria-label", "Play timeline");
}

function start(fromStart = false) {
  const last = run().trace.length - 1;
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
  const firstRejection = run().trace.findIndex((entry) => entry.kind === "rejected");
  view.index = firstRejection < 0 ? run().trace.length - 1 : firstRejection;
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
