const $ = (s, el = document) => el.querySelector(s);
const el = (tag, props = {}, ...kids) => { const n = Object.assign(document.createElement(tag), props); n.append(...kids); return n; };
const LABEL = { draft: "Draft", approved: "Approved", rejected: "Rejected", published: "Posted", check_instagram: "Check Instagram" };
const DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];
const still = matchMedia("(prefers-reduced-motion: reduce)");

let brand = localStorage.getItem("brand") || "azuri";
let state = null;
let current = null;        // handle of the draft on the stage
let order = [];            // the API sorts by last change; the strip keeps its order while you work
const unsaved = {};        // handle -> caption typed but not saved yet
let lastSig = "", lastVideo = "";

async function api(path, body) {
  const res = await fetch(path, body === undefined ? {} : {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(typeof data.detail === "string" ? data.detail : `HTTP ${res.status}`);
  return data;
}

let toastTimer;
function toast(msg) {
  const t = $("#toast");
  t.hidePopover(); t.textContent = msg; t.showPopover();  // re-open to sit above an open dialog
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => t.hidePopover(), 6000);
}

async function act(btn, fn) {
  btn.disabled = true;
  try { await fn(); await refresh(); return true; }
  catch (err) { toast(err.message); return false; }
  finally { btn.disabled = false; if (state) renderEditor(); }
}

const priceDe = p => Number(p).toFixed(2).replace(".", ",") + " €";
const nameOf = d => d.title.split("|")[0].trim();
const skuOf = d => (d.title.split("|")[1] || "").trim();
const draft = () => state?.drafts.find(d => d.handle === current);
const dayKey = d => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;

// ---------- state ----------

async function refresh() {
  const asked = brand;
  const s = await api(`/api/state?brand=${asked}`);
  if (asked !== brand) return;  // brand was switched while this was loading
  state = s;
  if (!$("#brand").options.length) s.brands.forEach(b => $("#brand").add(new Option(b, b, false, b === brand)));
  $("#pcount").textContent = s.products_downloaded;
  renderJobs(s.jobs);

  const prov = $("#provider");
  if (!prov.options.length) Object.entries(s.providers).forEach(([k, v]) => prov.add(new Option(v, k)));
  const video = s.brand.video || { provider: "zoom", model: "" };
  if (JSON.stringify(video) !== lastVideo) {
    lastVideo = JSON.stringify(video);
    prov.value = video.provider;
    showModels(video.model);
  }

  const handles = s.drafts.map(d => d.handle);
  order = [...handles.filter(h => !order.includes(h)), ...order.filter(h => handles.includes(h))];
  const sig = JSON.stringify(s.drafts);
  if (sig === lastSig) return;
  lastSig = sig;
  if (!handles.includes(current)) current = order[0];
  $("#empty").hidden = order.length > 0;
  $("#studio").hidden = !order.length;
  renderStrip();
  if (current) { renderStage(); renderEditor(); }
  renderWeek();
}

function renderJobs(jobs) {
  const running = jobs.filter(j => j.status === "running" || j.status === "queued").length;
  $("#jobs-open").textContent = running ? `Jobs, ${running} running` : "Jobs";
  const list = $("#jobs");
  const sig = JSON.stringify(jobs);
  if (list.dataset.sig === sig) return;
  const open = new Set([...list.querySelectorAll("details[open]")].map(d => d.dataset.id));
  list.dataset.sig = sig;
  list.replaceChildren(...jobs.map(j => {
    const d = el("details", { open: open.has(String(j.id)) },
      el("summary", {}, `${j.title} `, el("span", { className: `state ${{ done: "ok", failed: "bad" }[j.status] || ""}`, textContent: j.status })),
      el("pre", { textContent: j.log.trim() || "No output yet" }));
    d.dataset.id = j.id;
    return el("li", {}, d);
  }));
  if (!jobs.length) list.append(el("li", { className: "hint", textContent: "Nothing has run since the app started" }));
}

// ---------- drafts ----------

function renderStrip() {
  const strip = $("#strip"), focused = strip.contains(document.activeElement);
  strip.replaceChildren(...order.map(h => {
    const d = state.drafts.find(x => x.handle === h);
    const b = el("button", { className: d.status, title: nameOf(d), onclick: () => select(h) },
      el("img", { src: d.files["post.jpg"] || d.files["photo.jpg"] || "", alt: "" }),
      el("span", {}, el("b", { textContent: skuOf(d) || nameOf(d) }), LABEL[d.status] || d.status));
    if (h === current) b.setAttribute("aria-current", "true");
    return b;
  }));
  if (focused) $("[aria-current]", strip)?.focus();
}

function select(handle) {
  current = handle;
  renderStrip(); renderStage(); renderEditor();
  $("#strip [aria-current]").scrollIntoView({ block: "nearest", inline: "nearest" });
}

function renderStage() {
  const d = draft(), reel = $("#reel"), pic = $("#picture");
  $("#title").textContent = nameOf(d);
  $("#sku").textContent = skuOf(d);
  $("#price").textContent = priceDe(d.price);
  const made = d.video ? `${state.providers[d.video.provider] || d.video.provider} ${d.video.model || ""}`.trim() : "";
  $("#made").textContent = d.files["clip.mp4"] && made ? `Video by ${made}` : "Video by built-in zoom";
  const swap = (node, src) => {
    node.hidden = !src;
    if ((node.getAttribute("src") || "") === (src || "")) return;
    if (src) node.src = src; else node.removeAttribute("src");
    node.classList.remove("enter"); void node.offsetWidth; node.classList.add("enter");
  };
  reel.poster = d.files["photo.jpg"] || "";
  swap(reel, d.files["reel.mp4"]);
  if (d.files["reel.mp4"] && !still.matches && !$("#view-drafts").hidden) reel.play().catch(() => {});
  pic.alt = `Picture post for ${nameOf(d)}`;
  swap(pic, d.files["post.jpg"]);
  paper(d);
}

function renderEditor() {
  const d = draft();
  if (!d) return;
  const sent = d.status === "published" || d.status === "check_instagram";
  const st = $("#status");
  st.textContent = d.published_at ? `Posted ${d.published_at.replace("T", " ").slice(0, 16)} as ${d.published_as}` : LABEL[d.status] || d.status;
  st.className = `state ${{ approved: "ok", published: "ok", rejected: "bad", check_instagram: "bad" }[d.status] || ""}`;
  $("#warn").hidden = d.status !== "check_instagram";
  $("#warn").textContent = "It is unclear whether Instagram posted this. Look at the account before doing anything else.";
  $("#shop-link").href = /^https?:/.test(d.product_url) ? d.product_url : "#";
  const text = $("#caption"), value = unsaved[current] ?? d.caption;
  if (text.value !== value) text.value = value;
  text.readOnly = sent;
  $("#tags").textContent = d.hashtags.join(" ");
  $("#actions").hidden = sent;
  $("#approve").textContent = d.status === "approved" ? "Undo approval" : "Approve";
  $("#approve").classList.toggle("quiet", d.status === "approved");
  $("#reject").disabled = d.status === "rejected";
  captionState();
}

function captionState() {
  const d = draft();
  const n = [...`${$("#caption").value.trim()}\n\n${d.hashtags.join(" ")}`].length;
  $("#chars").textContent = `${n} / 2200`;  // Instagram's caption limit
  $("#chars").className = n > 2200 ? "state bad" : "";
  $("#save").disabled = !(current in unsaved);
}

$("#caption").oninput = e => {
  if (e.target.value === draft().caption) delete unsaved[current]; else unsaved[current] = e.target.value;
  captionState();
};

// every action also saves the caption you see, so nothing older gets approved or posted
async function send(handle, body) {
  const typed = unsaved[handle];
  if (typed !== undefined) body = { ...body, caption: typed.trim() };
  if (!Object.keys(body).length) return;
  await api(`/api/drafts/${handle}`, body);
  if (unsaved[handle] === typed) delete unsaved[handle];
}
$("#save").onclick = e => act(e.target, () => send(current, {}));
$("#approve").onclick = e => act(e.target, () => send(current, { status: draft().status === "approved" ? "draft" : "approved" }));
$("#reject").onclick = e => act(e.target, () => send(current, { status: "rejected" }));
$("#video").onclick = e => act(e.target, async () => {
  const h = current;
  await send(h, {});
  await api(`/api/drafts/${h}/video`, {});
  toast("Making the video. Progress is under Jobs.");
});
$("#publish").onclick = () => {
  const d = draft();
  $("#confirm-text").textContent = `${nameOf(d)} goes live on the connected account with the caption shown.`;
  $("#confirm").dataset.handle = d.handle;
  $("#confirm").showModal();
};
$("#confirm-yes").onclick = e => act(e.target, async () => {
  const h = $("#confirm").dataset.handle;
  $("#confirm").close();
  await send(h, {});
  await api(`/api/drafts/${h}/publish`, { format: "reel" });
  toast("Posting. Progress is under Jobs.");
});

document.addEventListener("keydown", e => {
  if (e.key !== "ArrowLeft" && e.key !== "ArrowRight") return;
  if (e.metaKey || e.ctrlKey || e.altKey || $("#view-drafts").hidden || $("dialog[open]") || !order.length) return;
  if (e.target.closest("input, textarea, select, video")) return;
  const next = order[order.indexOf(current) + (e.key === "ArrowRight" ? 1 : -1)];
  if (next) { e.preventDefault(); select(next); }
});

// ---------- paper roll: the stage takes the garment's colour ----------

const papers = {};
function paper(d) {
  const src = d.files["photo.jpg"] || d.files["post.jpg"];
  if (!src) return;
  const show = rgb => {
    if (current !== d.handle) return;
    document.documentElement.style.setProperty("--paper", `rgb(${rgb.join(" ")})`);
    document.documentElement.style.setProperty("--on-paper", luminance(rgb) > 0.18 ? "#171717" : "#fff");
  };
  if (papers[src]) return show(papers[src]);
  const img = new Image();
  img.onload = () => show(papers[src] = garmentColour(img));
  img.src = src;
}

function luminance(rgb) {
  const [r, g, b] = rgb.map(v => (v /= 255) <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4);
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}

// most common colour in the middle of the photo, where the product is; saturated colours count more than grey walls
function garmentColour(img) {
  const c = el("canvas", { width: 48, height: 48 }), x = c.getContext("2d");
  const w = img.naturalWidth, h = img.naturalHeight;
  x.drawImage(img, w * .3, h * .3, w * .4, h * .4, 0, 0, 48, 48);
  const px = x.getImageData(0, 0, 48, 48).data, bins = {};
  for (let i = 0; i < px.length; i += 4) {
    const p = [px[i], px[i + 1], px[i + 2]], max = Math.max(...p);
    const weight = 0.25 + (max ? (max - Math.min(...p)) / max : 0) * (max / 255);
    const b = bins[p.map(v => v >> 5).join()] ??= { n: 0, sum: [0, 0, 0] };
    b.n += weight; p.forEach((v, k) => { b.sum[k] += v * weight; });
  }
  const top = Object.values(bins).sort((a, b) => b.n - a.n)[0];
  return top.sum.map(v => Math.round(v / top.n));
}

// ---------- schedule ----------

DAYS.forEach((n, i) => $("#sc-days").append(el("label", { className: "check" }, el("input", { type: "checkbox", value: i }), n)));

function readSchedule() {
  return {
    enabled: $("#sc-on").checked,
    times: $("#sc-times").value.split(",").map(t => t.trim()).filter(Boolean),
    days: [...$("#sc-days").querySelectorAll("input:checked")].map(x => Number(x.value)),
    max_per_day: Number($("#sc-max").value),
    format: $("#sc-format").value,
    require_approval: $("#sc-approval").checked,
  };
}

function showSchedule(sc) {
  $("#sc-on").checked = sc.enabled;
  $("#sc-times").value = sc.times.join(", ");
  $("#sc-days").querySelectorAll("input").forEach(x => { x.checked = sc.days.includes(Number(x.value)); });
  $("#sc-max").value = sc.max_per_day;
  $("#sc-format").value = sc.format;
  $("#sc-approval").checked = sc.require_approval;
  renderWeek();
}

// same order as next_in_queue in posting.py: approved first, then oldest change first
function renderWeek() {
  if (!state) return;
  const sc = readSchedule(), now = new Date();
  const ready = state.drafts.filter(d => d.files["reel.mp4"]).reverse();
  const queue = ready.filter(d => d.status === "approved");
  if (!sc.require_approval) queue.push(...ready.filter(d => d.status === "draft"));
  const waiting = queue.length;
  const times = [...new Set(sc.times)].filter(t => /^([01]\d|2[0-3]):[0-5]\d$/.test(t)).sort();
  $("#week-note").textContent = (sc.enabled ? "" : "Automatic posting is off, this is a preview. ")
    + (waiting ? `${waiting} ${waiting === 1 ? "draft" : "drafts"} ready to post` : "Approve a draft to fill the first slot");

  $("#week").replaceChildren(...DAYS.map((_, i) => {
    const day = new Date(now.getFullYear(), now.getMonth(), now.getDate() + i);
    const on = sc.days.includes((day.getDay() + 6) % 7);
    const box = el("div", { className: `day ${on ? "" : "off"}` },
      el("h2", { textContent: i ? day.toLocaleDateString("en-GB", { weekday: "short", day: "numeric", month: "short" }) : "Today" }));
    if (!on) { box.append("No posts"); return box; }
    let left = sc.max_per_day - state.drafts.filter(d => (d.published_at || "").startsWith(dayKey(day))).length;
    const open = times.filter(t => i || t > now.toTimeString().slice(0, 5));
    if (!open.length) box.append(i ? "No times set" : "No more slots today");
    open.forEach(t => {
      const d = left > 0 ? queue.shift() : null;
      if (d) left--;
      box.append(d
        ? el("a", { className: "slot", href: "#drafts", onclick: () => select(d.handle) },
            el("img", { src: d.files["post.jpg"] || d.files["photo.jpg"] || "", alt: nameOf(d) }), el("b", { textContent: t }), skuOf(d))
        : el("div", { className: "slot" }, el("b", { textContent: t }), left > 0 ? "Open" : "Daily limit reached"));
    });
    return box;
  }));
}

$("#sc-form").oninput = renderWeek;
$("#sc-form").onsubmit = async e => {
  e.preventDefault();
  const btn = $("#sc-save"), msg = $("#sc-msg");
  btn.disabled = true;
  try {
    const sc = await api(`/api/brand/${brand}/schedule`, readSchedule());
    showSchedule(sc);
    msg.textContent = sc.enabled ? `On: ${sc.times.join(", ")}, up to ${sc.max_per_day} a day` : "Saved, automatic posting is off";
  } catch (err) { msg.textContent = err.message; }
  finally { btn.disabled = false; }
};

// ---------- connections ----------

function connection({ form, status, out, msg, path, checking, text }) {
  const show = async () => {
    const asked = brand;
    try {
      const s = await api(`/api/brand/${asked}/${path}`);
      if (asked !== brand) return;
      $(status).textContent = text(s);
      $(status).classList.toggle("ok", s.connected);
      $(form).hidden = s.connected;
      $(out).hidden = !s.connected;
    } catch (err) { $(status).textContent = err.message; }
  };
  $(form).onsubmit = async e => {
    e.preventDefault();
    const btn = $("button", e.target);
    btn.disabled = true;
    $(msg).textContent = checking;
    try {
      await api(`/api/brand/${brand}/${path}`, Object.fromEntries(new FormData(e.target)));
      e.target.reset();
      $(msg).textContent = "";
      await show();
    } catch (err) { $(msg).textContent = err.message; }
    finally { btn.disabled = false; }
  };
  $(out).onclick = e => act(e.target, async () => { await api(`/api/brand/${brand}/${path}/disconnect`, {}); await show(); });
  return show;
}
const shopStatus = connection({
  form: "#shop-box", status: "#shop", out: "#shop-out", msg: "#shop-msg", path: "shopify", checking: "Checking with Shopify…",
  text: s => s.connected ? `Connected to ${s.shop_name || s.store}` : "Not connected, using the public shop pages (slow, can get blocked)",
});
const igStatus = connection({
  form: "#ig-form", status: "#ig", out: "#ig-out", msg: "#ig-msg", path: "instagram", checking: "Checking with Instagram and Cloudinary…",
  text: s => s.connected ? `Connected as @${s.username}` : "Not connected",
});

async function hfStatus() {
  const s = await api("/api/higgsfield/status");
  $("#hf").textContent = !s.installed ? "Higgsfield tool missing, run the setup file" : s.logged_in ? "Higgsfield: logged in" : "Higgsfield: not logged in";
  $("#hf").classList.toggle("ok", s.logged_in);
  $("#hf-login").hidden = s.logged_in;
  $("#hf-logout").hidden = !s.logged_in;
  return s;
}

async function showModels(selected) {
  const isHf = $("#provider").value === "higgsfield";
  $("#model-wrap").hidden = !isHf;
  if (!isHf) return;
  const m = $("#model");
  m.replaceChildren(new Option("Loading models…", ""));
  try {
    const models = await api("/api/higgsfield/models");
    m.replaceChildren(...models.map(x => new Option(x.name, x.id, false, x.id === selected)));
  } catch (err) {
    m.replaceChildren(new Option("Log in first", ""));
    $("#video-msg").textContent = err.message;
  }
}
$("#provider").onchange = () => showModels("");
$("#video-form").onsubmit = async e => {
  e.preventDefault();
  const zoom = $("#provider").value === "zoom";
  try {
    await api(`/api/brand/${brand}/video`, { provider: $("#provider").value, model: zoom ? "" : $("#model").value });
    $("#video-msg").textContent = "Saved";
  } catch (err) { $("#video-msg").textContent = err.message; }
};
$("#hf-login").onclick = e => act(e.target, async () => {
  await api("/api/higgsfield/login", {});
  $("#video-msg").textContent = "Finish the sign-in in the browser window that opened";
  const t = setInterval(async () => {
    const s = await hfStatus().catch(() => ({}));
    if (s.logged_in) { clearInterval(t); $("#video-msg").textContent = ""; showModels(""); }
  }, 3000);
  setTimeout(() => clearInterval(t), 180000);
});
$("#hf-logout").onclick = e => act(e.target, async () => { await api("/api/higgsfield/logout", {}); await hfStatus(); });

// ---------- add products ----------

$("#add-open").onclick = $("#empty-add").onclick = () => $("#add").showModal();
document.querySelectorAll("[data-close]").forEach(b => { b.onclick = () => b.closest("dialog").close(); });
async function startJob(e, btn, path, body) {
  e.preventDefault();
  if (await act($(btn), () => api(`/api/brand/${brand}/${path}`, body))) {
    $("#add").close();
    toast("Started. Progress is under Jobs.");
  }
}
$("#grab-form").onsubmit = e => startJob(e, "#grab", "grab", { skus: $("#skus").value });
$("#make-form").onsubmit = e => startJob(e, "#make", "drafts", { count: Number($("#count").value) });

// ---------- start ----------

function route() {
  const name = ["schedule", "connections"].find(v => location.hash === `#${v}`) || "drafts";
  for (const v of ["drafts", "schedule", "connections"]) {
    $(`#view-${v}`).hidden = v !== name;
    const a = $(`nav a[href="#${v}"]`);
    if (v === name) a.setAttribute("aria-current", "page"); else a.removeAttribute("aria-current");
  }
  if (name !== "drafts") $("#reel").pause();
  else if ($("#reel").src && !still.matches) $("#reel").play().catch(() => {});
}
window.onhashchange = route;

async function loadBrand() {
  lastSig = lastVideo = ""; order = []; current = null;
  shopStatus(); igStatus();
  await refresh();
  if (state) showSchedule(state.brand.schedule);
}
$("#brand").onchange = e => { brand = e.target.value; localStorage.setItem("brand", brand); loadBrand().catch(err => toast(err.message)); };

window.onbeforeunload = e => { if (Object.keys(unsaved).length) e.preventDefault(); };

route();
loadBrand().catch(err => toast(err.message));
hfStatus().catch(() => {});
let offline = false;
setInterval(() => refresh().then(() => { offline = false; }, () => {
  if (!offline) toast("ShopReel is not running. Start it again with the start file.");
  offline = true;
}), 3000);
