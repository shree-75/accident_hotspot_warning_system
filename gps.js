let ph_no = document.getElementById("ph_no").value;
let map, userMarker;
let clustersData = [];
let clusterCircles = [];

const statusEl = document.getElementById("location-status");
const latEl = document.getElementById("lat");
const lngEl = document.getElementById("lng");
const dangerBox = document.getElementById("dangerBox");

// ---------------- VOICE CONTROL ----------------
let voiceEnabled = false;
let lastSpokenSeverity = null;
let lastSpokenTime = 0;

function enableVoice() {
    const msg = new SpeechSynthesisUtterance("Voice alerts activated");
    msg.lang = "en-IN";
    window.speechSynthesis.speak(msg);
    voiceEnabled = true;

    const btn = document.getElementById("voiceBtn");
    if (btn) btn.innerText = "🔊 Voice ON";
}

function stopVoice() {
    window.speechSynthesis.cancel();
    voiceEnabled = false;

    const btn = document.getElementById("voiceBtn");
    if (btn) btn.innerText = "🔇 Voice OFF";
}

function speakWarning(severity) {
    if (!voiceEnabled) return;

    const now = Date.now();
    if (severity === lastSpokenSeverity && (now - lastSpokenTime) < 15000) {
        return;
    }

    let text = "";
    if (severity === 1) {
        text = "Warning. High accident risk zone ahead. Reduce speed immediately.";
    } else if (severity === 2) {
        text = "Caution. Moderate accident risk area. Drive carefully.";
    } else {
        return; // ❌ no voice for safe zone
    }

    const speech = new SpeechSynthesisUtterance(text);
    speech.lang = "en-IN";
    speech.rate = severity === 3 ? 0.85 : 1;

    window.speechSynthesis.cancel();
    window.speechSynthesis.speak(speech);

    lastSpokenSeverity = severity;
    lastSpokenTime = now;
}

// ---------------- POPUP CONTROL ----------------
function openModal(){
    document.getElementById("profilePopup").style.display = "flex";
}
function closeModal(){
    document.getElementById("profilePopup").style.display = "none";
}

// ---------------- UI ----------------
function setDanger(msg, type){
    dangerBox.innerText = msg;
    dangerBox.className = "warn " + type;
}

// ---------------- DISTANCE ----------------
function distanceMeters(lat1, lon1, lat2, lon2){
    const R = 6371e3;
    const toRad = d => d * Math.PI / 180;

    let p1 = toRad(lat1);
    let p2 = toRad(lat2);
    let dp = toRad(lat2 - lat1);
    let dl = toRad(lon2 - lon1);

    let a = Math.sin(dp/2)**2 +
            Math.cos(p1)*Math.cos(p2)*Math.sin(dl/2)**2;
    let c = 2 * Math.atan2(Math.sqrt(a), Math.sqrt(1-a));
    return R * c;
}

// ---------------- MAP ----------------
function initMap(){
    map = new google.maps.Map(document.getElementById("map"), {
        center:{lat:16.3067,lng:80.4365},
        zoom:14
    });

    userMarker = new google.maps.Marker({
        map:map,
        animation:google.maps.Animation.DROP,
        title:"Your live location"
    });

    fetch("/generate_clusters", { method:"POST" })
        .then(() => loadClusters());
}

// ---------------- CLUSTERS ----------------
function loadClusters(){
    fetch("/clusters")
    .then(res => res.json())
    .then(data => {
        clustersData = data;
        drawClusters();
    });
}

function drawClusters(){
    clusterCircles.forEach(c => c.setMap(null));
    clusterCircles = [];

    clustersData.forEach(c => {
        let color = c.severity === 3 ? "#ef4444" :
                    c.severity === 2 ? "#fb923c" :
                                       "#22c55e";

        let circle = new google.maps.Circle({
            map: map,
            center:{lat:c.latitude, lng:c.longitude},
            radius: 60 + c.points_count * 4,
            fillColor: color,
            fillOpacity: 0.35,
            strokeColor: color,
            strokeOpacity: 0.9,
            strokeWeight: 1
        });

        clusterCircles.push(circle);
    });
}

// ---------------- GPS ----------------
if ("geolocation" in navigator){
    statusEl.textContent = "Requesting GPS permission...";

    navigator.geolocation.watchPosition(
        pos => {
            let lat = pos.coords.latitude;
            let lng = pos.coords.longitude;

            latEl.textContent = lat.toFixed(6);
            lngEl.textContent = lng.toFixed(6);
            statusEl.textContent = "Location updated ✔";

            userMarker.setPosition({lat,lng});
            map.panTo({lat,lng});

            fetch("/save_location", {
                method:"POST",
                headers:{"Content-Type":"application/json"},
                body:JSON.stringify({
                    ph_no: ph_no,
                    latitude: lat,
                    longitude: lng
                })
            });

            if (clustersData.length === 0){
                setDanger("No danger zones yet.", "safe");
                return;
            }

            let closest = Infinity;
            let severity = 1;

            clustersData.forEach(c => {
                let d = distanceMeters(lat, lng, c.latitude, c.longitude);
                if (d < closest){
                    closest = d;
                    severity = c.severity;
                }
            });

            if (closest < 80 && severity === 3){
                setDanger("🚨 HIGH ACCIDENT ZONE AHEAD!", "danger");
                speakWarning(3);
            }
            else if (closest < 120 && severity === 2){
                setDanger("⚠ MEDIUM RISK AREA", "medium");
                speakWarning(2);
            }
            else {
                setDanger("✔ Safe Zone", "safe");
                speakWarning(1);
            }
        },
        () => {
            statusEl.textContent = "GPS error. Enable location.";
            statusEl.style.color = "red";
        },
        { enableHighAccuracy:true, maximumAge:2000, timeout:5000 }
    );
}
