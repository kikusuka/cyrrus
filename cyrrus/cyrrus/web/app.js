/* =============================================================
   Cyrrus Dashboard — app.js
   Vanilla JS, no framework, no eval, no innerHTML with data.
   CSP: default-src 'self'. All DOM built with createElement/textContent.
   ============================================================= */
"use strict";

/* ---- Translatable strings --------------------------------- */
const S = {
  appName: "Cyrrus",
  running: "Running",
  offline: "Offline",
  loading: "Loading\u2026",
  empty: "Nothing here yet",
  error: "Something went wrong",
  retry: "Retry",
  save: "Save",
  saved: "Saved",
  cancel: "Cancel",
  close: "Close",
  copy: "Copy",
  copied: "Copied!",
  confirm: "Confirm",
  delete: "Delete",
  forget: "Forget",
  export: "Export",
  add: "Add",
  search: "Search\u2026",
  back: "\u2190 Back",

  /* Nav */
  navHome: "Home",
  navKnowledge: "Knowledge",
  navSettings: "Settings",

  /* Home */
  sessions: "Sessions",
  activeFacts: "Active facts",
  superseded: "Superseded",
  tokensPerTurn: "Tokens / turn",
  uptime: "Uptime",
  address: "Address",
  sessionId: "Session",
  facts: "Facts",
  lastActive: "Last active",
  activity30d: "30-day activity",
  noSessions: "No sessions yet. Start using Cyrrus with an AI app to see activity here.",

  /* Session */
  tabFacts: "Facts",
  tabTrace: "Trace",
  tabHistory: "History",
  tabOverview: "Overview",
  factKey: "Key",
  factValue: "Value",
  factUpdated: "Updated",
  addFact: "Add a fact",
  forgetFact: "Forget this fact?",
  forgetFactBody: "This will permanently remove the fact. The AI will no longer receive it.",
  forgetSession: "Forget entire session?",
  forgetSessionBody: "This will permanently remove all facts and history for this session.",
  exportSession: "Export session data",
  noFacts: "No facts stored in this session yet.",

  /* Trace */
  traceTitle: "Last request trace",
  traceInjected: "tokens injected",
  traceIncluded: "Included",
  traceDropped: "Dropped",
  traceNoData: "No requests traced yet. Use an AI app through Cyrrus to see what gets sent.",
  traceValuesHidden: "Fact values are hidden. Enable \u201cShow trace values\u201d in Settings to see them.",
  whyDropped: "Why was this not sent?",
  reasonTopScore: "Highest relevance score",
  reasonBelowFloor: "Score below the relevance floor",
  reasonBelowRelativeFloor: "Score below the relative floor for this request",
  reasonMaxTokens: "Would exceed the token budget",
  reasonSuperseded: "Superseded by a newer value",
  reasonProfile: "Always-sent profile fact",
  reasonExpired: "Not used recently (expired)",

  /* History */
  historyTitle: "Value history",
  historySelect: "Select a fact key to see its history.",
  historyCurrent: "Current",
  historySuperseded: "Superseded",

  /* Knowledge */
  knowledgeTitle: "Knowledge",
  knowledgeDesc: "Give Cyrrus local documents to answer from. Files stay on this machine; excerpts are sent to your model only when relevant.",
  knowledgeAdd: "Add a file or folder",
  knowledgePathPlaceholder: "/path/to/docs or file.md",
  knowledgeIngest: "Ingest",
  knowledgeIngesting: "Ingesting\u2026",
  knowledgeSources: "Sources",
  knowledgeColPath: "Path",
  knowledgeColKind: "Type",
  knowledgeColChunks: "Chunks",
  knowledgeColAdded: "Added",
  knowledgeNoSources: "No documents ingested yet. Add a folder of notes, markdown, or text files.",
  knowledgeRemove: "Remove",
  knowledgeRemoveTitle: "Remove this source?",
  knowledgeRemoveBody: "Its chunks will be deleted and can no longer be retrieved. The files on disk are not touched.",
  knowledgeRemoved: "Source removed",
  knowledgeIngested: "Documents ingested",
  knowledgeSearchPlaceholder: "Search ingested documents\u2026",
  knowledgeResults: "Matching excerpts",
  knowledgeNoHits: "No matching excerpts.",
  knowledgePrivacy: "Document text is treated as untrusted data: excerpts are clearly marked in the prompt and are never used to create memories.",

  /* Settings */
  settingsTitle: "Settings",
  relevanceFloor: "Relevance floor",
  relevanceDesc: "How relevant a fact must be to get sent. Higher means fewer but more relevant facts.",
  traceValues: "Show trace values",
  traceValuesDesc: "Show the actual stored values in the trace view. Off by default for privacy.",
  retrievalMode: "Retrieval mode",
  retrievalBm25: "BM25 (keyword matching, runs locally, no external calls)",
  retrievalEmbedding: "Embedding (semantic search, needs an API endpoint)",
  retrievalHybrid: "Hybrid (both BM25 and embedding)",
  profileKeys: "Profile keys",
  profileKeysDesc: "Fact keys always considered for questions like \u201ctell me about myself\u201d. Comma-separated. Leave empty for the defaults; type \u201coff\u201d to disable profile memory.",
  provider: "Model provider",
  providerService: "Service",
  providerBaseUrl: "Base URL",
  providerModel: "Model",
  providerApiKey: "API key",
  providerKeySet: "Key is set",
  providerKeyNotSet: "No key configured",
  providerKeyPlaceholder: "Enter new key (write-only, never displayed)",
  privacyNote: "When using embedding retrieval, the text of stored facts is sent to the endpoint you configure above. No data leaves your machine with BM25.",
  validationError: "Please fix the errors below.",
  restartRequired: "Settings saved. Restart Cyrrus to apply changes.",

  /* Setup */
  setupWelcome: "Welcome to Cyrrus",
  setupSubtitle: "Let\u2019s connect your AI model in a few seconds.",
  setupStep1: "Pick your model provider",
  setupStep1Desc: "Cyrrus works with any OpenAI-compatible API. Local services are detected automatically.",
  setupDetected: "Detected on your machine",
  setupOther: "Other providers",
  setupStep2: "Enter your API key",
  setupStep2Desc: "This key is stored locally and never sent anywhere except the provider you chose.",
  setupStep2Skip: "This provider does not need an API key.",
  setupStep3: "You\u2019re all set!",
  setupStep3Desc: "Put this address in your AI app as the API base URL.",
  setupGatewayLabel: "Your Cyrrus address",
  setupNext: "Cyrrus will sit between your app and the model, remembering what matters across conversations.",
  setupContinue: "Continue",
  setupFinish: "Open dashboard",

  /* Provider names */
  provOllama: "Ollama",
  provOllamaDesc: "Local models, no API key needed",
  provOpenAI: "OpenAI",
  provOpenAIDesc: "GPT-4, GPT-3.5 and other models",
  provAnthropic: "Anthropic",
  provAnthropicDesc: "Claude models",
  provCustom: "Custom endpoint",
  provCustomDesc: "Any OpenAI-compatible API",

  /* Offline */
  offlineTitle: "Cyrrus is not running",
  offlineMessage: "Start the Cyrrus gateway to use this dashboard.",

  /* Auth */
  authTitle: "Access key required",
  authMessage: "Enter the access key to continue.",
  authLabel: "Access key",
  authSubmit: "Unlock",
  authError: "Invalid access key. Please try again.",

  /* Shortcuts */
  shortcutsTitle: "Keyboard shortcuts",
  shortcutSearch: "Focus search",
  shortcutHelp: "Show keyboard shortcuts",
  shortcutAddFact: "Add a fact",
  shortcutEsc: "Close dialog / go back",
  shortcutTheme: "Toggle theme",
  shortcutNavHome: "Go to home",
  shortcutNavSettings: "Go to settings",
  shortcutRefresh: "Refresh data",

  /* Footer */
  footerHints: [
    { key: "/", label: "Search" },
    { key: "?", label: "Help" },
    { key: "n", label: "Add" },
    { key: "Esc", label: "Back" },
  ],
};

/* ---- Helpers ---------------------------------------------- */
function el(tag, attrs, children) {
  const e = document.createElement(tag);
  if (attrs) {
    for (const [k, v] of Object.entries(attrs)) {
      if (k === "className") e.className = v;
      else if (k === "dataset") Object.assign(e.dataset, v);
      else if (k.startsWith("on") && typeof v === "function") {
        e.addEventListener(k.slice(2).toLowerCase(), v);
      }
      else if (k === "style") Object.assign(e.style, v);
      else e.setAttribute(k, v);
    }
  }
  if (children != null) {
    if (!Array.isArray(children)) children = [children];
    for (const c of children) {
      if (c == null) continue;
      e.appendChild(typeof c === "string" ? document.createTextNode(c) : c);
    }
  }
  return e;
}

function clearEl(e) { while (e.firstChild) e.removeChild(e.firstChild); }

function formatUptime(seconds) {
  if (seconds < 60) return seconds + "s";
  if (seconds < 3600) return Math.floor(seconds / 60) + "m";
  const h = Math.floor(seconds / 3600);
  const m = Math.floor((seconds % 3600) / 60);
  return h + "h " + m + "m";
}

function formatDate(iso) {
  if (!iso) return "\u2014";
  const d = new Date(iso);
  const now = new Date();
  const diff = now - d;
  if (diff < 60000) return "just now";
  if (diff < 3600000) return Math.floor(diff / 60000) + "m ago";
  if (diff < 86400000) return Math.floor(diff / 3600000) + "h ago";
  return d.toLocaleDateString(undefined, { month: "short", day: "numeric" });
}

function friendlyReason(reason) {
  const map = {
    top_score: S.reasonTopScore,
    below_floor: S.reasonBelowFloor,
    below_relative_floor: S.reasonBelowRelativeFloor,
    max_tokens: S.reasonMaxTokens,
    superseded: S.reasonSuperseded,
    profile: S.reasonProfile,
    expired: S.reasonExpired,
    included: "Matched this request",
    pinned: "Pinned fact",
    "below threshold": "Below the score threshold",
    "beyond embedding cap": "Held back by the embedding cap",
    "over fact cap": "Over the per-session fact cap",
    "over token budget": S.reasonMaxTokens,
    "over knowledge budget": "Over the knowledge token budget",
    "ghost expired": "Aged out of the tray",
  };
  return map[reason] || reason.replace(/_/g, " ");
}

/* ---- API layer -------------------------------------------- */
const params = new URLSearchParams(window.location.search);
const MOCK = params.get("mock") === "1";
const MOCK_STATE = params.get("state") || "default";

function getToken() {
  const meta = document.querySelector('meta[name="cyrrus-ui-token"]');
  return meta ? meta.getAttribute("content") : "";
}

let bearerKey = "";

async function api(path, opts) {
  if (MOCK) return mockApi(path, opts);

  const url = "/cyrrus/api/v1/" + path;
  const headers = { "Accept": "application/json" };
  const method = (opts && opts.method) || "GET";

  if (method !== "GET") {
    headers["X-Cyrrus-UI"] = getToken();
    headers["Content-Type"] = "application/json";
  }
  if (bearerKey) {
    headers["Authorization"] = "Bearer " + bearerKey;
  }

  const fetchOpts = { method: method, headers: headers };
  if (opts && opts.body) {
    fetchOpts.body = JSON.stringify(opts.body);
  }

  let res;
  try {
    res = await fetch(url, fetchOpts);
  } catch (e) {
    throw { offline: true, message: S.offlineTitle };
  }

  if (res.status === 204) return null;
  if (res.status === 401) throw { status: 401, message: S.authTitle };

  const data = await res.json();
  if (!res.ok) {
    const err = data.error || {};
    throw { status: res.status, code: err.code, message: err.message || S.error };
  }
  return data;
}

/* ---- Mock API --------------------------------------------- */
const mockCache = {};

async function loadMock(name) {
  if (mockCache[name]) return JSON.parse(JSON.stringify(mockCache[name]));
  const res = await fetch("mock/" + name + ".json");
  if (!res.ok) throw new Error("Mock fixture not found: " + name);
  const data = await res.json();
  mockCache[name] = data;
  return JSON.parse(JSON.stringify(data));
}

async function mockApi(path, opts) {
  await new Promise(r => setTimeout(r, 150 + Math.random() * 200));

  if (MOCK_STATE === "auth") throw { status: 401, message: S.authTitle };
  if (MOCK_STATE === "offline") throw { offline: true, message: S.offlineTitle };
  if (MOCK_STATE === "error") throw { status: 500, message: "Internal gateway error (mock)" };

  const method = (opts && opts.method) || "GET";

  if (path === "capabilities") return loadMock("capabilities");
  if (path === "overview") {
    if (MOCK_STATE === "empty") return loadMock("overview_empty");
    return loadMock("overview");
  }
  if (path === "sessions") {
    if (MOCK_STATE === "empty") return loadMock("sessions_empty");
    return loadMock("sessions");
  }
  if (path === "settings") return loadMock("settings");
  if (path === "setup/status") {
    if (MOCK_STATE === "setup") return loadMock("setup_status");
    return loadMock("setup_status_done");
  }

  if (path === "trace/last") return loadMock("trace");

  if (method === "PUT" && path === "settings") {
    if (MOCK_STATE === "validation") {
      throw { status: 422, code: "validation_error", message: "min_relative_score must be between 0 and 1" };
    }
    return { saved: true, restart_required: false };
  }

  if (method === "POST" && path === "setup") {
    return { saved: true, gateway_url: "http://127.0.0.1:8787/v1" };
  }

  /* knowledge (M4.1) */
  if (path === "knowledge/sources") {
    if (method === "GET") {
      return { sources: [
        { path: "/docs/handbook.txt", kind: "text", size: 2048, mtime: 0, ingested_at: 0, chunks: 4 },
        { path: "/docs/api.md", kind: "text", size: 4096, mtime: 0, ingested_at: 0, chunks: 9 },
      ]};
    }
    if (method === "POST") return { ok: true, sources: 1, chunks: 3, skipped: [] };
    if (method === "DELETE") return { ok: true, removed: true };
  }
  if (path === "knowledge/search") {
    return { hits: [
      { slide_id: "doc_1", source: "/docs/handbook.txt", source_name: "handbook.txt",
        chunk_index: 0, score: 4.2, tokens: 64, excerpt: "The on-call rotation changes every two weeks." },
    ]};
  }

  /* sessions/{id}/... */
  const sessMatch = path.match(/^sessions\/([^/]+)\/(.+)$/);
  if (sessMatch) {
    const sub = sessMatch[2];
    if (sub.startsWith("facts")) {
      if (method === "POST") {
        const body = opts && opts.body;
        return { key: body.key, value: body.value, updated_at: new Date().toISOString(), valid_at: new Date().toISOString(), invalid_at: null };
      }
      if (method === "DELETE") return null;
      return loadMock("facts_" + sessMatch[1]).catch(() => loadMock("facts"));
    }
    if (sub.startsWith("history")) return loadMock("history");
    if (sub === "export") return loadMock("facts");
  }
  if (path.match(/^sessions\/[^/]+$/) && method === "DELETE") return null;

  throw { status: 404, message: "Not found" };
}

/* ---- State ------------------------------------------------ */
const state = {
  screen: "loading",   /* loading, setup, home, session, settings, offline, auth */
  sessionId: null,
  sessionTab: "facts",
  setupStep: 0,
  setupProvider: null,
  setupService: null,
  setupBaseUrl: "",
  setupModel: "",
  setupKey: "",
  setupDetected: [],
  capabilities: null,
  overview: null,
  sessions: null,
  facts: null,
  trace: null,
  history: null,
  settings: null,
  knowledge: null,
  knowledgeQuery: "",
  knowledgeHits: null,
  searchQuery: "",
  historyKey: "",
  error: null,
};

/* ---- App / Router ----------------------------------------- */
const appRoot = document.getElementById("main-content");
const dialogRoot = document.getElementById("dialog-root");
const toastRoot = document.getElementById("toast-container");

function navigate(screen, extra) {
  state.screen = screen;
  state.error = null;
  if (extra) Object.assign(state, extra);
  render();
  window.scrollTo(0, 0);
  appRoot.focus({ preventScroll: true });
}

async function boot() {
  try {
    const [caps, setupStatus] = await Promise.all([
      api("capabilities"),
      api("setup/status"),
    ]);
    state.capabilities = caps;

    if (!setupStatus.onboarded && caps.features.setup) {
      state.setupDetected = setupStatus.detected || [];
      navigate("setup", { setupStep: 0 });
      return;
    }
    await loadHome();
  } catch (e) {
    if (e.status === 401) { navigate("auth"); return; }
    if (e.offline) { navigate("offline"); return; }
    state.error = e.message || S.error;
    navigate("home");
  }
}

async function loadHome() {
  navigate("loading");
  try {
    const [ov, sess] = await Promise.all([api("overview"), api("sessions")]);
    state.overview = ov;
    state.sessions = sess;
    navigate("home");
  } catch (e) {
    if (e.status === 401) { navigate("auth"); return; }
    if (e.offline) { navigate("offline"); return; }
    state.error = e.message || S.error;
    navigate("home");
  }
}

async function loadSession(id) {
  state.sessionId = id;
  state.sessionTab = "facts";
  state.searchQuery = "";
  state.historyKey = "";
  navigate("loading");
  try {
    const [facts, trace] = await Promise.all([
      api("sessions/" + encodeURIComponent(id) + "/facts"),
      api("trace/last").catch(() => ({ available: false })),
    ]);
    state.facts = facts;
    state.trace = trace;
    state.history = null;
    navigate("session");
  } catch (e) {
    if (e.offline) { navigate("offline"); return; }
    state.error = e.message || S.error;
    navigate("session");
  }
}

async function loadHistory(sessionId, key) {
  state.historyKey = key;
  try {
    const h = await api("sessions/" + encodeURIComponent(sessionId) + "/history?key=" + encodeURIComponent(key));
    state.history = h;
    render();
  } catch (e) {
    toast(e.message || S.error, "error");
  }
}

async function loadSettings() {
  navigate("loading");
  try {
    const s = await api("settings");
    state.settings = s;
    navigate("settings");
  } catch (e) {
    if (e.offline) { navigate("offline"); return; }
    state.error = e.message || S.error;
    navigate("settings");
  }
}

async function loadKnowledge() {
  navigate("loading");
  try {
    const k = await api("knowledge/sources");
    state.knowledge = k;
    state.knowledgeHits = null;
    state.knowledgeQuery = "";
    navigate("knowledge");
  } catch (e) {
    if (e.status === 404) { state.knowledge = { sources: [], disabled: true }; navigate("knowledge"); return; }
    if (e.offline) { navigate("offline"); return; }
    state.error = e.message || S.error;
    navigate("knowledge");
  }
}

async function ingestKnowledge(path, input) {
  try {
    const result = await api("knowledge/sources", { method: "POST", body: { path: path } });
    const skipped = (result.skipped && result.skipped.length) ? " (" + result.skipped.length + " skipped)" : "";
    toast(S.knowledgeIngested + ": " + result.chunks + " chunks" + skipped, "success");
    input.value = "";
    await loadKnowledge();
  } catch (e) {
    toast(e.message || S.error, "error");
  }
}

function confirmRemoveKnowledge(path) {
  showDialog(S.knowledgeRemoveTitle, path + "\n\n" + S.knowledgeRemoveBody, [
    { label: S.cancel, cls: "btn-secondary", focus: true, action: closeDialog },
    { label: S.knowledgeRemove, cls: "btn-danger", action: async () => {
      try {
        await api("knowledge/sources", { method: "DELETE", body: { path: path } });
        toast(S.knowledgeRemoved, "success");
        closeDialog();
        loadKnowledge();
      } catch (e) { toast(e.message || S.error, "error"); }
    }},
  ]);
}

async function searchKnowledge(query) {
  state.knowledgeQuery = query;
  try {
    const res = await api("knowledge/search?q=" + encodeURIComponent(query));
    state.knowledgeHits = res.hits || [];
    render();
  } catch (e) {
    toast(e.message || S.error, "error");
  }
}

/* ---- Render dispatcher ------------------------------------ */
function render() {
  clearEl(appRoot);
  clearEl(dialogRoot);

  switch (state.screen) {
    case "loading": renderLoading(); break;
    case "setup":   renderSetup();   break;
    case "home":    renderHome();    break;
    case "session": renderSession(); break;
    case "knowledge":renderKnowledge();break;
    case "settings":renderSettings();break;
    case "offline": renderOffline(); break;
    case "auth":    renderAuth();    break;
    default:        renderLoading();
  }
}

/* ---- Topbar (shared across home/session/settings) --------- */
function renderTopbar(active) {
  const brand = el("button", { className: "topbar-brand", "aria-label": "Cyrrus home", onClick: () => loadHome() }, [
    el("span", { className: "topbar-logo", "aria-hidden": "true" }, "\u2601"),
    el("span", {}, S.appName),
  ]);

  const navItems = [
    { id: "home", label: S.navHome, action: () => loadHome() },
    { id: "knowledge", label: S.navKnowledge, action: () => loadKnowledge() },
    { id: "settings", label: S.navSettings, action: () => loadSettings() },
  ];

  const nav = el("nav", { className: "topbar-nav", "aria-label": "Main navigation" },
    navItems.map(n => {
      const btn = el("button", {
        className: "topbar-link",
        "aria-current": n.id === active ? "page" : null,
        onClick: n.action,
      }, n.label);
      if (n.id === active) btn.classList.add("active");
      return btn;
    })
  );

  const themeBtn = el("button", {
    className: "theme-toggle",
    "aria-label": "Toggle theme",
    title: "Toggle theme",
    onClick: toggleTheme,
  }, getThemeIcon());

  const bar = el("header", { className: "topbar", role: "banner" }, [brand, nav, el("div", { className: "topbar-actions" }, [themeBtn])]);
  appRoot.appendChild(bar);
}

function getThemeIcon() {
  const theme = document.documentElement.getAttribute("data-theme");
  if (theme === "dark") return "\u2600"; /* sun */
  if (theme === "light") return "\u263D"; /* moon */
  /* auto - check system */
  return window.matchMedia("(prefers-color-scheme: dark)").matches ? "\u2600" : "\u263D";
}

function toggleTheme() {
  const root = document.documentElement;
  const current = root.getAttribute("data-theme");
  const sysDark = window.matchMedia("(prefers-color-scheme: dark)").matches;

  let next;
  if (!current) next = sysDark ? "light" : "dark";
  else if (current === "dark") next = "light";
  else next = "dark";

  root.setAttribute("data-theme", next);
  try { localStorage.setItem("cyrrus-theme", next); } catch (e) { /* ok */ }
  render();
}

/* ---- Footer ----------------------------------------------- */
function renderFooter() {
  const hints = S.footerHints.map(h =>
    el("span", { className: "footer-hint" }, [
      el("span", { className: "kbd" }, h.key),
      el("span", {}, " " + h.label),
    ])
  );
  appRoot.appendChild(el("footer", { className: "app-footer", role: "contentinfo" }, hints));
}

/* ---- Loading screen --------------------------------------- */
function renderLoading() {
  appRoot.appendChild(
    el("div", { className: "state-screen", role: "status", "aria-label": S.loading }, [
      el("div", { className: "spinner", "aria-hidden": "true" }),
      el("p", { className: "state-message" }, S.loading),
    ])
  );
}

/* ---- Offline screen --------------------------------------- */
function renderOffline() {
  renderTopbar(null);
  appRoot.appendChild(
    el("div", { className: "state-screen" }, [
      el("div", { className: "state-icon", "aria-hidden": "true" }, "\u26A0"),
      el("h1", { className: "state-title" }, S.offlineTitle),
      el("p", { className: "state-message" }, S.offlineMessage),
      el("button", { className: "btn btn-primary", onClick: () => boot() }, S.retry),
    ])
  );
  renderFooter();
}

/* ---- Auth screen ------------------------------------------ */
function renderAuth() {
  const container = el("div", { className: "auth-screen" });
  container.appendChild(el("div", { className: "state-icon", "aria-hidden": "true" }, "\uD83D\uDD12"));
  container.appendChild(el("h1", { className: "state-title" }, S.authTitle));
  container.appendChild(el("p", { className: "state-message" }, S.authMessage));

  const form = el("form", { className: "panel", onSubmit: async (e) => {
    e.preventDefault();
    const inp = form.querySelector("input");
    bearerKey = inp.value.trim();
    boot();
  }});

  const group = el("div", { className: "form-group" });
  group.appendChild(el("label", { className: "form-label", for: "auth-key" }, S.authLabel));
  group.appendChild(el("input", { className: "form-input", id: "auth-key", type: "password", autocomplete: "off", required: "true" }));
  form.appendChild(group);
  form.appendChild(el("button", { className: "btn btn-primary btn-lg", type: "submit", style: { width: "100%" } }, S.authSubmit));
  container.appendChild(form);
  appRoot.appendChild(container);
}

/* ---- Setup wizard ----------------------------------------- */
function renderSetup() {
  const container = el("div", { className: "setup-container" });

  /* Progress dots */
  const progress = el("div", { className: "setup-progress", "aria-label": "Step " + (state.setupStep + 1) + " of 3" });
  for (let i = 0; i < 3; i++) {
    const dot = el("div", { className: "setup-dot" });
    if (i < state.setupStep) dot.classList.add("done");
    if (i === state.setupStep) dot.classList.add("active");
    progress.appendChild(dot);
  }
  container.appendChild(progress);

  if (state.setupStep === 0) renderSetupStep1(container);
  else if (state.setupStep === 1) renderSetupStep2(container);
  else renderSetupStep3(container);

  appRoot.appendChild(container);
}

function renderSetupStep1(container) {
  container.appendChild(el("h1", { className: "setup-title" }, S.setupWelcome));
  container.appendChild(el("p", { className: "setup-subtitle" }, S.setupSubtitle));

  const opts = el("div", { className: "provider-options" });

  /* Detected services first */
  if (state.setupDetected.length > 0) {
    opts.appendChild(el("span", { className: "section-label" }, S.setupDetected));
    for (const det of state.setupDetected) {
      const opt = makeProviderOption(det.service, det.base_url, det.models, true);
      opts.appendChild(opt);
    }
  }

  /* Other providers */
  opts.appendChild(el("span", { className: "section-label mt-4" }, S.setupOther));
  const others = [
    { service: "openai", name: S.provOpenAI, desc: S.provOpenAIDesc },
    { service: "anthropic", name: S.provAnthropic, desc: S.provAnthropicDesc },
    { service: "custom", name: S.provCustom, desc: S.provCustomDesc },
  ];
  /* Don't repeat detected services */
  const detectedServices = state.setupDetected.map(d => d.service);
  for (const o of others) {
    if (detectedServices.indexOf(o.service) >= 0) continue;
    const opt = makeProviderOption(o.service, "", [], false, o.name, o.desc);
    opts.appendChild(opt);
  }

  container.appendChild(opts);
}

function makeProviderOption(service, baseUrl, models, detected, name, desc) {
  const displayName = name || (service.charAt(0).toUpperCase() + service.slice(1));
  const displayDesc = desc || (baseUrl || "");

  const opt = el("div", {
    className: "provider-option",
    role: "option",
    tabindex: "0",
    "aria-selected": state.setupService === service ? "true" : "false",
    onClick: () => selectProvider(service, baseUrl, models),
    onKeydown: (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); selectProvider(service, baseUrl, models); } },
  }, [
    el("div", {}, [
      el("div", { className: "provider-name" }, displayName),
      el("div", { className: "provider-desc" }, displayDesc),
      detected ? el("div", { className: "provider-detected" }, "\u2713 " + S.setupDetected.toLowerCase()) : null,
      models && models.length ? el("div", { className: "provider-desc" }, "Models: " + models.join(", ")) : null,
    ]),
  ]);

  if (state.setupService === service) opt.classList.add("selected");
  return opt;
}

function selectProvider(service, baseUrl, models) {
  state.setupService = service;
  state.setupBaseUrl = baseUrl || "";
  state.setupModel = (models && models.length) ? models[0] : "";
  state.setupProvider = service;

  /* Advance to step 2 */
  const needsKey = service !== "ollama";
  state.setupStep = 1;
  render();
}

function renderSetupStep2(container) {
  container.appendChild(el("h1", { className: "setup-title" }, S.setupStep2));

  const needsKey = state.setupService !== "ollama";

  if (!needsKey) {
    container.appendChild(el("p", { className: "setup-subtitle" }, S.setupStep2Skip));

    /* Base URL and model fields for non-key providers */
    if (!state.setupBaseUrl) {
      const form = el("form", { onSubmit: (e) => { e.preventDefault(); submitSetup(); } });
      const g1 = el("div", { className: "form-group", style: { textAlign: "left" } });
      g1.appendChild(el("label", { className: "form-label", for: "setup-url" }, S.providerBaseUrl));
      g1.appendChild(el("input", { className: "form-input", id: "setup-url", type: "url", value: state.setupBaseUrl, required: "true",
        onInput: (e) => { state.setupBaseUrl = e.target.value; }
      }));
      form.appendChild(g1);
      const g2 = el("div", { className: "form-group", style: { textAlign: "left" } });
      g2.appendChild(el("label", { className: "form-label", for: "setup-model" }, S.providerModel));
      g2.appendChild(el("input", { className: "form-input", id: "setup-model", type: "text", value: state.setupModel,
        onInput: (e) => { state.setupModel = e.target.value; }
      }));
      form.appendChild(g2);
      form.appendChild(el("button", { className: "btn btn-primary btn-lg", type: "submit", style: { width: "100%", marginTop: "16px" } }, S.setupContinue));
      container.appendChild(form);
    } else {
      container.appendChild(
        el("button", { className: "btn btn-primary btn-lg mt-4", onClick: () => submitSetup() }, S.setupContinue)
      );
    }
    return;
  }

  container.appendChild(el("p", { className: "setup-subtitle" }, S.setupStep2Desc));

  const form = el("form", { onSubmit: (e) => { e.preventDefault(); submitSetup(); } });

  if (state.setupService === "custom") {
    const g0 = el("div", { className: "form-group", style: { textAlign: "left" } });
    g0.appendChild(el("label", { className: "form-label", for: "setup-url" }, S.providerBaseUrl));
    g0.appendChild(el("input", { className: "form-input", id: "setup-url", type: "url", placeholder: "https://api.example.com/v1", required: "true",
      onInput: (e) => { state.setupBaseUrl = e.target.value; }
    }));
    form.appendChild(g0);

    const g1 = el("div", { className: "form-group", style: { textAlign: "left" } });
    g1.appendChild(el("label", { className: "form-label", for: "setup-model" }, S.providerModel));
    g1.appendChild(el("input", { className: "form-input", id: "setup-model", type: "text", placeholder: "model-name",
      onInput: (e) => { state.setupModel = e.target.value; }
    }));
    form.appendChild(g1);
  }

  const g2 = el("div", { className: "form-group", style: { textAlign: "left" } });
  g2.appendChild(el("label", { className: "form-label", for: "setup-key" }, S.providerApiKey));
  g2.appendChild(el("input", { className: "form-input", id: "setup-key", type: "password", autocomplete: "off", required: "true",
    placeholder: S.providerKeyPlaceholder,
    onInput: (e) => { state.setupKey = e.target.value; }
  }));
  g2.appendChild(el("span", { className: "form-hint" }, S.setupStep2Desc));
  form.appendChild(g2);
  form.appendChild(el("button", { className: "btn btn-primary btn-lg", type: "submit", style: { width: "100%", marginTop: "16px" } }, S.setupContinue));
  container.appendChild(form);
}

async function submitSetup() {
  try {
    const body = {
      service: state.setupService,
      base_url: state.setupBaseUrl,
      model: state.setupModel,
    };
    if (state.setupKey) body.api_key = state.setupKey;
    const res = await api("setup", { method: "POST", body: body });
    state.setupStep = 2;
    state.gatewayUrl = res.gateway_url;
    render();
  } catch (e) {
    toast(e.message || S.error, "error");
  }
}

function renderSetupStep3(container) {
  container.appendChild(el("div", { className: "success-icon", "aria-hidden": "true" }, "\u2713"));
  container.appendChild(el("h1", { className: "setup-title" }, S.setupStep3));
  container.appendChild(el("p", { className: "setup-subtitle" }, S.setupStep3Desc));

  const url = state.gatewayUrl || "http://127.0.0.1:8787/v1";
  container.appendChild(el("span", { className: "section-label" }, S.setupGatewayLabel));
  container.appendChild(el("div", { className: "gateway-url-display" }, url));

  container.appendChild(el("button", {
    className: "btn btn-primary btn-lg mt-4",
    onClick: () => copyText(url),
  }, [el("span", {}, S.copy)]));

  container.appendChild(el("p", { className: "text-muted text-sm mt-4" }, S.setupNext));
  container.appendChild(el("button", {
    className: "btn btn-secondary mt-2",
    onClick: () => loadHome(),
  }, S.setupFinish));
}

/* ---- Home screen ------------------------------------------ */
function renderHome() {
  renderTopbar("home");

  if (state.error) {
    renderError(state.error);
    renderFooter();
    return;
  }

  const ov = state.overview;
  if (!ov) { renderEmpty(S.noSessions); renderFooter(); return; }

  /* Status bar */
  const gw = ov.gateway;
  const statusBar = el("div", { className: "panel flex-between gap-2", style: { flexWrap: "wrap" } });
  const statusLeft = el("div", { style: { display: "flex", alignItems: "center", gap: "8px", flexWrap: "wrap" } });
  statusLeft.appendChild(el("span", { className: "status-dot status-dot-running", "aria-hidden": "true" }));
  statusLeft.appendChild(el("span", { className: "badge badge-success" }, S.running));

  const addr = gw.host + ":" + gw.port;
  const urlBox = el("div", { className: "gateway-url-box" }, [
    el("span", {}, addr),
    el("button", { className: "btn btn-ghost btn-sm copy-btn", onClick: () => copyText("http://" + addr + "/v1"), "aria-label": S.copy }, S.copy),
  ]);
  statusLeft.appendChild(urlBox);
  statusLeft.appendChild(el("span", { className: "text-muted text-sm" }, S.uptime + ": " + formatUptime(gw.uptime_s)));
  statusBar.appendChild(statusLeft);

  if (ov.provider && ov.provider.configured) {
    const prov = el("span", { className: "badge badge-info" }, ov.provider.service + " / " + ov.provider.model);
    statusBar.appendChild(prov);
  }
  appRoot.appendChild(statusBar);

  /* Stats */
  const stats = el("div", { className: "stats-grid" });
  const statItems = [
    { value: ov.counts.sessions, label: S.sessions },
    { value: ov.counts.facts_active, label: S.activeFacts },
    { value: ov.counts.facts_superseded, label: S.superseded },
    { value: ov.tokens.avg_injected_per_turn.toFixed(1), label: S.tokensPerTurn },
  ];
  for (const si of statItems) {
    stats.appendChild(el("div", { className: "stat-card" }, [
      el("div", { className: "stat-value" }, String(si.value)),
      el("div", { className: "stat-label" }, si.label),
    ]));
  }
  appRoot.appendChild(stats);

  /* Sessions table */
  const sessPanel = el("div", { className: "panel" });
  sessPanel.appendChild(el("div", { className: "panel-header" }, [
    el("span", { className: "panel-title" }, S.sessions),
  ]));

  const items = state.sessions && state.sessions.items;
  if (!items || items.length === 0) {
    sessPanel.appendChild(renderEmptyInline(S.noSessions));
    appRoot.appendChild(sessPanel);
    renderFooter();
    return;
  }

  const table = el("table", { className: "data-table data-table-responsive" });

  const thead = el("thead", {}, [
    el("tr", {}, [
      el("th", { scope: "col" }, S.sessionId),
      el("th", { scope: "col" }, S.facts),
      el("th", { scope: "col" }, S.lastActive),
      el("th", { scope: "col" }, S.activity30d),
    ]),
  ]);
  table.appendChild(thead);

function handleTableArrowKey(e, row) {
  if (e.key === "ArrowDown") {
    e.preventDefault();
    const next = row.nextElementSibling;
    if (next) next.focus();
  } else if (e.key === "ArrowUp") {
    e.preventDefault();
    const prev = row.previousElementSibling;
    if (prev) prev.focus();
  }
}

  const tbody = el("tbody", {});
  for (let i = 0; i < items.length; i++) {
    const s = items[i];
    const row = el("tr", {
      role: "link",
      tabindex: "0",
      "aria-label": "Session " + s.id,
      onClick: () => loadSession(s.id),
      onKeydown: (e) => {
        if (e.key === "Enter" || e.key === " ") { e.preventDefault(); loadSession(s.id); }
        else handleTableArrowKey(e, row);
      },
    }, [
      el("td", { dataset: { label: S.sessionId } }, [
        el("span", { className: "text-mono" }, s.id),
      ]),
      el("td", { dataset: { label: S.facts } }, String(s.facts_active)),
      el("td", { dataset: { label: S.lastActive } }, formatDate(s.last_active)),
      el("td", { dataset: { label: S.activity30d } }, [renderSparkline(s.activity_30d)]),
    ]);
    tbody.appendChild(row);
  }
  table.appendChild(tbody);
  sessPanel.appendChild(table);
  appRoot.appendChild(sessPanel);
  renderFooter();
}

function renderSparkline(data) {
  if (!data || !data.length) return el("span", { className: "text-muted" }, "\u2014");
  const max = Math.max.apply(null, data) || 1;
  const container = el("div", { className: "sparkline", "aria-label": "30-day activity", role: "img" });
  for (let i = 0; i < data.length; i++) {
    const v = data[i];
    const h = Math.max(1, Math.round((v / max) * 18));
    const heat = v === 0 ? 0 : Math.min(5, Math.ceil((v / max) * 5));
    const bar = el("div", { className: "sparkline-bar" });
    bar.style.height = h + "px";
    bar.style.background = "var(--heat-" + heat + ")";
    container.appendChild(bar);
  }
  return container;
}

/* ---- Session screen --------------------------------------- */
function renderSession() {
  renderTopbar("home");

  /* Back + header */
  const header = el("div", { className: "session-header" });
  header.appendChild(el("button", { className: "back-btn", onClick: () => loadHome(), "aria-label": "Back to sessions" }, S.back));
  header.appendChild(el("span", { className: "session-id" }, state.sessionId));

  const headerActions = el("div", { style: { display: "flex", gap: "8px", marginLeft: "auto" } });
  headerActions.appendChild(el("button", { className: "btn btn-secondary btn-sm", onClick: () => exportSession() }, S.export));
  headerActions.appendChild(el("button", { className: "btn btn-danger btn-sm", onClick: () => confirmForgetSession() }, S.forget + " session"));
  header.appendChild(headerActions);
  appRoot.appendChild(header);

  if (state.error) { renderError(state.error); renderFooter(); return; }

  /* Tabs */
  const tabs = el("div", { className: "tabs", role: "tablist" });
  const tabDefs = [
    { id: "facts", label: S.tabFacts },
    { id: "trace", label: S.tabTrace },
    { id: "history", label: S.tabHistory },
    { id: "overview", label: S.tabOverview },
  ];
  for (const t of tabDefs) {
    const btn = el("button", {
      className: "tab-btn",
      role: "tab",
      "aria-selected": state.sessionTab === t.id ? "true" : "false",
      "aria-controls": "panel-" + t.id,
      id: "tab-" + t.id,
      onClick: () => switchTab(t.id),
      onKeydown: (e) => {
        if (e.key === "ArrowRight") {
          e.preventDefault();
          const next = btn.nextElementSibling || tabs.firstElementChild;
          if (next) { next.focus(); next.click(); }
        } else if (e.key === "ArrowLeft") {
          e.preventDefault();
          const prev = btn.previousElementSibling || tabs.lastElementChild;
          if (prev) { prev.focus(); prev.click(); }
        }
      },
    }, t.label);
    tabs.appendChild(btn);
  }
  appRoot.appendChild(tabs);

  /* Tab panels */
  for (const t of tabDefs) {
    const panel = el("div", {
      className: "tab-panel",
      role: "tabpanel",
      id: "panel-" + t.id,
      "aria-hidden": state.sessionTab === t.id ? "false" : "true",
      "aria-labelledby": "tab-" + t.id,
    });
    if (state.sessionTab === t.id) {
      switch (t.id) {
        case "facts": renderFactsTab(panel); break;
        case "trace": renderTraceTab(panel); break;
        case "history": renderHistoryTab(panel); break;
        case "overview": renderOverviewTab(panel); break;
      }
    }
    appRoot.appendChild(panel);
  }

  renderFooter();
}

function switchTab(tabId) {
  state.sessionTab = tabId;
  render();
}

/* Facts tab */
function renderFactsTab(panel) {
  /* Search + Add bar */
  const toolbar = el("div", { className: "flex-between gap-2 mb-4", style: { flexWrap: "wrap" } });

  const searchBox = el("div", { className: "search-box" });
  searchBox.appendChild(el("span", { className: "search-icon", "aria-hidden": "true" }, "\uD83D\uDD0D"));
  const searchInput = el("input", {
    className: "form-input",
    type: "search",
    placeholder: S.search,
    id: "fact-search",
    "aria-label": S.search,
    value: state.searchQuery,
    onInput: (e) => { state.searchQuery = e.target.value; renderFactsContent(); },
  });
  searchBox.appendChild(searchInput);
  searchBox.appendChild(el("span", { className: "search-hint" }, [el("span", { className: "kbd" }, "/")]));
  toolbar.appendChild(searchBox);

  toolbar.appendChild(el("button", {
    className: "btn btn-primary btn-sm",
    onClick: () => showAddFactDialog(),
    "aria-label": S.addFact,
  }, [el("span", {}, "+ " + S.add)]));

  panel.appendChild(toolbar);

  /* Facts content area */
  const content = el("div", { id: "facts-content" });
  panel.appendChild(content);
  renderFactsContent();
}

function renderFactsContent() {
  const content = document.getElementById("facts-content");
  if (!content) return;
  clearEl(content);

  const facts = state.facts;
  if (!facts || !facts.items || facts.items.length === 0) {
    content.appendChild(renderEmptyInline(S.noFacts));
    return;
  }

  let items = facts.items;
  if (state.searchQuery) {
    const q = state.searchQuery.toLowerCase();
    items = items.filter(f => f.key.toLowerCase().indexOf(q) >= 0 || f.value.toLowerCase().indexOf(q) >= 0);
  }

  if (items.length === 0) {
    content.appendChild(renderEmptyInline("No facts match your search."));
    return;
  }

  const table = el("table", { className: "data-table data-table-responsive" });
  table.appendChild(el("thead", {}, [
    el("tr", {}, [
      el("th", { scope: "col" }, S.factKey),
      el("th", { scope: "col" }, S.factValue),
      el("th", { scope: "col" }, S.factUpdated),
      el("th", { scope: "col" }, ""),
    ]),
  ]));

  const tbody = el("tbody", {});
  for (const f of items) {
    const row = el("tr", {
      tabindex: "0",
      onKeydown: (e) => {
        if (e.key === "Delete" || e.key === "Backspace") {
          if (e.target === row) { e.preventDefault(); confirmForgetFact(f.key); }
        } else {
          handleTableArrowKey(e, row);
        }
      },
    }, [
      el("td", { dataset: { label: S.factKey } }, [el("span", { className: "text-mono" }, f.key)]),
      el("td", { dataset: { label: S.factValue } }, f.value),
      el("td", { dataset: { label: S.factUpdated } }, formatDate(f.updated_at)),
      el("td", {}, [
        el("button", {
          className: "btn btn-ghost btn-sm",
          onClick: () => confirmForgetFact(f.key),
          "aria-label": "Forget " + f.key,
          title: "Forget this fact",
        }, "\u2715"),
      ]),
    ]);
    tbody.appendChild(row);
  }
  table.appendChild(tbody);
  content.appendChild(table);

  content.appendChild(el("p", { className: "text-muted text-sm mt-2" }, facts.total + " facts total"));
}

/* Trace tab */
function renderTraceTab(panel) {
  const trace = state.trace;
  if (!trace || !trace.available) {
    panel.appendChild(renderEmptyInline(S.traceNoData));
    return;
  }

  /* Header info */
  const info = el("div", { className: "panel mb-4" });
  info.appendChild(el("div", { className: "panel-header" }, [
    el("span", { className: "panel-title" }, S.traceTitle),
    el("span", { className: "badge badge-info" }, trace.injected_tokens + " " + S.traceInjected),
  ]));
  info.appendChild(el("p", { className: "text-sm text-muted" }, "Session: " + trace.session + " \u00B7 " + formatDate(trace.at)));
  if (trace.values_hidden) {
    info.appendChild(el("p", { className: "text-sm text-muted mt-2", style: { fontStyle: "italic" } }, S.traceValuesHidden));
  }
  panel.appendChild(info);

  /* Candidates */
  if (!trace.candidates || trace.candidates.length === 0) {
    panel.appendChild(renderEmptyInline("No candidates in this trace."));
    return;
  }

  const included = trace.candidates.filter(c => c.included);
  const dropped = trace.candidates.filter(c => !c.included);

  if (included.length > 0) {
    panel.appendChild(el("span", { className: "section-label" }, S.traceIncluded + " (" + included.length + ")"));
    for (const c of included) panel.appendChild(renderTraceCandidate(c));
  }

  if (dropped.length > 0) {
    const droppedHeader = el("div", { className: "flex-between mt-4 mb-2" });
    droppedHeader.appendChild(el("span", { className: "section-label", style: { marginBottom: "0" } }, S.traceDropped + " (" + dropped.length + ")"));
    droppedHeader.appendChild(el("span", { className: "text-sm text-muted" }, S.whyDropped));
    panel.appendChild(droppedHeader);
    for (const c of dropped) panel.appendChild(renderTraceCandidate(c));
  }
}

function renderTraceCandidate(c) {
  const card = el("div", { className: "trace-candidate" });
  card.appendChild(el("span", { className: "trace-rank" }, "#" + c.rank));
  const keyEl = el("span", { className: "trace-key" }, c.key);
  if (c.value) {
    const valSpan = el("span", { className: "text-muted text-sm" }, " = " + c.value);
    keyEl.appendChild(valSpan);
  }
  card.appendChild(keyEl);
  card.appendChild(el("span", { className: "trace-score" }, c.score.toFixed(2)));

  const statusCls = c.included ? "trace-included" : "trace-dropped";
  const statusText = c.included ? "\u2713 " + S.traceIncluded : "\u2715 " + S.traceDropped;
  card.appendChild(el("span", { className: "trace-status " + statusCls }, statusText));
  card.appendChild(el("span", { className: "trace-reason" }, friendlyReason(c.reason)));

  return card;
}

/* History tab */
function renderHistoryTab(panel) {
  /* Key selector */
  const toolbar = el("div", { className: "mb-4" });

  if (state.facts && state.facts.items && state.facts.items.length > 0) {
    const group = el("div", { className: "form-group" });
    group.appendChild(el("label", { className: "form-label", for: "history-key-select" }, "Select a fact key"));

    const select = el("select", {
      className: "form-select",
      id: "history-key-select",
      onChange: (e) => { if (e.target.value) loadHistory(state.sessionId, e.target.value); },
    });
    select.appendChild(el("option", { value: "" }, "Choose\u2026"));
    for (const f of state.facts.items) {
      const opt = el("option", { value: f.key }, f.key);
      if (f.key === state.historyKey) opt.setAttribute("selected", "true");
      select.appendChild(opt);
    }
    group.appendChild(select);
    toolbar.appendChild(group);
  }
  panel.appendChild(toolbar);

  if (!state.historyKey) {
    panel.appendChild(renderEmptyInline(S.historySelect));
    return;
  }

  if (!state.history) {
    panel.appendChild(el("div", { className: "spinner" }));
    return;
  }

  /* Timeline */
  panel.appendChild(el("h3", { className: "section-label" }, S.historyTitle + ": " + state.history.key));

  const timeline = el("div", { className: "timeline" });
  const versions = state.history.versions;
  for (let i = versions.length - 1; i >= 0; i--) {
    const v = versions[i];
    const isCurrent = v.invalid_at === null;
    const item = el("div", { className: "timeline-item" + (isCurrent ? "" : " timeline-superseded") });
    const dot = el("div", { className: "timeline-dot" + (isCurrent ? " current" : " superseded") });
    item.appendChild(dot);
    item.appendChild(el("div", { className: "timeline-value" }, v.value));
    const dateStr = formatDate(v.valid_at) + (v.invalid_at ? " \u2192 " + formatDate(v.invalid_at) : " \u2014 " + S.historyCurrent);
    item.appendChild(el("div", { className: "timeline-date" }, dateStr));
    timeline.appendChild(item);
  }
  panel.appendChild(timeline);
}

/* Overview tab */
function renderOverviewTab(panel) {
  const facts = state.facts;
  const trace = state.trace;

  const grid = el("div", { className: "stats-grid" });
  grid.appendChild(el("div", { className: "stat-card" }, [
    el("div", { className: "stat-value" }, facts ? String(facts.total) : "0"),
    el("div", { className: "stat-label" }, S.activeFacts),
  ]));
  if (trace && trace.available) {
    grid.appendChild(el("div", { className: "stat-card" }, [
      el("div", { className: "stat-value" }, String(trace.injected_tokens)),
      el("div", { className: "stat-label" }, "Last injected"),
    ]));
    grid.appendChild(el("div", { className: "stat-card" }, [
      el("div", { className: "stat-value" }, String(trace.candidates ? trace.candidates.length : 0)),
      el("div", { className: "stat-label" }, "Candidates evaluated"),
    ]));
  }
  panel.appendChild(grid);

  /* Quick actions */
  const actions = el("div", { className: "panel" });
  actions.appendChild(el("span", { className: "section-label" }, "Quick actions"));
  const btns = el("div", { style: { display: "flex", gap: "8px", flexWrap: "wrap" } });
  btns.appendChild(el("button", { className: "btn btn-secondary btn-sm", onClick: () => { state.sessionTab = "facts"; render(); } }, "View facts"));
  btns.appendChild(el("button", { className: "btn btn-secondary btn-sm", onClick: () => { state.sessionTab = "trace"; render(); } }, "View trace"));
  btns.appendChild(el("button", { className: "btn btn-secondary btn-sm", onClick: () => exportSession() }, S.export));
  actions.appendChild(btns);
  panel.appendChild(actions);
}

/* ---- Settings screen -------------------------------------- */
function renderKnowledge() {
  renderTopbar("knowledge");

  if (state.error && !state.knowledge) { renderError(state.error); renderFooter(); return; }
  const k = state.knowledge;
  if (!k) { renderEmpty(S.loading); renderFooter(); return; }

  const container = el("div", {});
  container.appendChild(el("h1", { style: { fontSize: "var(--text-xl)", fontWeight: "700", marginBottom: "var(--sp-2)" } }, S.knowledgeTitle));
  container.appendChild(el("p", { className: "text-muted mb-4", style: { maxWidth: "60ch" } }, S.knowledgeDesc));

  if (k.disabled) {
    container.appendChild(el("div", { className: "panel" }, [
      el("p", { className: "text-muted" }, "Document knowledge is disabled in the gateway config (knowledge.enabled = false)."),
    ]));
    appRoot.appendChild(container);
    renderFooter();
    return;
  }

  /* Add source form */
  const form = el("form", {
    className: "panel mb-4",
    onSubmit: (e) => {
      e.preventDefault();
      const input = form.querySelector("input[name='knowledge_path']");
      const path = input.value.trim();
      if (path) ingestKnowledge(path, input);
    },
  }, [
    el("label", { className: "form-label", for: "knowledge-path" }, S.knowledgeAdd),
    el("div", { className: "flex gap-2" }, [
      el("input", {
        className: "form-input", type: "text", id: "knowledge-path",
        name: "knowledge_path", placeholder: S.knowledgePathPlaceholder,
        autocomplete: "off", spellcheck: "false", required: "required",
      }),
      el("button", { className: "btn btn-primary btn-sm", type: "submit" }, S.knowledgeIngest),
    ]),
    el("p", { className: "form-hint mt-2" }, S.knowledgePrivacy),
  ]);
  container.appendChild(form);

  /* Sources table */
  container.appendChild(el("h2", { className: "section-label" }, S.knowledgeSources));
  const sources = k.sources || [];
  if (sources.length === 0) {
    container.appendChild(el("div", { className: "panel" }, [
      el("p", { className: "text-muted" }, S.knowledgeNoSources),
    ]));
  } else {
    const table = el("table", { className: "data-table data-table-responsive" });
    table.appendChild(el("thead", {}, [
      el("tr", {}, [
        el("th", { scope: "col" }, S.knowledgeColPath),
        el("th", { scope: "col" }, S.knowledgeColKind),
        el("th", { scope: "col" }, S.knowledgeColChunks),
        el("th", { scope: "col" }, S.knowledgeColAdded),
        el("th", { scope: "col" }, ""),
      ]),
    ]));
    const tbody = el("tbody", {});
    for (const s of sources) {
      tbody.appendChild(el("tr", {}, [
        el("td", { dataset: { label: S.knowledgeColPath } }, [
          el("span", { className: "text-mono text-sm", style: { wordBreak: "break-all" } }, s.path),
        ]),
        el("td", { dataset: { label: S.knowledgeColKind } }, s.kind),
        el("td", { dataset: { label: S.knowledgeColChunks } }, String(s.chunks)),
        el("td", { dataset: { label: S.knowledgeColAdded } }, formatDate(s.ingested_at ? new Date(s.ingested_at * 1000).toISOString() : null)),
        el("td", {}, [
          el("button", {
            className: "btn btn-danger btn-sm",
            onClick: () => confirmRemoveKnowledge(s.path),
          }, S.knowledgeRemove),
        ]),
      ]));
    }
    table.appendChild(tbody);
    container.appendChild(table);
  }

  /* Search box */
  container.appendChild(el("h2", { className: "section-label mt-4" }, S.knowledgeSearchPlaceholder.replace("\u2026", "")));
  const searchForm = el("form", {
    onSubmit: (e) => {
      e.preventDefault();
      const input = searchForm.querySelector("input");
      const q = input.value.trim();
      if (q) searchKnowledge(q);
    },
  }, [
    el("div", { className: "flex gap-2" }, [
      el("input", {
        className: "form-input", type: "search", id: "knowledge-search",
        placeholder: S.knowledgeSearchPlaceholder,
        value: state.knowledgeQuery || "",
        "aria-label": S.knowledgeSearchPlaceholder,
      }),
      el("button", { className: "btn btn-secondary btn-sm", type: "submit" }, S.search.replace("\u2026", "")),
    ]),
  ]);
  container.appendChild(searchForm);

  if (state.knowledgeHits !== null) {
    container.appendChild(el("h3", { className: "section-label mt-4" }, S.knowledgeResults));
    if (state.knowledgeHits.length === 0) {
      container.appendChild(el("p", { className: "text-muted" }, S.knowledgeNoHits));
    } else {
      for (const hit of state.knowledgeHits) {
        container.appendChild(el("div", { className: "panel mb-2" }, [
          el("div", { className: "flex-between mb-2" }, [
            el("span", { className: "text-mono text-sm" }, hit.source_name + " · part " + (hit.chunk_index + 1)),
            el("span", { className: "badge badge-info" }, "score " + hit.score),
          ]),
          el("p", { className: "text-sm", style: { whiteSpace: "pre-wrap" } }, hit.excerpt),
        ]));
      }
    }
  }

  appRoot.appendChild(container);
  renderFooter();
}

function renderSettings() {
  renderTopbar("settings");

  if (state.error && !state.settings) { renderError(state.error); renderFooter(); return; }

  const s = state.settings;
  if (!s) { renderEmpty("Settings could not be loaded."); renderFooter(); return; }

  const container = el("div", {});
  container.appendChild(el("h1", { style: { fontSize: "var(--text-xl)", fontWeight: "700", marginBottom: "var(--sp-4)" } }, S.settingsTitle));

  const form = el("form", { onSubmit: (e) => { e.preventDefault(); saveSettings(form); } });

  /* Memory section */
  form.appendChild(el("span", { className: "section-label" }, "Memory"));
  const memPanel = el("div", { className: "panel" });

  /* Relevance floor */
  const rfGroup = el("div", { className: "form-group" });
  rfGroup.appendChild(el("label", { className: "form-label", for: "setting-relevance" }, S.relevanceFloor));
  rfGroup.appendChild(el("p", { className: "form-hint mb-2" }, S.relevanceDesc));

  const rfVal = el("span", { className: "text-mono", id: "relevance-value" }, String(s.memory.min_relative_score));
  const rfRow = el("div", { className: "flex-between" });
  rfRow.appendChild(el("span", { className: "text-sm text-muted" }, "0"));
  rfRow.appendChild(rfVal);
  rfRow.appendChild(el("span", { className: "text-sm text-muted" }, "1"));
  rfGroup.appendChild(rfRow);

  const slider = el("input", {
    className: "range-slider",
    type: "range",
    id: "setting-relevance",
    name: "min_relative_score",
    min: "0",
    max: "1",
    step: "0.05",
    value: String(s.memory.min_relative_score),
    "aria-label": S.relevanceFloor,
    onInput: (e) => { document.getElementById("relevance-value").textContent = e.target.value; },
  });
  rfGroup.appendChild(slider);
  memPanel.appendChild(rfGroup);

  /* Trace values toggle */
  const tvGroup = el("div", { className: "form-group" });
  const tvLabel = el("label", { className: "toggle" });
  const tvInput = el("input", {
    className: "toggle-input",
    type: "checkbox",
    name: "trace_values",
    id: "setting-trace-values",
  });
  if (s.memory.trace_values) tvInput.setAttribute("checked", "true");
  tvLabel.appendChild(tvInput);
  tvLabel.appendChild(el("span", { className: "toggle-track" }));
  tvLabel.appendChild(el("span", { className: "toggle-label" }, S.traceValues));
  tvGroup.appendChild(tvLabel);
  tvGroup.appendChild(el("p", { className: "form-hint" }, S.traceValuesDesc));
  memPanel.appendChild(tvGroup);

  /* Retrieval mode */
  const rmGroup = el("div", { className: "form-group" });
  rmGroup.appendChild(el("label", { className: "form-label", for: "setting-retrieval" }, S.retrievalMode));
  const rmSelect = el("select", { className: "form-select", id: "setting-retrieval", name: "retrieval",
    onChange: (e) => {
      const pn = document.getElementById("privacy-note");
      if (pn) pn.style.display = (e.target.value === "bm25") ? "none" : "flex";
    }
  });
  const modes = [
    { value: "bm25", label: S.retrievalBm25 },
    { value: "embedding", label: S.retrievalEmbedding },
    { value: "hybrid", label: S.retrievalHybrid },
  ];
  for (const m of modes) {
    const opt = el("option", { value: m.value }, m.label);
    if (m.value === s.memory.retrieval) opt.setAttribute("selected", "true");
    rmSelect.appendChild(opt);
  }
  rmGroup.appendChild(rmSelect);

  /* Privacy note */
  const privNote = el("div", {
    className: "privacy-note",
    id: "privacy-note",
    style: { display: s.memory.retrieval !== "bm25" ? "flex" : "none" },
  }, [
    el("span", { className: "privacy-note-icon", "aria-hidden": "true" }, "\u26A0"),
    el("span", {}, S.privacyNote),
  ]);
  rmGroup.appendChild(privNote);
  memPanel.appendChild(rmGroup);

  /* Profile keys */
  const profGroup = el("div", { className: "form-group" });
  profGroup.appendChild(el("label", { className: "form-label", for: "setting-profile-keys" }, S.profileKeys));
  profGroup.appendChild(el("p", { className: "form-hint mb-2" }, S.profileKeysDesc));
  const profInput = el("input", {
    className: "form-input",
    id: "setting-profile-keys",
    name: "profile_keys",
    type: "text",
    value: Array.isArray(s.memory.profile_keys) ? s.memory.profile_keys.join(", ") : "",
    placeholder: "user_name, user_location, user_job, user_workplace, user_preference",
  });
  profGroup.appendChild(profInput);
  memPanel.appendChild(profGroup);
  form.appendChild(memPanel);

  /* Provider section */
  form.appendChild(el("span", { className: "section-label mt-4" }, S.provider));
  const provPanel = el("div", { className: "panel" });

  const psGroup = el("div", { className: "form-group" });
  psGroup.appendChild(el("label", { className: "form-label", for: "setting-service" }, S.providerService));
  const psInput = el("input", { className: "form-input", id: "setting-service", name: "service", type: "text", value: s.provider.service });
  psGroup.appendChild(psInput);
  provPanel.appendChild(psGroup);

  const puGroup = el("div", { className: "form-group" });
  puGroup.appendChild(el("label", { className: "form-label", for: "setting-base-url" }, S.providerBaseUrl));
  puGroup.appendChild(el("input", { className: "form-input", id: "setting-base-url", name: "base_url", type: "url", value: s.provider.base_url }));
  provPanel.appendChild(puGroup);

  const pmGroup = el("div", { className: "form-group" });
  pmGroup.appendChild(el("label", { className: "form-label", for: "setting-model" }, S.providerModel));
  pmGroup.appendChild(el("input", { className: "form-input", id: "setting-model", name: "model", type: "text", value: s.provider.model }));
  provPanel.appendChild(pmGroup);

  /* API key (write-only) */
  const pkGroup = el("div", { className: "form-group" });
  pkGroup.appendChild(el("label", { className: "form-label", for: "setting-api-key" }, S.providerApiKey));
  const keyStatus = s.provider.api_key && s.provider.api_key.set ? S.providerKeySet : S.providerKeyNotSet;
  pkGroup.appendChild(el("p", { className: "form-hint mb-2" }, keyStatus));
  pkGroup.appendChild(el("input", {
    className: "form-input",
    id: "setting-api-key",
    name: "api_key",
    type: "password",
    autocomplete: "off",
    placeholder: S.providerKeyPlaceholder,
  }));
  provPanel.appendChild(pkGroup);
  form.appendChild(provPanel);

  /* Validation error display */
  const errBox = el("div", { id: "settings-error", className: "hidden" });
  form.appendChild(errBox);

  /* Save button */
  form.appendChild(el("button", { className: "btn btn-primary btn-lg", type: "submit", style: { marginTop: "var(--sp-4)" } }, S.save));

  container.appendChild(form);
  appRoot.appendChild(container);
  renderFooter();
}

function parseProfileKeys(raw) {
  const text = (raw || "").trim();
  if (!text) return null;          // empty -> built-in defaults
  if (text.toLowerCase() === "off" || text === "-") return [];  // disable channel
  return text.split(",").map((k) => k.trim()).filter(Boolean);
}

async function saveSettings(form) {
  const errBox = document.getElementById("settings-error");
  if (errBox) { errBox.classList.add("hidden"); clearEl(errBox); }

  const body = {
    memory: {
      min_relative_score: parseFloat(form.querySelector('[name="min_relative_score"]').value),
      trace_values: form.querySelector('[name="trace_values"]').checked,
      retrieval: form.querySelector('[name="retrieval"]').value,
      profile_keys: parseProfileKeys(form.querySelector('[name="profile_keys"]').value),
    },
    provider: {
      service: form.querySelector('[name="service"]').value,
      base_url: form.querySelector('[name="base_url"]').value,
      model: form.querySelector('[name="model"]').value,
    },
  };

  const keyVal = form.querySelector('[name="api_key"]').value.trim();
  if (keyVal) body.provider.api_key = keyVal;

  try {
    const res = await api("settings", { method: "PUT", body: body });
    if (res.restart_required) {
      toast(S.restartRequired, "info");
    } else {
      toast(S.saved, "success");
    }
  } catch (e) {
    if (errBox) {
      errBox.classList.remove("hidden");
      errBox.appendChild(el("div", { className: "form-error", style: { padding: "var(--sp-3)", background: "color-mix(in srgb, var(--color-danger) 10%, transparent)", borderRadius: "var(--radius-md)", marginTop: "var(--sp-3)" } }, e.message || S.validationError));
    }
    toast(e.message || S.validationError, "error");
  }
}

/* ---- Dialogs ---------------------------------------------- */
function showDialog(title, body, actions) {
  clearEl(dialogRoot);
  const backdrop = el("div", { className: "dialog-backdrop", onClick: (e) => { if (e.target === backdrop) closeDialog(); } });
  const dialog = el("div", { className: "dialog", role: "alertdialog", "aria-modal": "true", "aria-label": title });
  dialog.appendChild(el("h2", { className: "dialog-title" }, title));
  if (typeof body === "string") {
    dialog.appendChild(el("p", { className: "dialog-body" }, body));
  } else {
    dialog.appendChild(body);
  }
  const actionsDiv = el("div", { className: "dialog-actions" });
  for (const a of actions) {
    actionsDiv.appendChild(el("button", { className: "btn " + (a.cls || "btn-secondary"), onClick: a.action, autofocus: a.focus ? "true" : null }, a.label));
  }
  dialog.appendChild(actionsDiv);
  backdrop.appendChild(dialog);
  dialogRoot.appendChild(backdrop);

  /* Focus first button with focus flag, or Cancel */
  const focusBtn = dialog.querySelector("[autofocus]") || dialog.querySelector(".btn-secondary");
  if (focusBtn) focusBtn.focus();

  /* Trap focus */
  dialog.addEventListener("keydown", (e) => {
    if (e.key === "Escape") {
    closeDialog();
    return;
  }
    if (e.key === "Tab") trapFocus(e, dialog);
  });
}

function closeDialog() {
  clearEl(dialogRoot);
}

function trapFocus(e, container) {
  const focusable = container.querySelectorAll('button, input, select, textarea, [tabindex]:not([tabindex="-1"])');
  if (focusable.length === 0) return;
  const first = focusable[0];
  const last = focusable[focusable.length - 1];
  if (e.shiftKey && document.activeElement === first) {
    e.preventDefault();
    last.focus();
  } else if (!e.shiftKey && document.activeElement === last) {
    e.preventDefault();
    first.focus();
  }
}

function showAddFactDialog() {
  clearEl(dialogRoot);
  const backdrop = el("div", { className: "dialog-backdrop", onClick: (e) => { if (e.target === backdrop) closeDialog(); } });
  const dialog = el("div", { className: "dialog", role: "dialog", "aria-modal": "true", "aria-label": S.addFact });
  dialog.appendChild(el("h2", { className: "dialog-title" }, S.addFact));

  const form = el("form", { onSubmit: async (e) => {
    e.preventDefault();
    const keyInput = form.querySelector('[name="key"]');
    const valInput = form.querySelector('[name="value"]');
    try {
      await api("sessions/" + encodeURIComponent(state.sessionId) + "/facts", {
        method: "POST",
        body: { key: keyInput.value.trim(), value: valInput.value.trim() },
      });
      toast("Fact added", "success");
      closeDialog();
      loadSession(state.sessionId);
    } catch (err) {
      toast(err.message || S.error, "error");
    }
  }});

  const g1 = el("div", { className: "form-group" });
  g1.appendChild(el("label", { className: "form-label", for: "add-key" }, S.factKey));
  g1.appendChild(el("input", { className: "form-input", id: "add-key", name: "key", type: "text", required: "true", placeholder: "e.g. user_pet" }));
  form.appendChild(g1);

  const g2 = el("div", { className: "form-group" });
  g2.appendChild(el("label", { className: "form-label", for: "add-value" }, S.factValue));
  g2.appendChild(el("input", { className: "form-input", id: "add-value", name: "value", type: "text", required: "true", placeholder: "e.g. cat named Miso" }));
  form.appendChild(g2);

  const actions = el("div", { className: "dialog-actions" });
  actions.appendChild(el("button", { className: "btn btn-secondary", type: "button", onClick: closeDialog }, S.cancel));
  actions.appendChild(el("button", { className: "btn btn-primary", type: "submit" }, S.add));
  form.appendChild(actions);

  dialog.appendChild(form);
  backdrop.appendChild(dialog);
  dialogRoot.appendChild(backdrop);

  const firstInput = dialog.querySelector("input");
  if (firstInput) firstInput.focus();

  dialog.addEventListener("keydown", (e) => {
    if (e.key === "Escape") closeDialog();
    if (e.key === "Tab") trapFocus(e, dialog);
  });
}

function confirmForgetFact(key) {
  showDialog(S.forgetFact, S.forgetFactBody, [
    { label: S.cancel, cls: "btn-secondary", focus: true, action: closeDialog },
    { label: S.forget, cls: "btn-danger", action: async () => {
      try {
        await api("sessions/" + encodeURIComponent(state.sessionId) + "/facts/" + encodeURIComponent(key), { method: "DELETE" });
        toast("Fact forgotten", "success");
        closeDialog();
        loadSession(state.sessionId);
      } catch (e) { toast(e.message || S.error, "error"); }
    }},
  ]);
}

function confirmForgetSession() {
  showDialog(S.forgetSession, S.forgetSessionBody, [
    { label: S.cancel, cls: "btn-secondary", focus: true, action: closeDialog },
    { label: S.forget + " session", cls: "btn-danger", action: async () => {
      try {
        await api("sessions/" + encodeURIComponent(state.sessionId), { method: "DELETE" });
        toast("Session forgotten", "success");
        closeDialog();
        loadHome();
      } catch (e) { toast(e.message || S.error, "error"); }
    }},
  ]);
}

async function exportSession() {
  try {
    const data = await api("sessions/" + encodeURIComponent(state.sessionId) + "/export");
    const blob = new Blob([JSON.stringify(data, null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const a = el("a", { href: url, download: state.sessionId + "_export.json" });
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    URL.revokeObjectURL(url);
    toast("Exported", "success");
  } catch (e) {
    toast(e.message || S.error, "error");
  }
}

/* ---- Toast ------------------------------------------------ */
function toast(message, type) {
  type = type || "info";
  const t = el("div", { className: "toast toast-" + type, role: "status" }, [
    el("span", {}, message),
  ]);
  toastRoot.appendChild(t);
  setTimeout(() => {
    if (t.parentNode) t.parentNode.removeChild(t);
  }, 4000);
}

/* ---- Copy ------------------------------------------------- */
async function copyText(text) {
  try {
    await navigator.clipboard.writeText(text);
    toast(S.copied, "success");
  } catch (e) {
    /* Fallback: select a hidden input */
    toast("Copy failed", "error");
  }
}

/* ---- Empty / Error states --------------------------------- */
function renderEmptyInline(message) {
  return el("div", { className: "state-screen empty-inline" }, [
    el("p", { className: "state-message" }, message),
  ]);
}

function renderEmpty(message) {
  appRoot.appendChild(renderEmptyInline(message));
}

function renderError(message) {
  appRoot.appendChild(
    el("div", { className: "state-screen" }, [
      el("div", { className: "state-icon", "aria-hidden": "true" }, "\u26A0"),
      el("h2", { className: "state-title" }, S.error),
      el("p", { className: "state-message" }, message),
      el("button", { className: "btn btn-primary", onClick: () => boot() }, S.retry),
    ])
  );
}

/* ---- Shortcut help dialog --------------------------------- */
function showShortcutHelp() {
  const shortcuts = [
    { key: "/", desc: S.shortcutSearch },
    { key: "?", desc: S.shortcutHelp },
    { key: "n", desc: S.shortcutAddFact },
    { key: "\u2191 \u2193", desc: "Move in tables" },
    { key: "Esc", desc: S.shortcutEsc },
    { key: "t", desc: S.shortcutTheme },
    { key: "g h", desc: S.shortcutNavHome },
    { key: "g k", desc: S.navKnowledge },
    { key: "g s", desc: S.shortcutNavSettings },
    { key: "r", desc: S.shortcutRefresh },
  ];

  const grid = el("div", { className: "shortcuts-grid" });
  for (const s of shortcuts) {
    grid.appendChild(el("span", { className: "kbd" }, s.key));
    grid.appendChild(el("span", { className: "shortcut-desc" }, s.desc));
  }

  showDialog(S.shortcutsTitle, grid, [
    { label: S.close, cls: "btn-secondary", focus: true, action: closeDialog },
  ]);
}

/* ---- Keyboard shortcuts ----------------------------------- */
let goPending = false;

document.addEventListener("keydown", (e) => {
  /* Don't intercept when typing in an input */
  const tag = e.target.tagName;
  if (tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT") {
    if (e.key === "Escape") { e.target.blur(); closeDialog(); }
    return;
  }

  if (e.key === "Escape") {
    closeDialog();
    return;
  }

  if (e.key === "/") {
    e.preventDefault();
    const search = document.getElementById("fact-search")
      || document.getElementById("knowledge-search");
    if (search) search.focus();
    return;
  }

  if (e.key === "?") {
    e.preventDefault();
    showShortcutHelp();
    return;
  }

  if (e.key === "n" && !e.ctrlKey && !e.metaKey) {
    if (state.screen === "session" && state.sessionTab === "facts") {
      e.preventDefault();
      showAddFactDialog();
    } else if (state.screen === "knowledge") {
      e.preventDefault();
      const input = document.getElementById("knowledge-path");
      if (input) input.focus();
    }
    return;
  }

  if (e.key === "t" && !e.ctrlKey && !e.metaKey) {
    e.preventDefault();
    toggleTheme();
    return;
  }

  if (e.key === "r" && !e.ctrlKey && !e.metaKey) {
    e.preventDefault();
    if (state.screen === "session") loadSession(state.sessionId);
    else if (state.screen === "settings") loadSettings();
    else if (state.screen === "knowledge") loadKnowledge();
    else loadHome();
    return;
  }

  /* g + h / g + s navigation */
  if (e.key === "g" && !e.ctrlKey && !e.metaKey) {
    goPending = true;
    setTimeout(() => { goPending = false; }, 1000);
    return;
  }
  if (goPending) {
    goPending = false;
    if (e.key === "h") { e.preventDefault(); loadHome(); return; }
    if (e.key === "k") { e.preventDefault(); loadKnowledge(); return; }
    if (e.key === "s") { e.preventDefault(); loadSettings(); return; }
  }
});

/* ---- Theme init ------------------------------------------- */
(function initTheme() {
  try {
    const saved = localStorage.getItem("cyrrus-theme");
    if (saved === "dark" || saved === "light") {
      document.documentElement.setAttribute("data-theme", saved);
    }
  } catch (e) { /* ok */ }
})();

/* ---- Boot ------------------------------------------------- */
boot();
