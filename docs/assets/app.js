"use strict";

const DATA_URL = "data/radar.json";
const DATA_UNAVAILABLE_MESSAGE = "Radar data unavailable";
const PAGE_SIZE = 25;

const filterState = {
  query: "",
  opencodeOnly: false,
  licence: "",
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
  let text = total + (total === 1 ? " candidate · " : " candidates · ") + shown + " shown";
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
    list.appendChild(make("li", "empty-state", "No candidates match these filters."));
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

async function init() {
  const generated = document.getElementById("last-generated");
  if (generated) generated.textContent = "Loading radar data…";
  readFilterState();
  wireFilters();
  wirePagination();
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
      currentPage = 1;
      renderStatic(site);
      renderCandidates(site);
      renderAdopted(site);
      if (typeof renderTrends === "function") renderTrends(site);
    })
    .catch(() => showNotice(DATA_UNAVAILABLE_MESSAGE));
}

document.addEventListener("DOMContentLoaded", init);

const SVG_NS = "http://www.w3.org/2000/svg";
const TREND_METRICS = [
  { key: "stars", label: "GitHub stars (public)", className: "spark-stars" },
  { key: "clean_runs", label: "clean scorecard runs (internal)", className: "spark-clean" },
];

function renderSparkline(points, label) {
  const values = points.map((point) => Number(point && point.value) || 0);
  const width = 120;
  const height = 32;
  const padX = 3;
  const padY = 4;
  const min = Math.min(...values);
  const max = Math.max(...values);
  const span = max - min;
  const step = (width - padX * 2) / Math.max(values.length - 1, 1);
  const coords = values.map((value, index) => {
    const x = padX + index * step;
    const y = span === 0 ? height / 2 : padY + (1 - (value - min) / span) * (height - padY * 2);
    return x.toFixed(2) + "," + y.toFixed(2);
  });
  const svg = document.createElementNS(SVG_NS, "svg");
  svg.setAttribute("viewBox", "0 0 120 32");
  svg.setAttribute("role", "img");
  svg.setAttribute("aria-label", label);
  svg.setAttribute("class", "spark-svg");
  const polyline = document.createElementNS(SVG_NS, "polyline");
  polyline.setAttribute("points", coords.join(" "));
  polyline.setAttribute("fill", "none");
  polyline.setAttribute("stroke-width", "2");
  polyline.setAttribute("stroke-linecap", "round");
  polyline.setAttribute("stroke-linejoin", "round");
  svg.appendChild(polyline);
  return svg;
}

function renderTrendTable(points) {
  const details = make("details", "trend-table");
  details.appendChild(make("summary", null, "Data table"));
  const table = make("table");
  const tbody = make("tbody");
  if (points.length === 0) {
    const row = make("tr");
    row.appendChild(make("td", null, "No points yet"));
    tbody.appendChild(row);
  } else {
    points.forEach((point) => {
      const row = make("tr");
      const label = make("th", null, point && point.label !== undefined ? point.label : "unknown");
      label.setAttribute("scope", "row");
      row.appendChild(label);
      row.appendChild(make("td", null, point && point.value !== undefined ? point.value : ""));
      tbody.appendChild(row);
    });
  }
  table.appendChild(tbody);
  details.appendChild(table);
  return details;
}

function renderTrends(site) {
  const list = document.getElementById("trends-list");
  if (!list) return;
  list.textContent = "";
  const adopted = Array.isArray(site && site.adopted) ? site.adopted : [];
  const trends = site && site.trends && typeof site.trends === "object" ? site.trends : {};
  if (adopted.length === 0) {
    list.appendChild(make("p", "empty-state", "No adopted packs yet."));
    return;
  }
  adopted.forEach((entry) => {
    const card = make("article", "trend-card");
    card.dataset.packId = entry.id;
    const title = make("h3", "trend-title");
    title.appendChild(repoRef(entry.repo, entry.id || "unknown pack"));
    card.appendChild(title);
    card.appendChild(make("p", "trend-caption", "Stars (public, daily) and clean scorecard runs (internal, weekly)."));
    const series = make("div", "trend-series");
    const packTrends = trends[entry.id] && typeof trends[entry.id] === "object" ? trends[entry.id] : {};
    TREND_METRICS.forEach((metric) => {
      const trend = packTrends[metric.key] && typeof packTrends[metric.key] === "object"
        ? packTrends[metric.key]
        : { state: "collecting", count: 0, current: null, points: [] };
      const points = Array.isArray(trend.points) ? trend.points : [];
      const block = make("div", "trend-metric");
      block.appendChild(make("p", "trend-label", metric.label));
      if (trend.state === "ready" && points.length >= 2) {
        const spark = renderSparkline(points, metric.label);
        spark.classList.add(metric.className);
        block.appendChild(spark);
      } else {
        const count = Number.isFinite(Number(trend.count)) ? Number(trend.count) : 0;
        const current = trend.current !== null && trend.current !== undefined
          ? " · current " + trend.current
          : " · no data yet";
        block.appendChild(make("p", "trend-collecting", `collecting trend (${count}/2)${current}`));
      }
      block.appendChild(renderTrendTable(points));
      series.appendChild(block);
    });
    card.appendChild(series);
    list.appendChild(card);
  });
}
