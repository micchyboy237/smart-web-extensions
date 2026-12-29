const API = "http://localhost:8000";
const PAGE = 24;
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
  sort: "topic_score",
  completion: "all",
  from: "",
  to: "",
  genres: [],
});

// Preview Logic Helpers (Mirrored from videos/app.js)
const playing = new Map(); // key -> <video> currently loaded
const visible = new Set(); // keys of fully visible cards
let viewportObserver = null;
let settleTimer = null;

function startVideo(key, el) {
  if (!el.getAttribute("src")) {
    if (!el.dataset.src) return;
    el.src = el.dataset.src;
  }
  el.muted = true; // required for autoplay
  playing.set(key, el);
  if (el.paused) el.play()?.catch(() => {});
}

function releaseVideo(key, el) {
  el.pause();
  el.removeAttribute("src");
  el.load(); // aborts the download and frees the buffer
  playing.delete(key);
}

function resetVisibility() {
  clearTimeout(settleTimer);
  visible.clear();
}

function app() {
  let listGen = 0,
    videoGen = 0; // drop stale responses
  return {
    all: [],
    results: null,
    loading: false,
    error: "",
    query: "",
    code: "",
    codeText: "",
    minSize: 0,
    sort: "size",
    balance: 0.5,
    diversity: 0,
    shown: PAGE,
    topic: null,
    words: [],
    videos: [],
    total: 0,
    videoLoading: false,
    hover: null,
    vf: DEFAULT_VF(),
    // Play Visible State
    autoplayAll: false,
    autoPreviews: [],
    pageHidden: document.hidden,

    async boot() {
      // Turn <i data-lucide> into SVG each time video cards are rendered
      this.$watch("videos", () =>
        this.$nextTick(() => window.lucide?.createIcons()),
      );
      addEventListener("popstate", () => this.fromURL());
      addEventListener("keydown", (e) => e.key === "Escape" && this.close());
      // Visibility Change Listener
      document.addEventListener("visibilitychange", () => {
        this.pageHidden = document.hidden;
      });
      const p = new URLSearchParams(location.search);
      const hasQuery = !!p.get("q");
      // Hydrate autoplay state from URL if present
      this.autoplayAll = p.get("pv") === "true";
      if (!hasQuery) await this.loadAll();
      await this.fromURL();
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

    // The server's scroll offset is a point ID, so load once and page here.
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
      this.code = this.codeText = p.get("code") || "";
      // Hydrate autoplay
      this.autoplayAll = p.get("pv") === "true";
      await this.search(false);
      const t = this.all.find((x) => x.topic_id === p.get("topic"));
      t ? await this.open(t, false) : (this.topic = null);
    },

    syncURL(push) {
      const p = new URLSearchParams();
      if (this.query) p.set("q", this.query);
      if (this.code) p.set("code", this.code);
      if (this.topic) p.set("topic", this.topic.topic_id);
      if (this.autoplayAll) p.set("pv", "true");
      history[push ? "pushState" : "replaceState"](
        null,
        "",
        `${location.pathname}?${p}`,
      );
    },

    async search(push = true) {
      const gen = ++listGen;
      const query = this.query.trim();
      this.shown = PAGE;
      if (push) this.syncURL(true);
      if (!query) {
        this.results = null;
        this.loading = false;
        return;
      }
      this.loading = true;
      await this.guard(async () => {
        const res = await api("/topics/search", {
          query,
          codes: this.code ? [this.code] : null,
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

    get codes() {
      const m = {};
      this.all.forEach((t) => (m[t.code] = (m[t.code] || 0) + 1));
      return Object.keys(m)
        .sort()
        .map((code) => ({ code, count: m[code] }));
    },

    setCode(value) {
      this.code = this.codeText = value.trim().toLowerCase();
      this.search();
    },

    get list() {
      const rows = (this.results ?? this.all).filter(
        (t) => (!this.code || t.code === this.code) && t.size >= this.minSize,
      );
      if (this.results) return rows; // keep search ranking
      const by = {
        size: (a, b) => b.size - a.size,
        label: (a, b) => a.label.localeCompare(b.label),
        code: (a, b) => a.code.localeCompare(b.code) || b.size - a.size,
      };
      return [...rows].sort(by[this.sort]);
    },

    async open(topic, push = true) {
      this.topic = topic;
      this.words = [];
      this.hover = null;
      this.vf = DEFAULT_VF();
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
      document.body.style.overflow = "";
      this.syncURL(true);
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

    async loadVideos(reset) {
      const gen = ++videoGen;
      if (reset) {
        this.videos = [];
        this.total = 0;
        this.clearPreviews();
      }
      this.videoLoading = true;
      const f = this.vf;
      await this.guard(async () => {
        const res = await api("/topics/videos", {
          topic_id: this.topic.topic_id,
          limit: PAGE,
          offset: this.videos.length,
          sort_by: f.sort,
          completion_filter: f.completion,
          query: f.query.trim() || null,
          date_from: f.from || null,
          date_to: f.to || null,
          genres: f.genres.length ? f.genres : null,
          genres_mode: "all",
        });
        if (gen !== videoGen) return;
        this.videos.push(...res.items);
        this.total = res.total;
        // Observe new cards after data load
        this.$nextTick(() => this.observeCards());
      });
      if (gen === videoGen) this.videoLoading = false;
    },

    toggleGenre(g) {
      const i = this.vf.genres.indexOf(g);
      i < 0 ? this.vf.genres.push(g) : this.vf.genres.splice(i, 1);
      this.loadVideos(true);
    },

    // --- Preview / Autoplay Logic ---
    _activeKeys() {
      // If modal is closed or page hidden, no previews active
      if (!this.topic || this.pageHidden) return new Set();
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
        // Release videos that are no longer wanted
        for (const [key, el] of playing) {
          if (!wanted.has(key) || !el.isConnected) releaseVideo(key, el);
        }
        // Start videos that are wanted
        for (const key of wanted) {
          const el = document.getElementById(`preview-${key}`);
          if (el) startVideo(key, el);
        }
      });
    },

    toggleAutoplayAll() {
      this.autoplayAll = !this.autoplayAll;
      this.syncURL(true); // Save state to URL
      this.autoPreviews = [];
      this.observeCards();
    },

    observeCards() {
      viewportObserver?.disconnect();
      viewportObserver = null;
      resetVisibility();
      if (!this.autoplayAll || !this.topic) return;
      // Cards behind the sticky filter form don't count as visible
      const headerHeight = this.$refs.filters?.offsetHeight ?? 0;
      viewportObserver = new IntersectionObserver(
        (entries) => {
          for (const entry of entries) {
            const key = entry.target.dataset.previewKey;
            // 0.99 tolerates sub-pixel rounding
            if (entry.isIntersecting && entry.intersectionRatio >= 0.99) {
              visible.add(key);
            } else {
              visible.delete(key);
            }
          }
          // Wait for scrolling to settle so passing cards aren't downloaded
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
      // Release all currently playing videos
      for (const [key, el] of playing) {
        releaseVideo(key, el);
      }
    },

    previewError(key) {
      visible.delete(key);
      this.autoPreviews = this.autoPreviews.filter((k) => k !== key);
      // Show the thumbnail again if the hovered preview failed
      if (key === `topic-${this.topic?.topic_id}-${this.hover}`)
        this.hover = null;
    },
  };
}
