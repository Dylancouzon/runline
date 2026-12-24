"use strict";
const $ = (x) => document.getElementById(x),
  tau = 2 * Math.PI,
  sin = Math.sin,
  cos = Math.cos,
  acid = "#dcff49";
const curve = (n, f) =>
  Array.from({ length: n + 1 }, (_, i) => f((i * tau) / n, i));
const shapes = {
  Heart: curve(120, (t) => [
    16 * sin(t) ** 3,
    -13 * cos(t) + 5 * cos(2 * t) + 2 * cos(3 * t) + cos(4 * t),
  ]),
  Bolt: [
    [54, 0],
    [15, 58],
    [46, 58],
    [33, 100],
    [87, 38],
    [54, 38],
    [70, 0],
    [54, 0],
  ],
  Star: curve(10, (t, i) => [
    sin(t) * (i % 2 ? 0.46 : 1),
    -cos(t) * (i % 2 ? 0.46 : 1),
  ]),
  Ghost: [
    [0, 94],
    [0, 40],
    ...curve(50, (t) => [40 - 40 * cos(t / 2), 40 - 40 * sin(t / 2)]),
    [80, 94],
    [60, 75],
    [40, 94],
    [20, 75],
    [0, 94],
  ],
  Infinity: curve(120, (t) => [cos(t), 0.53 * sin(2 * t)]),
  Mountain: [
    [0, 80],
    [32, 24],
    [44, 45],
    [66, 6],
    [105, 80],
    [0, 80],
  ],
};
let line = [],
  drawing = false,
  seq = 0,
  result,
  item,
  stats,
  scene,
  zoom = 1,
  dx = 0,
  dy = 0,
  progress = 1,
  frame,
  drag;
function city(c) {
  return c.replace(/([a-z])([A-Z])/g, "$1 $2");
}
function fit(p, w, h, pad) {
  const u = p.map((a) => a[0]),
    v = p.map((a) => a[1]),
    x = Math.min(...u),
    y = Math.min(...v),
    a = Math.max(...u) - x,
    b = Math.max(...v) - y,
    k = Math.min(
      (w - pad * 2) / Math.max(a, 0.001),
      (h - pad * 2) / Math.max(b, 0.001),
    );
  return p.map(([i, j]) => [
    (i - x - a / 2) * k + w / 2,
    (j - y - b / 2) * k + h / 2,
  ]);
}
function icon(p) {
  return (
    '<svg viewBox="0 0 60 44" aria-hidden="true"><polyline stroke="currentColor" stroke-width="3" stroke-linejoin="round" stroke-linecap="round" fill="none" points="' +
    fit(p, 60, 44, 4).join(" ") +
    '"/></svg>'
  );
}
function canvas(id) {
  const el = $(id),
    d = Math.min(2, devicePixelRatio),
    w = el.clientWidth,
    h = el.clientHeight;
  el.width = w * d;
  el.height = h * d;
  const g = el.getContext("2d", { willReadFrequently: true });
  g.scale(d, d);
  g.lineCap = g.lineJoin = "round";
  return { g, w, h };
}
function stroke(g, p, color, width) {
  if (!p.length) return;
  g.beginPath();
  p.forEach(([x, y]) => g.lineTo(x, y));
  g.strokeStyle = color;
  g.lineWidth = width;
  g.stroke();
}
function sketch() {
  ink.setAttribute(
    "viewBox",
    "0 0 " + ink.clientWidth + " " + ink.clientHeight,
  );
  ink.innerHTML = line.length
    ? '<polyline points="' +
      line.join(" ") +
      '" fill="none" stroke="#142824" stroke-width="5" stroke-linecap="round" stroke-linejoin="round"/>'
    : '<text x="50%" y="50%" text-anchor="middle" fill="#5c695e">Draw here</text>';
}
function choose(k) {
  line = fit(shapes[k], $("ink").clientWidth, $("ink").clientHeight, 13);
  active(k);
  sketch();
  search();
}
function active(k) {
  for (let b of $("tools").children)
    b.classList.toggle("active", b.title === k);
}
for (const [k, p] of Object.entries(shapes)) {
  let b = document.createElement("button");
  b.title = k;
  b.ariaLabel = k;
  b.innerHTML = icon(p);
  b.onclick = () => choose(k);
  $("tools").append(b);
}
const ink = $("ink");
ink.onpointerdown = (e) => {
  if (!e.isPrimary) return;
  seq++;
  resetMap();
  drawing = true;
  ink.setPointerCapture(e.pointerId);
  line = [[e.offsetX, e.offsetY]];
  active();
  sketch();
  $("note").textContent = "Lift to search the street maps.";
};
ink.onpointermove = (e) => {
  if (!drawing || !e.isPrimary) return;
  const [x, y] = line.at(-1);
  if (Math.hypot(e.offsetX - x, e.offsetY - y) > 1.8 && line.length < 2400) {
    line.push([
      Math.max(0, Math.min(ink.clientWidth, e.offsetX)),
      Math.max(0, Math.min(ink.clientHeight, e.offsetY)),
    ]);
    sketch();
  }
};
ink.onpointerup = (e) => {
  if (drawing && e.isPrimary) {
    drawing = false;
    search(matchMedia("(max-width:900px)").matches);
  }
};
ink.onpointercancel = () => {
  drawing = false;
  clearAll();
};
function clearAll() {
  seq++;
  line = [];
  active();
  sketch();
  resetMap();
  $("note").textContent = "Draw a new line or pick a shape.";
}
function resetMap() {
  activeRequest?.abort();
  finished();
  $("perf").hidden = true;
  hideCity();
  $("replay").disabled = true;
  $("cityview").disabled = true;
  $("trace").hidden = true;
  preview = [];
  loadId++;
  cancelAnimationFrame(frame);
  scene = null;
  item = null;
  result = null;
  $("map").width = 1;
  for (let id of ["list", "where", "street", "tag", "scale", "timing"])
    $(id).textContent = "";
  $("save").disabled = $("poster").disabled = true;
}
$("clear").onclick = clearAll;
$("city").onchange = $("distance").onchange = () => search();
$("go").onclick = () => search(true);
async function get(url, body, retries = 2) {
  let r = await fetch(
    url,
    body
      ? {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(body),
        }
      : {},
  );
  if (retries && [429, 502, 503, 504].includes(r.status)) {
    await new Promise((done) => setTimeout(done, 850 + Math.random() * 550));
    return get(url, body, retries - 1);
  }
  if (!r.ok) throw Error("Request failed " + r.status);
  return r.json();
}
let activeRequest, clock;
function duration(ms) {
  if (!Number.isFinite(ms) || ms < 0) return "—";
  return ms >= 1000
    ? (ms / 1000).toFixed(2) + " s"
    : Number(ms.toFixed(2)) + " ms";
}
// Only per-city response times come from Qdrant. Batch elapsed includes app work.
function showEngine(rows, count) {
  const times = rows.map((r) => r.ms).sort((a, b) => a - b);
  const valid =
    count > 0 &&
    times.length === count &&
    times.every((t) => Number.isFinite(t) && t >= 0);
  const mid = Math.floor(count / 2);
  const median = valid
    ? (times[mid] + times[Math.floor((count - 1) / 2)]) / 2
    : null;
  $("qlabel").textContent = count > 1 ? "Qdrant median" : "Qdrant";
  $("qtime").textContent = duration(median);
  return valid ? "✓ " + $("qlabel").textContent + " · " + duration(median) : "";
}
function loading(stage, detail, completed = 0, count = 1) {
  $("loader").hidden = false;
  $("stage").textContent = stage;
  $("activity").textContent = detail;
  $("fill").style.width = (100 * completed) / count + "%";
}
function finished() {
  clearInterval(clock);
  $("retrieved").textContent = "";
  $("fill").style.width = "100%";
  $("loader").hidden = true;
}
async function liveSearch(body, signal) {
  let started, response;
  for (let attempt = 0; attempt < 3; attempt++) {
    signal.throwIfAborted();
    started = performance.now();
    clearInterval(clock);
    clock = setInterval(() => {
      $("htime").textContent = duration(
        Math.round(performance.now() - started),
      );
    }, 50);
    response = await fetch("/draw", {
      method: "POST",
      signal,
      headers: {
        "Content-Type": "application/json",
        Accept: "text/event-stream",
      },
      body: JSON.stringify(body),
    });
    if (![429, 502, 503, 504].includes(response.status) || attempt === 2) break;
    clearInterval(clock);
    loading("Waiting for a search slot", "Retrying shortly…");
    await new Promise((resolve) =>
      setTimeout(resolve, 900 + Math.random() * 500),
    );
  }
  if (!response.ok) throw Error(response.status);
  const complete = (data) => ({
    ...data,
    http: Math.round(performance.now() - started),
  });
  if (!response.headers.get("content-type")?.includes("text/event-stream"))
    return complete(await response.json());
  let pending = "",
    total = 1,
    found = 0,
    planned = 0,
    result;
  const engineRows = [];
  const decoder = new TextDecoder();
  const reader = response.body.getReader();
  while (true) {
    const { done, value: chunk } = await reader.read();
    if (done) break;
    signal.throwIfAborted();
    pending += decoder.decode(chunk, { stream: true });
    let lines = pending.split("\n");
    pending = lines.pop();
    for (const line of lines) {
      if (!line.startsWith("data: ")) continue;
      const e = JSON.parse(line.slice(6));
      switch (e.kind) {
        case "start":
          total = e.cities.length;
          loading(
            "Searching with Qdrant",
            "0 / " + total + " searches complete",
            1,
            2 * total + 3,
          );
          break;
        case "city":
          engineRows.push(e);
          found++;
          loading(
            "Searching with Qdrant",
            found +
              " / " +
              total +
              " · " +
              city(e.city) +
              " · " +
              duration(e.ms),
            1 + found,
            2 * total + 3,
          );
          break;
        case "search":
          $("retrieved").textContent = showEngine(engineRows, total);
          loading(
            "Connecting streets",
            "Checking street connections…",
            1 + total,
            2 * total + 3,
          );
          break;
        case "planned":
          planned++;
          loading(
            "Connecting streets",
            planned + " / " + total + " · " + e.checked + " placements checked",
            1 + total + planned,
            2 * total + 3,
          );
          break;
        case "done":
          result = e.result;
          break;
        case "error":
          throw Error("Routing failed");
      }
    }
  }
  if (!result) throw Error("Incomplete response");
  return complete(result);
}

async function search(scroll = false) {
  const ticket = ++seq;
  resetMap();
  if (line.length < 2) {
    $("note").textContent = "Draw a longer line first.";
    return;
  }
  $("note").textContent = "";
  activeRequest = new AbortController();
  loading("Sending sketch", "Waiting for the server…");
  $("qlabel").textContent = $("city").value ? "Qdrant" : "Qdrant median";
  $("perf").hidden = false;
  for (const id of ["qtime", "rtime", "htime"]) $(id).textContent = "…";
  if (scroll) $("world").scrollIntoView({ behavior: "smooth" });
  $("tag").textContent = "MATCHING STREETS";
  try {
    let data = await liveSearch(
      {
        points: line,
        city: $("city").value,
        target: +$("distance").value,
      },
      activeRequest.signal,
    );
    if (ticket !== seq) return;
    clearInterval(clock);
    showTrace(data);
    if (!data.options.length) {
      finished();
      $("note").textContent =
        "No connected route. Try a simpler shape or any distance.";
      $("tag").textContent = "NO ROUTE";
      return;
    }
    result = data;
    data.options.forEach((m, i) => {
      let b = document.createElement("button");
      b.innerHTML =
        icon(m.line) +
        (m.meters / 1000).toFixed(2) +
        " km<small>" +
        city(m.city) +
        "</small>";
      b.onclick = () => select(i);
      $("list").append(b);
    });

    select(0);
  } catch (e) {
    if (ticket === seq) {
      finished();
      $("perf").hidden = true;
      $("tag").textContent = "SEARCH UNAVAILABLE";
      $("note").textContent = "Search unavailable. Try again in a moment.";
    }
  }
}
async function select(i) {
  const keepCity = !$("overview").hidden;
  cancelAnimationFrame(frame);
  const id = ++loadId,
    started = performance.now();
  const m = (item = result.options[i]);
  preview = [];
  progress = 0;
  $("map").width = 1;
  $("cityview").disabled = false;
  $("replay").disabled = true;
  scene = null;
  $("poster").disabled = true;
  zoom = 1;
  dx = dy = 0;
  Array.from($("list").children).forEach((b, j) =>
    b.classList.toggle("active", j === i),
  );
  $("tag").textContent =
    "ROUTE 0" + (i + 1) + "  /  " + (m.meters / 1000).toFixed(2) + " KM";
  if (result.target) {
    const delta = m.meters - result.target;
    $("tag").textContent =
      (m.meters / 1000).toFixed(2) +
      " KM  ·  " +
      (delta === 0
        ? "ON TARGET"
        : Math.abs(delta) + " M " + (delta > 0 ? "OVER" : "UNDER"));
  }
  $("where").textContent = city(m.city);
  $("street").textContent = m.streets.slice(0, 2).join("  ·  ");
  $("save").disabled = false;
  if (keepCity) showCity();
  const full = get(
    "/scene/" + m.city + "/" + m.center.join("/") + "/" + m.width,
  ).then((s) => {
    if (id !== loadId) return;
    scene = s;
    $("poster").disabled = false;
  });
  const quick = streetTiles(m).then((tiles) => {
    if (id === loadId) preview = tiles;
  });
  $("network").textContent = "Loading streets…";
  const steps = 2 * (result.queries?.length || 1) + 3;
  loading(
    "Loading street map",
    city(m.city) + " · " + (m.meters / 1000).toFixed(2) + " km",
    steps - 1,
    steps,
  );
  try {
    await Promise.any([quick, full]);
    if (id !== loadId) return;
    finished();
    $("replay").disabled = false;
    $("network").textContent =
      "Street map ready · " + duration(Math.round(performance.now() - started));
    animate();
    full
      .then(() => {
        if (id === loadId) render();
      })
      .catch(() => {});
  } catch {
    if (id === loadId) {
      finished();
      $("network").textContent = "Street map unavailable";
      $("note").textContent = "Street map unavailable. Try city view.";
      showCity();
    }
  }
}
let preview = [],
  loadId = 0,
  worldMap,
  routeLayer;
const tileCache = new Map();
async function streetTiles(m) {
  if (m.width > 4200) throw Error("Large viewport");
  const [x, y] = m.center,
    tasks = [],
    r = m.width * 0.85;
  for (let i = 0; i < 7; i++)
    for (let j = 0; j < 7; j++) {
      const a = i * 3000 - 10500,
        b = j * 3000 - 10500;
      if (a > x + r || b > y + r || a + 3000 < x - r || b + 3000 < y - r)
        continue;
      let key = "/maps/" + m.city + "/" + i + "-" + j + ".png";
      if (!tileCache.has(key)) {
        let img = new Image();
        img.src = key;
        tileCache.set(
          key,
          img
            .decode()
            .then(() => [img, a, b])
            .catch((e) => {
              tileCache.delete(key);
              throw e;
            }),
        );
        if (tileCache.size > 14)
          tileCache.delete(tileCache.keys().next().value);
      }
      tasks.push(tileCache.get(key));
    }
  if (!tasks.length) throw Error("Outside preview");
  return Promise.all(tasks);
}
function showTrace(d) {
  const rows = d.queries || [],
    n = rows.length;
  $("note").textContent = "";
  $("trace").hidden = false;
  showEngine(rows, n);
  $("rtime").textContent = duration(d.routing_ms);
  $("htime").textContent = duration(d.http);
  $("summary").textContent =
    "Qdrant search log · " + n + (n === 1 ? " query" : " parallel queries");
  $("network").textContent = "";
  $("entries").replaceChildren();
  const max = Math.max(1, ...rows.map((v) => v.ms));
  for (let v of rows) {
    let row = document.createElement("div");
    row.innerHTML = "<span></span><div><i></i></div><strong></strong>";
    row.firstChild.textContent = city(v.city);
    row.querySelector("i").style.width = (100 * v.ms) / max + "%";
    row.lastChild.textContent = duration(v.ms);
    row.title = v.candidates + " candidates";
    $("entries").append(row);
  }
  $("timing").textContent =
    duration(d.ms) +
    " batch elapsed · " +
    d.checked +
    " placements · " +
    duration(d.total) +
    " server · " +
    duration(d.http) +
    " HTTP total";
  if (n) {
    const line = document.createElement("small");
    line.textContent =
      "Batch elapsed " + duration(d.ms) + " · Server " + duration(d.total);
    $("entries").append(line);
  }
}
$("trace").ontoggle = () => {
  if (!item) return;
  requestAnimationFrame(() => {
    if (!$("overview").hidden) worldMap.invalidateSize();
    render();
  });
};
function hideCity() {
  $("overview").hidden = true;
  $("world").classList.remove("wide");
  $("cityview").textContent = "City view";
}
function showCity() {
  if (!item) return;
  $("overview").hidden = false;
  $("world").classList.add("wide");
  $("cityview").textContent = "Route view";
  if (!worldMap) {
    worldMap = L.map("overview", {
      zoomControl: false,
      attributionControl: false,
      minZoom: 3,
      maxZoom: 19,
      zoomSnap: 0.25,
    });
    L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
      maxZoom: 19,
      keepBuffer: 1,
      updateWhenIdle: true,
      referrerPolicy: "strict-origin-when-cross-origin",
    }).addTo(worldMap);
  }
  worldMap.invalidateSize();
  if (routeLayer) routeLayer.remove();
  let [lat, lon] = stats.cities[item.city];
  const toGeo = ([x, y]) => [
    lat - y / 111320,
    lon + x / (111320 * cos((lat * Math.PI) / 180)),
  ];
  const points = item.line.map(toGeo);
  routeLayer = L.layerGroup().addTo(worldMap);
  L.polyline(points, { color: "#101613", weight: 8 }).addTo(routeLayer);
  L.polyline(points, { color: acid, weight: 4 }).addTo(routeLayer);
  const center = toGeo(item.center);
  const pin = L.circleMarker(center, {
    radius: 19,
    color: "#fff",
    fillColor: acid,
    fillOpacity: 0.12,
    weight: 2,
  }).addTo(routeLayer);
  pin.bindTooltip("Your route", {
    permanent: true,
    direction: "top",
    offset: [0, -22],
    className: "routeTip",
  });
  pin.on("click", hideCity);
  worldMap.on("zoomend", adjustMarker);
  const bounds = {
    Berlin: [
      [52.335, 13.08],
      [52.68, 13.762],
    ],
    Paris: [
      [48.806, 2.22],
      [48.91, 2.48],
    ],
    London: [
      [51.28, -0.51],
      [51.7, 0.34],
    ],
    Amsterdam: [
      [52.265, 4.72],
      [52.44, 5.08],
    ],
    SanFrancisco: [
      [37.698, -122.52],
      [37.818, -122.35],
    ],
    NewYork: [
      [40.49, -74.26],
      [40.92, -73.7],
    ],
  };
  worldMap.fitBounds(
    L.latLngBounds(bounds[item.city]).extend(L.latLngBounds(points)),
    { paddingTopLeft: [22, 94], paddingBottomRight: [32, 144], animate: false },
  );
  adjustMarker();
}
function adjustMarker() {
  if (!routeLayer) return;
  const marker = routeLayer.getLayers()[2];
  if (worldMap.getZoom() >= 14) {
    marker.closeTooltip();
    marker.setStyle({ opacity: 0, fillOpacity: 0 });
  } else {
    marker.openTooltip();
    marker.setStyle({ opacity: 1, fillOpacity: 0.12 });
  }
}
$("cityview").onclick = () => ($("overview").hidden ? showCity() : hideCity());
let base = document.createElement("canvas"),
  project,
  px;
function render() {
  if (!item) return;
  const el = $("map"),
    w = el.clientWidth,
    h = el.clientHeight,
    d = Math.min(devicePixelRatio, 2),
    m = item;
  base.width = w * d;
  base.height = h * d;
  const g = base.getContext("2d");
  g.scale(d, d);
  px = (Math.min(w * 0.88, h * 0.72) * zoom) / m.width;
  project = ([x, y]) => [
    w / 2 + dx + (x - m.center[0]) * px,
    h * 0.483 + dy + (y - m.center[1]) * px,
  ];
  g.fillStyle = "#162025";
  g.fillRect(0, 0, w, h);
  if (!scene && !preview.length) return;
  if (!scene)
    for (const [img, x, y] of preview) {
      const [a, b] = project([x, y]);
      g.drawImage(img, a, b, 3000 * px + 0.5, 3000 * px + 0.5);
    }
  if (scene) {
    g.save();
    g.translate(w / 2 + dx, h * 0.483 + dy);
    g.scale(px, px);
    g.translate(-m.center[0], -m.center[1]);
    for (let [k, c] of [
      [4, "#1f3933"],
      [2, "#263238"],
    ]) {
      g.fillStyle = c;
      for (const p of scene[k]) {
        g.beginPath();
        for (let j = 0; j < p.length; j += 2) g.lineTo(p[j], p[j + 1]);
        g.fill();
      }
    }
    g.fillStyle = "#0b3449";
    for (const p of scene[3]) {
      g.beginPath();
      for (let j = 0; j < p.length; j += 2) g.lineTo(p[j], p[j + 1]);
      g.fill();
    }
    g.lineCap = "round";
    for (let k of [0, 1]) {
      let s = scene[k];
      g.beginPath();
      for (let j = 0; j < s.length; j += 4) {
        g.moveTo(s[j], s[j + 1]);
        g.lineTo(s[j + 2], s[j + 3]);
      }
      g.strokeStyle = k ? "#485559" : "#303f43";
      g.lineWidth = Math.max(k ? 1.25 : 0.75, px * (k ? 4 : 2)) / px;
      g.stroke();
    }
    g.restore();
    g.font = "10px Mona";
    g.textAlign = "center";
    g.fillStyle = "#95a2a5";
    g.lineWidth = 3;
    g.strokeStyle = "#172126";
    let used = [];
    for (let [name, x, y, a] of scene[5]) {
      let [u, v] = project([x, y]);
      if (
        u < 35 ||
        u > w - 35 ||
        v < 85 ||
        v > h - 130 ||
        used.some(([i, j]) => Math.hypot(i - u, j - v) < 110)
      )
        continue;
      used.push([u, v]);
      g.save();
      g.translate(u, v);
      g.rotate(Math.abs(a) > Math.PI / 2 ? a - Math.sign(a) * Math.PI : a);
      g.strokeText(name, 0, -4);
      g.fillText(name, 0, -4);
      g.restore();
    }
  }
  const dist =
    [10, 20, 50, 100, 200, 500, 1000].filter((n) => n * px < 108).pop() || 10;
  $("scale").style.width = dist * px + "px";
  $("scale").textContent = dist + " m";
  paint();
}
function paint() {
  if (!item || (!scene && !preview.length)) return;
  const { g, w, h } = canvas("map");
  g.drawImage(base, 0, 0, w, h);
  let p = item.line.map(project),
    n = Math.max(2, Math.ceil(p.length * progress)),
    r = p.slice(0, n);
  g.shadowColor = "#bcff2c80";
  g.shadowBlur = 15;
  stroke(g, r, "#233011", 9);
  g.shadowBlur = 0;
  stroke(g, r, acid, 5);
  if ($("overlay").ariaPressed === "true") {
    g.setLineDash([6, 6]);
    stroke(
      g,
      result.template.map(([x, y]) =>
        project([
          item.center[0] + x * item.width,
          item.center[1] + y * item.width,
        ]),
      ),
      "#ffffff",
      2.5,
    );
    g.setLineDash([]);
  }
  for (let [x, y] of [r[0], r.at(-1)]) {
    g.beginPath();
    g.arc(x, y, 7, 0, tau);
    g.fillStyle = "#101916";
    g.fill();
    g.lineWidth = 3;
    g.strokeStyle = "#fff";
    g.stroke();
  }
}
function animate() {
  cancelAnimationFrame(frame);
  progress = matchMedia("(prefers-reduced-motion:reduce)").matches ? 1 : 0;
  render();
  let t = performance.now();
  function tick(now) {
    progress = Math.min(1, (now - t) / 1550);
    paint();
    if (progress < 1) frame = requestAnimationFrame(tick);
  }
  if (!progress) frame = requestAnimationFrame(tick);
}
$("replay").onclick = () => {
  if (item) animate();
};
$("overlay").onclick = () => {
  $("overlay").ariaPressed =
    $("overlay").ariaPressed !== "true" ? "true" : "false";
  paint();
};
$("plus").onclick = () => {
  if (!$("overview").hidden) return worldMap.zoomIn();
  zoom = Math.min(6, zoom * 1.4);
  render();
};
$("minus").onclick = () => {
  if (!$("overview").hidden) return worldMap.zoomOut();
  if (zoom <= 1) return showCity();
  zoom = Math.max(1, zoom / 1.4);
  render();
};
$("home").onclick = () => {
  hideCity();
  zoom = 1;
  dx = dy = 0;
  render();
};
$("map").onpointerdown = (e) => {
  $("map").setPointerCapture(e.pointerId);
  drag = [e.clientX - dx, e.clientY - dy];
};
$("map").onpointermove = (e) => {
  if (drag) {
    dx = e.clientX - drag[0];
    dy = e.clientY - drag[1];
    render();
  }
};
$("map").onpointerup = $("map").onpointercancel = () => (drag = null);
$("explain").onclick = () => $("info").showModal();
$("close").onclick = () => $("info").close();
$("save").onclick = () => {
  if (!item) return;
  let [lat, lon] = stats.cities[item.city];
  let xml =
    '<?xml version="1.0" encoding="UTF-8"?><gpx version="1.1" creator="Runline" xmlns="http://www.topografix.com/GPX/1/1"><trk><name>Runline ' +
    city(item.city) +
    "</name><desc>Experimental trace. Check access and crossings. © OpenStreetMap contributors, ODbL.</desc><trkseg>" +
    item.line
      .map(
        ([x, y]) =>
          '<trkpt lat="' +
          (lat - y / 111320).toFixed(7) +
          '" lon="' +
          (lon + x / (111320 * cos((lat * Math.PI) / 180))).toFixed(7) +
          '"/>',
      )
      .join("") +
    "</trkseg></trk></gpx>";
  let a = document.createElement("a");
  a.href = URL.createObjectURL(
    new Blob([xml], { type: "application/gpx+xml" }),
  );
  a.download = "Runline-" + item.city + ".gpx";
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1500);
};
window.onresize = () => {
  if (!$("overview").hidden) worldMap.invalidateSize();
  if (ink.clientHeight < 40 || ink.clientWidth < 40) return;
  if (line.length > 1) line = fit(line, ink.clientWidth, ink.clientHeight, 13);
  sketch();
  render();
};
get("/stats")
  .then((s) => {
    stats = s;
    for (let c of Object.keys(s.cities).sort())
      $("city").add(new Option(city(c), c));
    $("count").textContent = s.tiles.toLocaleString("en-US");
    choose("Heart");
  })
  .catch(() => {
    finished();
    $("note").textContent = "Street search is unavailable. Reload to retry.";
  });
$("poster").onclick = () => {
  if (!scene || !item) return;
  const sheet = document.createElement("canvas");
  sheet.width = 1800;
  sheet.height = 2400;
  const g = sheet.getContext("2d"),
    m = item;
  g.fillStyle = "#121d20";
  g.fillRect(0, 0, 1800, 2400);
  g.save();
  g.translate(900, 1240);
  const k = 1570 / m.width;
  g.scale(k, k);
  g.translate(-m.center[0], -m.center[1]);
  for (const [index, color] of [
    [4, "#254637"],
    [2, "#243035"],
    [3, "#103348"],
  ]) {
    g.fillStyle = color;
    for (let p of scene[index]) {
      g.beginPath();
      for (let j = 0; j < p.length; j += 2) g.lineTo(p[j], p[j + 1]);
      g.fill();
    }
  }
  for (let index of [0, 1]) {
    const s = scene[index];
    g.beginPath();
    for (let j = 0; j < s.length; j += 4) {
      g.moveTo(s[j], s[j + 1]);
      g.lineTo(s[j + 2], s[j + 3]);
    }
    g.strokeStyle = index ? "#516163" : "#39474a";
    g.lineWidth = (index ? 4 : 2) / k;
    g.stroke();
  }
  g.lineJoin = g.lineCap = "round";
  stroke(g, m.line, "#142013", 24 / k);
  stroke(g, m.line, acid, 15 / k);
  g.restore();
  const grad = g.createLinearGradient(0, 0, 0, 2400);
  for (const [p, c] of [
    [0, "#0c1417"],
    [0.24, "#0c141700"],
    [0.77, "#0c141700"],
    [1, "#0c1417"],
  ])
    grad.addColorStop(p, c);
  g.fillStyle = grad;
  g.fillRect(0, 0, 1800, 2400);
  g.fillStyle = acid;
  g.font = "bold 39px monospace";
  g.fillText("RUNLINE   /   QDRANT", 100, 131);
  g.fillStyle = "#f3f4ec";
  g.font = "680 184px Mona";
  g.letterSpacing = "-9px";
  g.fillText(city(m.city), 90, 335, 1610);
  g.letterSpacing = "0px";
  g.font = "90px Serif";
  g.fillText((m.meters / 1000).toFixed(2) + " km", 100, 2180);
  g.font = "34px Mona";
  g.fillText(m.streets.slice(0, 3).join("   /   "), 100, 2250, 1580);
  g.font = "24px monospace";
  g.fillStyle = "#c1ccc6";
  g.fillText(
    "© OpenStreetMap contributors  ·  openstreetmap.org/copyright",
    100,
    2320,
  );
  stroke(
    g,
    fit(result.template, 208, 200, 10).map(([x, y]) => [x + 1475, y + 1990]),
    "#ffffff",
    8,
  );
  const a = document.createElement("a");
  a.href = sheet.toDataURL("image/png");
  a.download = "Runline-" + m.city + ".png";
  a.click();
};
