import folium
from folium.plugins import MarkerCluster
from flask import Flask, request, render_template_string
import mysql.connector

app = Flask(__name__)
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
    # rows = ACCIDENTS
    # if city:
    #     rows = [r for r in rows if r["City"].lower() == city.lower()]
    # if min_sev:
    #     rows = [r for r in rows if int(r["Severity"]) >= int(min_sev)]
    # return rows

    #connect to mysql
    connection = mysql.connector.connect(
        host="100.72.56.93",
        port=3306,
        user="testuser",
        password="password123!",
        database="AccidentDB"
    )
    if connection.is_connected():
        print("Success! Connected to MySQL server for filter")

    cursor = connection.cursor(dictionary=True)

    # fetch coordinates
    cursor.execute("SELECT ac.Accident_ID, ac.Severity, ac.Description, ac.Latitude, ac.Longitude, ad.City FROM Accident ac, Address ad WHERE ac.Zipcode = ad.Zipcode LIMIT 10000") #(city, min_sev)
    locations = cursor.fetchall()
    cursor.close()
    connection.close()

    return locations

def build_map(locations):
    # 3. Create Folium map and add markers
    m = folium.Map(location=[38.2, -121.5], zoom_start=7)
    cluster = MarkerCluster().add_to(m)
    for loc in locations:
        folium.Marker(
            location=[loc["Latitude"], loc["Longitude"]],
            popup=folium.Popup(f"<b>ID: {loc['Accident_ID']}<br>Severity: {loc['Severity']}<br>Description: {loc['Description']}", max_width=150)
            #popup=loc["Accident_ID", "Severity", "Description"]
        ).add_to(cluster)

    print("Clusters created.")

    return m._repr_html_()
    # 4. Render map HTML in Flask
    #map_html = m._repr_html_()
    #return render_template_string("{{ map_html|safe }}", map_html=map_html)

@app.route("/")
def index():
    city = request.args.get("city", "").strip()
    min_sev = request.args.get("min_sev", "").strip()
    locations = filter_accidents(city, min_sev)
    return render_template_string(PAGE, city=city, min_sev=min_sev,rows=locations, map_html=build_map(locations))

if __name__ == "__main__":
    app.run(debug=True)