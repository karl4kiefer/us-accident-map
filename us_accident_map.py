########################################################
# Final Project: US Accident Map
# us_accident_map.py: complete project
# Authors: Karl Kiefer, Nicholas Price, Aidan Vesto
# Date: Dec 12, 2026
#######################################################
import json
import math
from urllib.parse import urlencode
import time

import folium
from folium.plugins import MarkerCluster
from flask import Flask, request, render_template_string, g, redirect, url_for, flash
import mysql.connector

app = Flask(__name__)
app.secret_key = "us-accident-map"

DATABASE = {
    'host': '100.72.56.93', #ip address of server
    'port': 3306,
    'user': 'testuser',
    'password': 'password123!',
    'database': 'AccidentDB'
}

RESULT_LIMIT = 20000
TABLE_PAGE = 250
CLUSTER_CDN = "https://cdn.jsdelivr.net/npm/leaflet.markercluster@1.5.3/dist/"

MarkerCluster.default_js = [("markerclusterjs", CLUSTER_CDN + "leaflet.markercluster.js")]
MarkerCluster.default_css = [
    ("markerclustercss", CLUSTER_CDN + "MarkerCluster.css"),
    ("markerclusterdefaultcss", CLUSTER_CDN + "MarkerCluster.Default.css"),
]
SEVERITY_COLORS = {1: "#52b788", 2: "#e9c46a", 3: "#f4a261", 4: "#e63946"}
SCHEMA = {}
OPTIONS = {}


def get_db():
    if 'db' not in g:
        g.db = mysql.connector.connect(**DATABASE)
    return g.db


@app.teardown_appcontext
def close_db(exception):
    db = g.pop('db', None)
    if db is not None and db.is_connected():
        db.close()


def run_query(sql, params=None, one=False):
    #print(sql)     #testing
    #print(params)

    print(f"Running: ${sql}")
    start = time.perf_counter()
    cursor = get_db().cursor(dictionary=True)
    cursor.execute(sql, params)
    rows = cursor.fetchall()
    cursor.close()
    elapsed = time.perf_counter() - start
    print(f"Elapsed time: {elapsed:.4f} seconds")
    if one:
        return rows[0] if rows else None
    return rows


def table_columns(table):
    rows = run_query(
        "SELECT COLUMN_NAME FROM INFORMATION_SCHEMA.COLUMNS WHERE TABLE_SCHEMA = %s AND TABLE_NAME = %s",
        (DATABASE['database'], table)
    )
    return {r["COLUMN_NAME"].lower(): r["COLUMN_NAME"] for r in rows}


def load_schema():
    if SCHEMA:
        return SCHEMA
    accident = table_columns("Accident")
    location = table_columns("Location")
    infrastructure = table_columns("Infrastructure")
    SCHEMA.update(
        accident=accident,
        location=location,
        infrastructure=infrastructure,
        region=bool(table_columns("Region")),
        address=bool(table_columns("Address")),
        belongs=bool(table_columns("Belongs")),
        source=bool(table_columns("Source")) and "source_id" in accident,
        weather=bool(table_columns("Observed_Weather")) and "observed_id" in accident,
        period=bool(table_columns("Period")) and "period_id" in accident,
        time=accident.get("time") or accident.get("start_time"),
    )
    SCHEMA["city"] = SCHEMA["address"] and ("zipcode" in accident or "zipcode" in location)
    return SCHEMA


def col(name):
    return load_schema()["accident"].get(name.lower())


def load_options():
    if OPTIONS:
        return OPTIONS
    schema = load_schema()
    OPTIONS["states"] = []
    OPTIONS["weather"] = []
    OPTIONS["sources"] = []
    if col("State"):
        rows = run_query("SELECT DISTINCT State FROM Accident WHERE State IS NOT NULL ORDER BY State")
        OPTIONS["states"] = [r["State"] for r in rows]
    if schema["weather"]:
        rows = run_query(
            "SELECT ow.Observed_Condition AS c, COUNT(*) AS n FROM Accident ac "
            "JOIN Observed_Weather ow ON ow.Observed_ID = ac.Observed_ID "
            "WHERE ow.Observed_Condition IS NOT NULL GROUP BY ow.Observed_Condition ORDER BY n DESC LIMIT 40"
        )
        OPTIONS["weather"] = sorted(r["c"] for r in rows)
    if schema["source"]:
        OPTIONS["sources"] = run_query("SELECT Source_ID, Name FROM Source ORDER BY Source_ID")
    return OPTIONS


def from_clause():
    schema = load_schema()
    sql = " FROM Accident ac"
    if schema["city"] and col("Zipcode"):
        sql += " LEFT JOIN Address ad ON ad.Zipcode = ac.Zipcode"
    elif schema["city"]:
        sql += (" LEFT JOIN Location lo ON lo.Latitude = ac.Latitude AND lo.Longitude = ac.Longitude"
                " LEFT JOIN Address ad ON ad.Zipcode = lo.Zipcode")
    if schema["weather"]:
        sql += " LEFT JOIN Observed_Weather ow ON ow.Observed_ID = ac.Observed_ID"
    if schema["period"]:
        sql += " LEFT JOIN Period pe ON pe.Period_ID = ac.Period_ID"
    if schema["infrastructure"]:
        sql += " LEFT JOIN Infrastructure inf ON inf.Infrastructure_ID = ac.Infrastructure_ID"
    return sql


def select_clause():
    schema = load_schema()
    fields = ["ac.Accident_ID", "ac.Severity", "ac.Latitude", "ac.Longitude", "ac.Description"]
    fields.append(f"ac.{schema['time']} AS Time" if schema["time"] else "NULL AS Time")
    for name in ["Street", "County", "State"]:
        fields.append(f"ac.{col(name)} AS {name}" if col(name) else f"NULL AS {name}")
    fields.append("ad.City" if schema["city"] else "NULL AS City")
    fields.append("ow.Observed_Condition AS Weather" if schema["weather"] else "NULL AS Weather")
    fields.append("pe.Sunrise_Sunset AS Daylight" if schema["period"] else "NULL AS Daylight")
    return "SELECT " + ", ".join(fields)


def read_filters(args):
    severity = []
    for value in args.getlist("severity"):
        if value in ("1", "2", "3", "4"):
            severity.append(int(value))

    infrastructure = []
    for value in args.getlist("infrastructure"):
        if value in ("Traffic_Calming", "Traffic_Signal", "Roundabout", "Give_Way", "Junction", "Crossing", "Railway", "Amenity", "No_Exit", "Station", "Bump", "Stop"):
            infrastructure.append(value)

    return {
        "q": args.get("q", "").strip(),
        "severity": severity,
        "infrastructure": infrastructure,
        "state": args.get("state", "").strip(),
        "date_from": args.get("date_from", "").strip(),
        "date_to": args.get("date_to", "").strip(),
        "weather": args.get("weather", "").strip(),
        "daylight": args.get("daylight", "").strip(),
        "street": args.get("street", "").strip(),
        "city": args.get("city", "").strip(),
        "county": args.get("county", "").strip(),
        "zipcode": args.get("zipcode", "").strip(),
        "latitude": args.get("latitude", "").strip(),
        "longitude": args.get("longitude", "").strip(),
        "radius": args.get("radius", "").strip(),
    }


def near_point(filters):
    try:
        lat = float(filters["latitude"])
        lng = float(filters["longitude"])
    except ValueError:
        return None
    try:
        radius = float(filters["radius"]) if filters["radius"] else 5.0
    except ValueError:
        radius = 5.0
    if not (-90 <= lat <= 90 and -180 <= lng <= 180 and radius > 0):
        return None
    return lat, lng, radius


def where_clause(filters):
    schema = load_schema()
    conditions = []
    params = []

    if col("is_active"):
        conditions.append("ac.is_active = TRUE")

    if filters["q"]:
        like = f"%{filters['q']}%"
        parts = ["ac.Accident_ID = %s", "ac.Description LIKE %s"]
        params += [filters["q"], like]
        if schema["city"]:
            parts.append("ad.City LIKE %s")
            params.append(like)
        if col("Street"):
            parts.append("ac.Street LIKE %s")
            params.append(like)
        conditions.append("(" + " OR ".join(parts) + ")")

    if filters["severity"]:
        conditions.append("ac.Severity IN (" + ", ".join(["%s"] * len(filters["severity"])) + ")")
        params += filters["severity"]

    if filters["infrastructure"]:
        for selected in filters["infrastructure"]:
            conditions.append(f"inf.{selected} = %s")
            params += '1'

    if filters["state"] and col("State"):
        conditions.append("ac.State = %s")
        params.append(filters["state"])

    if filters["date_from"] and schema["time"]:
        conditions.append(f"ac.{schema['time']} >= %s")
        params.append(filters["date_from"])

    if filters["date_to"] and schema["time"]:
        conditions.append(f"ac.{schema['time']} < DATE_ADD(%s, INTERVAL 1 DAY)")
        params.append(filters["date_to"])

    if filters["weather"] and schema["weather"]:
        conditions.append("ow.Observed_Condition = %s")
        params.append(filters["weather"])

    if filters["daylight"] and schema["period"]:
        conditions.append("pe.Sunrise_Sunset = %s")
        params.append(filters["daylight"])

    if filters["street"] and col("Street"):
        conditions.append("ac.Street LIKE %s")
        params.append(f"%{filters['street']}%")

    if filters["city"] and schema["city"]:
        conditions.append("ad.City LIKE %s")
        params.append(f"%{filters['city']}%")

    if filters["county"] and col("County"):
        conditions.append("ac.County LIKE %s")
        params.append(f"%{filters['county']}%")

    if filters["zipcode"]:
        if col("Zipcode"):
            conditions.append("ac.Zipcode LIKE %s")
            params.append(f"{filters['zipcode']}%")
        elif schema["city"]:
            conditions.append("ad.Zipcode LIKE %s")
            params.append(f"{filters['zipcode']}%")

    near = near_point(filters)
    if near:
        lat, lng, radius = near
        lat_range = radius / 69.0
        lng_range = radius / (69.0 * max(math.cos(math.radians(lat)), 0.01))
        conditions.append("ac.Latitude BETWEEN %s AND %s AND ac.Longitude BETWEEN %s AND %s")
        params += [lat - lat_range, lat + lat_range, lng - lng_range, lng + lng_range]

    if not conditions:
        return "", params
    return " WHERE " + " AND ".join(conditions), params


def search_accidents(filters):
    schema = load_schema()
    where, params = where_clause(filters)
    total = run_query("SELECT COUNT(*) AS n" + from_clause() + where, tuple(params), one=True)["n"]
    order = f" ORDER BY ac.{schema['time']} DESC" if schema["time"] else ""
    rows = run_query(select_clause() + from_clause() + where + order + " LIMIT %s", tuple(params + [RESULT_LIMIT]))
    return rows, total


def page_url(**changes):
    args = request.args.to_dict(flat=False)
    for key, value in changes.items():
        if value is None:
            args.pop(key, None)
        else:
            args[key] = value if isinstance(value, list) else [value]
    query = urlencode(args, doseq=True)
    return url_for("index") + ("?" + query if query else "")


def active_chips(filters):
    chips = []
    if filters["q"]:
        chips.append((f'"{filters["q"]}"', page_url(q=None, edit=None)))
    for sev in filters["severity"]:
        remaining = [str(s) for s in filters["severity"] if s != sev]
        chips.append((f"Severity {sev}", page_url(severity=remaining or None, edit=None)))
    labels = {
        "state": "State", "date_from": "From", "date_to": "To", "weather": "Weather", "daylight": "",
        "street": "Street", "city": "City", "county": "County", "zipcode": "Zip",
    }
    for key, label in labels.items():
        if filters[key]:
            text = f"{label}: {filters[key]}" if label else filters[key]
            chips.append((text, page_url(**{key: None, "edit": None})))
    near = near_point(filters)
    if near:
        lat, lng, radius = near
        chips.append((f"Within {radius:g} mi of {lat:g}, {lng:g}", page_url(latitude=None, longitude=None, radius=None, edit=None)))
    return chips


def count_filters(filters):
    keys = ["state", "date_from", "date_to", "weather", "daylight", "street", "city", "county", "zipcode"]
    count = len(filters["severity"]) + sum(1 for k in keys if filters[k]) + len(filters["infrastructure"])
    if near_point(filters):
        count += 1
    return count


def accident_data(rows):
    data = []
    for r in rows:
        lat = float(r["Latitude"]) if r["Latitude"] is not None else None
        lng = float(r["Longitude"]) if r["Longitude"] is not None else None
        data.append([
            r["Accident_ID"],
            lat,
            lng,
            r["Severity"],
            str(r["Time"] or ""),
            r["Street"] or "",
            ", ".join(str(p) for p in [r["City"], r["State"]] if p),
            r["Description"] or "",
            " \u00b7 ".join(str(p) for p in [r["Weather"], r["Daylight"]] if p),
        ])
    return json.dumps(data, separators=(",", ":")).replace("</", "<\\/")


def build_map(rows):
    m = folium.Map(location=[39.5, -98.35], zoom_start=4, min_zoom=3, max_bounds=True, tiles=None)
    folium.TileLayer("OpenStreetMap", no_wrap=True).add_to(m)
    cluster = MarkerCluster(options={"maxClusterRadius": 45, "chunkedLoading": True, "animate": False}).add_to(m)

    lats = [float(r["Latitude"]) for r in rows if r["Latitude"] is not None and r["Longitude"] is not None]
    lngs = [float(r["Longitude"]) for r in rows if r["Latitude"] is not None and r["Longitude"] is not None]
    if lats:
        m.fit_bounds([[min(lats), min(lngs)], [max(lats), max(lngs)]], max_zoom=13)

    script = MARKER_SCRIPT.replace("__MAP__", m.get_name()).replace("__CLUSTER__", cluster.get_name())
    m.get_root().html.add_child(folium.Element("<script>" + script + "</script>"))
    return m.get_root().render()


MARKER_SCRIPT = """
(function () {
    var site = window.parent;
    function esc(value) {
        return String(value == null ? "" : value).replace(/[&<>"']/g, function (c) {
            return {"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[c];
        });
    }
    window.addEventListener("load", function () {
        var map = __MAP__;
        var cluster = __CLUSTER__;
        var markers = {};
        var layers = [];
        site.ACCIDENTS.forEach(function (d) {
            if (d[1] === null || d[2] === null) {
                return;
            }
            var id = d[0];
            var color = site.SEVERITY_COLORS[d[3]] || "#6c757d";
            var place = d[5] && d[6] ? esc(d[5]) + " &middot; " + esc(d[6]) : esc(d[5] || d[6]);
            var marker = L.circleMarker([d[1], d[2]], {
                radius: 7, color: "#1d3557", weight: 1, fillColor: color, fillOpacity: 0.9
            });
            marker.bindPopup(function () {
                return "<div style='font-family:system-ui,sans-serif;font-size:13px;min-width:200px'>" +
                    "<b>" + esc(id) + "</b> " +
                    "<span style='background:" + color + ";border-radius:4px;padding:1px 6px;font-size:11px'>Severity " + esc(d[3]) + "</span>" +
                    "<div style='color:#555;margin:4px 0'>" + esc(d[4]) + "</div>" +
                    "<div>" + place + "</div>" +
                    "<div style='margin:6px 0'>" + esc(d[7]) + "</div>" +
                    "<a href='" + esc(site.EDIT_URL.replace("__ID__", encodeURIComponent(id))) + "' target='_top'>Edit accident</a></div>";
            }, {maxWidth: 280});
            marker.on("click", function () {
                select(marker);
                site.highlightRow(id, true);
            });
            markers[id] = marker;
            layers.push(marker);
        });
        var ready = false;
        var pending = null;
        var selected = null;
        function select(marker) {
            if (selected && selected !== marker) {
                selected.setStyle({weight: 1, color: "#1d3557", radius: 7});
            }
            selected = marker;
            marker.setStyle({weight: 3, color: "#111111", radius: 10});
            if (marker._path) {
                marker.bringToFront();
            }
        }
        function openQuietly(marker) {
            var popup = marker.getPopup();
            popup.options.autoPan = false;
            marker.openPopup();
            popup.options.autoPan = true;
        }
        var focusToken = 0;
        function focus(id) {
            var marker = markers[id];
            var token = ++focusToken;
            var tries = 0;
            var steady = 0;
            map.closePopup();
            if (cluster._spiderfied) {
                cluster.unspiderfy();
            }
            map.setView(marker.getLatLng(), 17, {animate: false});
            function show() {
                if (token !== focusToken) {
                    return;
                }
                tries += 1;
                if (!cluster._inZoomAnimation) {
                    var parent = cluster.getVisibleParent(marker);
                    if (map.hasLayer(marker)) {
                        select(marker);
                        if (marker.isPopupOpen()) {
                            steady += 1;
                        } else {
                            steady = 0;
                            openQuietly(marker);
                        }
                    } else if (parent && parent._icon && parent.spiderfy && cluster._spiderfied !== parent) {
                        steady = 0;
                        parent.spiderfy();
                    }
                }
                if (steady < 2 && tries < 40) {
                    setTimeout(show, 120);
                }
            }
            setTimeout(show, 120);
        }
        cluster.options.chunkProgress = function (processed, total) {
            if (processed === total && !ready) {
                ready = true;
                window.mapReady = true;
                if (pending) {
                    focus(pending);
                    pending = null;
                }
            }
        };
        window.focusAccident = function (id) {
            if (!markers[id]) {
                return false;
            }
            if (ready) {
                focus(id);
            } else {
                pending = id;
            }
            return true;
        };
        cluster.addLayers(layers);
        if (layers.length === 0) {
            ready = true;
            window.mapReady = true;
        }
    });
})();
"""


def load_accident(accident_id):
    schema = load_schema()
    row = run_query(select_clause() + from_clause() + " WHERE ac.Accident_ID = %s", (accident_id,), one=True)
    if row is None:
        return None
    if schema["time"]:
        extra = run_query(f"SELECT {schema['time']} AS t FROM Accident WHERE Accident_ID = %s", (accident_id,), one=True)
        row["TimeInput"] = extra["t"].strftime("%Y-%m-%dT%H:%M") if extra["t"] else ""
    if col("Distance"):
        row["Distance"] = run_query("SELECT Distance FROM Accident WHERE Accident_ID = %s", (accident_id,), one=True)["Distance"]
    return row


def form_value(name):
    value = request.form.get(name, "").strip()
    return value or None


def form_time():
    value = form_value("time")
    if value is None:
        return None
    return value.replace("T", " ") + (":00" if len(value) == 16 else "")


def form_severity():
    value = form_value("severity")
    if value not in ("1", "2", "3", "4"):
        raise ValueError("Severity must be between 1 and 4.")
    return int(value)


def form_infrastructure():
    value = form_value("infrastructure")
    if value not in ("Traffic_Calming", "Traffic_Signal", "Roundabout", "Give_Way", "Junction", "Crossing", "Railway", "Amenity", "No_Exit", "Station", "Bump", "Stop"):
        return None
    return value


def form_float(name, low, high, label):
    value = form_value(name)
    if value is None:
        raise ValueError(f"{label} is required.")
    try:
        number = float(value)
    except ValueError:
        raise ValueError(f"{label} must be a number.")
    if not low <= number <= high:
        raise ValueError(f"{label} must be between {low} and {high}.")
    return number


def next_accident_id():
    row = run_query("SELECT MAX(CAST(SUBSTRING(Accident_ID, 3) AS UNSIGNED)) AS n FROM Accident WHERE Accident_ID LIKE 'A-%'", one=True)
    return f"A-{(row['n'] or 0) + 1}"


def back_url():
    return request.form.get("next") or url_for("index")


@app.route("/accidents", methods=["POST"])
def add_accident():
    schema = load_schema()
    db = get_db()
    try:
        severity = form_severity()
        latitude = form_float("latitude", -90, 90, "Latitude")
        longitude = form_float("longitude", -180, 180, "Longitude")
        state = (form_value("state") or "").upper() or None
        county = form_value("county")
        zipcode = form_value("zipcode")
        city = form_value("city")
        if col("State") and (state is None or len(state) != 2):
            raise ValueError("State must be a 2-letter code.")
        if schema["region"] and col("County") and county is None:
            raise ValueError("County is required.")
    except ValueError as e:
        flash(str(e), "error")
        return redirect(back_url())

    cursor = db.cursor()
    try:
        if schema["region"] and county and state:
            cursor.execute("INSERT IGNORE INTO Region (County, State) VALUES (%s, %s)", (county, state))
        if schema["address"] and zipcode:
            cursor.execute("INSERT IGNORE INTO Address (Zipcode, City) VALUES (%s, %s)", (zipcode, city))
        if schema["belongs"] and zipcode and county and state:
            cursor.execute("INSERT IGNORE INTO Belongs (State, County, Zipcode) VALUES (%s, %s, %s)", (state, county, zipcode))
        if "zipcode" in schema["location"]:
            cursor.execute("INSERT IGNORE INTO Location (Latitude, Longitude, Zipcode) VALUES (%s, %s, %s)", (latitude, longitude, zipcode))
        elif schema["location"]:
            cursor.execute("INSERT IGNORE INTO Location (Latitude, Longitude) VALUES (%s, %s)", (latitude, longitude))

        new_id = next_accident_id()
        values = {
            "Accident_ID": new_id,
            "Severity": severity,
            schema["time"]: form_time(),
            "Distance": form_value("distance"),
            "Description": form_value("description"),
            "Street": form_value("street"),
            "Latitude": latitude,
            "Longitude": longitude,
            "Zipcode": zipcode,
            "County": county,
            "State": state,
            "Source_ID": form_value("source"),
        }
        values = {col(k): v for k, v in values.items() if k and col(k) and v is not None}
        columns = ", ".join(values)
        placeholders = ", ".join(["%s"] * len(values))
        cursor.execute(f"INSERT INTO Accident ({columns}) VALUES ({placeholders})", tuple(values.values()))
        db.commit()
        flash(f"Accident {new_id} added.", "ok")
        return redirect(url_for("index", q=new_id))
    except mysql.connector.Error as e:
        db.rollback()
        flash(f"Could not add accident: {e.msg}", "error")
        return redirect(back_url())
    finally:
        cursor.close()


@app.route("/accidents/<accident_id>/edit", methods=["POST"])
def edit_accident(accident_id):
    schema = load_schema()
    db = get_db()
    try:
        severity = form_severity()
    except ValueError as e:
        flash(str(e), "error")
        return redirect(back_url())

    values = {
        "Severity": severity,
        schema["time"]: form_time(),
        "Street": form_value("street"),
        "Description": form_value("description"),
        "Distance": form_value("distance"),
    }
    values = {col(k): v for k, v in values.items() if k and col(k)}
    assignments = ", ".join(f"{name} = %s" for name in values)

    cursor = db.cursor()
    try:
        cursor.execute(f"UPDATE Accident SET {assignments} WHERE Accident_ID = %s", tuple(values.values()) + (accident_id,))
        db.commit()
        if cursor.rowcount:
            flash(f"Accident {accident_id} updated.", "ok")
        else:
            flash(f"No changes saved for {accident_id}.", "ok")
    except mysql.connector.Error as e:
        db.rollback()
        flash(f"Could not update accident: {e.msg}", "error")
    finally:
        cursor.close()
    return redirect(back_url())


@app.route("/accidents/<accident_id>/delete", methods=["POST"])
def delete_accident(accident_id):
    db = get_db()
    cursor = db.cursor()
    try:
        if col("is_active"):
            cursor.execute("UPDATE Accident SET is_active = FALSE WHERE Accident_ID = %s", (accident_id,))
            message = f"Accident {accident_id} deactivated."
        else:
            cursor.execute("DELETE FROM Accident WHERE Accident_ID = %s", (accident_id,))
            message = f"Accident {accident_id} deleted."
        db.commit()
        flash(message if cursor.rowcount else f"Accident {accident_id} was not found.", "ok" if cursor.rowcount else "error")
    except mysql.connector.Error as e:
        db.rollback()
        flash(f"Could not delete accident: {e.msg}", "error")
    finally:
        cursor.close()
    return redirect(back_url())


PAGE = """
<!doctype html>
<html>
<head>
<meta charset="utf-8">
<title>US Accident Map</title>
<script>
  window.ACCIDENTS = {{ data_json|safe }};
  window.SEVERITY_COLORS = {{ colors|tojson }};
  window.EDIT_URL = {{ edit_url|tojson }};
  window.DELETE_URL = {{ delete_url|tojson }};
  window.NEXT_PATH = {{ request.full_path|tojson }};
  window.TABLE_PAGE = {{ table_page }};
</script>
<style>
  :root { --navy: #1d3557; --blue: #457b9d; --teal: #2a9d8f; --red: #e63946; --bg: #f3f5f8; --line: #e3e7ee; --muted: #6b7684; }
  * { box-sizing: border-box }
  html, body { height: 100% }
  body { display: flex; flex-direction: column; margin: 0; font-family: system-ui, -apple-system, "Segoe UI", Roboto, sans-serif; background: var(--bg); color: #1f2933 }
  header { background: var(--navy); color: #fff; padding: 14px 28px; display: flex; align-items: center; gap: 16px }
  header h1 { font-size: 19px; margin: 0; font-weight: 650 }
  header .sub { color: #a8bbd4; font-size: 13px }
  header .spacer { flex: 1 }
  main { padding: 18px 24px 24px; flex: 1; min-height: 0; display: flex; flex-direction: column }
  .btn { border: 0; border-radius: 7px; padding: 9px 16px; font-size: 14px; font-weight: 550; cursor: pointer; text-decoration: none; display: inline-flex; align-items: center; gap: 6px; line-height: 1.2 }
  .btn-primary { background: var(--navy); color: #fff }
  .btn-add { background: var(--teal); color: #fff }
  .btn-light { background: #fff; color: var(--navy); border: 1px solid var(--line) }
  .btn-danger { background: #fff; color: var(--red); border: 1px solid #f3c4c8 }
  .btn-sm { padding: 5px 10px; font-size: 12.5px }
  .btn:hover { filter: brightness(0.95) }
  .card { background: #fff; border: 1px solid var(--line); border-radius: 12px; box-shadow: 0 1px 2px rgba(16,24,40,.04) }
  .toolbar { padding: 14px; display: flex; gap: 10px; align-items: center }
  .search { flex: 1; position: relative }
  .search input { width: 100%; padding: 10px 14px; border: 1px solid var(--line); border-radius: 8px; font-size: 15px }
  .search input:focus, .field input:focus, .field select:focus, .field textarea:focus { outline: 2px solid #a8c5e0; border-color: var(--blue) }
  .badge { background: var(--red); color: #fff; border-radius: 10px; font-size: 11px; padding: 1px 7px }
  .filters { display: none; border-top: 1px solid var(--line); padding: 16px 14px; gap: 16px 18px; grid-template-columns: repeat(7, minmax(0, 1fr)); align-items: end }
  .filters .span-2 { grid-column: span 2 }
  .filters .section { grid-column: 1 / -1; font-size: 12px; font-weight: 700; color: var(--navy); text-transform: uppercase; letter-spacing: .05em; margin-bottom: -6px }
  .filters .section.next { border-top: 1px solid var(--line); padding-top: 14px }
  .filters.open { display: grid }
  .field label { display: block; font-size: 12px; font-weight: 600; color: var(--muted); margin-bottom: 5px; text-transform: uppercase; letter-spacing: .03em }
  .field input, .field select, .field textarea { width: 100%; padding: 8px 10px; border: 1px solid var(--line); border-radius: 7px; font-size: 14px; background: #fff; font-family: inherit }
  .sev-group { display: flex; gap: 6px }
  .sev-group input { display: none }
  .sev-group label.pill { margin: 0; text-transform: none; letter-spacing: 0; font-size: 13px; color: #1f2933; border: 1px solid var(--line); border-radius: 7px; padding: 7px 11px; cursor: pointer; display: flex; align-items: center; gap: 6px; background: #fff }
  .sev-group input:checked + label.pill { border-color: var(--navy); background: #eef3f9; font-weight: 600 }
  .inf-group { display: grid; grid-template-columns: repeat(auto-fit, minmax(100px, max-content)); gap: 6px; width: 100% }
  .inf-group input { display: none }
  .inf-group label.pill { margin: 0; text-transform: none; letter-spacing: 0; font-size: 13px; color: #1f2933; border: 1px solid var(--line); border-radius: 7px; padding: 7px 11px; cursor: pointer; display: inline-flex; flex: 0 0 auto; align-items: center; white-space: nowrap; gap: 6px; background: #fff }
  .inf-group input:checked + label.pill { border-color: var(--navy); background: #eef3f9; font-weight: 600 }
  .dot { width: 10px; height: 10px; border-radius: 50%; display: inline-block; border: 1px solid rgba(0,0,0,.2) }
  .filter-actions { grid-column: 1 / -1; display: flex; gap: 8px; justify-content: flex-end }
  .chips { display: flex; flex-wrap: wrap; gap: 8px; margin: 12px 2px 0 }
  .chip { background: #e8eef6; color: var(--navy); border-radius: 16px; padding: 4px 6px 4px 12px; font-size: 13px; display: inline-flex; align-items: center; gap: 6px }
  .chip a { color: var(--navy); text-decoration: none; font-weight: 700; padding: 0 6px; border-radius: 10px }
  .chip a:hover { background: #d3deeb }
  .chip.clear { background: none; padding-left: 6px }
  .chip.clear a { font-weight: 500; text-decoration: underline }
  .flash { margin: 0 0 14px; padding: 11px 14px; border-radius: 8px; font-size: 14px }
  .flash.ok { background: #e3f4ea; color: #1b4332; border: 1px solid #b7e0c6 }
  .flash.error { background: #fdecee; color: #7f1d1d; border: 1px solid #f6c3c8 }
  .content { display: grid; grid-template-columns: minmax(0, 1.4fr) minmax(520px, 1fr); gap: 16px; margin-top: 16px; flex: 1; min-height: 480px }
  .map-card { overflow: hidden; position: relative; height: 100% }
  .map-card iframe { width: 100%; height: 100%; border: 0; display: block }
  .legend { position: absolute; right: 12px; bottom: 26px; background: rgba(255,255,255,.95); border: 1px solid var(--line); border-radius: 8px; padding: 8px 12px; font-size: 12.5px; display: flex; gap: 12px; z-index: 5 }
  .legend span { display: flex; align-items: center; gap: 5px }
  .results { display: flex; flex-direction: column; overflow: hidden; height: 100% }
  .results-head { display: flex; align-items: baseline; justify-content: space-between; gap: 12px; padding: 14px 18px; border-bottom: 1px solid var(--line) }
  .table-wrap { overflow-y: auto; flex: 1 }
  .results-head h2 { font-size: 16px; margin: 0 }
  .results-head .muted { color: var(--muted); font-size: 13px }
  table { width: 100%; border-collapse: collapse; font-size: 13.5px }
  th { text-align: left; font-size: 12px; text-transform: uppercase; letter-spacing: .03em; color: var(--muted); padding: 10px 12px; background: #fafbfc; border-bottom: 1px solid var(--line); position: sticky; top: 0; z-index: 1 }
  td { padding: 10px 12px; border-bottom: 1px solid #eef1f5; vertical-align: top }
  td.actions { display: flex; flex-direction: column; gap: 6px; align-items: stretch }
  td.actions .btn { justify-content: center }
  td.actions form .btn { width: 100% }
  @media (max-width: 1100px) { .filters { grid-template-columns: repeat(3, minmax(0, 1fr)) } html, body { height: auto } main { display: block } .content { grid-template-columns: 1fr } .map-card { height: 520px } .results { height: auto } .table-wrap { overflow: visible } }
  tr:hover td { background: #fafcff }
  tr.active td { background: #fff6e0 }
  tr.pinned td { border-bottom: 2px solid #f4a261 }
  a.locate { color: var(--navy); font-weight: 700; text-decoration: none; border-bottom: 1px dashed #9fb3c8; cursor: pointer }
  a.locate:hover { color: var(--blue); border-bottom-style: solid }
  td.desc { color: #3e4c59; font-size: 13px }
  td.nowrap { white-space: nowrap }
  td.loc { min-width: 150px }
  td.actions form { display: inline }
  .sev { display: inline-block; min-width: 26px; text-align: center; border-radius: 6px; padding: 2px 7px; font-weight: 700; font-size: 12.5px; color: #111 }
  .inf { display: inline-block; min-width: 26px; text-align: center; border-radius: 6px; padding: 2px 7px; font-weight: 700; font-size: 12.5px; color: #111 }
  .empty { padding: 40px; text-align: center; color: var(--muted) }
  .more { padding: 14px; text-align: center; color: var(--muted); font-size: 13px }
  .more .btn { margin-left: 8px }
  dialog { border: 0; border-radius: 14px; padding: 0; width: min(720px, 94vw); box-shadow: 0 20px 60px rgba(16,24,40,.3) }
  dialog::backdrop { background: rgba(16,24,40,.45) }
  .dialog-head { padding: 18px 22px; border-bottom: 1px solid var(--line); display: flex; justify-content: space-between; align-items: center }
  .dialog-head h2 { margin: 0; font-size: 17px }
  .dialog-head .x { background: none; border: 0; font-size: 22px; color: var(--muted); cursor: pointer; text-decoration: none; line-height: 1 }
  .dialog-body { padding: 18px 22px; display: grid; grid-template-columns: repeat(4, 1fr); gap: 14px }
  .span-2 { grid-column: span 2 }
  .span-4 { grid-column: 1 / -1 }
  .dialog-foot { padding: 14px 22px; border-top: 1px solid var(--line); display: flex; justify-content: space-between; gap: 8px; background: #fafbfc }
  .dialog-foot .right { display: flex; gap: 8px; margin-left: auto }
  .req { color: var(--red) }
</style>
</head>
<body>
<header>
  <div>
    <h1>US Accident Map</h1>
    <div class="sub">CS366 Group 2 &middot; US Accidents dataset</div>
  </div>
  <div class="spacer"></div>
  <button class="btn btn-add" type="button" onclick="document.getElementById('add-dialog').showModal()">+ Add accident</button>
</header>

<main>
  {% for category, message in get_flashed_messages(with_categories=true) %}
  <div class="flash {{ category }}">{{ message }}</div>
  {% endfor %}

  <form method="get" class="card" id="search-form">
    <div class="toolbar">
      <div class="search">
        <input name="q" value="{{ f.q }}" placeholder="Search by city, street, description or accident ID" autocomplete="off">
      </div>
      <button class="btn btn-light" type="button" onclick="toggleFilters()">
        Filters {% if filter_count %}<span class="badge">{{ filter_count }}</span>{% endif %}
      </button>
      <button class="btn btn-primary" type="submit">Search</button>
    </div>

    <div class="filters" id="filters">
      <div class="section">Accident</div>
      <div class="field span-2">
        <label>Severity</label>
        <div class="sev-group">
          {% for s in [1, 2, 3, 4] %}
          <input type="checkbox" name="severity" value="{{ s }}" id="sev{{ s }}" {{ 'checked' if s in f.severity }}>
          <label class="pill" for="sev{{ s }}"><span class="dot" style="background:{{ colors[s] }}"></span>{{ s }}</label>
          {% endfor %}
        </div>
      </div>
      <div class="field">
        <label>State</label>
        <select name="state">
          <option value="">Any</option>
          {% for s in options.states %}<option {{ 'selected' if f.state == s }}>{{ s }}</option>{% endfor %}
        </select>
      </div>
      <div class="field">
        <label>From</label>
        <input type="date" name="date_from" value="{{ f.date_from }}">
      </div>
      <div class="field">
        <label>To</label>
        <input type="date" name="date_to" value="{{ f.date_to }}">
      </div>
      <div class="field">
        <label>Weather</label>
        <select name="weather" {{ 'disabled' if not options.weather }}>
          <option value="">Any</option>
          {% for w in options.weather %}<option {{ 'selected' if f.weather == w }}>{{ w }}</option>{% endfor %}
        </select>
      </div>
      <div class="field">
        <label>Day / Night</label>
        <select name="daylight" {{ 'disabled' if not has_period }}>
          <option value="">Any</option>
          <option {{ 'selected' if f.daylight == 'Day' }}>Day</option>
          <option {{ 'selected' if f.daylight == 'Night' }}>Night</option>
        </select>
      </div>
      <div class="section next">Location</div>
      <div class="field">
        <label>Street</label>
        <input name="street" value="{{ f.street }}" placeholder="e.g. I-80">
      </div>
      <div class="field">
        <label>City</label>
        <input name="city" value="{{ f.city }}">
      </div>
      <div class="field">
        <label>County</label>
        <input name="county" value="{{ f.county }}">
      </div>
      <div class="field">
        <label>Zipcode</label>
        <input name="zipcode" value="{{ f.zipcode }}" maxlength="10">
      </div>
      <div class="field">
        <label>Near latitude</label>
        <input name="latitude" type="number" step="any" min="-90" max="90" value="{{ f.latitude }}">
      </div>
      <div class="field">
        <label>Near longitude</label>
        <input name="longitude" type="number" step="any" min="-180" max="180" value="{{ f.longitude }}">
      </div>
      <div class="field">
        <label>Within (miles)</label>
        <input name="radius" type="number" step="any" min="0.1" value="{{ f.radius }}" placeholder="5">
      </div>
      <div class="section next">Infrastructure</div>
      <div class="field">
        <label>Types</label>
        <div class="inf-group">
          {% for i in ['Traffic_Calming', 'Traffic_Signal', 'Roundabout', 'Give_Way', 'Junction', 'Crossing', 'Railway', 'Amenity', 'No_Exit', 'Station', 'Bump', 'Stop'] %}
          <input type="checkbox" name="infrastructure" value="{{ i }}" id="inf{{ i }}" {{ 'checked' if i in f.infrastructure }}>
          <label class="pill" for="inf{{ i }}">{{ i | replace("_", " ")}}</label>
          {% endfor %}
        </div>
      </div>
      <div class="filter-actions">
        <a class="btn btn-light" href="{{ url_for('index', q=f.q) if f.q else url_for('index') }}">Reset filters</a>
        <button class="btn btn-primary" type="submit">Apply filters</button>
      </div>
    </div>
  </form>

  {% if chips %}
  <div class="chips">
    {% for text, remove in chips %}
    <span class="chip">{{ text }}<a href="{{ remove }}" title="Remove">&times;</a></span>
    {% endfor %}
    <span class="chip clear"><a href="{{ url_for('index') }}">Clear all</a></span>
  </div>
  {% endif %}

  <div class="content">
  <div class="card map-card">
    <iframe srcdoc="{{ map_doc }}" title="Accident map"></iframe>
    <div class="legend">
      {% for s in [1, 2, 3, 4] %}<span><span class="dot" style="background:{{ colors[s] }}"></span>Severity {{ s }}</span>{% endfor %}
    </div>
  </div>

  <div class="card results">
    <div class="results-head">
      <h2>{{ "{:,}".format(total) }} accident{{ '' if total == 1 else 's' }}</h2>
      <span class="muted">
        {% if total > rows|length %}Showing the newest {{ "{:,}".format(rows|length) }} {% endif %}
      </span>
    </div>
    {% if rows %}
    <div class="table-wrap" id="table-wrap">
    <table>
      <thead><tr><th>Sev</th><th>Accident</th><th>Location</th><th>Description</th><th></th></tr></thead>
      <tbody id="result-rows"></tbody>
    </table>
    <div class="more" id="more"><button class="btn btn-light" type="button" onclick="renderMore()">Show more</button></div>
    </div>
    {% else %}
    <div class="empty">No accidents match your search. Try removing a filter.</div>
    {% endif %}
  </div>
  </div>
</main>

<dialog id="add-dialog">
  <form method="post" action="{{ url_for('add_accident') }}">
    <input type="hidden" name="next" value="{{ request.full_path }}">
    <div class="dialog-head">
      <h2>Add accident</h2>
      <button class="x" type="button" onclick="this.closest('dialog').close()">&times;</button>
    </div>
    <div class="dialog-body">
      <div class="field"><label>Severity <span class="req">*</span></label>
        <select name="severity" required autofocus>{% for s in [1, 2, 3, 4] %}<option {{ 'selected' if s == 2 }}>{{ s }}</option>{% endfor %}</select></div>
      <div class="field span-2"><label>Date and time <span class="req">*</span></label><input type="datetime-local" name="time" required></div>
      <div class="field"><label>Distance (mi)</label><input name="distance" type="number" step="0.01" min="0" placeholder="0.00"></div>
      <div class="field span-2"><label>Street</label><input name="street" placeholder="e.g. I-80 E"></div>
      <div class="field span-2"><label>City</label><input name="city"></div>
      <div class="field span-2"><label>County <span class="req">*</span></label><input name="county" required></div>
      <div class="field"><label>State <span class="req">*</span></label><input name="state" maxlength="2" placeholder="CA" required style="text-transform:uppercase"></div>
      <div class="field"><label>Zipcode</label><input name="zipcode" maxlength="10"></div>
      <div class="field span-2"><label>Latitude <span class="req">*</span></label><input name="latitude" type="number" step="any" min="-90" max="90" required></div>
      <div class="field span-2"><label>Longitude <span class="req">*</span></label><input name="longitude" type="number" step="any" min="-180" max="180" required></div>
      {% if options.sources %}
      <div class="field span-4"><label>Source</label>
        <select name="source"><option value="">Unknown</option>{% for s in options.sources %}<option value="{{ s.Source_ID }}">{{ s.Source_ID }} &middot; {{ s.Name }}</option>{% endfor %}</select></div>
      {% endif %}
      <div class="field span-4"><label>Description</label><textarea name="description" rows="3"></textarea></div>
    </div>
    <div class="dialog-foot">
      <div class="right">
        <button class="btn btn-light" type="button" onclick="this.closest('dialog').close()">Cancel</button>
        <button class="btn btn-add" type="submit">Save accident</button>
      </div>
    </div>
  </form>
</dialog>

{% if edit %}
<dialog id="edit-dialog">
  <form method="post" action="{{ url_for('edit_accident', accident_id=edit.Accident_ID) }}">
    <input type="hidden" name="next" value="{{ close_url }}">
    <div class="dialog-head">
      <h2>Edit accident {{ edit.Accident_ID }}</h2>
      <a class="x" href="{{ close_url }}">&times;</a>
    </div>
    <div class="dialog-body">
      <div class="field"><label>Severity</label>
        <select name="severity" autofocus>{% for s in [1, 2, 3, 4] %}<option {{ 'selected' if s == edit.Severity }}>{{ s }}</option>{% endfor %}</select></div>
      {% if edit.TimeInput is defined %}
      <div class="field span-2"><label>Date and time</label><input type="datetime-local" name="time" value="{{ edit.TimeInput }}"></div>
      {% endif %}
      {% if edit.Distance is defined %}
      <div class="field"><label>Distance (mi)</label><input name="distance" type="number" step="0.01" min="0" value="{{ edit.Distance if edit.Distance is not none else '' }}"></div>
      {% endif %}
      <div class="field span-4"><label>Street</label><input name="street" value="{{ edit.Street or '' }}"></div>
      <div class="field span-4"><label>Description</label><textarea name="description" rows="4">{{ edit.Description or '' }}</textarea></div>
      <div class="span-4" style="color:#6b7684;font-size:13px">{{ [edit.City, edit.County, edit.State]|select|join(', ') }} &middot; {{ edit.Latitude }}, {{ edit.Longitude }}</div>
    </div>
    <div class="dialog-foot">
      <button class="btn btn-danger" type="submit" form="edit-delete">Delete accident</button>
      <div class="right">
        <a class="btn btn-light" href="{{ close_url }}">Cancel</a>
        <button class="btn btn-primary" type="submit">Save changes</button>
      </div>
    </div>
  </form>
  <form id="edit-delete" method="post" action="{{ url_for('delete_accident', accident_id=edit.Accident_ID) }}" onsubmit="return confirm('Delete accident {{ edit.Accident_ID }}?')">
    <input type="hidden" name="next" value="{{ close_url }}">
  </form>
</dialog>
{% endif %}

<script>
  function toggleFilters() {
    document.getElementById("filters").classList.toggle("open");
  }
  const rowIndex = {};
  window.ACCIDENTS.forEach(function (d, i) { rowIndex[d[0]] = i; });
  let shown = 0;
  function esc(value) {
    return String(value == null ? "" : value).replace(/[&<>"']/g, function (c) {
      return {"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[c];
    });
  }
  function rowHtml(d) {
    const id = esc(d[0]);
    const color = window.SEVERITY_COLORS[d[3]] || "#ccc";
    const editUrl = esc(window.EDIT_URL.replace("__ID__", encodeURIComponent(d[0])));
    const deleteUrl = esc(window.DELETE_URL.replace("__ID__", encodeURIComponent(d[0])));
    return '<tr id="row-' + id + '">' +
      '<td><span class="sev" style="background:' + color + '">' + esc(d[3]) + '</span></td>' +
      '<td class="nowrap"><a class="locate" href="#" title="Show on map" data-id="' + id + '" onclick="return showOnMap(this.dataset.id)">' + id + '</a>' +
      '<br><span style="color:#6b7684">' + esc(d[4]) + '</span></td>' +
      '<td class="loc">' + esc(d[5]) + '<br><span style="color:#6b7684">' + esc(d[6]) + '</span></td>' +
      '<td class="desc">' + esc(d[7]) + (d[8] ? '<br><span style="color:#6b7684">' + esc(d[8]) + '</span>' : '') + '</td>' +
      '<td class="actions"><a class="btn btn-light btn-sm" href="' + editUrl + '">Edit</a>' +
      '<form method="post" action="' + deleteUrl + '" data-id="' + id + '" onsubmit="return confirmDelete(this)">' +
      '<input type="hidden" name="next" value="' + esc(window.NEXT_PATH) + '">' +
      '<button class="btn btn-danger btn-sm">Delete</button></form></td></tr>';
  }
  function confirmDelete(form) {
    return confirm("Delete accident " + form.dataset.id + "?");
  }
  function renderMore(target) {
    const body = document.getElementById("result-rows");
    if (!body) {
      return;
    }
    const end = Math.min(window.ACCIDENTS.length, Math.max(target || 0, shown + window.TABLE_PAGE));
    let html = "";
    for (let i = shown; i < end; i++) {
      const pinned = document.getElementById("row-" + window.ACCIDENTS[i][0]);
      if (pinned) {
        pinned.remove();
      }
      html += rowHtml(window.ACCIDENTS[i]);
    }
    body.insertAdjacentHTML("beforeend", html);
    shown = end;
    const more = document.getElementById("more");
    if (shown >= window.ACCIDENTS.length) {
      more.innerHTML = "All " + window.ACCIDENTS.length.toLocaleString() + " shown";
    } else {
      more.firstChild.textContent = shown.toLocaleString() + " of " + window.ACCIDENTS.length.toLocaleString() + " in the list";
    }
  }
  function highlightRow(id, scroll) {
    const index = rowIndex[id];
    if (index !== undefined && index >= shown) {
      if (index < shown + 500) {
        renderMore(index + 1);
      } else if (!document.getElementById("row-" + id)) {
        document.querySelectorAll("tr.pinned").forEach(function (row) { row.remove(); });
        const body = document.getElementById("result-rows");
        body.insertAdjacentHTML("afterbegin", rowHtml(window.ACCIDENTS[index]));
        body.firstElementChild.classList.add("pinned");
      }
    }
    document.querySelectorAll("tr.active").forEach(function (row) { row.classList.remove("active"); });
    const row = document.getElementById("row-" + id);
    if (row) {
      row.classList.add("active");
      if (scroll) {
        row.scrollIntoView({block: "center", behavior: "smooth"});
      }
    }
  }
  function showOnMap(id) {
    const frame = document.querySelector(".map-card iframe");
    if (frame.contentWindow.focusAccident && frame.contentWindow.focusAccident(id)) {
      highlightRow(id, false);
    }
    return false;
  }
  const tableWrap = document.getElementById("table-wrap");
  if (tableWrap) {
    document.getElementById("more").insertBefore(document.createTextNode(""), document.getElementById("more").firstChild);
    renderMore();
    tableWrap.addEventListener("scroll", function () {
      if (tableWrap.scrollTop + tableWrap.clientHeight > tableWrap.scrollHeight - 400 && shown < window.ACCIDENTS.length) {
        renderMore();
      }
    });
  }
  {% if edit %}
  const editDialog = document.getElementById("edit-dialog");
  editDialog.showModal();
  editDialog.addEventListener("cancel", function () { window.location = "{{ close_url }}"; });
  {% endif %}
  {% if edit_missing %}
  history.replaceState(null, "", "{{ close_url }}");
  {% endif %}
</script>
</body>
</html>
"""


@app.route("/")
def index():
    schema = load_schema()
    options = load_options()
    filters = read_filters(request.args)
    rows, total = search_accidents(filters)

    edit = None
    edit_missing = False
    edit_id = request.args.get("edit")
    if edit_id:
        edit = load_accident(edit_id)
        if edit is None:
            flash(f"Accident {edit_id} was not found.", "error")
            edit_missing = True

    filter_count = count_filters(filters)
    if (filters["latitude"] or filters["longitude"]) and not near_point(filters):
        flash("Enter both a latitude and a longitude to search near a point.", "error")

    return render_template_string(
        PAGE,
        f=filters,
        rows=rows,
        total=total,
        data_json=accident_data(rows),
        edit_url=page_url(edit="__ID__"),
        delete_url=url_for("delete_accident", accident_id="__ID__"),
        table_page=TABLE_PAGE,
        map_doc=build_map(rows),
        chips=active_chips(filters),
        filter_count=filter_count,
        options=options,
        has_period=schema["period"],
        colors=SEVERITY_COLORS,
        edit=edit,
        edit_missing=edit_missing,
        close_url=page_url(edit=None),
        page_url=page_url,
    )


def main():
    app.run(debug=True)


if __name__ == "__main__":
    main()