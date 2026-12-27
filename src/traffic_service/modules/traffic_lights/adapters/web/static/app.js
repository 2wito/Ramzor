"use strict";

const API = "/traffic-lights";
const PAGE_SIZE = 50;
const MAX_PAGE_SIZE = 100;
const MAX_LOAD_ATTEMPTS = 3;
const COLOR_NAMES = { red: "אדום", yellow: "צהוב", green: "ירוק" };

// Mirrors the domain rule, and a test keeps the two equal. The server still decides.
const NEXT_STATE = {
  red: "green",
  green: "yellow",
  yellow: "red",
};

const ERROR_TEXT = {
  invalid_state_transition: "הרמזור כבר שונה ממקום אחר. התצוגה עודכנה.",
  concurrent_state_change: "הרמזור כבר שונה ממקום אחר. התצוגה עודכנה.",
  traffic_light_not_found: "הרמזור לא נמצא. התצוגה עודכנה.",
  invalid_name: "השם לא תקין. צריך 1 עד 50 תווים, בלי ירידת שורה.",
  internal_error: "השרת לא הצליח לבצע את הפעולה. נסה שוב.",
  storage_busy: "השרת עמוס כרגע. נסה שוב בעוד רגע.",
  rate_limited: "נשלחו יותר מדי בקשות. נסה שוב בעוד רגע.",
  network: "אין חיבור לשרת. בדוק שהוא פועל ונסה שוב.",
};

const street = document.querySelector("#street");
const empty = document.querySelector("#empty");
const message = document.querySelector("#message");
const addButton = document.querySelector("#add");
const moreButton = document.querySelector("#more");
const nameDialog = document.querySelector("#name-dialog");
const nameInput = document.querySelector("#name-input");
const deleteDialog = document.querySelector("#delete-dialog");
const template = document.querySelector("#light-template");

// Counts local changes, so a list requested before a change never overwrites it.
let changes = 0;

// How many lights exist on the server, including those not shown yet.
let total = 0;

async function request(path, method = "GET", body = undefined) {
  let response;
  try {
    response = await fetch(API + path, {
      method,
      headers: body && { "Content-Type": "application/json" },
      body: body && JSON.stringify(body),
    });
  } catch {
    throw new Error("network");
  }
  const answer = await response.json().catch(() => null);
  if (!response.ok) throw new Error(answer?.error?.code ?? "internal_error");
  return answer;
}

function showMessage(text, isError = false) {
  message.textContent = text;
  message.classList.toggle("error", isError);
}

function showError(error) {
  showMessage(ERROR_TEXT[error.message] ?? ERROR_TEXT.internal_error, true);
}

// Keeps a name in any language from disturbing the text around it.
function isolate(name) {
  return `\u2068${name}\u2069`;
}

function createItem(light) {
  const item = template.content.firstElementChild.cloneNode(true);
  item.dataset.id = light.id;
  const id = item.querySelector("code");
  id.textContent = light.id.slice(0, 8);
  id.title = light.id;
  item.querySelector(".change").addEventListener("click", () => changeState(item));
  item.querySelector(".rename").addEventListener("click", () => renameLight(item));
  item.querySelector(".delete").addEventListener("click", () => deleteLight(item));
  return item;
}

function showLight(item, { name, state }) {
  const button = item.querySelector(".change");
  const next = COLOR_NAMES[NEXT_STATE[state]];
  item.dataset.name = name;
  item.dataset.state = state;
  item.querySelector("h2").textContent = name;
  item.querySelector(".state").textContent = COLOR_NAMES[state];
  button.textContent = `העבר ל${next}`;
  button.setAttribute("aria-label", `העבר את ${isolate(name)} ל${next}`);
  item.querySelector(".rename").setAttribute("aria-label", `שנה שם ל${isolate(name)}`);
  item.querySelector(".delete").setAttribute("aria-label", `מחק את ${isolate(name)}`);
}

// Makes the page match the list, without moving items that are already in place.
function showLights(lights) {
  const items = new Map([...street.children].map((item) => [item.dataset.id, item]));
  const listed = new Set(lights.map(({ id }) => id));
  for (const [id, item] of items) if (!listed.has(id)) item.remove();
  lights.forEach((light, index) => {
    const item = items.get(light.id) ?? createItem(light);
    showLight(item, light);
    const current = street.children[index];
    if (current !== item) street.insertBefore(item, current ?? null);
  });
}

function showTotal(newTotal) {
  total = newTotal;
  empty.hidden = total > 0;
  moreButton.hidden = !hasHiddenLights();
  moreButton.textContent = `הצג עוד (${street.children.length} מתוך ${total})`;
}

function hasHiddenLights() {
  return street.children.length < total;
}

async function requestLights(wanted) {
  const lights = new Map();
  let newTotal = 0;
  for (let offset = 0; offset < wanted; offset += MAX_PAGE_SIZE) {
    const limit = Math.min(MAX_PAGE_SIZE, wanted - offset);
    const page = await request(`?limit=${limit}&offset=${offset}`);
    page.items.forEach((light) => lights.set(light.id, light));
    newTotal = page.total;
    if (offset + limit >= newTotal) break;
  }
  return { lights: [...lights.values()], newTotal };
}

// Always reads from the start, because lights may be deleted elsewhere.
async function loadLights({ more = !hasHiddenLights() } = {}) {
  for (let attempt = 0; attempt < MAX_LOAD_ATTEMPTS; attempt += 1) {
    const changesAtStart = changes;
    const shown = street.children.length;
    const wanted = more ? shown + PAGE_SIZE : Math.max(shown, PAGE_SIZE);
    const { lights, newTotal } = await requestLights(wanted);
    if (changes === changesAtStart) {
      showLights(lights);
      showTotal(newTotal);
      return;
    }
  }
}

async function runAction(button, action) {
  button.disabled = true;
  const hadFocus = document.activeElement === button;
  changes += 1;
  try {
    await action();
  } catch (error) {
    showError(error);
    if (error.message !== "network") await loadLights().catch(showError);
  } finally {
    changes += 1;
    button.disabled = false;
    if (hadFocus) button.focus();
  }
}

// Opens the dialog and waits. Escape and the cancel button both answer false.
function ask(dialog) {
  dialog.returnValue = "";
  dialog.showModal();
  return new Promise((resolve) => {
    const answer = () => resolve(dialog.returnValue === "confirm");
    dialog.addEventListener("close", answer, { once: true });
  });
}

async function askName(title, submitText, currentName = "") {
  document.querySelector("#name-title").textContent = title;
  document.querySelector("#name-submit").textContent = submitText;
  nameInput.value = currentName;
  const answer = ask(nameDialog);
  nameInput.select();
  return (await answer) ? nameInput.value : null;
}

function showMore() {
  return runAction(moreButton, async () => {
    await loadLights({ more: true });
    showMessage("");
  });
}

async function createLight() {
  const name = await askName("רמזור חדש", "הוסף רמזור");
  if (name === null) return;
  await runAction(addButton, async () => {
    const light = await request("", "POST", { name });
    await loadLights();
    const isShown = [...street.children].some(({ dataset }) => dataset.id === light.id);
    const place = isShown ? "" : " בסוף הרשימה";
    showMessage(`${isolate(light.name)} נוסף${place}.`);
  });
}

function changeState(item) {
  return runAction(item.querySelector(".change"), async () => {
    const state = NEXT_STATE[item.dataset.state];
    const light = await request(`/${item.dataset.id}/state`, "PATCH", { state });
    showLight(item, light);
    showMessage(`${isolate(light.name)} עבר ל${COLOR_NAMES[light.state]}.`);
  });
}

async function renameLight(item) {
  const oldName = item.dataset.name;
  const name = await askName(`שינוי שם ל${isolate(oldName)}`, "שמור שם", oldName);
  if (name === null || name === oldName) return;
  await runAction(item.querySelector(".rename"), async () => {
    const light = await request(`/${item.dataset.id}/name`, "PATCH", { name });
    showLight(item, light);
    showMessage(`השם שונה ל${isolate(light.name)}.`);
  });
}

async function deleteLight(item) {
  const name = isolate(item.dataset.name);
  document.querySelector("#delete-title").textContent = `למחוק את ${name}?`;
  if (!(await ask(deleteDialog))) return;
  await runAction(item.querySelector(".delete"), async () => {
    await request(`/${item.dataset.id}`, "DELETE");
    const neighbor = item.nextElementSibling ?? item.previousElementSibling;
    item.remove();
    showTotal(total - 1);
    showMessage(`${name} נמחק.`);
    (neighbor?.querySelector(".change") ?? addButton).focus();
  });
}

addButton.addEventListener("click", createLight);
moreButton.addEventListener("click", showMore);
window.addEventListener("focus", () => loadLights().catch(showError));
loadLights().catch(showError);
