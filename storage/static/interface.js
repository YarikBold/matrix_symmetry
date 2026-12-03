const ui = (id) => document.getElementById(id);
const editor = ui("editor");
const filter = ui("filter");
const filterIds = ["query", "size", "sort"];
const storageKey = "symmetry-history-filters";
const api = "/api/checks";
let editing = null;
let requestNumber = 0;

async function request(path, method = "GET", data) {
  const options = {method};
  if (data !== undefined) {
    options.headers = {"Content-Type": "application/json"};
    options.body = JSON.stringify(data);
  }
  const response = await fetch(path, options);
  if (response.status === 204) return;
  const body = await response.json();
  if (!response.ok) {
    const message = typeof body.detail === "string" ? body.detail : "Проверь данные формы.";
    throw new Error(message);
  }
  return body;
}

function report(text, error = false) {
  ui("result").textContent = text;
  ui("result").classList.toggle("error", error);
}

function verdict(check) {
  return check.symmetric ? "Симметрична" : "Несимметрична";
}

function setEditor(check = null) {
  editing = check?.id ?? null;
  ui("editor-title").textContent = check ? "Изменение проверки" : "Новая проверка";
  ui("title").value = check?.title ?? "";
  ui("matrix").value = check?.matrix.map((row) => row.join(" ")).join("\n") ?? "";
  ui("cancel-edit").hidden = !check;
  ui("save-check").textContent = check ? "Сохранить изменения" : "Проверить и сохранить";
  if (check) {
    report(`Проверка №${check.id}. ${verdict(check)}.`);
    ui("title").focus();
  }
}

function action(label, callback) {
  const element = document.createElement("button");
  element.className = "secondary";
  element.textContent = label;
  element.addEventListener("click", async () => {
    element.disabled = true;
    try { await callback(); }
    catch (error) { report(error.message, true); }
    finally { element.disabled = false; }
  });
  return element;
}

async function refresh() {
  const current = ++requestNumber;
  const params = new URLSearchParams({q: ui("query").value, sort: ui("sort").value});
  if (ui("size").value) params.set("size", ui("size").value);
  try {
    const checks = await request(`${api}?${params}`);
    if (current !== requestNumber) return;
    const table = ui("checks");
    table.replaceChildren();
    for (const check of checks) {
      const row = table.insertRow();
      const path = `${api}/${check.id}`;
      for (const value of [check.id, check.title, `${check.size} × ${check.size}`, verdict(check)]) {
        row.insertCell().textContent = value;
      }
      row.insertCell().append(
        action("Открыть", async () => setEditor(await request(path))),
        action("Удалить", async () => {
          if (!confirm(`Удалить проверку «${check.title}»?`)) return;
          await request(path, "DELETE");
          if (editing === check.id) setEditor();
          report("Проверка удалена.");
          await refresh();
          await refreshAnalytics();
        }),
      );
    }
    ui("count").textContent = `Проверок найдено: ${checks.length}`;
  } catch (error) {
    if (current === requestNumber) ui("count").textContent = error.message;
  }
}

editor.addEventListener("submit", async (event) => {
  event.preventDefault();
  const submit = ui("save-check");
  submit.disabled = true;
  try {
    const grid = ui("matrix").value.trim().split(/\r?\n/).map((row) =>
      row.trim() ? row.trim().split(/\s+/).map(Number) : []
    );
    const path = editing === null ? api : `${api}/${editing}`;
    const result = await request(path, editing === null ? "POST" : "PUT",
      {title: ui("title").value, matrix: grid});
    setEditor();
    report(`Проверка №${result.id} сохранена. ${verdict(result)}.`);
    await refresh();
    await refreshAnalytics();
  } catch (error) { report(error.message, true); }
  finally { submit.disabled = false; }
});

ui("cancel-edit").addEventListener("click", () => { setEditor(); report(""); });

function applyFilters() {
  try {
    localStorage.setItem(storageKey, JSON.stringify(filterIds.map((id) => ui(id).value)));
  } catch (error) { report("Не удалось запомнить фильтры.", true); }
  refresh();
}

filter.addEventListener("submit", (event) => { event.preventDefault(); applyFilters(); });
ui("reset-filters").addEventListener("click", () => { filter.reset(); applyFilters(); });

try {
  const saved = JSON.parse(localStorage.getItem(storageKey));
  if (Array.isArray(saved) && saved.length === filterIds.length) {
    filterIds.forEach((id, index) => { ui(id).value = saved[index]; });
    if (!ui("sort").value) ui("sort").value = "newest";
  }
} catch (error) { report("Не удалось восстановить фильтры.", true); }

async function refreshAnalytics() {
  try {
    const data = await request("/api/analytics");
    ui("analytics").hidden = data.total === 0;
    ui("analytics-status").textContent = data.total ? "" : "В истории пока нет данных.";
    ui("total").textContent = data.total;
    ui("symmetric-percent").textContent = `${data.symmetric_percent} %`;
    ui("average-size").textContent = data.average_size ?? "";
    ui("forecast").textContent = data.forecast
      ? `Прогноз на ${data.forecast.date}: ${data.forecast.estimated_checks} проверок.`
      : "Для прогноза нужны записи как минимум за три дня.";
  } catch (error) {
    ui("analytics-status").textContent = error.message;
  }
}

refresh();
refreshAnalytics();
