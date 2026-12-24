function app() {
  const API = "http://localhost:8000";
  const PAGE_SIZE = 20;
  const DIVERSITY_LEVELS = { off: 0, low: 0.25, medium: 0.5, high: 0.8 };

  function formatCount(num) {
    if (num == null) return "0";
    if (num < 1000) return num.toString();
    if (num < 10000) return (num / 1000).toFixed(1) + "k";
    return Math.floor(num / 1000) + "k";
  }

  function normalizeGrouped(g) {
    return {
      ...g,
      similarity: g.score ?? null,
      url: g.url || g.url_uncnsrd || g.url_engsub || null,
    };
  }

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

  return {
    // ── state ──
    mode: "search", // Only search mode remains
    query: "",
    lastQuery: "",
    similarityTarget: "", // Store the video_id we're searching similar to
    searchMode: "hybrid", // New state for search algorithm: hybrid, dense, sparse

    // Vector Weights State
    weightsOpen: false,
    weights: {
      title_dense: 0.4,
      details_dense: 0.2,
      title_sparse: 0.2,
      details_sparse: 0.2,
    },

    items: [],
    offset: 0,
    exhausted: false,
    loading: false,
    online: true,
    lastTook: null,
    filtersOpen: false,
    filters: {
      code: "",
      from: "",
      to: "",
      genresMode: "any",
      genres: [],
      completionFilter: "all",
    },
    diversity: "off",

    // Code Autocomplete State
    codeInput: "",
    codeSuggestions: [],
    showCodeDropdown: false,
    highlightedIndex: -1,

    // Modal States
    genresModalOpen: false,
    codesModalOpen: false,
    genreSearchQuery: "",
    codeSearchQuery: "",

    // Sorting
    genreSortBy: "count",
    genreSortOrder: "desc",
    codeSortBy: "count",
    codeSortOrder: "desc",

    facets: { genres: [], years: [], codes: [] },
    allGenres: [],
    detail: { open: false, loading: false, video: null },
    toasts: [],

    // ── preview state ──
    showPreview: null,
    holdPreviews: [],
    autoplayAll: false,
    autoPreviews: [],
    pageHidden: document.hidden,
    _gen: 0,

    boot() {
      this.hydrateFromURL();
      this.refreshIcons();
      this.$nextTick(() => this.refreshIcons());
      this.fetchFacets();

      window.addEventListener("popstate", () => {
        this.hydrateFromURL();
        this.refetch();
      });

      // Initial Load Logic
      this.refetch();

      document.addEventListener("keydown", (e) => {
        if (e.key === "Escape") {
          if (this.genresModalOpen) this.genresModalOpen = false;
          if (this.codesModalOpen) this.codesModalOpen = false;
          if (this.weightsOpen) this.weightsOpen = false;
          else this.closeDetail();
        }

        // Handle Autocomplete Keyboard Navigation
        if (this.showCodeDropdown && this.codeSuggestions.length > 0) {
          if (e.key === "ArrowDown") {
            e.preventDefault();
            this.highlightedIndex =
              (this.highlightedIndex + 1) % this.codeSuggestions.length;
          } else if (e.key === "ArrowUp") {
            e.preventDefault();
            this.highlightedIndex =
              (this.highlightedIndex - 1 + this.codeSuggestions.length) %
              this.codeSuggestions.length;
          } else if (e.key === "Enter") {
            if (
              this.highlightedIndex >= 0 &&
              this.highlightedIndex < this.codeSuggestions.length
            ) {
              e.preventDefault();
              this.addCodeChip(this.codeSuggestions[this.highlightedIndex]);
            } else if (this.codeInput.trim()) {
              const exactMatch = this.facets.codes.find(
                (c) =>
                  c.code.toLowerCase() === this.codeInput.trim().toLowerCase(),
              );
              if (exactMatch) {
                e.preventDefault();
                this.addCodeChip(exactMatch);
              }
            }
          }
        }

        if (
          e.key === "/" &&
          !["INPUT", "TEXTAREA"].includes(document.activeElement.tagName)
        ) {
          e.preventDefault();
          this.$refs.searchInput?.focus();
        }
      });

      // Infinite Scroll Setup
      const io = new IntersectionObserver(
        (entries) => {
          if (
            entries[0].isIntersecting &&
            !this.exhausted &&
            !this.loading &&
            this.items.length
          ) {
            this.loadMore();
          }
        },
        { rootMargin: "400px" },
      );

      // Ensure sentinel exists before observing
      this.$nextTick(() => {
        if (this.$refs.sentinel) {
          io.observe(this.$refs.sentinel);
        }
      });

      this.$watch("items", () => {
        this.$nextTick(() => {
          this.refreshIcons();
          this.observeCards();
        });
      });

      this.$watch("detail.open", () =>
        this.$nextTick(() => this.refreshIcons()),
      );

      document.addEventListener("visibilitychange", () => {
        this.pageHidden = document.hidden;
      });
    },

    refreshIcons() {
      if (window.lucide) lucide.createIcons();
    },

    // ── Preview Helpers ──
    _previewKeyOf(item) {
      return item?.id ? `home-0-${item.id}` : null;
    },

    _activeKeys() {
      const covered =
        this.pageHidden ||
        this.filtersOpen ||
        this.genresModalOpen ||
        this.codesModalOpen ||
        this.weightsOpen || // Cover when weights modal is open
        this.detail.open;
      if (covered) return new Set();
      return new Set(
        [this.showPreview, ...this.holdPreviews, ...this.autoPreviews].filter(
          Boolean,
        ),
      );
    },

    isPreviewActive(key) {
      return this._activeKeys().has(key);
    },

    // Single place that starts and stops videos (run by x-effect)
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
      this.syncURL(); // Sync URL when toggling autoplay
      this.holdPreviews = [];
      this.autoPreviews = [];
      this.observeCards();
    },

    observeCards() {
      viewportObserver?.disconnect();
      viewportObserver = null;
      resetVisibility();
      if (!this.autoplayAll) return;

      const headerHeight = document.querySelector("header")?.offsetHeight ?? 0;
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

      document
        .querySelectorAll("article[data-preview-key]")
        .forEach((card) => viewportObserver.observe(card));
    },

    setPreview(key) {
      this.showPreview = key || null;
    },

    clickPreview(key) {
      // Pinning is unnecessary while visible cards already play
      if (!key || this.autoplayAll) return;
      this.holdPreviews = this.holdPreviews.includes(key)
        ? this.holdPreviews.filter((k) => k !== key)
        : [...this.holdPreviews, key];
    },

    previewError(key) {
      visible.delete(key);
      if (this.showPreview === key) this.showPreview = null;
      this.holdPreviews = this.holdPreviews.filter((k) => k !== key);
      this.autoPreviews = this.autoPreviews.filter((k) => k !== key);
    },

    clearPreviews() {
      resetVisibility();
      this.showPreview = null;
      this.holdPreviews = [];
      this.autoPreviews = [];
    },

    // ── URL Sync ──
    hydrateFromURL() {
      const p = new URLSearchParams(location.search);

      // Check if we're in similarity mode
      const similarTo = p.get("similar_to");
      if (similarTo) {
        this.mode = "similarity";
        // Normalize to lowercase immediately upon hydration
        this.similarityTarget = similarTo.toLowerCase();
        this.lastQuery = this.similarityTarget;
        this.query = "";
      } else {
        // Standard Search Mode
        this.mode = "search";
        this.query = p.get("q") || "";
        this.lastQuery = this.query;
        this.similarityTarget = "";
      }

      // Load search algorithm mode
      const sm = p.get("sm");
      this.searchMode = sm === "dense" || sm === "sparse" ? sm : "hybrid";

      // Load Vector Weights
      const w = p.get("w");
      if (w) {
        try {
          const parsedWeights = JSON.parse(decodeURIComponent(w));
          // Merge with defaults to ensure all keys exist
          this.weights = {
            title_dense: 0.4,
            details_dense: 0.2,
            title_sparse: 0.2,
            details_sparse: 0.2,
            ...parsedWeights,
          };
        } catch (e) {
          console.error("Failed to parse weights from URL", e);
        }
      }

      // Load Play Visible (Autoplay All)
      const pv = p.get("pv");
      this.autoplayAll = pv === "true";

      // Load common filters
      this.filters.code = p.get("code") || "";
      this.filters.from = p.get("from") || "";
      this.filters.to = p.get("to") || "";
      this.filters.genresMode = p.get("gmode") || "any";
      this.filters.genres = (p.get("genres") || "").split(",").filter(Boolean);
      const cf = p.get("cf");
      this.filters.completionFilter =
        cf === "complete" || cf === "incomplete" ? cf : "all";
      const div = p.get("div");
      this.diversity = div && div in DIVERSITY_LEVELS ? div : "off";
    },

    syncURL(push = false) {
      const p = new URLSearchParams();

      // Use either similar_to or q depending on mode
      if (this.mode === "similarity" && this.similarityTarget) {
        // Ensure lowercase in URL
        p.set("similar_to", this.similarityTarget.toLowerCase());
      } else if (this.lastQuery) {
        p.set("q", this.lastQuery);
      }

      // Add search mode if not default (hybrid) and not in similarity mode
      if (this.mode !== "similarity" && this.searchMode !== "hybrid") {
        p.set("sm", this.searchMode);
      }

      // Save Vector Weights if not default
      const defaultWeights = {
        title_dense: 0.4,
        details_dense: 0.2,
        title_sparse: 0.2,
        details_sparse: 0.2,
      };
      if (JSON.stringify(this.weights) !== JSON.stringify(defaultWeights)) {
        p.set("w", encodeURIComponent(JSON.stringify(this.weights)));
      }

      // Save Play Visible state
      if (this.autoplayAll) {
        p.set("pv", "true");
      }

      if (this.filters.code) p.set("code", this.filters.code);
      if (this.filters.from) p.set("from", this.filters.from);
      if (this.filters.to) p.set("to", this.filters.to);
      if (this.filters.genresMode !== "any")
        p.set("gmode", this.filters.genresMode);
      if (this.filters.genres.length)
        p.set("genres", this.filters.genres.join(","));
      if (this.filters.completionFilter !== "all")
        p.set("cf", this.filters.completionFilter);
      if (this.diversity !== "off") p.set("div", this.diversity);

      const newUrl = `${location.pathname}?${p}`;
      if (push) history.pushState(null, "", newUrl);
      else history.replaceState(null, "", newUrl);
    },

    // ── Actions ──
    doSearch(event) {
      const q = this.query.trim();
      console.log("[search] submit", {
        query: q,
        searchMode: this.searchMode,
        submitter: event?.submitter?.textContent.trim(),
      });
      this.mode = "search";
      this.lastQuery = q;
      this.similarityTarget = "";
      this.syncURL(true);
      this.refetch();
    },

    setSearchMode(mode) {
      this.searchMode = mode;
      this.syncURL();
      this.refetch();
    },

    searchSimilar(videoId) {
      // Use the video_id for similarity search via dedicated endpoint
      this.clearPreviews();
      this.mode = "similarity";
      // Normalize to lowercase before storing
      this.similarityTarget = videoId.toLowerCase();
      this.lastQuery = this.similarityTarget;
      this.query = ""; // Clear the search input
      this.syncURL(true);
      this.refetch();
      this.toast(
        "info",
        `Finding videos similar to ${this.similarityTarget}...`,
      );
    },

    setDiversity(level) {
      if (!(level in DIVERSITY_LEVELS)) return;
      this.diversity = level;
      this.syncURL();
      this.refetch();
    },

    // Vector Weights Actions
    toggleWeights() {
      this.weightsOpen = !this.weightsOpen;
      console.log("[weights] modal", this.weightsOpen ? "opened" : "closed");
    },
    applyWeights() {
      console.log("[weights] apply", { ...this.weights });
      this.syncURL(true);
      this.weightsOpen = false;
      this.refetch();
    },

    resetWeights() {
      this.weights = {
        title_dense: 0.4,
        details_dense: 0.2,
        title_sparse: 0.2,
        details_sparse: 0.2,
      };
    },

    // Code autocomplete
    onCodeInputFocus() {
      this.showCodeDropdown = true;
      this.updateCodeSuggestions();
      if (this.codeSuggestions.length > 0) {
        this.highlightedIndex = 0;
      } else {
        this.highlightedIndex = -1;
      }
    },

    onCodeInputBlur() {
      setTimeout(() => {
        this.showCodeDropdown = false;
        this.highlightedIndex = -1;
      }, 200);
    },

    updateCodeSuggestions() {
      const input = this.codeInput.toLowerCase().trim();
      const currentCodes = this._currentCodes();
      let filtered = this.facets.codes;
      // Filter by input
      if (input) {
        filtered = filtered.filter((c) => c.code.toLowerCase().includes(input));
      }
      // Remove already selected codes
      filtered = filtered.filter((c) => !currentCodes.includes(c.code));

      this.codeSuggestions = filtered.slice(0, 10);

      // ✅ FIX: Automatically show dropdown if there are suggestions
      if (this.codeSuggestions.length > 0) {
        this.showCodeDropdown = true;
        if (this.highlightedIndex >= this.codeSuggestions.length) {
          this.highlightedIndex = this.codeSuggestions.length - 1;
        }
      } else {
        this.showCodeDropdown = false;
        this.highlightedIndex = -1;
      }
    },

    _currentCodes() {
      return this.filters.code
        ? this.filters.code
            .split(",")
            .map((c) => c.trim())
            .filter(Boolean)
        : [];
    },

    addCodeChip(codeObj) {
      const code = codeObj.code;
      const currentCodes = this._currentCodes();
      if (!currentCodes.includes(code)) {
        currentCodes.push(code);
        this.filters.code = currentCodes.join(", ");
      }
      this.codeInput = "";
      this.showCodeDropdown = false;
      this.highlightedIndex = -1;
      this.syncURL();
      this.refetch();
    },

    removeCodeChip(code) {
      this.filters.code = this._currentCodes()
        .filter((c) => c !== code)
        .join(", ");
      this.syncURL();
      this.refetch();
    },

    toggleGenre(name) {
      const i = this.filters.genres.indexOf(name);
      if (i >= 0) this.filters.genres.splice(i, 1);
      else this.filters.genres.push(name);
      this.syncURL();
      this.refetch();
    },

    setCompletionFilter(val) {
      this.filters.completionFilter = val;
      this.syncURL();
      this.refetch();
      this.fetchFacets();
    },

    pickYear(year) {
      this.filters.from = `${year}-01-01`;
      this.filters.to = `${year}-12-31`;
      this.syncURL();
      this.refetch();
    },

    clearFilters() {
      this.filters = {
        code: "",
        from: "",
        to: "",
        genresMode: "any",
        genres: [],
        completionFilter: "all",
      };
      this.codeInput = "";
      this.syncURL();
      this.refetch();
    },

    recentYears() {
      return this.facets.years
        .filter((y) => y.year >= 2000)
        .slice(-10)
        .reverse();
    },

    // Sorting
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

    get sortedAllCodes() {
      let codes = [...this.facets.codes];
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

    // ── Fetching ──
    refetch() {
      this.clearPreviews();
      this.items = [];
      this.offset = 0;
      this.exhausted = false;
      this.fetchPage({ reset: true });
    },

    loadMore() {
      if (!this.exhausted && !this.loading) this.fetchPage();
    },

    async fetchPage({ reset = false } = {}) {
      this.loading = true;
      const gen = ++this._gen;
      try {
        const params = this.buildParams(reset);
        if (!params) {
          if (gen === this._gen) this.loading = false;
          return;
        }
        const res = await fetch(`${API}${params.path}`, {
          method: params.method,
          headers: params.body
            ? { "Content-Type": "application/json" }
            : undefined,
          body: params.body ? JSON.stringify(params.body) : undefined,
        });
        if (gen !== this._gen) return;
        this.online = true;
        if (!res.ok) throw new Error(`${res.status}: ${await res.text()}`);
        const page = await res.json();
        if (gen !== this._gen) return;
        if (reset) {
          this.items = [];
          this.offset = 0;
          this.exhausted = false;
        }
        const incoming = page.results.map(normalizeGrouped);
        this.items.push(...incoming);
        // Update offset for next page
        if (page.next_offset !== null && page.next_offset !== undefined) {
          this.offset = page.next_offset;
          this.exhausted = false;
        } else {
          this.exhausted = true;
        }
        this.lastTook = page.took_ms ?? null;
        this.$nextTick(() => this.refreshIcons());
      } catch (e) {
        if (gen !== this._gen) return;
        this.online = false;
        this.toast("error", e.message);
      } finally {
        if (gen === this._gen) this.loading = false;
      }
    },

    // ── Shared Filter Helpers ──
    _codeList() {
      const raw = (this.filters.code || "").trim();
      if (!raw) return [];
      return [
        ...new Set(
          raw
            .split(",")
            .map((c) => c.trim().toLowerCase())
            .filter(Boolean),
        ),
      ];
    },

    _isoFrom() {
      return this.filters.from
        ? new Date(this.filters.from + "T00:00:00Z").toISOString()
        : null;
    },

    _isoTo() {
      return this.filters.to
        ? new Date(this.filters.to + "T23:59:59Z").toISOString()
        : null;
    },

    buildParams(reset) {
      // Check if we're in similarity search mode
      if (this.mode === "similarity") {
        const body = {
          video_id: this.similarityTarget.toLowerCase(),
          limit: PAGE_SIZE,
          include_codes:
            this._codeList().length > 0 ? this._codeList() : undefined,
          payload_fields: [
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
          ],
          weights: this.weights,
        };
        if (!reset && this.offset) {
          body.offset = this.offset;
        }
        // ✅ Apply Diversity (MMR) to Similarity Search
        const divLevel = DIVERSITY_LEVELS[this.diversity] ?? 0;
        if (divLevel > 0) {
          body.mmr = {
            enabled: true,
            diversity: divLevel,
            candidates_limit: 100,
          };
        }
        return {
          kind: "similarity",
          path: `/search/similarity`,
          method: "POST",
          body: body,
        };
      }

      // Standard Search Logic
      const body = {
        query: this.lastQuery || "",
        limit: PAGE_SIZE,
        mode: this.searchMode,
        include_codes:
          this._codeList().length > 0 ? this._codeList() : undefined,
        payload_fields: [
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
        ],
        weights: this.weights,
      };
      if (!reset && this.offset) {
        body.offset = this.offset;
      }
      // ✅ Apply Diversity (MMR) to Standard Search
      const divLevel = DIVERSITY_LEVELS[this.diversity] ?? 0;
      if (divLevel > 0) {
        body.mmr = {
          enabled: true,
          diversity: divLevel,
          candidates_limit: 100,
        };
      }
      return {
        kind: "grouped",
        path: `/search/`,
        method: "POST",
        body: body,
      };
    },

    async fetchFacets() {
      try {
        // Helper to build URL with query params
        const buildUrl = (path, params) => {
          const queryParams = new URLSearchParams(params);
          return `${API}/facets/${path}?${queryParams}`;
        };

        // 1. Fetch Codes
        const codesParams = { limit: 50000, exact: true };
        const codesRes = await fetch(buildUrl("code", codesParams), {
          method: "GET",
        });

        if (!codesRes.ok)
          throw new Error(`Failed to fetch codes: ${codesRes.statusText}`);
        const codesData = await codesRes.json();

        this.facets.codes = (codesData.hits || [])
          .map((h) => ({ code: h.value, count: h.count }))
          .filter((c) => c.count >= 10);
        this.codeSuggestions = this.facets.codes.slice(0, 10);

        // 2. Fetch Genres
        const genresParams = { limit: 1000, exact: false };
        const genresRes = await fetch(buildUrl("genres", genresParams), {
          method: "GET",
        });

        if (!genresRes.ok)
          throw new Error(`Failed to fetch genres: ${genresRes.statusText}`);
        const genresData = await genresRes.json();

        this.allGenres = (genresData.hits || [])
          .map((h) => ({ name: h.value, count: h.count }))
          .filter((g) => g.count >= 10);
        this.facets.genres = this.allGenres.slice(0, 20); // Show top 20 in sidebar

        // 3. Fetch Years
        const yearsParams = { limit: 50 };
        const yearsRes = await fetch(buildUrl("release_year", yearsParams), {
          method: "GET",
        });

        if (!yearsRes.ok)
          throw new Error(`Failed to fetch years: ${yearsRes.statusText}`);
        const yearsData = await yearsRes.json();

        this.facets.years = (yearsData.hits || []).map((h) => ({
          year: h.value,
          count: h.count,
        }));
      } catch (e) {
        console.error("Failed to fetch facets", e);
        this.toast("error", "Failed to load filters");
      }
    },

    // ── Detail Modal ──
    async openDetail(id) {
      this.detail = { open: true, loading: true, video: null };
      this.$nextTick(() => this.refreshIcons());
      try {
        throw new Error("Detail view not supported by current API");
      } catch (e) {
        this.toast("error", e.message);
        this.closeDetail();
      } finally {
        this.detail.loading = false;
        this.$nextTick(() => this.refreshIcons());
      }
    },

    closeDetail() {
      this.detail = { open: false, loading: false, video: null };
    },

    toast(type, msg) {
      const id = Math.random().toString(36).slice(2);
      this.toasts.push({ id, type, msg });
      setTimeout(() => {
        this.toasts = this.toasts.filter((t) => t.id !== id);
      }, 4000);
      this.$nextTick(() => this.refreshIcons());
    },

    formatCount,
  };
}
