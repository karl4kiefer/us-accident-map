import csv, html
import folium
from folium.plugins import MarkerCluster
from flask import Flask, request, render_template_string

app = Flask(__name__)
ACCIDENTS = list(csv.DictReader(open("data\\sample.csv", encoding="utf-8")))
PAGE = """
<!doctype html><html><head><title>Accident Explorer</title>
<style>
  body { font-family: sans-serif; margin: 0 }
  header { background: #1d3557; color: white; padding: 12px 20px }
  form { padding: 12px 20px; display: flex; gap: 10px; align-items: end }
  form button { padding: 6px 14px; border: 0; border-radius: 4px; cursor: pointer }
  .map { height: 500px; margin: 0 20px }
  table { margin: 16px 20px; border-collapse: collapse; font-size: 13px }
  td, th { padding: 4px 8px; border-bottom: 1px solid #ddd; text-align: left }
</style></head><body>
<header><b>US Accidents</b></header>
<form method="get">
  <label>City<br><input name="city" value="{{ city }}"></label>
  <label>Min severity<br><input name="min_sev" type="number" min="1" max="4" value="{{ min_sev }}"></label>
  <button style="background:#1d3557;color:white">Search</button>
  <span style="margin-left:auto; display:flex; gap:8px">
    <button type="button" style="background:#2a9d8f;color:white">Insert accident</button>
    <button type="button" style="background:#457b9d;color:white">Modify accident</button>
    <button type="button" style="background:#c0392b;color:white">Delete accident</button>
  </span>
</form>
<div class="map">{{ map_html|safe }}</div>
<p style="margin:12px 20px">{{ rows|length }} accident(s)</p>
<table>
  <tr><th>ID</th><th>Time</th><th>Severity</th><th>City</th><th>Description</th></tr>
  {% for r in rows[:50] %}
  <tr><td>{{ r.ID }}</td><td>{{ r.Start_Time }}</td><td>{{ r.Severity }}</td><td>{{ r.City }}</td><td>{{ r.Description }}</td></tr>
  {% endfor %}
</table>
</body></html>
"""

def filter_accidents(city, min_sev):
    rows = ACCIDENTS
    if city:
        rows = [r for r in rows if r["City"].lower() == city.lower()]
    if min_sev:
        rows = [r for r in rows if int(r["Severity"]) >= int(min_sev)]
    return rows

def build_map(rows):
    m = folium.Map(location=[38.2, -121.5], zoom_start=7)
    cluster = MarkerCluster().add_to(m)
    for r in rows[:3000]:
        folium.Marker(
            [float(r["Start_Lat"]), float(r["Start_Lng"])],
            popup=html.escape(f"{r['Start_Time']} - {r['Description']}"),
        ).add_to(cluster)
    return m._repr_html_()

@app.route("/")
def index():
    city = request.args.get("city", "").strip()
    min_sev = request.args.get("min_sev", "").strip()
    rows = filter_accidents(city, min_sev)
    return render_template_string(PAGE, city=city, min_sev=min_sev,rows=rows, map_html=build_map(rows))

if __name__ == "__main__":
    app.run(debug=True)