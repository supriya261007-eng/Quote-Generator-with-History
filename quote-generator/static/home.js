const nextButton = document.getElementById("next");
const categorySelect = document.getElementById("category");
const message = document.getElementById("message");
const historyList = document.getElementById("history");
const quoteHolder = document.getElementById("quote-holder");

let category = new URLSearchParams(location.search).get("category") || "";
if (!CATEGORY_INFO[category]) category = "";
categorySelect.value = category;

function formatTime(iso) {
  const d = new Date(iso);
  return isNaN(d) ? "" : d.toLocaleString([], { dateStyle: "medium", timeStyle: "short" });
}

function showHistory(quotes) {
  historyList.replaceChildren();
  if (!quotes || quotes.length === 0) {
    historyList.appendChild(el("li", "muted", "No quotes yet. Click \u201cNext quote\u201d to get started."));
    return;
  }
  for (const q of quotes) {
    const li = el("li", null, q.text);
    li.appendChild(el("small", null, q.author + (q.fetched_at ? " \u00b7 " + formatTime(q.fetched_at) : "")));
    historyList.appendChild(li);
  }
}

function setMessage(text, isError) {
  message.textContent = text;
  message.className = isError ? "error" : "muted";
}

let requestId = 0;
async function getQuote() {
  const myId = ++requestId;
  nextButton.disabled = true;
  nextButton.textContent = "Loading\u2026";
  setMessage("", false);
  const url = "/api/quote" + (category ? "?category=" + encodeURIComponent(category) : "");
  const result = await api("GET", url);
  if (myId !== requestId) return;   // a newer request has started; ignore this answer
  if (result.ok && result.data && result.data.quote) {
    quoteHolder.replaceChildren(quoteCard(result.data.quote));
    showHistory(result.data.history);
    if (result.data.saved === false) setMessage("You have seen this quote before, so it was not saved again.", false);
  } else {
    if (!quoteHolder.querySelector(".quote")) quoteHolder.replaceChildren();   // drop the "Loading" text
    setMessage(errorText(result.data), true);
    if (result.data && result.data.history) showHistory(result.data.history);
  }
  nextButton.disabled = false;
  nextButton.textContent = "Next quote";
}

categorySelect.addEventListener("change", () => {
  category = categorySelect.value;
  window.history.replaceState(null, "", category ? "/?category=" + encodeURIComponent(category) : "/");
  getQuote();
});
nextButton.addEventListener("click", getQuote);
getQuote();
