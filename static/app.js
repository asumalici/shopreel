const $ = (s, el = document) => el.querySelector(s);
let brand = localStorage.getItem("brand") || "azuri";
let lastCards = "";
let lastBrandVideo = "";

async function api(path, body) {
  const res = await fetch(path, body === undefined ? {} : {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.detail || `HTTP ${res.status}`);
  return data;
}

function priceDe(p) { return Number(p).toFixed(2).replace(".", ",") + " €"; }

async function refresh() {
  const s = await api(`/api/state?brand=${brand}`);
  const sel = $("#brand");
  if (!sel.options.length) {
    s.brands.forEach(b => sel.add(new Option(b, b, false, b === brand)));
  }
  $("#pcount").textContent = s.products_downloaded;
  renderJobs(s.jobs);

  const prov = $("#provider");
  if (!prov.options.length) Object.entries(s.providers).forEach(([k, v]) => prov.add(new Option(v, k)));
  const video = s.brand.video || { provider: "zoom", model: "" };
  const key = JSON.stringify(video);
  if (key !== lastBrandVideo) {
    lastBrandVideo = key;
    prov.value = video.provider;
    await showModels(video.model);
  }

  const sig = JSON.stringify(s.drafts.map(d => [d.handle, d.status, d.files]));
  const editing = document.activeElement?.closest?.(".card");
  if (sig !== lastCards && !editing) {
    lastCards = sig;
    renderCards(s.drafts);
  }
  return s;
}

function renderJobs(jobs) {
  const ul = $("#jobs");
  ul.replaceChildren(...jobs.map(j => {
    const li = document.createElement("li");
    const d = document.createElement("details");
    const sum = document.createElement("summary");
    sum.textContent = `${j.title}: ${j.status}`;
    sum.className = `job-${j.status}`;
    const pre = document.createElement("pre");
    pre.textContent = j.log || "…";
    d.append(sum, pre);
    li.append(d);
    return li;
  }));
  if (!jobs.length) ul.innerHTML = '<li class="hint">Nothing running.</li>';
}

function renderCards(drafts) {
  const box = $("#cards");
  $("#empty").hidden = drafts.length > 0;
  box.replaceChildren(...drafts.map(d => {
    const c = $("#card-t").content.firstElementChild.cloneNode(true);
    const v = $("video", c);
    if (d.files["reel.mp4"]) v.src = d.files["reel.mp4"]; else v.hidden = true;
    const img = $("img", c);
    if (d.files["post.jpg"]) img.src = d.files["post.jpg"]; else img.hidden = true;
    $("h3", c).textContent = d.title;
    const chip = $(".chip", c);
    chip.textContent = d.status;
    chip.classList.add(d.status);
    const made = d.video ? `${d.video.provider} ${d.video.model}`.trim() : "zoom";
    const when = d.published_at ? ` · posted ${d.published_at.replace("T", " ").slice(0, 16)} as ${d.published_as}` : "";
    $(".meta", c).textContent = `${priceDe(d.price)} · video: ${d.files["clip.mp4"] ? made : "built-in zoom"}${when}`;
    const sent = d.status === "published" || d.status === "check_instagram";
    c.querySelectorAll("button, textarea").forEach(el => { if (sent) el.disabled = true; });
    if (d.status === "check_instagram") $(".meta", c).textContent += " · outcome unclear: check Instagram before doing anything";
    $(".caption", c).value = `${d.caption}\n\n${d.hashtags.join(" ")}`;
    const links = $(".links", c);
    const a = document.createElement("a");
    a.href = d.product_url; a.target = "_blank"; a.rel = "noopener"; a.textContent = "Product in shop";
    links.append(a);

    const post = (body, btn) => act(btn, () => api(`/api/drafts/${d.handle}`, body));
    $(".save", c).onclick = e => {
      const text = $(".caption", c).value;
      const tags = d.hashtags.join(" ");
      post({
        caption: text.endsWith(tags) ? text.slice(0, -tags.length).trim() : text.trim(),
      }, e.target);
    };
    $(".approve", c).onclick = e => post({ status: "approved" }, e.target);
    $(".reject", c).onclick = e => post({ status: "rejected" }, e.target);
    $(".video", c).onclick = e => act(e.target, () => api(`/api/drafts/${d.handle}/video`, {}));
    $(".publish", c).onclick = e => {
      if (!confirm(`Post "${d.title}" to Instagram now?`)) return;
      act(e.target, () => api(`/api/drafts/${d.handle}/publish`, { format: "reel" }));
    };
    return c;
  }));
}

async function act(btn, fn) {
  btn.disabled = true;
  try { await fn(); lastCards = ""; await refresh(); }
  catch (err) { alertBox(err.message); }
  finally { btn.disabled = false; }
}

function alertBox(msg) { $("#video-msg").textContent = msg; }

async function hfStatus() {
  const s = await api("/api/higgsfield/status");
  const el = $("#hf");
  el.textContent = !s.installed ? "Higgsfield tool missing (run setup)."
    : s.logged_in ? "Higgsfield: logged in" : "Higgsfield: not logged in";
  el.classList.toggle("ok", s.logged_in);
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
    alertBox(err.message);
  }
}

$("#brand").onchange = e => { brand = e.target.value; localStorage.setItem("brand", brand); lastCards = ""; lastBrandVideo = ""; refresh(); igStatus(); shopStatus(); api(`/api/state?brand=${brand}`).then(x => showSchedule(x.brand.schedule)); };
$("#provider").onchange = () => showModels("");
$("#save-video").onclick = e => act(e.target, async () => {
  const v = await api(`/api/brand/${brand}/video`, { provider: $("#provider").value, model: $("#model").value });
  alertBox(`Saved: ${v.provider} ${v.model}`.trim());
});
$("#hf-login").onclick = async () => {
  await api("/api/higgsfield/login", {});
  alertBox("Finish the sign-in in the browser window that opened.");
  const t = setInterval(async () => { if ((await hfStatus()).logged_in) { clearInterval(t); showModels(""); } }, 3000);
  setTimeout(() => clearInterval(t), 180000);
};
$("#hf-logout").onclick = async () => { await api("/api/higgsfield/logout", {}); hfStatus(); };
$("#grab").onclick = e => act(e.target, () => api(`/api/brand/${brand}/grab`, { skus: $("#skus").value }));
$("#make").onclick = e => act(e.target, () => api(`/api/brand/${brand}/drafts`, { count: Number($("#count").value) }));

const DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];
DAYS.forEach((n, i) => {
  const l = document.createElement("label"); l.className = "check";
  l.innerHTML = `<input type="checkbox" value="${i}"> ${n}`;
  $("#sc-days").append(l);
});

function showSchedule(sc) {
  $("#sc-on").checked = sc.enabled;
  $("#sc-times").value = sc.times.join(", ");
  $("#sc-days").querySelectorAll("input").forEach(x => { x.checked = sc.days.includes(Number(x.value)); });
  $("#sc-max").value = sc.max_per_day;
  $("#sc-format").value = sc.format;
  $("#sc-approval").checked = sc.require_approval;
}

$("#sc-save").onclick = e => act(e.target, async () => {
  try {
    const sc = await api(`/api/brand/${brand}/schedule`, {
      enabled: $("#sc-on").checked,
      times: $("#sc-times").value.split(",").map(t => t.trim()).filter(Boolean),
      days: [...$("#sc-days").querySelectorAll("input:checked")].map(x => Number(x.value)),
      max_per_day: Number($("#sc-max").value),
      format: $("#sc-format").value,
      require_approval: $("#sc-approval").checked,
    });
    showSchedule(sc);
    $("#sc-msg").textContent = sc.enabled ? `On: ${sc.times.join(", ")}, up to ${sc.max_per_day} a day.` : "Saved. Automatic posting is off.";
  } catch (err) { $("#sc-msg").textContent = err.message; }
});

async function igStatus() {
  const s = await api(`/api/brand/${brand}/instagram`);
  $("#ig").textContent = s.connected ? `Connected as @${s.username}` : "Not connected";
  $("#ig").classList.toggle("ok", s.connected);
  $("#ig-form").hidden = s.connected;
  $("#ig-out").hidden = !s.connected;
}

$("#ig-form").onsubmit = async e => {
  e.preventDefault();
  const btn = $("button", e.target);
  btn.disabled = true;
  $("#ig-msg").textContent = "Checking with Instagram and Cloudinary…";
  try {
    await api(`/api/brand/${brand}/instagram`, Object.fromEntries(new FormData(e.target)));
    e.target.reset();
    $("#ig-msg").textContent = "";
    igStatus();
  } catch (err) { $("#ig-msg").textContent = err.message; }
  finally { btn.disabled = false; }
};
$("#ig-out").onclick = async () => { await api(`/api/brand/${brand}/instagram/disconnect`, {}); igStatus(); };

async function shopStatus() {
  const s = await api(`/api/brand/${brand}/shopify`);
  $("#shop").textContent = s.connected ? `Connected: ${s.shop_name || s.store}` : "Not connected: using the public shop pages (slow, can get blocked)";
  $("#shop").classList.toggle("ok", s.connected);
  $("#shop-box").hidden = s.connected;
  $("#shop-out").hidden = !s.connected;
}
$("#shop-box").onsubmit = async e => {
  e.preventDefault();
  const btn = $("button", e.target);
  btn.disabled = true;
  $("#shop-msg").textContent = "Checking with Shopify…";
  try {
    await api(`/api/brand/${brand}/shopify`, Object.fromEntries(new FormData(e.target)));
    e.target.reset();
    $("#shop-msg").textContent = "";
    shopStatus();
  } catch (err) { $("#shop-msg").textContent = err.message; }
  finally { btn.disabled = false; }
};
$("#shop-out").onclick = async () => { await api(`/api/brand/${brand}/shopify/disconnect`, {}); shopStatus(); };

api(`/api/state?brand=${brand}`).then(s => showSchedule(s.brand.schedule));
shopStatus();
igStatus();
refresh();
hfStatus();
setInterval(refresh, 3000);
