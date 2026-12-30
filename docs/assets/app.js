"use strict";

const DATA_URL = "data/radar.json";
const DATA_UNAVAILABLE_MESSAGE = "Radar data unavailable";

const filterState = {
  query: "",
  opencodeOnly: false,
  licence: "",
  hideFlagged: false,
  sort: "score",
};

let currentSite = null;

function safeRepoUrl(url) {
  const prefix = "https://github.com/";
  if (typeof url !== "string" || !url.startsWith(prefix)) return null;
  const rest = url.slice(prefix.length).replace(/\/+$/, "");
  const parts = rest.split("/");
  if (parts.length !== 2) return null;
  const owner = parts[0];
  const repo = parts[1];
  const segment = /^[A-Za-z0-9_.-]+$/;
  if (!segment.test(owner) || !segment.test(repo)) return null;
  if (owner === "." || owner === ".." || repo === "." || repo === "..") return null;
  return prefix + owner + "/" + repo;
}

function filterCandidates(candidates, state) {
  const list = Array.isArray(candidates) ? candidates : [];
  const query = String((state && state.query) || "").trim().toLowerCase();
  const licence = (state && state.licence) || "";
  const opencodeOnly = Boolean(state && state.opencodeOnly);
  const hideFlagged = Boolean(state && state.hideFlagged);
  const sort = (state && state.sort) || "score";

  const visible = list.filter((cand) => {
    if (opencodeOnly && !cand.opencode_mentioned) return false;
    if (hideFlagged && Array.isArray(cand.flags) && cand.flags.length > 0) return false;
    if (licence && (cand.licence || "unknown") !== licence) return false;
    if (query) {
      const topics = Array.isArray(cand.topics) ? cand.topics : [];
      const haystack = [cand.full_name || "", cand.description || "", ...topics]
        .join(" ")
        .toLowerCase();
      if (!haystack.includes(query)) return false;
    }
    return true;
  });

  visible.sort((a, b) => {
    if (sort === "stars") {
      return (Number(b.stars) || 0) - (Number(a.stars) || 0)
        || String(a.full_name || "").localeCompare(String(b.full_name || ""));
    }
    if (sort === "pushed") {
      return String(b.pushed_at || "").localeCompare(String(a.pushed_at || ""))
        || (Number(b.score) || 0) - (Number(a.score) || 0);
    }
    return (Number(b.score) || 0) - (Number(a.score) || 0)
      || (Number(b.stars) || 0) - (Number(a.stars) || 0)
      || String(a.full_name || "").localeCompare(String(b.full_name || ""));
  });
  return visible;
}

function make(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined && text !== null) node.textContent = String(text);
  return node;
}

function repoRef(url, label) {
  const safe = safeRepoUrl(url);
  const text = label || (safe ? safe.replace("https://github.com/", "") : "invalid repository link");
  if (!safe) return make("span", "repo-ref", text);
  const link = make("a", null, text);
  link.href = safe;
  link.target = "_blank";
  link.rel = "noopener noreferrer";
  return link;
}

function showNotice(message) {
  const notice = document.getElementById("status-notice");
  if (!notice) return;
  notice.textContent = message;
  notice.hidden = false;
}

function renderCandidates(site) {
  const list = document.getElementById("candidate-list");
  if (!list) return;
  list.textContent = "";
  const candidates = Array.isArray(site && site.candidates) ? site.candidates : [];
  const visible = filterCandidates(candidates, filterState);
  if (visible.length === 0) {
    list.appendChild(make("li", "empty-state", "No candidates match these filters."));
    return;
  }
  visible.forEach((cand, index) => {
    const rank = Number.isInteger(cand.rank) ? cand.rank : index + 1;
    const item = make("li", "candidate");
    item.appendChild(make("span", "candidate-rank", "#" + rank));

    const body = make("div", "candidate-body");
    const title = make("h3", "candidate-title");
    title.appendChild(repoRef(cand.repo_url, cand.full_name || "unknown repository"));
    body.appendChild(title);

    if (cand.description) body.appendChild(make("p", "candidate-desc", cand.description));

    const meta = make("div", "candidate-meta");
    const stars = Number.isFinite(Number(cand.stars)) ? Number(cand.stars) : 0;
    meta.appendChild(make("span", null, stars.toLocaleString("en") + " stars"));
    meta.appendChild(make("span", null, cand.licence || "unknown licence"));
    if (cand.pushed_at) meta.appendChild(make("span", null, "pushed " + cand.pushed_at));
    body.appendChild(meta);

    const chips = make("div", "chips");
    (Array.isArray(cand.reasons) ? cand.reasons : []).forEach((reason) => {
      chips.appendChild(make("span", "chip", reason));
    });
    (Array.isArray(cand.flags) ? cand.flags : []).forEach((flag) => {
      chips.appendChild(make("span", "flag", flag));
    });
    if (chips.childNodes.length > 0) body.appendChild(chips);

    item.appendChild(body);

    const score = make("div", "candidate-score");
    score.appendChild(make("span", null, String(cand.score ?? 0)));
    score.appendChild(make("small", null, "score"));
    item.appendChild(score);

    list.appendChild(item);
  });
}

function badgeFor(updateAvailable) {
  if (updateAvailable === true) return { text: "update available", className: "badge badge-update" };
  if (updateAvailable === false) return { text: "up to date", className: "badge badge-ok" };
  return { text: "not checked", className: "badge badge-unknown" };
}

function renderAdopted(site) {
  const strip = document.getElementById("adopted-strip");
  if (!strip) return;
  strip.textContent = "";
  const adopted = Array.isArray(site && site.adopted) ? site.adopted : [];
  if (adopted.length === 0) {
    strip.appendChild(make("p", "empty-state", "No adopted packs yet."));
    return;
  }
  adopted.forEach((pack) => {
    const card = make("article", "adopted-card");
    const title = make("h3", "adopted-title");
    title.appendChild(repoRef(pack.repo, pack.id || "unknown pack"));
    card.appendChild(title);
    if (pack.status) card.appendChild(make("p", "adopted-status", "status: " + pack.status));
    const badge = badgeFor(pack.update_available);
    card.appendChild(make("span", badge.className, badge.text));
    strip.appendChild(card);
  });
}

function renderStatic(site) {
  const generated = document.getElementById("last-generated");
  if (generated) {
    generated.textContent = site.generated
      ? "Data generated " + site.generated
      : "Data generation date unavailable";
  }

  const thresholdsLine = document.getElementById("thresholds-line");
  const thresholds = site.thresholds || {};
  if (thresholdsLine) {
    const parts = [];
    if (thresholds.min_stars !== undefined) parts.push("min " + thresholds.min_stars + " stars");
    if (thresholds.since_days !== undefined) parts.push("pushed within " + thresholds.since_days + " days");
    if (thresholds.limit !== undefined) parts.push("top " + thresholds.limit);
    if (thresholds.enrich !== undefined) parts.push("enrich " + thresholds.enrich);
    if (thresholds.sources !== undefined) parts.push(thresholds.sources + " sources");
    if (thresholds.watch !== undefined) parts.push("watch " + (thresholds.watch ? "on" : "off"));
    thresholdsLine.textContent = parts.length ? "Run thresholds: " + parts.join(" · ") : "";
  }

  const queryList = document.getElementById("query-list");
  if (queryList) {
    queryList.textContent = "";
    const sources = Array.isArray(site.sources) ? site.sources : [];
    if (sources.length === 0) {
      queryList.appendChild(make("li", null, "No sources recorded for this run."));
    }
    sources.forEach((source) => {
      const text = source && typeof source === "object"
        ? (source.id ? source.id + ": " : "") + (source.query || "")
        : String(source);
      queryList.appendChild(make("li", null, text));
    });
  }

  const licenceSelect = document.getElementById("filter-licence");
  const candidates = Array.isArray(site.candidates) ? site.candidates : [];
  if (licenceSelect) {
    const previous = licenceSelect.value;
    licenceSelect.textContent = "";
    const anyOption = make("option", null, "Any licence");
    anyOption.value = "";
    licenceSelect.appendChild(anyOption);
    const licences = Array.from(new Set(candidates.map((cand) => cand.licence || "unknown"))).sort();
    licences.forEach((licence) => {
      const option = make("option", null, licence);
      option.value = licence;
      licenceSelect.appendChild(option);
    });
    licenceSelect.value = licences.includes(previous) ? previous : "";
    filterState.licence = licenceSelect.value;
  }

  const warnings = Array.isArray(site.warnings) ? site.warnings : [];
  if (warnings.length > 0) {
    showNotice("Data warnings: " + warnings.join(" · "));
  }
}

function readFilterState() {
  const search = document.getElementById("search");
  const opencode = document.getElementById("filter-opencode");
  const licence = document.getElementById("filter-licence");
  const hideFlagged = document.getElementById("filter-hide-flagged");
  const sort = document.getElementById("sort");
  filterState.query = search ? search.value : "";
  filterState.opencodeOnly = Boolean(opencode && opencode.checked);
  filterState.licence = licence ? licence.value : "";
  filterState.hideFlagged = Boolean(hideFlagged && hideFlagged.checked);
  filterState.sort = sort && sort.value ? sort.value : "score";
}

function wireFilters() {
  const ids = ["search", "filter-opencode", "filter-licence", "filter-hide-flagged", "sort"];
  ids.forEach((id) => {
    const control = document.getElementById(id);
    if (!control) return;
    const eventName = id === "search" ? "input" : "change";
    control.addEventListener(eventName, () => {
      readFilterState();
      if (currentSite) renderCandidates(currentSite);
    });
  });
}

async function init() {
  const generated = document.getElementById("last-generated");
  if (generated) generated.textContent = "Loading radar data…";
  readFilterState();
  wireFilters();
  await fetch(DATA_URL)
    .then((response) => {
      if (!response.ok) throw new Error(String(response.status));
      return response.json();
    })
    .then((site) => {
      if (!site || !Array.isArray(site.candidates) || !Array.isArray(site.adopted)) {
        throw new Error("Malformed radar data");
      }
      currentSite = site;
      readFilterState();
      renderStatic(site);
      renderCandidates(site);
      renderAdopted(site);
      if (typeof renderTrends === "function") renderTrends(site);
    })
    .catch(() => showNotice(DATA_UNAVAILABLE_MESSAGE));
}

document.addEventListener("DOMContentLoaded", init);
