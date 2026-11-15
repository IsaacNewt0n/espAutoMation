const form = document.querySelector("#unlock");
const keyInput = document.querySelector("#key");
const lock = document.querySelector("#lock");
const notice = document.querySelector("#notice");
const connection = document.querySelector("#connection");
const devices = document.querySelector("#devices");
const boardTemplate = document.querySelector("#board");
const cards = new Map();
let key = "";
let generation = 0;
let refreshInProgress = false;
let writeInProgress = false;

async function api(path, data) {
  const headers = { Authorization: "Bearer " + key };
  const options = { headers, signal: AbortSignal.timeout(5000) };
  if (data) {
    options.method = "POST";
    headers["Content-Type"] = "application/json";
    options.body = JSON.stringify(data);
  }
  const response = await fetch(path, options);
  const result = await response.json();
  if (!response.ok) throw new Error(result.error);
  return result;
}

function showBoards(boards) {
  const present = new Set(boards.map(board => board.id));
  for (const [id, card] of cards) {
    if (!present.has(id)) {
      card.element.remove();
      cards.delete(id);
    }
  }

  for (const board of boards) {
    if (!cards.has(board.id)) {
      const element = boardTemplate.content.firstElementChild.cloneNode(true);
      element.querySelector("h2").textContent = board.id;
      const card = { element, presence: element.querySelector(".presence"), relays: {} };
      for (const relay of ["fan", "light"]) {
        const row = document.createElement("div");
        row.className = "relay";
        const label = document.createElement("div");
        const title = document.createElement("strong");
        title.textContent = relay === "fan" ? "Fan" : "Light";
        const state = document.createElement("small");
        const button = document.createElement("button");
        button.type = "button";
        button.addEventListener("click", () => command(board.id, relay, button.dataset.on === "true"));
        label.append(title, state);
        row.append(label, button);
        element.querySelector(".relays").append(row);
        card.relays[relay] = { state, button, title };
      }
      devices.append(element);
      cards.set(board.id, card);
    }

    const card = cards.get(board.id);
    card.presence.textContent = board.online ? "Online" : "Offline";
    card.presence.classList.toggle("online", board.online);
    for (const [relay, { state, button, title }] of Object.entries(card.relays)) {
      const desired = board.desired[relay];
      const actual = board.actual[relay];
      const apply = desired ? "on" : "off";
      state.textContent = !board.online ? "State unavailable" :
        actual !== desired ? "Switching " + apply : actual ? "On" : "Off";
      button.disabled = !board.online || writeInProgress || actual !== desired;
      button.dataset.on = String(!desired);
      button.textContent = desired ? "Turn off" : "Turn on";
      button.setAttribute("aria-label", button.textContent + " " + title.textContent + " on " + board.id);
    }
  }
}

async function refresh() {
  if (!key || refreshInProgress || writeInProgress) return;
  refreshInProgress = true;
  const current = generation;
  try {
    const boards = await api("/api/devices");
    if (current !== generation) return;
    connection.textContent = boards.filter(board => board.online).length + " online";
    notice.textContent = boards.length ? "" : "Waiting for a board to check in.";
    showBoards(boards);
  } catch (error) {
    if (current !== generation) return;
    connection.textContent = "Hub unavailable";
    notice.textContent = error.message;
    for (const button of devices.querySelectorAll("button")) button.disabled = true;
  } finally {
    refreshInProgress = false;
  }
}

async function command(id, relay, on) {
  if (writeInProgress) return;
  writeInProgress = true;
  generation++;
  for (const button of devices.querySelectorAll("button")) button.disabled = true;
  const current = generation;
  try {
    await api("/api/relay", { id, relay, on });
    if (current === generation) notice.textContent = "Command sent. Waiting for the board.";
  } catch (error) {
    if (current === generation) notice.textContent = error.message;
  } finally {
    writeInProgress = false;
  }
}

form.addEventListener("submit", async event => {
  event.preventDefault();
  key = keyInput.value.trim();
  keyInput.value = "";
  form.hidden = true;
  lock.hidden = false;
  await refresh();
});
lock.addEventListener("click", () => {
  generation++;
  key = "";
  devices.replaceChildren();
  cards.clear();
  notice.textContent = "";
  connection.textContent = "Hub locked";
  lock.hidden = true;
  form.hidden = false;
  keyInput.focus();
});
setInterval(refresh, 2000);
