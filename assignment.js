const assignmentQuery = new URLSearchParams(window.location.search);
const matchToken = assignmentQuery.get("match");

function assignmentText(value) {
  return String(value || "").trim() || "Not provided";
}

if (matchToken) {
  document.querySelector(".topbar")?.classList.add("hidden");
  document.querySelector(".shell")?.classList.add("hidden");
  document.querySelector("#assignment-view")?.classList.remove("hidden");
  const intro = document.querySelector("#assignment-intro");
  intro.textContent = "Checking your private match…";
  api("/api/assignment?token=" + encodeURIComponent(matchToken))
    .then((data) => {
      intro.textContent = "Hello " + (data.name || "there") + ". Here is the person you are gifting.";
      const recipient = data.recipient || {};
      document.querySelector("#assignment-recipient").textContent = assignmentText(recipient.name);
      document.querySelector("#assignment-address").textContent = assignmentText(recipient.address);
      document.querySelector("#assignment-interests").textContent = assignmentText(recipient.interests);
      document.querySelector("#assignment-wishlist").textContent = assignmentText(recipient.wishlist);
      document.querySelector("#assignment-avoid").textContent = assignmentText(recipient.avoid_gifts);
      document.querySelector("#assignment-details").classList.remove("hidden");
    })
    .catch((error) => {
      intro.textContent = error.message || "This private link could not be opened.";
    });
}

const assignmentButton = document.querySelector("#assignment-links-button");
assignmentButton?.addEventListener("click", async () => {
  if (!window.confirm("Create a private link for each participant? Each link reveals only that person's match.")) return;
  const message = document.querySelector("#assignment-links-message");
  const list = document.querySelector("#assignment-link-list");
  setBusy(assignmentButton, true, "Creating private links…");
  showMessage(message, "");
  list.replaceChildren();
  try {
    const result = await api("/api/admin/assignment-links", {
      method: "POST",
      body: JSON.stringify({})
    });
    (result.links || []).forEach((item) => {
      const row = document.createElement("div");
      row.className = "assignment-link-item";
      const person = document.createElement("div");
      person.className = "assignment-link-person";
      const name = document.createElement("strong");
      name.textContent = item.name || "Participant";
      const email = document.createElement("small");
      email.textContent = item.email || "";
      const link = document.createElement("a");
      link.href = item.url;
      link.textContent = "Open private link";
      link.target = "_blank";
      link.rel = "noopener noreferrer";
      link.style.fontSize = "10px";
      link.style.color = "#9b6337";
      const copy = document.createElement("button");
      copy.type = "button";
      copy.textContent = "Copy link";
      copy.addEventListener("click", async () => {
        try {
          await navigator.clipboard.writeText(item.url);
          copy.textContent = "Copied!";
        } catch {
          const field = document.createElement("input");
          field.value = item.url;
          field.readOnly = true;
          field.setAttribute("aria-label", "Private assignment link");
          row.insertBefore(field, copy);
          field.focus();
          field.select();
          copy.textContent = "Select and copy";
        }
      });
      person.append(name, email, link);
      row.append(person, copy);
      list.append(row);
    });
    showMessage(message, "Created " + (result.links || []).length + " private links. Share each link only with the participant named beside it.", true);
  } catch (error) {
    showMessage(message, error.message);
  } finally {
    setBusy(assignmentButton, false);
  }
});
