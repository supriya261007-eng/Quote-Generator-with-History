const list = document.getElementById("favorites");
const count = document.getElementById("count");
const message = document.getElementById("message");

function updateCount() {
  const n = list.querySelectorAll(".quote").length;
  if (n === 0) {
    count.textContent = "";
    list.replaceChildren();
    const empty = el("div", "empty");
    empty.append(el("p", null, "You have no favorite quotes yet."));
    const link = el("a", null, "Find a quote to save \u2192");
    link.href = "/";
    empty.appendChild(link);
    list.appendChild(empty);
  } else {
    count.textContent = n + (n === 1 ? " saved quote" : " saved quotes");
  }
}

async function loadFavorites() {
  const result = await api("GET", "/api/favorites");
  if (!result.ok || !Array.isArray(result.data)) {
    count.textContent = "";
    message.textContent = errorText(result.data);
    message.className = "error";
    return;
  }
  list.replaceChildren();
  for (const f of result.data) {
    const q = { text: f.text, author: f.author, category: f.category, favorite_id: f.id };
    list.appendChild(quoteCard(q, { onUnfavorite: (quote, card) => { card.remove(); updateCount(); } }));
  }
  updateCount();
}

loadFavorites();
