from fastapi import APIRouter
from fastapi.responses import HTMLResponse

router = APIRouter()

PAGE = """
<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <title>Market Desk</title>
  <style>
    body { font-family: Georgia, serif; margin: 2rem auto; max-width: 860px; color: #1c1c1c; background: #f7f4ee; }
    h1 { font-weight: normal; }
    section { background: white; padding: 1.25rem 1.5rem; margin: 1rem 0; border: 1px solid #e4dccf; }
    a { color: #0b3d91; }
    li { margin: 0.7rem 0; }
    .meta { color: #555; font-size: 0.9rem; }
    table { width: 100%; border-collapse: collapse; }
    td, th { text-align: left; padding: 0.4rem 0; border-bottom: 1px solid #eee; }
    button { font: inherit; padding: 0.4rem 0.8rem; }
  </style>
</head>
<body>
  <h1>Market Desk</h1>
  <p class="meta">News is fetched when you ask. Gold is sampled when the app starts, then every hour.</p>
  <section>
    <h2>Gold</h2>
    <p id="gold-now">Loading the latest sample…</p>
    <table>
      <thead><tr><th>Recorded</th><th>USD / oz</th></tr></thead>
      <tbody id="gold-rows"></tbody>
    </table>
  </section>
  <section>
    <h2>News from the past 30 minutes</h2>
    <button id="load-news" type="button">Show latest 10</button>
    <ol id="news-list"></ol>
  </section>
  <script>
    async function loadGold() {
      const response = await fetch("/gold/history");
      const body = await response.json();
      const samples = body.data.samples || [];
      const latest = samples[samples.length - 1];
      document.getElementById("gold-now").textContent = latest
        ? "Latest sample: $" + Number(latest.price_usd).toFixed(2) + " at " + latest.recorded_at
        : "No sample yet.";
      document.getElementById("gold-rows").innerHTML = samples.map(function (sample) {
        return "<tr><td>" + sample.recorded_at + "</td><td>$" + Number(sample.price_usd).toFixed(2) + "</td></tr>";
      }).join("");
    }

    async function loadNews() {
      const list = document.getElementById("news-list");
      list.innerHTML = "<li>Fetching…</li>";
      const response = await fetch("/news/latest");
      const body = await response.json();
      const items = body.data.items || [];
      list.innerHTML = items.length ? items.map(function (item) {
        return "<li><a href='" + item.link + "' target='_blank' rel='noopener'>" + item.title + "</a>"
          + "<div class='meta'>" + (item.source || "Web") + " · " + item.published_at + "</div></li>";
      }).join("") : "<li>No general news items were published in the last 30 minutes.</li>";
    }

    document.getElementById("load-news").addEventListener("click", loadNews);
    loadGold();
  </script>
</body>
</html>
"""


@router.get("/", response_class=HTMLResponse)
async def desk():
    return PAGE
