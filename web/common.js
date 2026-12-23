// Small helpers shared by both pages. Plain JavaScript, no libraries.

// Call our API and always return {ok, status, data}.
async function api(path, options) {
  const res = await fetch(path, {
    credentials: "same-origin",            // send the voter_id cookie
    headers: { "Content-Type": "application/json" },
    ...options,
  });
  let data = null;
  try { data = await res.json(); } catch (e) { /* no JSON body */ }
  return { ok: res.ok, status: res.status, data: data };
}

// Make an element with optional class and text.
// We use textContent (never innerHTML) so names can never inject HTML.
function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

// 93784 seconds -> "1d 02h 03m 04s"
function formatSeconds(total) {
  const d = Math.floor(total / 86400);
  const h = Math.floor((total % 86400) / 3600);
  const m = Math.floor((total % 3600) / 60);
  const s = total % 60;
  const pad = (n) => String(n).padStart(2, "0");
  return (d > 0 ? d + "d " : "") + pad(h) + "h " + pad(m) + "m " + pad(s) + "s";
}

// localStorage can fail (private mode), so wrap it.
function saveLocal(key, value) { try { localStorage.setItem(key, value); } catch (e) {} }
function readLocal(key) { try { return localStorage.getItem(key) || ""; } catch (e) { return ""; } }

// Fill a banner with the countdown or the "closed" text.
// Returns a function that stops the timer.
function showStatus(banner, status) {
  banner.className = "banner";
  if (status.round === "final") {
    banner.textContent = "Final poll is open. One vote each!";
    return function () {};
  }
  if (status.round === "closed") {
    banner.textContent = "Voting has finished. Thanks for taking part!";
    banner.classList.add("closed");
    return function () {};
  }
  let left = status.seconds_remaining;
  function draw() {
    if (left <= 0) {
      banner.textContent = "Round 1 voting is closed. The final poll will open soon.";
      banner.classList.add("closed");
    } else {
      banner.textContent = "Round 1 closes in " + formatSeconds(left);
    }
  }
  draw();
  const timer = setInterval(function () { left = Math.max(0, left - 1); draw(); }, 1000);
  return function () { clearInterval(timer); };
}
