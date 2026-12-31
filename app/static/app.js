"use strict";

const $ = (selector) => document.querySelector(selector);
const state = {
  token: sessionStorage.getItem("todos-token"),
  user: null,
  view: "tasks",
  offset: 0,
  companies: [],
};
const pageSize = 20;
let loadVersion = 0;
let editingTask = null;
let editingCompany = null;

function message(text, error = false, dialog = null) {
  const target = dialog ? dialog.querySelector(".dialog-error") : $("#notice");
  target.textContent = text;
  target.hidden = !text;
  target.classList.toggle("error", error);
}

function showAuthMode(registering) {
  $("#register-form").hidden = !registering;
  $("#login-form").hidden = registering;
  $("#auth-title").textContent = registering ? "A fresh start" : "Welcome back";
  $("#auth-description").textContent = registering ? "Create your account and make yourself at home." : "Sign in to pick up where you left off.";
  $("#auth-toggle").textContent = registering ? "Already have an account? Sign in" : "New here? Create an account";
}

function resetSession() {
  loadVersion += 1;
  state.token = null;
  state.user = null;
  state.companies = [];
  sessionStorage.removeItem("todos-token");
  $("#workspace").hidden = true;
  $("#auth").hidden = false;
  $("#account").hidden = true;
  $("#logout").hidden = true;
  $("#startup").hidden = true;
  showAuthMode(false);
  $("#login-form").reset();
  $("#register-form").reset();
  $("#results").replaceChildren();
  document.querySelectorAll("dialog[open]").forEach((dialog) => dialog.close());
}

async function api(path, { method = "GET", body } = {}) {
  const headers = new Headers();
  if (state.token) headers.set("Authorization", `Bearer ${state.token}`);
  if (body && !(body instanceof URLSearchParams)) {
    headers.set("Content-Type", "application/json");
    body = JSON.stringify(body);
  }
  let response;
  try {
    response = await fetch(`/api/v1${path}`, { method, headers, body });
  } catch (error) {
    throw new Error("Cannot reach the API. Check your connection and try again.", { cause: error });
  }
  if (response.status === 204) return null;
  let data;
  try {
    data = await response.json();
  } catch (error) {
    throw new Error(`The API returned an unexpected response (${response.status}). Please try again.`, { cause: error });
  }
  if (!response.ok) {
    if (response.status === 401 && state.token) {
      resetSession();
      throw new Error("Your session has expired. Please sign in again.");
    }
    const detail = Array.isArray(data.detail)
      ? data.detail.map((item) => `${item.loc.slice(1).join(".")}: ${item.msg}`).join("; ")
      : data.detail;
    throw new Error(detail || `Request failed (${response.status}).`);
  }
  return data;
}

async function perform(button, action, dialog = null) {
  if (button.disabled) return;
  button.disabled = true;
  message("", false, dialog);
  try {
    await action();
  } catch (error) {
    message(error.message, true, dialog?.open ? dialog : null);
  } finally {
    button.disabled = false;
  }
}

async function loadCompanies() {
  const companies = [];
  let batch;
  do {
    batch = await api(`/companies?skip=${companies.length}&limit=100`);
    companies.push(...batch);
  } while (batch.length === 100);
  state.companies = companies;
}

async function openWorkspace() {
  state.user = await api("/users/me");
  $("#account").textContent = `${state.user.username}${state.user.is_admin ? " / Admin" : ""}`;
  $("#account").hidden = false;
  $("#logout").hidden = false;
  $("#auth").hidden = true;
  $("#workspace").hidden = false;
  $("#startup").hidden = true;
  document.querySelectorAll("[data-admin]").forEach((element) => {
    element.hidden = !state.user.is_admin;
  });
  state.view = "tasks";
  state.offset = 0;
  $("#filters").reset();
  configureView();
  await loadCompanies();
  await loadView();
}

function configureView() {
  const isTasks = state.view === "tasks";
  const isCompanies = state.view === "companies";
  $("#view-title").textContent = isTasks
    ? (state.user.is_admin ? "All tasks" : "My tasks")
    : (isCompanies ? "Companies" : "Users");
  $("#view-description").textContent = isTasks
    ? (state.user.is_admin ? "An overview of everyone's work." : "Small steps. Clear priorities. Real progress.")
    : (isCompanies ? "The teams behind the work." : "Manage workspace access and administrator roles.");
  $("#create").hidden = !isTasks && !(isCompanies && state.user.is_admin);
  $("#create").textContent = isTasks ? "+ New task" : "+ New company";
  $("#search").placeholder = `Search ${state.view}...`;
  document.querySelectorAll("[data-task-filter]").forEach((element) => {
    element.hidden = !isTasks;
  });
  document.querySelectorAll("[data-view]").forEach((button) => {
    if (button.dataset.view === state.view) button.setAttribute("aria-current", "page");
    else button.removeAttribute("aria-current");
  });
}

function element(tag, text, className) {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  if (className) node.className = className;
  return node;
}

function actionButton(text, action, danger = false) {
  const button = element("button", text, `secondary small${danger ? " danger" : ""}`);
  button.type = "button";
  button.addEventListener("click", () => perform(button, action));
  return button;
}

const labels = {
  todo: "To do", in_progress: "In progress", done: "Done",
  low: "Low", medium: "Medium", high: "High", active: "Active", inactive: "Inactive",
};

function badge(value, text = labels[value]) {
  return element("span", text, `badge ${value}`);
}

function renderCard(item) {
  const card = $("#card-template").content.firstElementChild.cloneNode(true);
  const actions = card.querySelector(".item-actions");
  const badges = card.querySelector(".badges");
  card.querySelector("h2").textContent = item.summary || item.name || item.username;
  card.querySelector(".item-description").textContent = item.description || "";
  const meta = card.querySelector(".item-meta");
  if (state.view === "tasks") {
    badges.append(badge(item.status), badge(item.priority, `${labels[item.priority]} priority`));
    const company = state.companies.find((entry) => entry.id === item.company_id);
    meta.textContent = [
      `Task #${item.id}`,
      item.company_id ? (company?.name || `Company #${item.company_id}`) : "No company",
      state.user.is_admin ? `Owner #${item.owner_id}` : "",
    ].filter(Boolean).join(" / ");
    actions.append(actionButton("Edit", () => openTask(item)));
  } else if (state.view === "companies") {
    badges.append(badge(item.mode), badge("rating", `${item.rating} / 5`));
    meta.textContent = `Company #${item.id}`;
    if (state.user.is_admin) actions.append(actionButton("Edit", () => openCompany(item)));
  } else {
    badges.append(badge(item.is_active ? "active" : "inactive"), badge("role", item.is_admin ? "Admin" : "Member"));
    meta.textContent = item.email;
    if (item.id !== state.user.id) {
      actions.append(
        actionButton(item.is_active ? "Deactivate" : "Activate", async () => {
          if (!confirm(`${item.is_active ? "Deactivate" : "Activate"} ${item.username}?`)) return;
          await api(`/users/${item.id}`, { method: "PATCH", body: { is_active: !item.is_active } });
          await loadView();
          message("User access updated.");
        }),
        actionButton(item.is_admin ? "Remove admin" : "Make admin", async () => {
          if (!confirm(`Change the administrator role for ${item.username}?`)) return;
          await api(`/users/${item.id}`, { method: "PATCH", body: { is_admin: !item.is_admin } });
          await loadView();
          message("User role updated.");
        }),
      );
    }
  }
  if (state.view !== "users" || item.id !== state.user.id) {
    if (state.view === "tasks" || state.user.is_admin) {
      const resource = state.view;
      actions.append(actionButton("Delete", async () => {
        const consequence = resource === "users" ? " This also deletes their tasks."
          : resource === "companies" ? " Linked tasks will be kept without a company." : "";
        if (!confirm(`Delete "${item.summary || item.name || item.username}"?${consequence}`)) return;
        await api(`/${resource}/${item.id}`, { method: "DELETE" });
        if (resource === "companies") await loadCompanies();
        await loadView();
        message("Deleted successfully.");
      }, true));
    }
  }
  return card;
}

async function loadView() {
  const version = ++loadVersion;
  const params = new URLSearchParams({ skip: state.offset, limit: pageSize + 1 });
  const search = $("#search").value.trim();
  if (search) params.set("q", search);
  if (state.view === "tasks") {
    if ($("#status-filter").value) params.set("status", $("#status-filter").value);
    if ($("#priority-filter").value) params.set("priority", $("#priority-filter").value);
  }
  $("#results").setAttribute("aria-busy", "true");
  $("#previous").disabled = true;
  $("#next").disabled = true;
  try {
    const items = await api(`/${state.view}?${params}`);
    if (version !== loadVersion || !state.user) return;
    if (!items.length && state.offset > 0) {
      state.offset = Math.max(0, state.offset - pageSize);
      await loadView();
      return;
    }
    const shown = items.slice(0, pageSize);
    $("#results").replaceChildren(...shown.map(renderCard));
    if (!shown.length) {
      const empty = element("div", undefined, "empty");
      empty.append(element("h2", `No ${state.view} found`));
      empty.append(element("p", search || $("#status-filter").value || $("#priority-filter").value
        ? "Try a different search or filter." : "Your workspace is ready for a fresh start."));
      $("#results").append(empty);
    }
    $("#page-info").textContent = shown.length
      ? `Showing ${state.offset + 1}-${state.offset + shown.length}`
      : "0 results";
    $("#previous").disabled = state.offset === 0;
    $("#next").disabled = items.length <= pageSize;
  } catch (error) {
    if (version === loadVersion) {
      $("#results").replaceChildren(element("p", "Could not load this view. Use Apply filters to retry.", "empty"));
      $("#page-info").textContent = "";
    }
    throw error;
  } finally {
    if (version === loadVersion) $("#results").setAttribute("aria-busy", "false");
  }
}

async function openTask(task = null) {
  await loadCompanies();
  editingTask = task;
  const form = $("#task-form");
  form.reset();
  $("#task-title").textContent = task ? "Edit task" : "New task";
  const companySelect = form.elements.company_id;
  companySelect.replaceChildren(new Option("No company", ""));
  state.companies.forEach((company) => companySelect.add(new Option(company.name, company.id)));
  if (task) {
    for (const field of ["summary", "description", "status", "priority"]) form.elements[field].value = task[field];
    if (task.company_id && !state.companies.some((company) => company.id === task.company_id)) {
      companySelect.add(new Option(`Company #${task.company_id}`, task.company_id));
    }
    companySelect.value = task.company_id ?? "";
  }
  message("", false, $("#task-dialog"));
  $("#task-dialog").showModal();
}

function openCompany(company = null) {
  editingCompany = company;
  const form = $("#company-form");
  form.reset();
  $("#company-title").textContent = company ? "Edit company" : "New company";
  if (company) {
    for (const field of ["name", "description", "mode", "rating"]) form.elements[field].value = company[field];
  }
  message("", false, $("#company-dialog"));
  $("#company-dialog").showModal();
}

$("#auth-toggle").addEventListener("click", () => {
  showAuthMode($("#register-form").hidden);
  message("");
});

$("#login-form").addEventListener("submit", (event) => {
  event.preventDefault();
  const form = event.currentTarget;
  perform(form.querySelector("[type=submit]"), async () => {
    const token = await api("/auth/token", { method: "POST", body: new URLSearchParams(new FormData(form)) });
    state.token = token.access_token;
    sessionStorage.setItem("todos-token", state.token);
    form.reset();
    await openWorkspace();
  });
});

$("#register-form").addEventListener("submit", (event) => {
  event.preventDefault();
  const form = event.currentTarget;
  perform(form.querySelector("[type=submit]"), async () => {
    const data = Object.fromEntries(new FormData(form));
    await api("/auth/register", { method: "POST", body: data });
    const token = await api("/auth/token", { method: "POST", body: new URLSearchParams({ username: data.username, password: data.password }) });
    state.token = token.access_token;
    sessionStorage.setItem("todos-token", state.token);
    form.reset();
    await openWorkspace();
    message("Account created. Welcome to your workspace!");
  });
});

$("#logout").addEventListener("click", () => {
  resetSession();
  message("You have signed out.");
});

document.querySelectorAll("[data-view]").forEach((button) => {
  button.addEventListener("click", () => perform(button, async () => {
    state.view = button.dataset.view;
    state.offset = 0;
    $("#filters").reset();
    configureView();
    await loadView();
  }));
});

$("#filters").addEventListener("submit", (event) => {
  event.preventDefault();
  perform(event.currentTarget.querySelector("[type=submit]"), async () => {
    state.offset = 0;
    await loadView();
  });
});

for (const [id, direction] of [["previous", -1], ["next", 1]]) {
  $(`#${id}`).addEventListener("click", () => {
    state.offset = Math.max(0, state.offset + direction * pageSize);
    loadView().catch((error) => message(error.message, true));
  });
}

$("#create").addEventListener("click", () => {
  perform($("#create"), async () => {
    if (state.view === "tasks") await openTask();
    else openCompany();
  });
});

document.querySelectorAll("[data-close]").forEach((button) => {
  button.addEventListener("click", () => button.closest("dialog").close());
});

for (const resource of ["task", "company"]) {
  $(`#${resource}-form`).addEventListener("submit", (event) => {
    event.preventDefault();
    const form = event.currentTarget;
    const dialog = form.closest("dialog");
    perform(form.querySelector("[type=submit]"), async () => {
      const data = Object.fromEntries(new FormData(form));
      const editing = resource === "task" ? editingTask : editingCompany;
      if (resource === "task") data.company_id = data.company_id ? Number(data.company_id) : null;
      else data.rating = Number(data.rating);
      await api(`/${resource === "task" ? "tasks" : "companies"}${editing ? `/${editing.id}` : ""}`, {
        method: editing ? "PATCH" : "POST", body: data,
      });
      dialog.close();
      if (resource === "company") await loadCompanies();
      await loadView();
      message(`${resource === "task" ? "Task" : "Company"} saved.`);
    }, dialog);
  });
}

if (state.token) {
  openWorkspace().catch((error) => {
    $("#startup").hidden = true;
    if (!state.user) resetSession();
    message(error.message, true);
  });
} else {
  resetSession();
}
