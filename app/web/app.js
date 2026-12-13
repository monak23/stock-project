"use strict";

const fields = [
  ["annual_demand", "Годовой спрос, шт.", 1, 10000000, 1],
  ["order_cost", "Оформление заказа, ₽", 1, 1000000, "any"],
  ["holding_cost", "Хранение шт. за год, ₽", 1, 1000000, "any"],
  ["shortage_weight", "Вес дефицита, ₽", 0, 1000000, "any"],
  ["unit_price", "Закупка единицы, ₽", 1, 1000000, "any"],
  ["order_budget", "Бюджет на партию, ₽", 1, 1000000000, "any"],
  ["capacity", "Вместимость, шт.", 1, 10000, 1],
];
const risks = [["expected", "По ожиданию"], ["worst", "По худшему сценарию"]];
const methodNames = {"broken-lines": "Метод ломаных", lagrange: "Метод Лагранжа"};
const fmt = new Intl.NumberFormat("ru-RU", {maximumFractionDigits: 2});
const money = new Intl.NumberFormat("ru-RU", {minimumFractionDigits: 2, maximumFractionDigits: 2});
const percent = new Intl.NumberFormat("ru-RU", {style: "percent", maximumFractionDigits: 2});
const element = id => document.getElementById(id);
const form = element("parameters");
const table = element("demand");
const status = element("status");
const error = element("error");
let result;
let revision = 0;
let loading = false;

for (const [id, label, min, max, step] of fields) {
  const wrapper = document.createElement("label");
  wrapper.textContent = label;
  const input = numericInput(min, max, step);
  input.id = id;
  wrapper.append(input);
  element("fields").append(wrapper);
}

function numericInput(min, max, step) {
  const input = document.createElement("input");
  Object.assign(input, {type: "number", min, max, step, required: true});
  return input;
}

function appendScenario(units, probability) {
  const row = table.insertRow();
  const demand = numericInput(0, 100000, 1);
  const weight = numericInput(0, 1, "any");
  demand.value = units ?? "";
  weight.value = probability ?? "";
  row.insertCell().append(demand);
  row.insertCell().append(weight);
  const remove = document.createElement("button");
  Object.assign(remove, {type: "button", className: "remove", textContent: "×"});
  remove.addEventListener("click", () => {
    row.remove();
    updateScenarios();
    markDirty();
  });
  row.insertCell().append(remove);
  return demand;
}

function updateScenarios() {
  const rows = [...table.rows];
  for (const [index, row] of rows.entries()) {
    const [units, probability] = row.querySelectorAll("input");
    units.setAttribute("aria-label", `Спрос в сценарии ${index + 1}, штук`);
    probability.setAttribute("aria-label", `Вероятность сценария ${index + 1}`);
    const remove = row.querySelector("button");
    remove.setAttribute("aria-label", `Удалить сценарий ${index + 1}`);
    remove.disabled = rows.length <= 1;
  }
  element("add-scenario").disabled = rows.length >= 20;
  const total = rows.reduce((sum, row) => sum + (row.cells[1].firstChild.valueAsNumber || 0), 0);
  element("probability-total").textContent = `Сумма ${fmt.format(total)}`;
  element("probability-total").classList.toggle("invalid", Math.abs(total - 1) > 1e-10);
}

function markDirty() {
  revision += 1;
  element("export").disabled = true;
  error.hidden = true;
  status.textContent = result ? "Показан предыдущий расчёт. Параметры изменились." : "Введите параметры и запустите расчёт.";
}

form.addEventListener("input", () => {
  updateScenarios();
  markDirty();
});
element("add-scenario").addEventListener("click", () => {
  const newInput = appendScenario();
  updateScenarios();
  markDirty();
  newInput.focus();
});

async function fetchJSON(url, options) {
  const response = await fetch(url, options);
  const data = await response.json();
  if (!response.ok) throw new Error(data.error || "Расчёт недоступен.");
  return data;
}

function showError(message) {
  error.textContent = message;
  error.hidden = false;
}

async function loadDemo() {
  if (loading) return;
  try {
    const demo = await fetchJSON("/api/example");
    for (const [id] of fields) element(id).value = demo[id];
    table.replaceChildren();
    for (const row of demo.lead_time_demand) appendScenario(row.units, row.probability);
    element("method").value = "compare";
    updateScenarios();
    markDirty();
    await calculate();
  } catch (issue) {
    status.textContent = "Учебный пример недоступен.";
    showError(issue.message);
  }
}

async function calculate() {
  if (loading) return;
  const before = revision;
  loading = true;
  element("calculate").disabled = true;
  element("export").disabled = true;
  error.hidden = true;
  status.textContent = "Выполняется расчёт…";
  const problem = Object.fromEntries(fields.map(([id]) => [id, element(id).valueAsNumber]));
  problem.lead_time_demand = [...table.rows].map(row => {
    const [units, probability] = row.querySelectorAll("input");
    return {units: units.valueAsNumber, probability: probability.valueAsNumber};
  });
  try {
    const data = await fetchJSON("/api/solve", {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({problem, method: element("method").value}),
    });
    if (revision !== before) return;
    result = data;
    renderResults();
    status.textContent = data.method === "compare"
      ? "Оба метода дали одинаковые решения. Ограничения выполнены."
      : `${methodNames[data.method]}. Ограничения выполнены.`;
    element("export").disabled = false;
  } catch (issue) {
    if (revision !== before) return;
    status.textContent = result ? "Показан предыдущий расчёт." : "Расчёт не выполнен.";
    showError(issue.message);
  } finally {
    loading = false;
    element("calculate").disabled = false;
  }
}

form.addEventListener("submit", event => {
  event.preventDefault();
  calculate();
});
element("demo").addEventListener("click", loadDemo);
element("full-range").addEventListener("change", renderChart);
element("export").addEventListener("click", () => {
  const blob = new Blob([JSON.stringify(result, null, 2)], {type: "application/json"});
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  Object.assign(link, {href: url, download: "stock-plan.json"});
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
});

function renderResults() {
  element("result-content").hidden = false;
  element("plans").innerHTML = risks.map(([risk, label]) => {
    const plan = result.scenarios[risk].plan;
    const values = [["Партия", plan.lot], ["Порог заказа", plan.reorder_point], ["Страховой запас", plan.safety]];
    return `<article class="plan ${risk}"><h3>${label}</h3>
      <dl class="metrics">${values.map(([key, value]) => `<div><dt>${key}</dt><dd>${value} <span>шт.</span></dd></div>`).join("")}</dl>
      <div class="cost"><strong>${money.format(plan.total_cost)} ₽/год</strong>
        <span>Без дефицита за поставку ${percent.format(plan.cycle_service)}</span></div></article>`;
  }).join("");
  const logs = [];
  for (const [risk, label] of risks) {
    const {plan, log} = result.scenarios[risk];
    logs.push(`<h4>${label}</h4><p>Пиковый остаток ${plan.peak_stock} из ${result.capacity} шт., закупка партии ${fmt.format(plan.order_spend)} ₽.
      Оформление ${money.format(plan.ordering_cost)} ₽, хранение ${money.format(plan.holding_cost)} ₽, штраф ${money.format(plan.shortage_cost)} ₽ в год.</p>
      <table><thead><tr><th scope="col">Метод</th><th scope="col">Оценки</th><th scope="col">Итерации</th><th scope="col">Время, мс</th></tr></thead>
      <tbody>${Object.entries(log).map(([method, row]) => `<tr><td>${methodNames[method]}</td><td>${row.evaluations}</td><td>${row.iterations}</td><td>${row.milliseconds}</td></tr>`).join("")}</tbody></table>`);
  }
  element("log").innerHTML = logs.join("");
  renderChart();
}

function renderChart() {
  if (!result) return;
  const minimum = element("full-range").checked ? 1 : Math.max(1, Math.floor(
    Math.min(...risks.map(([risk]) => result.scenarios[risk].plan.lot)) * 0.6
  ));
  const maximum = result.max_feasible_lot;
  const curves = risks.map(([risk]) => result.cost_curves[risk].filter(point => point.lot >= minimum));
  const values = curves.flat().map(point => point.cost);
  const span = Math.max(10, Math.max(...values) - Math.min(...values));
  const low = Math.max(0, Math.min(...values) - span * 0.10);
  const high = Math.max(...values) + span * 0.10;
  const x = lot => maximum === minimum ? 327 : 75 + (lot - minimum) / (maximum - minimum) * 504;
  const y = cost => 197 - (cost - low) / (high - low) * 151;
  const yTicks = Array.from({length: 4}, (_, i) => low + (high - low) * i / 3);
  const xTicks = [...new Set(Array.from({length: 5}, (_, i) => Math.round(minimum + (maximum - minimum) * i / 4)))];
  const colors = ["#1d644a", "#9c4a26"];
  const paths = curves.map((series, i) => {
    const coords = series.map(point => `${x(point.lot).toFixed(2)},${y(point.cost).toFixed(2)}`).join(" ");
    const {lot, total_cost: total} = result.scenarios[risks[i][0]].plan;
    return `<polyline points="${coords}" fill="none" stroke="${colors[i]}" stroke-width="2.4" ${i ? 'stroke-dasharray="6 4"' : ""}/>
      <circle cx="${x(lot)}" cy="${y(total)}" r="4.3" fill="${colors[i]}"><title>${risks[i][1]}, ${lot} шт., ${money.format(total)} ₽/год</title></circle>`;
  }).join("");
  element("chart").innerHTML = `<svg role="img" aria-labelledby="chart-title" viewBox="0 0 605 243" xmlns="http://www.w3.org/2000/svg">
    <title id="chart-title">Годовые затраты для двух сценариев с отмеченными оптимумами</title>
    <g font-size="12" fill="#54645b">
      <text x="75" y="28">₽/год</text>
      ${yTicks.map(v => `<path d="M75 ${y(v)}H579" stroke="#d8e0d8"/><text x="66" y="${y(v) + 4}" text-anchor="end">${fmt.format(Math.round(v))}</text>`).join("")}
      ${xTicks.map(v => `<text x="${x(v)}" y="216" text-anchor="middle">${v}</text>`).join("")}
      <text x="579" y="235" text-anchor="end">Партия, шт.</text>
    </g>${paths}</svg>`;
}

loadDemo();
