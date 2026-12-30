const API = "http://localhost:8000";
const PAGE = 24;
const PAYLOAD_FIELDS = [
  "code",
  "episode",
  "title",
  "genres",
  "release_date",
  "thumbnail",
  "url",
  "url_uncnsrd",
  "url_engsub",
  "video_id",
  "preview",
];
const DEFAULT_WEIGHTS = () => ({
  title_dense: 0.4,
  details_dense: 0.2,
  title_sparse: 0.2,
  details_sparse: 0.2,
});
const DIVERSITY_LEVELS = { off: 0, low: 0.25, medium: 0.5, high: 0.8 };
const log = (tag, ...a) => console.log(`[topics:${tag}]`, ...a);

async function api(path, body) {
  const t = performance.now();
  const res = await fetch(
    API + path,
    body && {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    },
  );
  log(
    "api",
    path,
    res.status,
    `${Math.round(performance.now() - t)}ms`,
    body ?? "",
  );
  if (!res.ok) throw new Error(`${res.status}: ${await res.text()}`);
  return res.json();
}

const DEFAULT_VF = () => ({
  query: "",
  searchMode: "hybrid",
  weights: DEFAULT_WEIGHTS(),
  diversity: 0,
  completion: "all",
  from: "",
  to: "",
  genres: [],
  genresMode: "all",
});

// Preview Logic Helpers
const playing = new Map();
const visible = new Set();
let viewportObserver = null;
let settleTimer = null;

function startVideo(key, el) {
  if (!el.getAttribute("src")) {
    if (!el.dataset.src) return;
    el.src = el.dataset.src;
  }
  el.muted = true;
  playing.set(key, el);
  if (el.paused) el.play()?.catch(() => {});
}

function releaseVideo(key, el) {
  el.pause();
  el.removeAttribute("src");
  el.load();
  playing.delete(key);
}

function resetVisibility() {
  clearTimeout(settleTimer);
  visible.clear();
}

function app() {
  let listGen = 0,
    videoGen = 0;

  let debounceTimer = null;

  return {
    all: [],
    results: null,
    loading: false,
    error: "",
    query: "",

    // --- FIXED: Renamed to selectedCodes to avoid collision with getter ---
    selectedCodes: [],
    codeInput: "",
    codeSuggestions: [],
    showCodeDropdown: false,
    highlightedCodeIndex: -1,

    minSize: 0,
    sort: "size",
    balance: 0.5,
    diversity: 0,
    shown: PAGE,
    topic: null,
    words: [],
    videos: [],
    videoLoading: false,
    hover: null,
    vf: DEFAULT_VF(),

    // Autocomplete State for Main Search
    suggestions: [],
    showSuggestions: false,
    highlightedIndex: -1,

    // /search pagination state
    vNextOffset: null,
    vExhausted: false,

    // Genres facet state
    allGenres: [],
    genresModalOpen: false,
    genreSearchQuery: "",
    genreSortBy: "count",
    genreSortOrder: "desc",

    // Codes Modal State
    codesModalOpen: false,
    codeSearchQuery: "",
    codeSortBy: "count",
    codeSortOrder: "desc",
    allCodes: [],

    // Weights modal state
    weightsOpen: false,

    // Play Visible State
    autoplayAll: false,
    autoPreviews: [],
    pageHidden: document.hidden,

    // Sidebar filter state
    filtersOpen: false,

    async boot() {
      // Watch videos for icons
      this.$watch("videos", () =>
        this.$nextTick(() => window.lucide?.createIcons()),
      );

      // --- ADDED: Watch selectedCodes for icons ---
      this.$watch("selectedCodes", () =>
        this.$nextTick(() => window.lucide?.createIcons()),
      );

      // Watch allGenres/codes for modal icons if needed
      this.$watch("genresModalOpen", () =>
        this.$nextTick(() => window.lucide?.createIcons()),
      );
      this.$watch("codesModalOpen", () =>
        this.$nextTick(() => window.lucide?.createIcons()),
      );

      addEventListener("popstate", () => this.fromURL());
      addEventListener("keydown", (e) => {
        if (e.key !== "Escape") return;
        if (this.genresModalOpen) this.genresModalOpen = false;
        else if (this.codesModalOpen) this.codesModalOpen = false;
        else if (this.weightsOpen) this.weightsOpen = false;
        else if (this.showSuggestions) {
          this.showSuggestions = false;
        } else this.close();
      });

      document.addEventListener("visibilitychange", () => {
        this.pageHidden = document.hidden;
      });

      const p = new URLSearchParams(location.search);
      const hasQuery = !!p.get("q");

      this.autoplayAll = p.get("pv") === "true";

      // Fetch facets on boot
      this.fetchFacets();

      if (!hasQuery) await this.loadAll();
      await this.fromURL();

      // Initial icon render
      this.$nextTick(() => window.lucide?.createIcons());
    },

    async guard(fn) {
      this.error = "";
      try {
        await fn();
      } catch (e) {
        console.error("[topics:error]", e);
        this.error = e.message;
      }
    },

    async loadAll() {
      this.loading = true;
      await this.guard(async () => {
        this.all = await api("/topics/", { limit: 10000 });
      });
      this.loading = false;
    },

    async fromURL() {
      const p = new URLSearchParams(location.search);
      this.query = p.get("q") || "";

      // --- FIXED: Hydrate selectedCodes ---
      const urlCodes = p.get("codes");
      this.selectedCodes = urlCodes ? urlCodes.split(",").filter(Boolean) : [];
      this.codeInput = "";

      this.minSize = Number(p.get("min_size")) || 0;
      this.sort = p.get("sort") || "size";
      this.balance = Number(p.get("balance")) ?? 0.5;
      const divUrl = p.get("diversity");
      if (divUrl && divUrl in DIVERSITY_LEVELS)
        this.diversity = DIVERSITY_LEVELS[divUrl];

      this.autoplayAll = p.get("pv") === "true";

      await this.search(false);
      const t = this.all.find((x) => x.topic_id === p.get("topic"));
      if (t) {
        this.hydrateVfFromURL(p);
        await this.open(t, false, true);
      } else {
        this.topic = null;
      }
    },

    hydrateVfFromURL(p) {
      const vf = DEFAULT_VF();
      vf.query = p.get("vq") || "";
      const sm = p.get("vm");
      if (sm === "dense" || sm === "sparse" || sm === "hybrid")
        vf.searchMode = sm;
      vf.genres = (p.get("vg") || "").split(",").filter(Boolean);
      vf.genresMode = p.get("vgmode") === "any" ? "any" : "all";
      const cf = p.get("vcf");
      vf.completion =
        cf === "complete" || cf === "incomplete" || cf === "no_release_date"
          ? cf
          : "all";
      vf.from = p.get("vfrom") || "";
      vf.to = p.get("vto") || "";
      const div = p.get("vdiv");
      vf.diversity = div && div in DIVERSITY_LEVELS ? DIVERSITY_LEVELS[div] : 0;
      const w = p.get("vw");
      if (w) {
        try {
          vf.weights = {
            ...DEFAULT_WEIGHTS(),
            ...JSON.parse(decodeURIComponent(w)),
          };
        } catch (e) {
          log("url", "bad weights param", e.message);
        }
      }
      this.vf = vf;
    },

    syncURL(push) {
      const p = new URLSearchParams();
      if (this.query) p.set("q", this.query);

      // --- FIXED: Sync selectedCodes ---
      if (this.selectedCodes.length)
        p.set("codes", this.selectedCodes.join(","));

      if (this.autoplayAll) p.set("pv", "true");

      if (this.minSize > 0) p.set("min_size", this.minSize);
      if (this.sort !== "size") p.set("sort", this.sort);
      if (this.balance !== 0.5) p.set("balance", this.balance);
      const divKey = Object.keys(DIVERSITY_LEVELS).find(
        (k) => DIVERSITY_LEVELS[k] === Number(this.diversity),
      );
      if (this.diversity > 0 && divKey) p.set("diversity", divKey);

      if (this.topic) {
        p.set("topic", this.topic.topic_id);
        if (this.vf.query) p.set("vq", this.vf.query);
        if (this.vf.searchMode !== "hybrid") p.set("vm", this.vf.searchMode);
        if (this.vf.genres.length) p.set("vg", this.vf.genres.join(","));
        if (this.vf.genresMode !== "all") p.set("vgmode", this.vf.genresMode);
        if (this.vf.completion !== "all") p.set("vcf", this.vf.completion);
        if (this.vf.from) p.set("vfrom", this.vf.from);
        if (this.vf.to) p.set("vto", this.vf.to);
        const divKeyModal = Object.keys(DIVERSITY_LEVELS).find(
          (k) => DIVERSITY_LEVELS[k] === Number(this.vf.diversity),
        );
        if (this.vf.diversity > 0 && divKeyModal) p.set("vdiv", divKeyModal);
        const defaultWeights = DEFAULT_WEIGHTS();
        if (
          JSON.stringify(this.vf.weights) !== JSON.stringify(defaultWeights)
        ) {
          p.set("vw", encodeURIComponent(JSON.stringify(this.vf.weights)));
        }
      }
      history[push ? "pushState" : "replaceState"](
        null,
        "",
        `${location.pathname}?${p}`,
      );
    },

    // --- Autocomplete Logic ---
    async fetchSuggestions(query) {
      if (!query || query.trim().length < 2) {
        this.suggestions = [];
        this.showSuggestions = false;
        return;
      }
      try {
        const res = await fetch(
          `${API}/topics/words?queries=${encodeURIComponent(query)}&top_n=8`,
        );
        if (!res.ok) throw new Error("Failed to fetch suggestions");
        const data = await res.json();
        this.suggestions = data.words.map((w) => w.term);
        this.showSuggestions = this.suggestions.length > 0;
        this.highlightedIndex = -1;
      } catch (e) {
        console.error("Autocomplete error", e);
        this.suggestions = [];
        this.showSuggestions = false;
      }
    },

    onQueryInput() {
      clearTimeout(debounceTimer);
      debounceTimer = setTimeout(() => {
        this.fetchSuggestions(this.query);
      }, 300);
    },

    selectSuggestion(term) {
      this.query = term;
      this.showSuggestions = false;
      this.search();
    },

    handleKeydown(e) {
      if (!this.showSuggestions) return;

      if (e.key === "ArrowDown") {
        e.preventDefault();
        this.highlightedIndex =
          (this.highlightedIndex + 1) % this.suggestions.length;
      } else if (e.key === "ArrowUp") {
        e.preventDefault();
        this.highlightedIndex =
          (this.highlightedIndex - 1 + this.suggestions.length) %
          this.suggestions.length;
      } else if (e.key === "Enter") {
        if (this.highlightedIndex >= 0) {
          e.preventDefault();
          this.selectSuggestion(this.suggestions[this.highlightedIndex]);
        }
      }
    },

    // --- Code Autocomplete Logic ---
    onCodeInputFocus() {
      this.showCodeDropdown = true;
      this.updateCodeSuggestions();
    },

    onCodeInputBlur() {
      setTimeout(() => {
        this.showCodeDropdown = false;
        this.highlightedCodeIndex = -1;
      }, 200);
    },

    updateCodeSuggestions() {
      const input = this.codeInput.toLowerCase().trim();
      let filtered = this.allCodes;

      // Filter by input
      if (input) {
        filtered = filtered.filter((c) => c.code.toLowerCase().includes(input));
      }

      // Remove already selected codes
      // --- FIXED: Use selectedCodes ---
      filtered = filtered.filter((c) => !this.selectedCodes.includes(c.code));

      this.codeSuggestions = filtered.slice(0, 10);
      if (this.codeSuggestions.length > 0) {
        this.showCodeDropdown = true;
        if (this.highlightedCodeIndex >= this.codeSuggestions.length) {
          this.highlightedCodeIndex = this.codeSuggestions.length - 1;
        }
      } else {
        this.showCodeDropdown = false;
        this.highlightedCodeIndex = -1;
      }
    },

    addCode(codeObj) {
      // --- FIXED: Use selectedCodes ---
      if (!this.selectedCodes.includes(codeObj.code)) {
        this.selectedCodes.push(codeObj.code);
      }
      this.codeInput = "";
      this.showCodeDropdown = false;
      this.highlightedCodeIndex = -1;
      this.syncURL();
      this.search();
    },

    removeCode(code) {
      // --- FIXED: Use selectedCodes ---
      this.selectedCodes = this.selectedCodes.filter((c) => c !== code);
      this.syncURL();
      this.search();
    },

    handleCodeKeydown(e) {
      if (!this.showCodeDropdown || this.codeSuggestions.length === 0) return;

      if (e.key === "ArrowDown") {
        e.preventDefault();
        this.highlightedCodeIndex =
          (this.highlightedCodeIndex + 1) % this.codeSuggestions.length;
      } else if (e.key === "ArrowUp") {
        e.preventDefault();
        this.highlightedCodeIndex =
          (this.highlightedCodeIndex - 1 + this.codeSuggestions.length) %
          this.codeSuggestions.length;
      } else if (e.key === "Enter") {
        if (this.highlightedCodeIndex >= 0) {
          e.preventDefault();
          this.addCode(this.codeSuggestions[this.highlightedCodeIndex]);
        } else if (this.codeInput.trim()) {
          // Allow adding exact match if typed manually
          const exact = this.allCodes.find(
            (c) => c.code.toLowerCase() === this.codeInput.toLowerCase(),
          );
          if (exact) {
            e.preventDefault();
            this.addCode(exact);
          }
        }
      }
    },

    async search(push = true) {
      const gen = ++listGen;
      const query = this.query.trim();
      this.shown = PAGE;
      if (push) this.syncURL(true);

      this.showSuggestions = false;

      // --- FIXED: Check selectedCodes ---
      if (!query && this.selectedCodes.length === 0) {
        this.results = null;
        this.loading = false;
        return;
      }
      this.loading = true;
      await this.guard(async () => {
        const res = await api("/topics/search", {
          query,
          // --- FIXED: Send selectedCodes ---
          codes: this.selectedCodes.length > 0 ? this.selectedCodes : null,
          min_size: Number(this.minSize) || null,
          limit: 100,
          weight_dense: 1 - this.balance,
          weight_sparse: Number(this.balance),
          mmr:
            this.diversity > 0
              ? { enabled: true, diversity: Number(this.diversity) }
              : null,
        });
        if (gen === listGen) this.results = res;
      });
      if (gen === listGen) this.loading = false;
    },

    // Getter for autocomplete source (unchanged)
    get codes() {
      const m = {};
      this.all.forEach((t) => (m[t.code] = (m[t.code] || 0) + 1));
      return Object.keys(m)
        .sort()
        .map((code) => ({ code, count: m[code] }));
    },

    get list() {
      const rows = (this.results ?? this.all).filter(
        (t) =>
          // --- FIXED: Filter by selectedCodes ---
          (this.selectedCodes.length === 0 ||
            this.selectedCodes.includes(t.code)) &&
          t.size >= this.minSize,
      );
      if (this.results) return rows; // keep search ranking
      const by = {
        size: (a, b) => b.size - a.size,
        label: (a, b) => a.label.localeCompare(b.label),
        code: (a, b) => a.code.localeCompare(b.code) || b.size - a.size,
      };
      return [...rows].sort(by[this.sort]);
    },

    setCode(value) {
      this.code = this.codeText = value.trim().toLowerCase();
      this.search();
    },

    async open(topic, push = true, fromURL = false) {
      this.topic = topic;
      this.words = [];
      this.hover = null;
      if (!fromURL) {
        // Fresh filters; seed the modal query from the page's search query
        this.vf = DEFAULT_VF();
        this.vf.query = this.query.trim();
      }
      document.body.style.overflow = "hidden";
      if (push) this.syncURL(true);
      // Reset previews when opening a new topic
      this.clearPreviews();
      this.loadVideos(true);
      try {
        const res = await api(
          `/topics/${encodeURIComponent(topic.topic_id)}/words?top_n=15`,
        );
        if (this.topic?.topic_id === topic.topic_id) this.words = res.words;
      } catch (e) {
        log("words", "no saved model, using keywords", e.message);
      }
    },

    close() {
      if (!this.topic) return;
      videoGen++;
      this.clearPreviews();
      this.topic = this.hover = null;
      this.genresModalOpen = this.weightsOpen = false;
      document.body.style.overflow = "";
      this.syncURL(true); // drops modal params from the URL
    },

    get bars() {
      const rows = this.words.length
        ? this.words.map((w) => ({ term: w.word, value: w.importance }))
        : (this.topic?.keywords ?? []).map((k) => ({
            term: k.term,
            value: k.score ?? 0,
          }));
      const max = Math.max(...rows.map((r) => r.value), 0) || 1;
      return rows.map((r) => ({ ...r, pct: (r.value / max) * 100 }));
    },

    get sortedAllCodes() {
      let codes = [...this.allCodes];
      if (this.codeSearchQuery) {
        const q = this.codeSearchQuery.toLowerCase();
        codes = codes.filter((c) => c.code.toLowerCase().includes(q));
      }
      if (this.codeSortBy === "name") {
        codes.sort((a, b) => a.code.localeCompare(b.code));
        return this.codeSortOrder === "desc" ? codes.reverse() : codes;
      }
      codes.sort((a, b) => b.count - a.count);
      return this.codeSortOrder === "asc" ? codes.reverse() : codes;
    },

    toggleCodeSort(by) {
      if (this.codeSortBy === by)
        this.codeSortOrder = this.codeSortOrder === "asc" ? "desc" : "asc";
      else {
        this.codeSortBy = by;
        this.codeSortOrder = by === "count" ? "desc" : "asc";
      }
    },

    async loadVideos(reset) {
      const gen = ++videoGen;
      if (reset) {
        this.videos = [];
        this.vNextOffset = null;
        this.vExhausted = false;
        this.clearPreviews();
      }
      this.videoLoading = true;
      const f = this.vf;
      await this.guard(async () => {
        const body = {
          query: f.query.trim(),
          mode: f.searchMode,
          limit: PAGE,
          topic_ids: [this.topic.topic_id],
          completion_filter: f.completion,
          date_from: f.from || null,
          date_to: f.to || null,
          genres: f.genres.length ? f.genres : null,
          genres_mode: f.genresMode,
          weights: f.weights,
          payload_fields: PAYLOAD_FIELDS,
        };
        if (!reset && this.vNextOffset != null) body.offset = this.vNextOffset;
        if (f.diversity > 0)
          body.mmr = {
            enabled: true,
            diversity: Number(f.diversity),
            candidates_limit: 100,
          };
        const res = await api("/search/", body);
        if (gen !== videoGen) return;
        this.videos.push(
          ...res.results.map((v) => ({
            ...v,
            url: v.url || v.url_uncnsrd || v.url_engsub || null,
          })),
        );
        this.vNextOffset = res.next_offset;
        this.vExhausted = res.next_offset == null;
        this.$nextTick(() => this.observeCards());
      });
      if (gen === videoGen) this.videoLoading = false;
    },

    toggleGenre(g) {
      const i = this.vf.genres.indexOf(g);
      i < 0 ? this.vf.genres.push(g) : this.vf.genres.splice(i, 1);
      this.syncURL();
      this.loadVideos(true);
    },

    resetVf() {
      this.vf = DEFAULT_VF();
      this.vf.query = this.query.trim();
      this.syncURL();
      this.loadVideos(true);
    },

    async fetchFacets() {
      try {
        // Fetch Codes
        const codesRes = await fetch(
          `${API}/facets/code?limit=50000&exact=true`,
        );
        if (codesRes.ok) {
          const codesData = await codesRes.json();
          this.allCodes = (codesData.hits || [])
            .map((h) => ({ code: h.value, count: h.count }))
            .filter((c) => c.count >= 10);
        }

        // Fetch Genres
        const genresRes = await fetch(
          `${API}/facets/genres?limit=1000&exact=false`,
        );
        if (!genresRes.ok) throw new Error(genresRes.statusText);
        const genresData = await genresRes.json();
        this.allGenres = (genresData.hits || [])
          .map((h) => ({ name: h.value, count: h.count }))
          .filter((g) => g.count >= 10);
      } catch (e) {
        log("facets", e.message);
      }
    },

    get sortedAllGenres() {
      let genres = [...this.allGenres];
      if (this.genreSearchQuery) {
        const q = this.genreSearchQuery.toLowerCase();
        genres = genres.filter((g) => g.name.toLowerCase().includes(q));
      }
      if (this.genreSortBy === "name") {
        genres.sort((a, b) => a.name.localeCompare(b.name));
        return this.genreSortOrder === "desc" ? genres.reverse() : genres;
      }
      genres.sort((a, b) => b.count - a.count);
      return this.genreSortOrder === "asc" ? genres.reverse() : genres;
    },

    toggleGenreSort(by) {
      if (this.genreSortBy === by)
        this.genreSortOrder = this.genreSortOrder === "asc" ? "desc" : "asc";
      else {
        this.genreSortBy = by;
        this.genreSortOrder = by === "count" ? "desc" : "asc";
      }
    },

    applyWeights() {
      this.weightsOpen = false;
      this.syncURL();
      this.loadVideos(true);
    },

    resetWeights() {
      this.vf.weights = DEFAULT_WEIGHTS();
    },

    _activeKeys() {
      if (!this.topic || this.pageHidden) return new Set();
      if (this.genresModalOpen || this.weightsOpen || this.codesModalOpen)
        return new Set();
      const keys = new Set(this.autoplayAll ? this.autoPreviews : []);
      if (this.hover) keys.add(`topic-${this.topic.topic_id}-${this.hover}`);
      return keys;
    },

    isPreviewActive(v) {
      return (
        !!v.preview &&
        this._activeKeys().has(`topic-${this.topic?.topic_id}-${v.id}`)
      );
    },

    syncPreviews() {
      const wanted = this._activeKeys();
      this.$nextTick(() => {
        for (const [key, el] of playing) {
          if (!wanted.has(key) || !el.isConnected) releaseVideo(key, el);
        }
        for (const key of wanted) {
          const el = document.getElementById(`preview-${key}`);
          if (el) startVideo(key, el);
        }
      });
    },

    toggleAutoplayAll() {
      this.autoplayAll = !this.autoplayAll;
      this.syncURL(true);
      this.autoPreviews = [];
      this.observeCards();
    },

    observeCards() {
      viewportObserver?.disconnect();
      viewportObserver = null;
      resetVisibility();
      if (!this.autoplayAll || !this.topic) return;
      const headerHeight = this.$refs.filters?.offsetHeight ?? 0;
      viewportObserver = new IntersectionObserver(
        (entries) => {
          for (const entry of entries) {
            const key = entry.target.dataset.previewKey;
            if (entry.isIntersecting && entry.intersectionRatio >= 0.99) {
              visible.add(key);
            } else {
              visible.delete(key);
            }
          }
          clearTimeout(settleTimer);
          settleTimer = setTimeout(() => {
            this.autoPreviews = [...visible];
          }, 150);
        },
        { rootMargin: `-${headerHeight}px 0px 0px 0px`, threshold: [0, 0.99] },
      );
      this.$nextTick(() => {
        document
          .querySelectorAll("article[data-preview-key]")
          .forEach((card) => viewportObserver?.observe(card));
      });
    },

    clearPreviews() {
      resetVisibility();
      this.autoPreviews = [];
      for (const [key, el] of playing) {
        releaseVideo(key, el);
      }
    },

    previewError(key) {
      visible.delete(key);
      this.autoPreviews = this.autoPreviews.filter((k) => k !== key);
      if (key === `topic-${this.topic?.topic_id}-${this.hover}`)
        this.hover = null;
    },
  };
}
