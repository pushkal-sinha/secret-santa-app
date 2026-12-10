const $ = (s) => document.querySelector(s);
let adminToken = "";
let cachedParticipants = [];
const profileFields = ["name", "email", "address", "interests", "wishlist", "avoid_gifts"];
function updateProfileProgress() {
  const form = $("#registration-form");
  if (!form) return;
  const values = Object.fromEntries(new FormData(form).entries());
  const completed = profileFields.filter((key) => String(values[key] || "").trim().length > 0).length;
  const percent = Math.round(completed / profileFields.length * 100);
  $("#profile-progress-label").textContent = percent + "% complete";
  $("#profile-progress-fill").style.width = percent + "%";
  $("#profile-progress-hint").textContent = percent === 100 ? "Lovely! Your Secret Santa has plenty to work with." : completed === 0 ? "Add a few details to help your Secret Santa pick something lovely." : "Nice start! " + (profileFields.length - completed) + " little details left if you'd like to add them.";
}
function filterParticipants() {
  const term = ($("#participant-search")?.value || "").trim().toLowerCase();
  const cards = [...$("#participant-list").querySelectorAll(".participant")];
  cards.forEach((card) => { card.hidden = !card.textContent.toLowerCase().includes(term); });
}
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
$("#snow-toggle").addEventListener("click", () => {
  const button = $("#snow-toggle"), active = button.getAttribute("aria-pressed") === "true";
  button.setAttribute("aria-pressed", String(!active));
  button.querySelector("span").textContent = active ? "Snowfall off" : "Snowfall on";
  document.body.classList.toggle("snow-paused", active);
});
$("#registration-form").addEventListener("input", updateProfileProgress);
document.querySelectorAll(".interest-chip").forEach((chip) => chip.addEventListener("click", () => {
  const interests = $("#registration-form [name=interests]");
  const value = chip.dataset.interest;
  const current = interests.value.split(",").map((item) => item.trim()).filter(Boolean);
  const exists = current.some((item) => item.toLowerCase() === value.toLowerCase());
  interests.value = exists ? current.filter((item) => item.toLowerCase() !== value.toLowerCase()).join(", ") : [...current, value].join(", ");
  chip.classList.toggle("selected", !exists);
  chip.setAttribute("aria-pressed", String(!exists));
  interests.dispatchEvent(new Event("input", { bubbles: true }));
}));

const feedbackToken = new URLSearchParams(window.location.search).get("feedback");
if (feedbackToken) {
  $("#feedback-modal").classList.remove("hidden");
  $("#feedback-intro").textContent = "Checking your private feedback invitation…";
  api("/api/feedback?token=" + encodeURIComponent(feedbackToken))
    .then((result) => {
      $("#feedback-intro").textContent = result.submitted ? "Your feedback has already been recorded. Thank you for taking part!" : "Hi " + result.name + "! Your honest feedback helps make the next exchange even better.";
      if (result.submitted) $("#feedback-form").classList.add("hidden");
    })
    .catch((error) => {
      $("#feedback-intro").textContent = error.message;
      $("#feedback-form").classList.add("hidden");
    });
}
$("#feedback-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const form = event.currentTarget, button = $("#feedback-submit"), message = $("#feedback-message");
  const payload = Object.fromEntries(new FormData(form).entries());
  payload.token = feedbackToken;
  setBusy(button, true, "Saving your feedback…"); showMessage(message, "");
  try {
    await api("/api/feedback", { method: "POST", body: JSON.stringify(payload) });
    form.classList.add("hidden");
    $("#feedback-intro").textContent = "Your feedback has been saved. Thank you for making this exchange special!";
  } catch (error) { showMessage(message, error.message); }
  finally { setBusy(button, false); }
});
$("#participant-search")?.addEventListener("input", filterParticipants);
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
  try { await api("/api/register", { method: "POST", body: JSON.stringify(payload) }); form.reset(); document.querySelectorAll(".interest-chip").forEach((chip) => { chip.classList.remove("selected"); chip.setAttribute("aria-pressed", "false"); }); updateProfileProgress(); $("#success-modal").classList.remove("hidden"); $("#close-modal").focus(); }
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
    cachedParticipants = people;
    $("#participant-count").textContent = people.length; $("#draw-status").textContent = result.drawn ? "Complete" : "Not yet run"; list.replaceChildren();
    $("#feedback-admin").classList.toggle("hidden", !result.drawn);
    $("#feedback-progress").textContent = (result.feedback_submitted || 0) + " of " + (result.feedback_total || people.length) + " feedback forms received";
    $("#feedback-invite-button").disabled = (result.feedback_invites_sent || 0) >= people.length;
    $("#feedback-invite-button").querySelector("span").textContent = result.feedback_invites_sent ? "Send remaining invitations" : "Send feedback invitations";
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
    $("#reset-draw-area").classList.toggle("hidden", !result.drawn); $("#confirm-reset-draw").checked = false; $("#reset-draw-button").disabled = true;
    filterParticipants();
    if (result.drawn) { const done = document.createElement("div"); done.className = "empty-state"; done.textContent = "The draw is complete. Assignments have been saved. A second draw is disabled."; list.append(done); }
  } catch (error) {
    list.replaceChildren(); const warning = document.createElement("div"); warning.className = "empty-state"; warning.textContent = error.message; list.append(warning);
    if (error.message.toLowerCase().includes("sign in")) logout();
  }
}
$("#refresh-button").addEventListener("click", loadParticipants);
$("#confirm-draw").addEventListener("change", (event) => { $("#draw-button").disabled = !event.target.checked; });
$("#draw-button").addEventListener("click", async () => {
  if (!$("#confirm-draw").checked || !window.confirm("This draw is permanent. Are you sure you want to create the matches?")) return;
  const button = $("#draw-button"), message = $("#draw-message"); setBusy(button, true, "Making the matches…"); showMessage(message, "");
  try {
    const result = await api("/api/admin/draw", { method: "POST", body: JSON.stringify({ confirm: true }) });
    const failed = result.failed || [];
    showMessage(message, "Draw saved. Participants can now enter their registered email on the home page to view their match.", true);
    await loadParticipants();
  } catch (error) { showMessage(message, error.message); }
  finally { setBusy(button, false); }
});
$("#confirm-reset-draw").addEventListener("change", (event) => {
  $("#reset-draw-button").disabled = !event.target.checked;
});
$("#reset-draw-button").addEventListener("click", async () => {
  if (!$("#confirm-reset-draw").checked || !window.confirm("Reset the current draw? This will invalidate every existing match and erase feedback invitations and responses. Participant registrations will remain."))
    return;
  const button = $("#reset-draw-button");
  setBusy(button, true, "Resetting the draw…");
  showMessage($("#reset-draw-message"), "");
  try {
    const result = await api("/api/admin/reset-draw", {
      method: "POST",
      body: JSON.stringify({ confirm: true })
    });
    await loadParticipants();
    showMessage($("#draw-message"), result.message || "The draw has been reset. New registrations are open.", true);
  } catch (error) {
    showMessage($("#reset-draw-message"), error.message);
  } finally {
    setBusy(button, false);
  }
});
function logout() { adminToken = ""; $("#admin-dashboard").classList.add("hidden"); $("#login-form").classList.remove("hidden"); $("#login-form").reset(); showMessage($("#login-message"), "You have signed out.", true); }
$("#logout-button").addEventListener("click", logout);
$("#feedback-invite-button").addEventListener("click", async () => {
  if (!window.confirm("Send a private gift-feedback link to every participant who hasn't received one yet?")) return;
  const button = $("#feedback-invite-button"), message = $("#feedback-admin-message");
  setBusy(button, true, "Sending invitations…"); showMessage(message, "");
  try {
    const result = await api("/api/admin/feedback-invite", { method: "POST", body: JSON.stringify({ confirm: true }) });
    showMessage(message, result.sent + " feedback invitation(s) sent." + (result.failed?.length ? " Failed: " + result.failed.join(", ") + ". You can retry safely." : ""), true);
    await loadParticipants();
  } catch (error) { showMessage(message, error.message); }
  finally { setBusy(button, false); }
});
document.addEventListener("keydown", (event) => { if (event.key === "Escape") $("#success-modal").classList.add("hidden"); });
updateProfileProgress();


// Tiny, optional Christmas easter eggs. These are purely visual and never
// touch registration data, admin credentials, or the Secret Santa draw.
const secretToast = document.createElement("div");
secretToast.className = "secret-toast";
secretToast.setAttribute("role", "status");
secretToast.setAttribute("aria-live", "polite");
document.body.append(secretToast);
let toastTimer;
function showSecret(message) {
  secretToast.textContent = message;
  secretToast.classList.add("show");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => secretToast.classList.remove("show"), 2600);
}
let logoClicks = 0;
let logoResetTimer;
$(".brand")?.addEventListener("click", (event) => {
  event.preventDefault();
  logoClicks += 1;
  clearTimeout(logoResetTimer);
  logoResetTimer = setTimeout(() => { logoClicks = 0; }, 1800);
  if (logoClicks >= 5) {
    logoClicks = 0;
    showSecret("You found Santa's secret workshop. Keep spreading the cheer!");
  } else if (logoClicks === 1) {
    showSecret("Psst… the logo has a little secret. ✦");
  }
});
$(".tree-art")?.addEventListener("click", () => {
  showSecret("Tree-t yourself! A little extra Christmas magic for you.");
  $(".tree-art").classList.remove("tree-wiggle");
  void $(".tree-art").offsetWidth;
  $(".tree-art").classList.add("tree-wiggle");
});
document.querySelectorAll(".spark,.floating-note").forEach((item) => {
  item.addEventListener("click", () => {
    const messages = [
      "A tiny sparkle for your day. ✨",
      "Santa says: thoughtful gifts are the best gifts.",
      "Secret mission: make someone smile.",
      "Jingle all the way!"
    ];
    showSecret(messages[Math.floor(Math.random() * messages.length)]);
  });
});


// Participant self-service match lookup. The API returns only the match
// associated with the exact registered email supplied by the participant.
$("#assignment-lookup-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const form = event.currentTarget;
  const button = $("#assignment-lookup-button");
  const message = $("#assignment-lookup-message");
  const resultBox = $("#assignment-lookup-result");
  const email = String(new FormData(form).get("email") || "").trim().toLowerCase();
  resultBox.classList.add("hidden");
  showMessage(message, "");
  setBusy(button, true, "Finding your match…");
  try {
    const data = await api("/api/assignment-lookup", {
      method: "POST",
      body: JSON.stringify({ email })
    });
    const recipient = data.recipient || {};
    $("#assignment-recipient").textContent = recipient.name || "Not provided";
    $("#assignment-address").textContent = recipient.address || "Not provided";
    $("#assignment-interests").textContent = recipient.interests || "Not provided";
    $("#assignment-wishlist").textContent = recipient.wishlist || "Not provided";
    $("#assignment-avoid").textContent = recipient.avoid_gifts || "Not provided";
    resultBox.classList.remove("hidden");
    showMessage(message, "Your match is ready, " + (data.name || "there") + ".", true);
  } catch (error) {
    showMessage(message, error.message);
  } finally {
    setBusy(button, false);
  }
});
