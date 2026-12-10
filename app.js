const $ = (s) => document.querySelector(s);
let adminToken = "";
function showMessage(target, message, success = false) { target.textContent = message || ""; target.classList.toggle("success", success); }
function setBusy(button, busy, label) {
  button.disabled = busy;
  if (busy) { button.dataset.oldLabel = button.querySelector("span")?.textContent || ""; if (button.querySelector("span")) button.querySelector("span").textContent = label || "Please wait…"; }
  else if (button.dataset.oldLabel && button.querySelector("span")) button.querySelector("span").textContent = button.dataset.oldLabel;
}
async function api(path, options = {}) {
  const headers = { "Content-Type": "application/json", ...(options.headers || {}) };
  if (adminToken) headers.Authorization = "Bearer " + adminToken;
  const response = await fetch(path, { ...options, headers });
  let data; try { data = await response.json(); } catch { data = {}; }
  if (!response.ok) throw new Error(data.error || "Something went wrong. Please try again.");
  return data;
}
function activateTab(which) {
  const join = which === "join";
  $("#join-tab").classList.toggle("active", join); $("#admin-tab").classList.toggle("active", !join);
  $("#join-tab").setAttribute("aria-selected", String(join)); $("#admin-tab").setAttribute("aria-selected", String(!join));
  $("#join-panel").classList.toggle("hidden", !join); $("#admin-panel").classList.toggle("hidden", join);
}
$("#join-tab").addEventListener("click", () => activateTab("join"));
$("#admin-tab").addEventListener("click", () => activateTab("admin"));
$("#registration-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const form = event.currentTarget, button = form.querySelector('button[type="submit"]'), message = $("#registration-message");
  const payload = Object.fromEntries(new FormData(form).entries());
  // Email is the participant's unique identifier: accept exactly one address.
  payload.email = String(payload.email || "").trim().toLowerCase();
  if (/[;,\s]/.test(payload.email) || !/^[^@\s,;]+@[^@\s,;]+\.[^@\s,;]+$/.test(payload.email)) {
    showMessage(message, "Enter one valid email address only. Multiple email addresses aren't allowed.");
    return;
  }
  setBusy(button, true, "Adding you to the nice list…"); showMessage(message, "");
  try { await api("/api/register", { method: "POST", body: JSON.stringify(payload) }); form.reset(); $("#success-modal").classList.remove("hidden"); $("#close-modal").focus(); }
  catch (error) { showMessage(message, error.message); }
  finally { setBusy(button, false); }
});
$("#close-modal").addEventListener("click", () => $("#success-modal").classList.add("hidden"));
$("#success-modal").addEventListener("click", (event) => { if (event.target.id === "success-modal") $("#success-modal").classList.add("hidden"); });
$("#login-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const form = event.currentTarget, button = form.querySelector('button[type="submit"]'), message = $("#login-message");
  const password = new FormData(form).get("password");
  setBusy(button, true, "Checking the secret password…"); showMessage(message, "");
  try { const result = await api("/api/admin/login", { method: "POST", body: JSON.stringify({ password }) }); adminToken = result.token; form.classList.add("hidden"); $("#admin-dashboard").classList.remove("hidden"); await loadParticipants(); }
  catch (error) { showMessage(message, error.message); }
  finally { setBusy(button, false); }
});
async function loadParticipants() {
  const list = $("#participant-list"); list.innerHTML = '<div class="empty-state">Checking Santa’s list…</div>';
  try {
    const result = await api("/api/admin/participants"), people = result.participants || [];
    $("#participant-count").textContent = people.length; $("#draw-status").textContent = result.drawn ? "Complete" : "Not yet run"; list.replaceChildren();
    if (!people.length) { const empty = document.createElement("div"); empty.className = "empty-state"; empty.textContent = "No registrations yet. The nice list is waiting!"; list.append(empty); }
    people.forEach((person, index) => {
      const card = document.createElement("article"); card.className = "participant";
      const name = document.createElement("strong"); name.textContent = String(index + 1).padStart(2, "0") + "  " + (person.name || "Unnamed");
      const email = document.createElement("small"); email.textContent = person.email || "";
      const details = document.createElement("div"); details.className = "participant-details";
      details.textContent = [person.address && "Address: " + person.address, person.interests && "Loves: " + person.interests, person.wishlist && "Wishlist: " + person.wishlist, person.avoid_gifts && "Avoid: " + person.avoid_gifts].filter(Boolean).join(" · ");
      card.append(name, email); if (details.textContent) card.append(details); list.append(card);
    });
    $("#draw-area").classList.toggle("hidden", result.drawn || people.length === 0); $("#confirm-draw").checked = false; $("#draw-button").disabled = true;
    if (result.drawn) { const done = document.createElement("div"); done.className = "empty-state"; done.textContent = "The draw is complete. Assignments have been saved. A second draw is disabled."; list.append(done); }
  } catch (error) {
    list.replaceChildren(); const warning = document.createElement("div"); warning.className = "empty-state"; warning.textContent = error.message; list.append(warning);
    if (error.message.toLowerCase().includes("sign in")) logout();
  }
}
$("#refresh-button").addEventListener("click", loadParticipants);
$("#confirm-draw").addEventListener("change", (event) => { $("#draw-button").disabled = !event.target.checked; });
$("#draw-button").addEventListener("click", async () => {
  if (!$("#confirm-draw").checked || !window.confirm("This draw is permanent. Save assignments and email everyone now?")) return;
  const button = $("#draw-button"), message = $("#draw-message"); setBusy(button, true, "Making the matches…"); showMessage(message, "");
  try {
    const result = await api("/api/admin/draw", { method: "POST", body: JSON.stringify({ confirm: true }) });
    const failed = result.failed || [];
    showMessage(message, "Draw saved. " + result.sent + " of " + result.total + " emails accepted by Resend." + (failed.length ? " Email failed for: " + failed.join(", ") + ". Do not run the draw again." : ""), true);
    await loadParticipants();
  } catch (error) { showMessage(message, error.message); }
  finally { setBusy(button, false); }
});
function logout() { adminToken = ""; $("#admin-dashboard").classList.add("hidden"); $("#login-form").classList.remove("hidden"); $("#login-form").reset(); showMessage($("#login-message"), "You have signed out.", true); }
$("#logout-button").addEventListener("click", logout);
