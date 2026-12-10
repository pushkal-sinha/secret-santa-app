(() => {
  "use strict";
  const tree = document.querySelector(".cute-tree");
  const santa = document.querySelector(".snow-shoveler");
  if (!tree || !santa) return;

  let lastTreeTap = 0;
  let lastSantaTap = 0;

  function launchFirework() {
    const now = Date.now();
    if (now - lastSantaTap < 450) return;
    lastSantaTap = now;
    santa.classList.remove("is-launching");
    void santa.offsetWidth;
    santa.classList.add("is-launching");
    const rect = santa.getBoundingClientRect();
    const rocket = document.createElement("span");
    rocket.className = "firework-rocket";
    rocket.style.left = (rect.left + rect.width * .52) + "px";
    rocket.style.top = (rect.top + 12) + "px";
    document.body.append(rocket);

    let burstDone = false;
    function burst() {
      if (burstDone) return;
      burstDone = true;
      const effect = document.createElement("span");
      effect.className = "firework-burst";
      effect.style.left = rocket.style.left;
      effect.style.top = Math.max(20, rect.top - 233) + "px";
      const colors = ["#ffd166", "#ff6b6b", "#8ed6a5", "#8bc5ff", "#f5a6d8"];
      for (let i = 0; i < 16; i++) {
        const spark = document.createElement("i");
        spark.style.setProperty("--spark-angle", (i * 22.5) + "deg");
        spark.style.setProperty("--spark-color", colors[i % colors.length]);
        effect.append(spark);
      }
      document.body.append(effect);
      rocket.remove();
      window.setTimeout(() => effect.remove(), 1100);
    }
    rocket.addEventListener("animationend", burst, { once: true });
    window.setTimeout(burst, 760);
    window.setTimeout(() => santa.classList.remove("is-launching"), 800);
  }

  function releaseGifts() {
    const now = Date.now();
    if (now - lastTreeTap < 450) return;
    lastTreeTap = now;
    tree.classList.remove("is-popping");
    void tree.offsetWidth;
    tree.classList.add("is-popping");
    const rect = tree.getBoundingClientRect();
    ["🎁", "🎀", "🎁", "✨", "🎁", "🎁"].forEach((gift, i) => {
      const item = document.createElement("span");
      item.className = "popped-gift";
      item.textContent = gift;
      item.style.left = (rect.left + rect.width * .48) + "px";
      item.style.top = (rect.top + rect.height * .56) + "px";
      item.style.setProperty("--gift-x", ((i - 2.5) * 27) + "px");
      item.style.setProperty("--gift-y", (-75 - (i % 3) * 22) + "px");
      item.style.setProperty("--gift-rotate", ((i % 2 ? 1 : -1) * (15 + i * 4)) + "deg");
      document.body.append(item);
      window.setTimeout(() => item.remove(), 1300);
    });
  }

  santa.addEventListener("click", launchFirework);
  tree.addEventListener("click", releaseGifts);
  [santa, tree].forEach((el, index) => {
    el.addEventListener("keydown", event => {
      if (event.key === "Enter" || event.key === " ") {
        event.preventDefault();
        index === 0 ? launchFirework() : releaseGifts();
      }
    });
  });
})();