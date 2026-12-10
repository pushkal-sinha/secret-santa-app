const $ = (s) => document.querySelector(s);
let adminToken = "";
let cachedParticipants = [];
let feedbackEnabled = false;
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
function setFeedbackAvailability(enabled) {
  feedbackEnabled = Boolean(enabled);
  $("#feedback-tab").classList.toggle("hidden", !feedbackEnabled);
  if (!feedbackEnabled && !$("#feedback-panel").classList.contains("hidden")) activateTab("match");
}
async function refreshFeedbackAvailability() {
  try { const status = await api("/api/feedback-status"); setFeedbackAvailability(status.enabled); }
  catch (_) { setFeedbackAvailability(false); }
}
function activateTab(which) {
  const tabs = { join: ["join-tab", "join-panel"], match: ["match-tab", "match-panel"], feedback: ["feedback-tab", "feedback-panel"], admin: ["admin-tab", "admin-panel"] };
  Object.entries(tabs).forEach(([key, ids]) => {
    const active = key === which;
    $("#"+ids[0]).classList.toggle("active", active);
    $("#"+ids[0]).setAttribute("aria-selected", String(active));
    $("#"+ids[1]).classList.toggle("hidden", !active);
  });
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

$("#participant-search")?.addEventListener("input", filterParticipants);
$("#join-tab").addEventListener("click", () => activateTab("join"));
$("#match-tab").addEventListener("click", () => activateTab("match"));
$("#feedback-tab").addEventListener("click", () => { if (feedbackEnabled) activateTab("feedback"); });
window.addEventListener("focus", refreshFeedbackAvailability);
document.addEventListener("visibilitychange", () => { if (!document.hidden) refreshFeedbackAvailability(); });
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
  try { const result = await api("/api/register", { method: "POST", body: JSON.stringify(payload) }); $("#registration-code").textContent = result.access_code; form.reset(); document.querySelectorAll(".interest-chip").forEach((chip) => { chip.classList.remove("selected"); chip.setAttribute("aria-pressed", "false"); }); updateProfileProgress(); $("#success-modal").classList.remove("hidden"); $("#close-modal").focus(); }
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
    setFeedbackAvailability(result.feedback_enabled);
    $("#feedback-availability-label").textContent = result.feedback_enabled ? "Feedback is open. Participants can submit it after verifying their registered email and 4-digit code." : "Feedback is currently closed. Enable it when you are ready for participants to respond.";
    $("#feedback-toggle").textContent = result.feedback_enabled ? "Disable feedback" : "Enable feedback";
    $("#feedback-toggle").disabled = !result.drawn;
    $("#feedback-progress").textContent = (result.feedback_submitted || 0) + " of " + (result.feedback_total || people.length) + " feedback forms received";
    if (!people.length) { const empty = document.createElement("div"); empty.className = "empty-state"; empty.textContent = "No registrations yet. The nice list is waiting!"; list.append(empty); }
    people.forEach((person, index) => {
      const card = document.createElement("article"); card.className = "participant";
      const name = document.createElement("strong"); name.textContent = String(index + 1).padStart(2, "0") + "  " + (person.name || "Unnamed");
      const email = document.createElement("small"); email.textContent = (person.email || "") + (person.access_code ? " · Code: " + person.access_code : " · Code not assigned");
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
$("#feedback-toggle").addEventListener("click", async () => {
  const button = $("#feedback-toggle"), next = !feedbackEnabled;
  setBusy(button, true, next ? "Enabling feedback…" : "Disabling feedback…");
  try { await api("/api/admin/feedback-settings", { method: "POST", body: JSON.stringify({ enabled: next }) }); await loadParticipants(); }
  catch (error) { showMessage($("#draw-message"), error.message); }
  finally { setBusy(button, false); }
});
$("#confirm-draw").addEventListener("change", (event) => { $("#draw-button").disabled = !event.target.checked; });
$("#draw-button").addEventListener("click", async () => {
  if (!$("#confirm-draw").checked || !window.confirm("This draw is permanent. Are you sure you want to create the matches?")) return;
  const button = $("#draw-button"), message = $("#draw-message"); setBusy(button, true, "Making the matches…"); showMessage(message, "");
  try {
    const result = await api("/api/admin/draw", { method: "POST", body: JSON.stringify({ confirm: true }) });
    const failed = result.failed || [];
    showMessage(message, "Draw saved. Participants can now enter their registered email and 4-digit code to view their match.", true);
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


// Verify a participant by matching their email to the registration row.
let verifiedParticipantEmail = "";
let verifiedParticipantCode = "";
document.querySelectorAll("#assignment-lookup-form [name=email], #assignment-lookup-form [name=access_code]").forEach((field) => field.addEventListener("input", () => {
  verifiedParticipantEmail = "";
  verifiedParticipantCode = "";
  $("#assignment-lookup-result").classList.add("hidden");
  $("#feedback-section").classList.add("hidden");
  $("#feedback-gate").classList.remove("hidden");
  $("#feedback-complete").classList.add("hidden");
  $("#feedback-form").classList.remove("hidden");
  showMessage($("#assignment-lookup-message"), "");
}));
$("#assignment-lookup-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const form = event.currentTarget, button = $("#assignment-lookup-button");
  const message = $("#assignment-lookup-message"), resultBox = $("#assignment-lookup-result");
  const formData = new FormData(form);
  const email = String(formData.get("email") || "").trim().toLowerCase();
  const access_code = String(formData.get("access_code") || "").trim();
  if (!/^\d{4}$/.test(access_code)) { showMessage(message, "Enter your 4-digit registration code."); return; }
  verifiedParticipantEmail = "";
  verifiedParticipantCode = "";
  resultBox.classList.add("hidden");
  $("#feedback-section").classList.add("hidden");
  $("#feedback-gate").classList.remove("hidden");
  $("#feedback-complete").classList.add("hidden");
  $("#feedback-form").classList.remove("hidden");
  showMessage(message, "");
  setBusy(button, true, "Checking your registration…");
  try {
    const data = await api("/api/assignment-lookup", { method: "POST", body: JSON.stringify({ email, access_code }) });
    verifiedParticipantEmail = email;
    verifiedParticipantCode = access_code;
    const recipient = data.recipient || {};
    $("#assignment-recipient").textContent = recipient.name || "Not provided";
    $("#assignment-address").textContent = recipient.address || "Not provided";
    $("#assignment-interests").textContent = recipient.interests || "Not provided";
    $("#assignment-wishlist").textContent = recipient.wishlist || "Not provided";
    $("#assignment-avoid").textContent = recipient.avoid_gifts || "Not provided";
    resultBox.classList.remove("hidden");
    setFeedbackAvailability(data.feedback_enabled);
    if (data.feedback_enabled) {
      if (data.feedback_submitted) {
        $("#feedback-form").classList.add("hidden");
        $("#feedback-complete").classList.remove("hidden");
      }
      $("#feedback-gate").classList.add("hidden");
      $("#feedback-section").classList.remove("hidden");
    } else {
      $("#feedback-section").classList.add("hidden");
      $("#feedback-gate").classList.remove("hidden");
    }
    showMessage(message, "Email matched to your registration. Your match is ready, " + (data.name || "there") + (data.feedback_enabled ? "." : ". Feedback will appear when the organiser enables it."), true);
  } catch (error) { showMessage(message, error.message); }
  finally { setBusy(button, false); }
});
$("#feedback-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  if (!verifiedParticipantEmail) return;
  const form = event.currentTarget, button = $("#feedback-submit"), message = $("#feedback-message");
  const payload = Object.fromEntries(new FormData(form).entries());
  payload.email = verifiedParticipantEmail;
  payload.access_code = verifiedParticipantCode;
  setBusy(button, true, "Saving your feedback…"); showMessage(message, "");
  try {
    await api("/api/feedback", { method: "POST", body: JSON.stringify(payload) });
    form.classList.add("hidden");
    $("#feedback-complete").classList.remove("hidden");
  } catch (error) { showMessage(message, error.message); }
  finally { setBusy(button, false); }
});

refreshFeedbackAvailability();


// Small festive interactions in the bottom corners.
function makeFirework() {
  const santa = document.querySelector(".snow-shoveler");
  if (!santa) return;
  santa.classList.remove("is-launching");
  void santa.offsetWidth;
  santa.classList.add("is-launching");
  const rect = santa.getBoundingClientRect();
  const rocket = document.createElement("span");
  rocket.className = "firework-rocket";
  rocket.style.left = (rect.left + rect.width * .52) + "px";
  rocket.style.top = (rect.top + 12) + "px";
  document.body.append(rocket);
  rocket.addEventListener("animationend", () => {
    const burst = document.createElement("span");
    burst.className = "firework-burst";
    burst.style.left = rocket.style.left;
    burst.style.top = (rect.top - 233) + "px";
    const colors = ["#ffd166", "#ff6b6b", "#8ed6a5", "#8bc5ff", "#f5a6d8"];
    for (let n = 0; n < 14; n++) {
      const spark = document.createElement("i");
      spark.style.setProperty("--spark-angle", (n * (360 / 14)) + "deg");
      spark.style.setProperty("--spark-color", colors[n % colors.length]);
      burst.append(spark);
    }
    document.body.append(burst);
    rocket.remove();
    burst.addEventListener("animationend", () => burst.remove(), { once: true });
  }, { once: true });
  window.setTimeout(() => { santa.classList.remove("is-launching"); }, 760);
}
function popTreeGifts() {
  const tree = document.querySelector(".cute-tree");
  if (!tree) return;
  tree.classList.remove("is-popping");
  void tree.offsetWidth;
  tree.classList.add("is-popping");
  const rect = tree.getBoundingClientRect();
  const gifts = ["🎁", "🎀", "🎁", "🎁", "✨", "🎁"];
  gifts.forEach((gift, index) => {
    const item = document.createElement("span");
    item.className = "popped-gift";
    item.textContent = gift;
    item.style.left = (rect.left + rect.width * .48) + "px";
    item.style.top = (rect.top + rect.height * .56) + "px";
    const spread = (index - 2.5) * 25;
    item.style.setProperty("--gift-x", spread + "px");
    item.style.setProperty("--gift-y", (-65 - (index % 3) * 23) + "px");
    item.style.setProperty("--gift-rotate", ((index % 2 ? 1 : -1) * (12 + index * 5)) + "deg");
    document.body.append(item);
    item.addEventListener("animationend", () => item.remove(), { once: true });
  });
}
function bindCornerInteraction(selector, action) {
  const element = document.querySelector(selector);
  if (!element) return;
  element.addEventListener("click", action);
  element.addEventListener("keydown", (event) => {
    if (event.key === "Enter" || event.key === " ") {
      event.preventDefault();
      action();
    }
  });
}
bindCornerInteraction(".snow-shoveler", makeFirework);
bindCornerInteraction(".cute-tree", popTreeGifts);
