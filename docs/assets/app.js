"use strict";

const DATA_URL = "data/radar.json";
const DATA_UNAVAILABLE_MESSAGE = "Radar data unavailable";
const STALE_DATA_MESSAGE = "Showing data from the previous scoring run. The v2 scoring refresh arrives after the next daily radar run.";
const PAGE_SIZE = 25;

const TREND_VIEWS = {
  up: { glyph: "↑", label: "trending up", className: "trend-up" },
  flat: { glyph: "→", label: "trending flat", className: "trend-flat" },
  down: { glyph: "↓", label: "trending down", className: "trend-down" },
};

function trendView(trend) {
  return Object.prototype.hasOwnProperty.call(TREND_VIEWS, trend) ? TREND_VIEWS[trend] : TREND_VIEWS.flat;
}

const LICENCE_GATE_LABELS = {
  review: "licence review",
  blocked: "licence blocked",
};

function licenceGateLabel(status) {
  return Object.prototype.hasOwnProperty.call(LICENCE_GATE_LABELS, status) ? LICENCE_GATE_LABELS[status] : "";
}

const filterState = {
  query: "",
  opencodeOnly: false,
  licence: "",
  showBlocked: false,
  hideFlagged: false,
  sort: "score",
};

let currentSite = null;
let currentPage = 1;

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
  const showBlocked = Boolean(state && state.showBlocked);
  const hideFlagged = Boolean(state && state.hideFlagged);
  const sort = (state && state.sort) || "score";

  const visible = list.filter((cand) => {
    if (!showBlocked && cand.licence_status === "blocked") return false;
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

function paginateCandidates(list, page) {
  const all = Array.isArray(list) ? list : [];
  const total = all.length;
  const pages = Math.max(1, Math.ceil(total / PAGE_SIZE));
  const requested = Math.trunc(Number(page)) || 1;
  const current = Math.min(Math.max(requested, 1), pages);
  const start = (current - 1) * PAGE_SIZE;
  return {
    items: all.slice(start, start + PAGE_SIZE),
    page: current,
    pages,
    total,
    pageSize: PAGE_SIZE,
  };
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

function updateCandidateCount(total, shown, page, pages) {
  const count = document.getElementById("candidate-count");
  if (!count) return;
  let text = total + (total === 1 ? " skill · " : " skills · ") + shown + " shown";
  if (pages > 1) text += " · page " + page + " of " + pages;
  count.textContent = text;
}

function updatePagination(result) {
  const nav = document.getElementById("pagination");
  const prev = document.getElementById("page-prev");
  const next = document.getElementById("page-next");
  const info = document.getElementById("page-info");
  if (!nav || !prev || !next || !info) return;
  const show = result.total > 0 && result.pages > 1;
  nav.hidden = !show;
  prev.disabled = !show || result.page <= 1;
  next.disabled = !show || result.page >= result.pages;
  info.textContent = show ? "Page " + result.page + " of " + result.pages : "";
}

function appendReason(chips, reason, className) {
  const text = String(reason);
  const chip = make("span", className);
  const parts = text.match(/^(.*?)\s+([+\-\u2212]\d+)$/);
  if (parts) {
    chip.appendChild(make("span", "chip-label", parts[1] + " "));
    chip.appendChild(make("span", "chip-points", parts[2]));
  } else {
    chip.textContent = text;
  }
  chips.appendChild(chip);
}

function renderCandidates(site) {
  const list = document.getElementById("candidate-list");
  if (!list) return;
  list.textContent = "";
  const candidates = Array.isArray(site && site.candidates) ? site.candidates : [];
  const visible = filterCandidates(candidates, filterState);
  const paged = paginateCandidates(visible, currentPage);
  currentPage = paged.page;
  updateCandidateCount(candidates.length, visible.length, paged.page, paged.pages);
  updatePagination(paged);
  if (visible.length === 0) {
    list.appendChild(make("li", "empty-state", "No skills match these filters."));
    return;
  }
  paged.items.forEach((cand, index) => {
    const rank = Number.isInteger(cand.rank) ? cand.rank : (paged.page - 1) * paged.pageSize + index + 1;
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
    const gateLabel = licenceGateLabel(cand.licence_status);
    if (gateLabel) meta.appendChild(make("span", "gate-badge gate-" + cand.licence_status, gateLabel));
    if (cand.pushed_at) meta.appendChild(make("span", null, "pushed " + cand.pushed_at));
    body.appendChild(meta);

    const chips = make("div", "chips");
    (Array.isArray(cand.reasons) ? cand.reasons : []).forEach((reason) => {
      appendReason(chips, reason, "chip");
    });
    (Array.isArray(cand.flags) ? cand.flags : []).forEach((flag) => {
      appendReason(chips, flag, "flag");
    });
    if (chips.childNodes.length > 0) body.appendChild(chips);

    item.appendChild(body);

    const trend = trendView(cand.trend);
    const trendCell = make("span", "candidate-trend " + trend.className, trend.glyph);
    trendCell.setAttribute("role", "img");
    trendCell.setAttribute("aria-label", trend.label);
    trendCell.setAttribute("title", trend.label);
    item.appendChild(trendCell);

    const score = make("div", "candidate-score");
    score.appendChild(make("span", null, String(cand.score ?? 0)));
    score.appendChild(make("small", null, "score"));
    item.appendChild(score);

    list.appendChild(item);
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

  const notices = [];
  if (site.scoring_version !== 2) notices.push(STALE_DATA_MESSAGE);
  const warnings = Array.isArray(site.warnings) ? site.warnings : [];
  if (warnings.length > 0) notices.push("Data warnings: " + warnings.join(" · "));
  if (notices.length > 0) showNotice(notices.join(" "));
}

function readFilterState() {
  const search = document.getElementById("search");
  const opencode = document.getElementById("filter-opencode");
  const licence = document.getElementById("filter-licence");
  const showBlocked = document.getElementById("filter-show-blocked");
  const hideFlagged = document.getElementById("filter-hide-flagged");
  const sort = document.getElementById("sort");
  filterState.query = search ? search.value : "";
  filterState.opencodeOnly = Boolean(opencode && opencode.checked);
  filterState.licence = licence ? licence.value : "";
  filterState.showBlocked = Boolean(showBlocked && showBlocked.checked);
  filterState.hideFlagged = Boolean(hideFlagged && hideFlagged.checked);
  filterState.sort = sort && sort.value ? sort.value : "score";
}

function wireFilters() {
  const ids = ["search", "filter-opencode", "filter-licence", "filter-show-blocked", "filter-hide-flagged", "sort"];
  ids.forEach((id) => {
    const control = document.getElementById(id);
    if (!control) return;
    const eventName = id === "search" ? "input" : "change";
    control.addEventListener(eventName, () => {
      readFilterState();
      currentPage = 1;
      if (currentSite) renderCandidates(currentSite);
    });
  });
}

function wirePagination() {
  const step = (delta) => {
    currentPage += delta;
    if (currentSite) renderCandidates(currentSite);
  };
  const prev = document.getElementById("page-prev");
  const next = document.getElementById("page-next");
  if (prev) prev.addEventListener("click", () => step(-1));
  if (next) next.addEventListener("click", () => step(1));
}

function openTargetDetails() {
  let id = "";
  try {
    id = decodeURIComponent(location.hash.slice(1));
  } catch {
    return; // malformed percent-encoding in the hash: ignore it
  }
  const target = id ? document.getElementById(id) : null;
  if (target && target.tagName === "DETAILS") target.open = true;
}

async function init() {
  const generated = document.getElementById("last-generated");
  if (generated) generated.textContent = "Loading radar data…";
  readFilterState();
  wireFilters();
  wirePagination();
  openTargetDetails();
  await fetch(DATA_URL)
    .then((response) => {
      if (!response.ok) throw new Error(String(response.status));
      return response.json();
    })
    .then((site) => {
      if (!site || !Array.isArray(site.candidates)) {
        throw new Error("Malformed radar data");
      }
      currentSite = site;
      readFilterState();
      currentPage = 1;
      renderStatic(site);
      renderCandidates(site);
    })
    .catch(() => {
      if (generated) generated.textContent = "Data unavailable";
      showNotice(DATA_UNAVAILABLE_MESSAGE);
    });
}

document.addEventListener("DOMContentLoaded", init);

window.addEventListener("hashchange", openTargetDetails);
