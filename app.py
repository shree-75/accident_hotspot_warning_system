import mysql.connector
from flask import Flask, render_template, request, redirect, session, jsonify
import random

# ---------------- DB CONNECTION -----------------
connection_object = mysql.connector.connect(
    host="localhost",
    user="root",
    password="msdhoni7",
    database="temperary"
)

app = Flask(__name__)
app.secret_key = "secret123"


# ---------------- DB TABLE CREATION -----------------
cursor = connection_object.cursor()

# USERS TABLE
cursor.execute("""
CREATE TABLE IF NOT EXISTS users (
    ph_no VARCHAR(20) PRIMARY KEY,
    psw VARCHAR(50),
    gender VARCHAR(20),
    age INT
)
""")

# LIVE USER LOCATIONS
cursor.execute("""
CREATE TABLE IF NOT EXISTS locations (
    id INT AUTO_INCREMENT PRIMARY KEY,
    ph_no VARCHAR(20),
    latitude DOUBLE,
    longitude DOUBLE,
    timestamp DATETIME DEFAULT CURRENT_TIMESTAMP
)
""")

# RAW ACCIDENT POINTS
cursor.execute("""
CREATE TABLE IF NOT EXISTS accidents (
    id INT AUTO_INCREMENT PRIMARY KEY,
    ph_no VARCHAR(20),
    latitude DOUBLE,
    longitude DOUBLE,
    count INT,
    timestamp DATETIME DEFAULT CURRENT_TIMESTAMP
)
""")

# K-MEANS CLUSTERED DANGER ZONES
cursor.execute("""
CREATE TABLE IF NOT EXISTS danger_clusters (
    id INT AUTO_INCREMENT PRIMARY KEY,
    ph_no VARCHAR(20),
    center_lat DOUBLE,
    center_lng DOUBLE,
    points_count INT,
    severity INT,    -- 1 = low, 2 = medium, 3 = high
    timestamp DATETIME DEFAULT CURRENT_TIMESTAMP
)
""")

connection_object.commit()


# ---------------- HELPER FUNCTIONS -----------------
def get_user_profile(ph_no):
    cur = connection_object.cursor()
    cur.execute("SELECT ph_no, gender, age FROM users WHERE ph_no=%s", (ph_no,))
    row = cur.fetchone()
    if row:
        return {"ph_no": row[0], "gender": row[1], "age": row[2]}
    return {"ph_no": ph_no, "gender": "Unknown", "age": None}


def get_last_location(ph_no):
    """Fetch last saved location for this user; if none, return default."""
    cur = connection_object.cursor()
    cur.execute("""
        SELECT latitude, longitude FROM locations
        WHERE ph_no=%s ORDER BY timestamp DESC LIMIT 1
    """, (ph_no,))
    row = cur.fetchone()
    if row:
        return row[0], row[1]
    # default (Vijayawada-ish)
    return 16.3067, 80.4365


def kmeans_clusters(points, k=4, iterations=10):
    """
    Simple K-Means on (lat, lng) points.
    points = [(lat, lng, count), ...]
    Returns: [{"lat": ..., "lng": ..., "points_count": ..., "severity": ...}, ...]
    """
    if not points:
        return []

    # init centers: choose k random points
    centers = random.sample(points, min(k, len(points)))
    centers = [(p[0], p[1]) for p in centers]  # (lat, lng)

    for _ in range(iterations):
        # assign points to nearest center
        clusters = [[] for __ in centers]
        for lat, lng, cnt in points:
            distances = []
            for c_lat, c_lng in centers:
                d = (lat - c_lat) ** 2 + (lng - c_lng) ** 2
                distances.append(d)
            idx = distances.index(min(distances))
            clusters[idx].append((lat, lng, cnt))

        # recompute centers
        new_centers = []
        for cluster in clusters:
            if not cluster:
                # if no points, keep old center
                new_centers.append(centers[len(new_centers)])
            else:
                avg_lat = sum(p[0] for p in cluster) / len(cluster)
                avg_lng = sum(p[1] for p in cluster) / len(cluster)
                new_centers.append((avg_lat, avg_lng))
        centers = new_centers

    # prepare result with severity based on points_count
    result = []
    for idx, c in enumerate(centers):
        cluster_points = []
        for lat, lng, cnt in points:
            distances = [(lat - cc[0]) ** 2 + (lng - cc[1]) ** 2 for cc in centers]
            nearest = distances.index(min(distances))
            if nearest == idx:
                cluster_points.append((lat, lng, cnt))

        if not cluster_points:
            continue

        total_count = sum(p[2] for p in cluster_points)

        # severity by total accident count
        if total_count >= 30:
            sev = 3  # high
        elif total_count >= 15:
            sev = 2  # medium
        else:
            sev = 1  # low

        result.append({
            "lat": c[0],
            "lng": c[1],
            "points_count": total_count,
            "severity": sev
        })

    return result


# ---------------- ROUTES -----------------
@app.route("/")
def home():
    return redirect("/login")


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        ph_no = request.form["ph_no"]
        password = request.form["password"]

        cursor.execute("SELECT * FROM users WHERE ph_no=%s AND psw=%s", (ph_no, password))
        data = cursor.fetchone()

        if data:
            session["ph_no"] = ph_no
            return redirect("/dashboard")
        else:
            return render_template("login.html", error="Invalid phone or password")

    return render_template("login.html")


@app.route("/create", methods=["GET", "POST"])
def create():
    if request.method == "POST":
        ph_no = request.form["ph_no"]
        password = request.form["password"]
        gender = request.form["gender"]
        age = int(request.form["age"])

        try:
            cursor.execute(
                "INSERT INTO users (ph_no, psw, gender, age) VALUES (%s,%s,%s,%s)",
                (ph_no, password, gender, age)
            )
            connection_object.commit()
            return redirect("/login")
        except:
            return render_template("create.html", msg="Account already exists!")

    return render_template("create.html")


@app.route("/restore", methods=["GET", "POST"])
def restore():
    password = None
    if request.method == "POST":
        ph_no = request.form["ph_no"]
        cursor.execute("SELECT psw FROM users WHERE ph_no=%s", (ph_no,))
        data = cursor.fetchone()
        if data:
            password = data[0]
        else:
            password = "No account with this number"
    return render_template("restore.html", password=password)


@app.route("/dashboard")
def dashboard():
    if "ph_no" not in session:
        return redirect("/login")
    profile = get_user_profile(session["ph_no"])
    return render_template("dashboard.html", profile=profile)


@app.route("/logout")
def logout():
    session.clear()
    return redirect("/login")


# ---- save live GPS location from JS ----
@app.route("/save_location", methods=["POST"])
def save_location():
    data = request.json
    ph_no = data["ph_no"]
    lat = data["latitude"]
    lng = data["longitude"]

    cursor.execute(
        "INSERT INTO locations (ph_no, latitude, longitude) VALUES (%s,%s,%s)",
        (ph_no, lat, lng)
    )
    connection_object.commit()

    return jsonify({"status": "saved"})


# ---- generate dummy accidents & K-Means clusters ----
@app.route("/generate_clusters", methods=["POST"])
def generate_clusters():
    if "ph_no" not in session:
        return jsonify({"status": "no_user"})

    ph_no = session["ph_no"]
    center_lat, center_lng = get_last_location(ph_no)

    # clear previous accidents + clusters for this user
    cursor.execute("DELETE FROM accidents WHERE ph_no=%s", (ph_no,))
    cursor.execute("DELETE FROM danger_clusters WHERE ph_no=%s", (ph_no,))
    connection_object.commit()

    # generate dummy accident points
    points = []
    for _ in range(80):
        d_lat = random.uniform(-0.008, 0.008)
        d_lng = random.uniform(-0.008, 0.008)
        lat = center_lat + d_lat
        lng = center_lng + d_lng
        count = random.randint(1, 10)

        cursor.execute(
            "INSERT INTO accidents (ph_no, latitude, longitude, count) VALUES (%s,%s,%s,%s)",
            (ph_no, lat, lng, count)
        )
        points.append((lat, lng, count))

    connection_object.commit()

    # run K-Means
    clusters = kmeans_clusters(points, k=4, iterations=10)

    # store clusters
    for c in clusters:
        cursor.execute("""
            INSERT INTO danger_clusters (ph_no, center_lat, center_lng, points_count, severity)
            VALUES (%s,%s,%s,%s,%s)
        """, (ph_no, c["lat"], c["lng"], c["points_count"], c["severity"]))
    connection_object.commit()

    return jsonify({"status": "ok", "clusters": len(clusters)})


# ---- get clusters for current user ----
@app.route("/clusters")
def get_clusters():
    if "ph_no" not in session:
        return jsonify([])

    ph_no = session["ph_no"]
    cur = connection_object.cursor(dictionary=True)
    cur.execute("""
        SELECT center_lat AS latitude,
               center_lng AS longitude,
               points_count,
               severity
        FROM danger_clusters
        WHERE ph_no=%s
    """, (ph_no,))
    rows = cur.fetchall()
    return jsonify(rows)


if __name__ == "__main__":
    app.run(debug=True)