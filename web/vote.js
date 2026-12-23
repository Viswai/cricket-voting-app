// Voting page: shows the players of one category and sends the vote.
const params = new URLSearchParams(window.location.search);
const category = params.get("c") || "";
const nameInput = document.getElementById("name");
const message = document.getElementById("message");
const list = document.getElementById("players");
let currentRound = "round1";

nameInput.value = readLocal("display_name");   // ask for the name only once

function showMessage(text, kind) {
  message.textContent = text;
  message.className = "message " + kind;
}

function disableButtons() {
  list.querySelectorAll("button").forEach(function (b) { b.disabled = true; });
}

async function sendVote(player) {
  const name = nameInput.value.trim();
  if (name.length < 1 || name.length > 30) {
    showMessage("Please enter a display name (1 to 30 characters).", "error");
    return;
  }
  saveLocal("display_name", name);

  const res = await api("/api/vote", {
    method: "POST",
    body: JSON.stringify({ category: category, player_id: player.id, voter_name: name }),
  });

  if (res.ok) {
    saveLocal("voted_" + currentRound + "_" + category, player.name);
    showMessage("Thanks " + name + "! You voted for " + player.name + ".", "ok");
    disableButtons();
  } else {
    // The server sends {error, message}; show its sentence.
    const text = (res.data && res.data.message) || "Something went wrong.";
    showMessage(text, "error");
    if (res.status === 403 || res.status === 409) disableButtons();
  }
}

function drawPlayers(players, canVote) {
  list.textContent = "";
  players.forEach(function (p) {
    const row = el("li");
    row.appendChild(el("span", null, p.name));
    const button = el("button", null, "Vote");
    button.disabled = !canVote;
    button.addEventListener("click", function () { sendVote(p); });
    row.appendChild(button);
    list.appendChild(row);
  });
}

async function start() {
  const statusRes = await api("/api/status");
  if (!statusRes.ok) { showMessage("Cannot load status.", "error"); return; }
  const status = statusRes.data;
  currentRound = status.round;
  showStatus(document.getElementById("banner"), status);

  let players = [];
  if (category === "overall") {
    document.getElementById("title").textContent = "Final poll";
    if (status.round === "round1") {
      showMessage("The final poll is not open yet. Come back after round 1 closes.", "error");
      return;
    }
    const res = await api("/api/final");
    players = res.ok ? res.data.candidates : [];
  } else {
    const res = await api("/api/categories/" + encodeURIComponent(category) + "/players");
    if (!res.ok) { showMessage("Unknown category.", "error"); return; }
    players = res.data;
    const label = (await api("/api/categories")).data.find(function (c) { return c.id === category; });
    document.getElementById("title").textContent = label ? label.name : category;
  }

  const already = readLocal("voted_" + currentRound + "_" + category);
  drawPlayers(players, status.voting_open && !already);
  if (already) showMessage("You already voted for " + already + " in this poll.", "ok");
  else if (!status.voting_open) showMessage("Voting is closed for now.", "error");
}

start();
