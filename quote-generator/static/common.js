// Calls your Flask API and returns { ok, status, data }. It never throws, so one place handles every error.
async function api(method, url, body) {
  const options = { method, headers: {} };
  if (body !== undefined) {
    options.headers["Content-Type"] = "application/json";
    options.body = JSON.stringify(body);
  }
  try {
    const res = await fetch(url, options);
    const data = await res.json().catch(() => null);
    return { ok: res.ok, status: res.status, data };
  } catch (err) {
    return { ok: false, status: 0, data: { error: "Cannot reach the server. Is it running?" } };
  }
}

// Picks a readable message from an error reply such as {"error": "..."}.
function errorText(data) {
  if (data && typeof data.error === "string") return data.error;
  return "Something went wrong. Please try again.";
}

function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

// Small pop-up message at the bottom of the screen.
let toastTimer;
function toast(message, isError) {
  let box = document.getElementById("toast");
  if (!box) {
    box = el("div");
    box.id = "toast";
    box.setAttribute("role", "status");
    box.setAttribute("aria-live", "polite");
    document.body.appendChild(box);
  }
  box.textContent = message;
  box.className = "show" + (isError ? " bad" : "");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { box.className = ""; }, 2500);
}

function quoteAsText(q) {
  return "\u201c" + q.text + "\u201d \u2014 " + q.author;
}

// ---- Copy -----------------------------------------------------------------
async function copyText(text) {
  try {
    await navigator.clipboard.writeText(text);
    return true;
  } catch (err) { /* fall through to the old method (needs no permission) */ }
  const area = el("textarea");
  area.value = text;
  area.setAttribute("readonly", "");
  area.style.cssText = "position:fixed;opacity:0;top:0;left:0";
  document.body.appendChild(area);
  area.select();
  let ok = false;
  try { ok = document.execCommand("copy"); } catch (err) { ok = false; }
  area.remove();
  return ok;
}

// ---- Share ----------------------------------------------------------------
function closeShareMenus() {
  document.querySelectorAll(".share-menu").forEach((m) => m.remove());
}
document.addEventListener("click", (e) => {
  if (!e.target.closest(".share-menu") && !e.target.closest("[data-share]")) closeShareMenus();
});
document.addEventListener("keydown", (e) => { if (e.key === "Escape") closeShareMenus(); });

function openShareMenu(button, text) {
  closeShareMenus();
  const encoded = encodeURIComponent(text);
  const links = [
    ["WhatsApp", "https://wa.me/?text=" + encoded],
    ["X (Twitter)", "https://twitter.com/intent/tweet?text=" + encoded],
    ["Email", "mailto:?subject=" + encodeURIComponent("A quote for you") + "&body=" + encoded],
  ];
  const menu = el("div", "share-menu");
  for (const [label, href] of links) {
    const a = el("a", null, label);
    a.href = href;
    if (href.startsWith("http")) { a.target = "_blank"; a.rel = "noopener noreferrer"; }
    menu.appendChild(a);
  }
  button.parentElement.appendChild(menu);
}

async function shareQuote(q, button) {
  const text = quoteAsText(q);
  if (navigator.share) {            // phones and some desktops: the system share sheet
    try {
      await navigator.share({ title: "A quote for you", text });
      return;
    } catch (err) {
      if (err && err.name === "AbortError") return;   // the person closed the sheet
    }
  }
  openShareMenu(button, text);      // everywhere else: a small menu of links
}

// ---- Quote card (used on Home and Favorites) ------------------------------
function setFavoriteButton(button, on) {
  button.setAttribute("aria-pressed", on ? "true" : "false");
  button.textContent = on ? "\u2665 Saved" : "\u2661 Favorite";
  button.classList.toggle("on", on);
}

// q = { text, author, category?, favorite_id? }.  options.onUnfavorite(q, card) runs after a favorite is removed.
function quoteCard(q, options) {
  options = options || {};
  const card = el("figure", "quote");
  card.appendChild(el("blockquote", null, q.text));
  const caption = el("figcaption", null, q.author);
  const info = q.category && CATEGORY_INFO[q.category];
  if (info) caption.appendChild(el("span", "chip", info.emoji + " " + info.label));
  card.appendChild(caption);

  const actions = el("div", "actions");

  const copyBtn = el("button", "btn secondary", "Copy");
  copyBtn.type = "button";
  copyBtn.addEventListener("click", async () => {
    const ok = await copyText(quoteAsText(q));
    toast(ok ? "Copied to clipboard" : "Could not copy. Select the text and copy it by hand.", !ok);
  });

  const shareBtn = el("button", "btn secondary", "Share");
  shareBtn.type = "button";
  shareBtn.setAttribute("data-share", "");
  shareBtn.addEventListener("click", () => shareQuote(q, shareBtn));

  const favBtn = el("button", "btn secondary fav");
  favBtn.type = "button";
  setFavoriteButton(favBtn, Boolean(q.favorite_id));
  favBtn.addEventListener("click", async () => {
    favBtn.disabled = true;
    if (q.favorite_id) {
      const r = await api("DELETE", "/api/favorites/" + q.favorite_id);
      if (r.ok || r.status === 404) {
        q.favorite_id = null;
        setFavoriteButton(favBtn, false);
        toast("Removed from favorites");
        if (options.onUnfavorite) options.onUnfavorite(q, card);
      } else {
        toast(errorText(r.data), true);
      }
    } else {
      const r = await api("POST", "/api/favorites", { text: q.text, author: q.author, category: q.category || null });
      if (r.ok && r.data && r.data.favorite) {
        q.favorite_id = r.data.favorite.id;
        setFavoriteButton(favBtn, true);
        toast("Saved to favorites");
      } else {
        toast(errorText(r.data), true);
      }
    }
    favBtn.disabled = false;
  });

  actions.append(favBtn, copyBtn, shareBtn);
  card.appendChild(actions);
  return card;
}
