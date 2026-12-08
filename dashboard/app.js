const taskList = document.querySelector("#task-list");
const taskDialog = document.querySelector("#task-dialog");
const taskForm = document.querySelector("#task-form");
const toast = document.querySelector("#toast");
const filters = [...document.querySelectorAll(".filter-button")];
let tasks = [];
let currentFilter = "all";
let toastTimer;

const categoryNames = { study: "学习成长", life: "生活日常" };
const priorityNames = { high: "重要", medium: "适中", low: "轻松" };

function localDate(date = new Date()) {
  const year = date.getFullYear();
  const month = String(date.getMonth() + 1).padStart(2, "0");
  const day = String(date.getDate()).padStart(2, "0");
  return `${year}-${month}-${day}`;
}

function updateDates() {
  const now = new Date();
  const dateOptions = { weekday: "long", month: "long", day: "numeric" };
  document.querySelector("#today-label").textContent = new Intl.DateTimeFormat("zh-CN", dateOptions).format(now);
  document.querySelector("#date-day").textContent = String(now.getDate()).padStart(2, "0");
  document.querySelector("#date-month").textContent = new Intl.DateTimeFormat("zh-CN", { month: "long", year: "numeric" }).format(now);
}

function showToast(message, isError = false) {
  window.clearTimeout(toastTimer);
  toast.textContent = message;
  toast.classList.toggle("error", isError);
  toast.classList.add("show");
  toastTimer = window.setTimeout(() => toast.classList.remove("show"), 2600);
}

async function request(path, options = {}) {
  const response = await fetch(path, {
    ...options,
    headers: { "Content-Type": "application/json", ...options.headers },
  });
  const result = await response.json();
  if (!response.ok) throw new Error(result.error || "请求失败，请稍后重试");
  return result;
}

function formatDueDate(value) {
  if (!value) return "";
  const today = localDate();
  if (value === today) return "今天";
  const tomorrow = new Date();
  tomorrow.setDate(tomorrow.getDate() + 1);
  if (value === localDate(tomorrow)) return "明天";
  const date = new Date(`${value}T00:00:00`);
  return new Intl.DateTimeFormat("zh-CN", { month: "numeric", day: "numeric" }).format(date);
}

function updateStats() {
  const studyCount = tasks.filter((task) => task.category === "study").length;
  const lifeCount = tasks.filter((task) => task.category === "life").length;
  const completed = tasks.filter((task) => task.completed).length;
  const remaining = tasks.length - completed;
  const progress = tasks.length ? Math.round((completed / tasks.length) * 100) : 0;
  document.querySelector("#stat-total").textContent = remaining;
  document.querySelector("#stat-study").textContent = studyCount;
  document.querySelector("#stat-life").textContent = lifeCount;
  document.querySelector("#stat-done").textContent = completed;
  document.querySelector("#section-count").textContent = tasks.length;
  document.querySelector("#nav-count").textContent = remaining;
  document.querySelector("#filter-all-count").textContent = tasks.length;
  document.querySelector("#progress-label").textContent = `${progress}% 已完成`;
  document.querySelector("#progress-bar").style.width = `${progress}%`;
}

function renderTask(task, index) {
  const row = document.createElement("article");
  row.className = `task-row${task.completed ? " completed" : ""}`;
  row.style.animationDelay = `${Math.min(index, 6) * 35}ms`;
  const check = document.createElement("button");
  check.type = "button";
  check.className = `task-check${task.completed ? " checked" : ""}`;
  check.setAttribute("aria-label", task.completed ? `标记“${task.title}”为未完成` : `完成“${task.title}”`);
  check.setAttribute("aria-pressed", String(task.completed));
  check.innerHTML = "<span>✓</span>";
  check.addEventListener("click", () => toggleTask(task));

  const content = document.createElement("div");
  content.className = "task-content";
  const title = document.createElement("div");
  title.className = "task-title";
  title.textContent = task.title;
  const meta = document.createElement("div");
  meta.className = "task-meta";
  const category = document.createElement("span");
  category.className = `category-tag${task.category === "life" ? " life" : ""}`;
  category.textContent = categoryNames[task.category];
  meta.append(category);
  content.append(title, meta);

  const priority = document.createElement("span");
  priority.className = `priority${task.priority === "high" ? " high" : task.priority === "low" ? " low" : ""}`;
  priority.textContent = priorityNames[task.priority];
  const due = document.createElement("time");
  due.className = "due-date";
  due.textContent = formatDueDate(task.due_date);
  if (task.due_date) due.dateTime = task.due_date;
  const remove = document.createElement("button");
  remove.type = "button";
  remove.className = "delete-task";
  remove.setAttribute("aria-label", `删除“${task.title}”`);
  remove.textContent = "×";
  remove.addEventListener("click", () => deleteTask(task));
  row.append(check, content, priority, due, remove);
  return row;
}

function renderTasks() {
  const visible = tasks.filter((task) => currentFilter === "all" || task.category === currentFilter);
  taskList.replaceChildren();
  if (!visible.length) {
    const empty = document.createElement("div");
    empty.className = "empty-state";
    empty.innerHTML = '<div class="empty-icon">✦</div><strong>这里还很空，刚好可以开始</strong><p>添加一个小计划，让今天更有方向。</p>';
    taskList.append(empty);
  } else {
    visible.forEach((task, index) => taskList.append(renderTask(task, index)));
  }
  updateStats();
}

async function loadTasks() {
  taskList.innerHTML = '<div class="empty-state"><div class="empty-icon">✦</div><strong>正在整理你的计划…</strong></div>';
  try {
    tasks = await request("/api/tasks");
    renderTasks();
  } catch (error) {
    taskList.innerHTML = '<div class="empty-state"><strong>暂时无法连接到工作台</strong><p>请确认本地服务正在运行，然后刷新页面。</p></div>';
    showToast(error.message, true);
  }
}

async function toggleTask(task) {
  try {
    const updated = await request(`/api/tasks/${encodeURIComponent(task.id)}`, {
      method: "PATCH",
      body: JSON.stringify({ completed: !task.completed }),
    });
    tasks = tasks.map((item) => item.id === task.id ? updated : item);
    renderTasks();
  } catch (error) {
    showToast(error.message, true);
  }
}

async function deleteTask(task) {
  try {
    await request(`/api/tasks/${encodeURIComponent(task.id)}`, { method: "DELETE" });
    tasks = tasks.filter((item) => item.id !== task.id);
    renderTasks();
    showToast("计划已移除");
  } catch (error) {
    showToast(error.message, true);
  }
}

function closeDialog() {
  taskDialog.close();
  taskForm.reset();
  document.querySelector("#form-error").textContent = "";
}

document.querySelector("#open-modal").addEventListener("click", () => {
  taskForm.reset();
  document.querySelector("#form-error").textContent = "";
  document.querySelector("#task-due").value = "";
  taskDialog.showModal();
  document.querySelector("#task-title").focus();
});
document.querySelector("#close-modal").addEventListener("click", closeDialog);
document.querySelector("#cancel-modal").addEventListener("click", closeDialog);
taskDialog.addEventListener("click", (event) => {
  if (event.target === taskDialog) closeDialog();
});
filters.forEach((button) => {
  button.addEventListener("click", () => {
    currentFilter = button.dataset.filter;
    filters.forEach((filter) => filter.classList.toggle("selected", filter === button));
    renderTasks();
  });
});
taskForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  const formData = new FormData(taskForm);
  const plan = Object.fromEntries(formData.entries());
  document.querySelector("#form-error").textContent = "";
  try {
    const created = await request("/api/tasks", { method: "POST", body: JSON.stringify(plan) });
    tasks.unshift(created);
    currentFilter = "all";
    filters.forEach((filter) => filter.classList.toggle("selected", filter.dataset.filter === "all"));
    renderTasks();
    closeDialog();
    showToast("新的计划已加入 ✦");
  } catch (error) {
    document.querySelector("#form-error").textContent = error.message;
  }
});

updateDates();
loadTasks();
