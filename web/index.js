// Home page: category boxes, top 5 per category, and (later) the final poll.
const banner = document.getElementById("banner");
let stopTimer = function () {};

// Draw an ordered list of {name, votes} into a parent element.
function drawList(parent, rows) {
  parent.textContent = "";
  if (rows.length === 0) {
    parent.appendChild(el("p", "empty", "No votes yet"));
    return;
  }
  const list = el("ol");
  rows.forEach(function (row) {
    const item = el("li", null, row.name + " ");
    item.appendChild(el("span", "votes", "(" + row.votes + (row.votes === 1 ? " vote)" : " votes)")));
    list.appendChild(item);
  });
  parent.appendChild(list);
}

async function loadStatus() {
  const res = await api("/api/status");
  if (!res.ok) { banner.textContent = "Cannot load status. Try again later."; return null; }
  stopTimer();
  stopTimer = showStatus(banner, res.data);
  return res.data;
}

async function loadBoxes() {
  const res = await api("/api/categories");
  const boxes = document.getElementById("boxes");
  boxes.textContent = "";
  (res.data || []).forEach(function (c) {
    const link = el("a", "box", c.name);
    link.href = "vote.html?c=" + encodeURIComponent(c.id);
    boxes.appendChild(link);
  });
}

async function loadTop5() {
  const res = await api("/api/top5");
  const grid = document.getElementById("top5");
  grid.textContent = "";
  if (!res.ok) return;
  res.data.categories.forEach(function (cat) {
    const card = el("div", "card");
    card.appendChild(el("h3", null, cat.name));
    drawList(card, cat.top5);
    grid.appendChild(card);
  });
}

async function loadFinal(status) {
  const section = document.getElementById("final-section");
  if (status.round === "round1") { section.hidden = true; return; }
  const res = await api("/api/final");
  if (!res.ok) return;
  section.hidden = false;
  drawList(document.getElementById("overall"), res.data.top5);
}

async function refresh() {
  const status = await loadStatus();
  if (!status) return;
  await loadTop5();
  await loadFinal(status);
}

loadBoxes();
refresh();
setInterval(refresh, 15000);   // update the numbers every 15 seconds
