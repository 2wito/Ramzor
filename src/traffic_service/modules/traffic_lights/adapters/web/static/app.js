"use strict";

const API = "/traffic-lights";
const PAGE_SIZE = 50;
const MAX_PAGE_SIZE = 100;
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
const template = document.querySelector("#light-template");

// Counts local changes, so a list requested before a change never overwrites it.
let changes = 0;

// How many lights exist on the server, including those not shown yet.
let total = 0;

async function request(path, options) {
  let response;
  try {
    response = await fetch(API + path, options);
  } catch {
    throw new Error("network");
  }
  const body = await response.json().catch(() => null);
  if (!response.ok) throw new Error(body?.error?.code ?? "internal_error");
  return body;
}

function showMessage(text, isError = false) {
  message.textContent = text;
  message.classList.toggle("error", isError);
}

function showError(error) {
  showMessage(ERROR_TEXT[error.message] ?? ERROR_TEXT.internal_error, true);
}

function addLight(light) {
  const item = template.content.firstElementChild.cloneNode(true);
  const number = street.children.length + 1;
  item.dataset.id = light.id;
  item.dataset.name = `רמזור ${number}`;
  item.querySelector("h2").textContent = item.dataset.name;
  const id = item.querySelector("code");
  id.textContent = light.id.slice(0, 8);
  id.title = light.id;
  item.querySelector(".change").addEventListener("click", () => changeState(item));
  street.append(item);
  showState(item, light.state);
}

function showState(item, state) {
  const button = item.querySelector(".change");
  const next = COLOR_NAMES[NEXT_STATE[state]];
  item.dataset.state = state;
  item.querySelector(".state").textContent = COLOR_NAMES[state];
  button.textContent = `העבר ל${next}`;
  button.setAttribute("aria-label", `העבר את ${item.dataset.name} ל${next}`);
}

function showPage({ items: lights, total: newTotal }) {
  const shown = new Map([...street.children].map((item) => [item.dataset.id, item]));
  for (const light of lights) {
    const item = shown.get(light.id);
    if (item) showState(item, light.state);
    else addLight(light);
  }
  total = newTotal;
  empty.hidden = total > 0;
  moreButton.hidden = !hasHiddenLights();
  moreButton.textContent = `הצג עוד (${street.children.length} מתוך ${total})`;
}

function hasHiddenLights() {
  return street.children.length < total;
}

function requestPage(offset, limit = PAGE_SIZE) {
  return request(`?limit=${limit}&offset=${offset}`);
}

async function loadLights() {
  const changesAtStart = changes;
  const shown = street.children.length;
  const wanted = hasHiddenLights() ? shown : shown + PAGE_SIZE;
  const pages = [];
  for (let offset = 0; offset < wanted; offset += MAX_PAGE_SIZE) {
    pages.push(await requestPage(offset, Math.min(MAX_PAGE_SIZE, wanted - offset)));
  }
  if (changes === changesAtStart) pages.forEach(showPage);
}

function showMore() {
  return runAction(moreButton, async () => {
    showPage(await requestPage(street.children.length));
    showMessage("");
  });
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

function createLight() {
  return runAction(addButton, async () => {
    const wasComplete = !hasHiddenLights();
    const light = await request("", { method: "POST" });
    // Continue from what is shown, so lights added elsewhere are not skipped.
    if (wasComplete) showPage(await requestPage(street.children.length));
    else showPage(await requestPage(0, 1));
    const item = [...street.children].find(({ dataset }) => dataset.id === light.id);
    showMessage(item ? `${item.dataset.name} נוסף.` : "הרמזור נוסף בסוף הרשימה.");
  });
}

function changeState(item) {
  return runAction(item.querySelector(".change"), async () => {
    const light = await request(`/${item.dataset.id}/state`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ state: NEXT_STATE[item.dataset.state] }),
    });
    showState(item, light.state);
    showMessage(`${item.dataset.name} עבר ל${COLOR_NAMES[light.state]}.`);
  });
}

addButton.addEventListener("click", createLight);
moreButton.addEventListener("click", showMore);
window.addEventListener("focus", () => loadLights().catch(showError));
loadLights().catch(showError);
