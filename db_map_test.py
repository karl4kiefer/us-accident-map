import folium
from folium.plugins import MarkerCluster
from flask import Flask, request, render_template_string, g
import mysql.connector

app = Flask(__name__)

DATABASE = {
    'host': '100.72.56.93',
    'port': '3306',
    'user': 'testuser',
    'password': 'password123!',
    'database': 'AccidentDB'
}

def get_db():
    if 'db' not in g:
        g.db = mysql.connector.connect(**DATABASE)
    return g.db

@app.teardown_appcontext
def close_db(exception):
    db = g.pop('db', None)
    if db is not None and db.is_connected():
        db.close()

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
  <label>Severity<br><input name="severity" type="number" min="1" max="4" value="{{ severity }}"></label>
  <label>Street<br><input name="street" value="{{ street }}"></label>
  <label>City<br><input name="city" value="{{ city }}"></label>
  <label>County<br><input name="county" value="{{ county }}"></label>
  <label>State<br><input name="state" value="{{ state }}"></label>
  <label>Zipcode<br><input name="zipcode" value="{{ zipcode }}"></label>
  <label>Latitude<br><input name="latitude" type="number" min="-90" max="90" value="{{ latitude }}"></label>
  <label>Longitude<br><input name="longitude" type="number" min="-180" max="180" value="{{ longitude }}"></label>
  <button style="background:#1d3557;color:white">Search</button>
  <span style="margin-left:auto; display:flex; gap:8px">
    <button type="button" style="background:#2a9d8f;color:white">Insert accident</button>
    <button type="button" style="background:#457b9d;color:white">Modify accident</button>
    <button type="button" style="background:#c0392b;color:white">Delete accident</button>
  </span>
</form>
<div class="map">{{ map_html|safe }}</div>
<p style="margin:12px 20px">{{ rows|length }} accident(s)</p>
</body></html>
"""
# Testing if this is what causes the listing at the bottom of page
# <table>
#   <tr><th>ID</th><th>Time</th><th>Severity</th><th>City</th><th>Description</th></tr>
#   {% for r in rows[:50] %}
#   <tr><td>{{ r.ID }}</td><td>{{ r.Start_Time }}</td><td>{{ r.Severity }}</td><td>{{ r.City }}</td><td>{{ r.Description }}</td></tr>
#   {% endfor %}
# </table>

def filter_accidents( severity = None, street = None, city = None, county = None, state = None, zipcode = None, latitude = None, longitude = None,  limit = None):
    db = get_db()
    cursor = db.cursor(dictionary=True)

    conditions= []
    params = []

    #begin building select
    query = "SELECT ac.Accident_ID, ac.Severity, ac.Time, ac.Street, ac.Description, ac.Latitude, ac.Longitude "

    #begin building tables
    query += " FROM Accident ac, Address ad "

    if severity: #Accident
        conditions.append("ac.Severity LIKE %s")
        params.append(int(severity))

    if street: #Accident
        conditions.append("ac.Street LIKE %s")
        params.append(f"%{street.lower()}%")

    if city: #Address
        query += ", Address ad "
        conditions.append("ad.Zipcode = ac.Zipcode")
        conditions.append("ad.City LIKE %s")
        params.append(f"%{city.lower()}%")

    if county: #Region
        query += ", Region re "
        conditions.append("re.County = ac.County AND re.State = ac.State")
        conditions.append("re.County LIKE %s")
        params.append(f"%{county.lower()}%")

    if state: #Region
        if not county:
            query += ", Region re "
            conditions.append("re.County = ac.County AND re.State = ac.State")
        conditions.append("re.State LIKE %s")
        params.append(f"%{state.lower()}%")

    if zipcode: #Address/Accident
        conditions.append("ad.Zipcode LIKE %s")
        params.append(f"%{zipcode.lower()}%")

    if latitude: #Accident/Accident
        conditions.append("ac.Latitude LIKE %s")
        params.append(float(latitude))

    if longitude: #Accident/Accident
        conditions.append("ac.Longitude LIKE %s")
        params.append(float(longitude))

    #begin building joins and conditions
    query += " WHERE ac.Zipcode = ad.Zipcode "
    if conditions:
        query += " AND " + " AND ".join(conditions)
    if limit:
        query += " LIMIT %s"
        params.append(limit)

    # fetch coordinates
    cursor.execute(query, tuple(params)) #(city, severity)
    locations = cursor.fetchall()
    cursor.close()
    return locations

def build_map(locations):
    # 3. Create Folium map and add markers
    if locations:
        # Center the map on the first matching result
        start_coords = [locations[0]["Latitude"], locations[0]["Longitude"]]
    else:
        # Fallback default if no results match
        start_coords = [38.2, -121.5]
    m = folium.Map(location=start_coords, zoom_start=7)
    cluster = MarkerCluster().add_to(m)
    for loc in locations:
        folium.Marker(
            location=[loc["Latitude"], loc["Longitude"]],
            popup=folium.Popup(f"<b>ID: {loc['Accident_ID']}<br>Severity: {loc['Severity']}<br>Date: {loc['Street']}<br>Date: {loc['Time']}<br>Description: {loc['Description']}", max_width=150)
            #popup=loc["Accident_ID", "Severity", "Description"]
        ).add_to(cluster)

    print("Clusters created.")

    return m._repr_html_()

@app.route("/")
def index():
    severity = request.args.get("severity", "").strip()
    street = request.args.get("street", "").strip()
    city = request.args.get("city", "").strip()
    county = request.args.get("county", "").strip()
    state = request.args.get("state", "").strip()
    zipcode = request.args.get("zipcode", "").strip()
    latitude = request.args.get("latitude", "").strip()
    longitude = request.args.get("longitude", "").strip()
    locations = filter_accidents(severity=severity, street=street, city=city, county=county, state=state, zipcode=zipcode, latitude=latitude, longitude=longitude, limit=10000)
    return render_template_string(PAGE, map_html=build_map(locations), severity=severity, city=city, county=county, rows=locations)

def main():
    app.run(debug=True)

if __name__ == "__main__":
    main()