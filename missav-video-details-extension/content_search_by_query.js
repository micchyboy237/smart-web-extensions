// Jet_Apps/web-extensions/smart-web-extensions/missav-video-details-extension/content_search_by_query.js
(function () {
  "use strict";

  // --- GUARD CLAUSE: Must be /en/search/ AND NOT end with '-' (query search) ---
  const path = window.location.pathname;
  if (!path.includes("/en/search/")) return;

  const segments = path.split("/").filter((s) => s);
  const lastSegment = segments[segments.length - 1];

  // If it ends with '-', it's a code search, handled by content_search_by_code.js
  if (lastSegment && lastSegment.endsWith("-")) {
    return;
  }

  const LOG_PREFIX = "[MissAV-Query-Search]";
  const DEBUG = true;
  const MAX_SCROLLS = 10;
  const SCROLL_TIMEOUT_MS = 15000; // 15s wait for new items

  function log(...args) {
    if (DEBUG) console.log(LOG_PREFIX, ...args);
  }

  // --- Regex Patterns ---
  const THREE_PART_WITH_SUFFIX = /\b([a-z]+\d*-[a-z]+)-(\d+)(-[a-z0-9-]+)?\b/i;
  const TWO_PART_WITH_SUFFIX = /\b([a-z0-9]+)-(\d+)(-[a-z0-9-]+)?\b/i;
  const LETTERS_THEN_DIGITS = /\b([a-z]+)(\d{3,6})\b/i;
  const DIGITS_THEN_LETTERS = /\b(\d+[a-z]+)(\d{3,6})\b/i;

  function extractJavInfo(url, text) {
    let match = null;
    const patterns = [
      THREE_PART_WITH_SUFFIX,
      TWO_PART_WITH_SUFFIX,
      LETTERS_THEN_DIGITS,
      DIGITS_THEN_LETTERS,
    ];

    for (const pattern of patterns) {
      match = url.match(pattern);
      if (!match && text) {
        match = text.match(pattern);
      }
      if (match) break;
    }

    if (match) {
      const fullMatch = match[0].toLowerCase();
      if (fullMatch.includes("-")) {
        return {
          videoId: fullMatch,
          code: match[1].toLowerCase(),
          episode: match[2],
        };
      } else {
        return {
          videoId: fullMatch,
          code: match[1] ? match[1].toLowerCase() : null,
          episode: match[2] || null,
        };
      }
    }
    return { videoId: null, code: null, episode: null };
  }

  function generateIdFromUrl(url, videoId) {
    const inputStr = url || videoId;
    if (!inputStr) return "unknown-" + Date.now();

    let normalized = inputStr;
    try {
      const u = new URL(inputStr);
      if (u.protocol && u.hostname) {
        normalized = u.protocol + "//" + u.hostname + u.pathname;
      }
    } catch (e) {
      normalized = inputStr;
    }

    let hashVal = 0x811c9dc5;
    for (let i = 0; i < normalized.length; i++) {
      hashVal ^= normalized.charCodeAt(i);
      hashVal = Math.imul(hashVal, 0x01000193) >>> 0;
    }
    return "jav-" + (hashVal >>> 0).toString(36);
  }

  function isValidMediaUrl(url) {
    if (!url || typeof url !== "string") return false;
    const t = url.trim();
    if (!t) return false;
    if (/[()?:]/.test(t) && /\s/.test(t)) return false;
    if (
      t.startsWith("javascript:") ||
      t.startsWith("blob:") ||
      t.startsWith("data:")
    )
      return false;
    if (!/^https?:\/\//i.test(t)) return false;
    return true;
  }

  function getSrcOrDataSrc(el) {
    if (!el) return null;
    if (el.currentSrc) {
      const cs = el.currentSrc.trim();
      if (isValidMediaUrl(cs)) return cs;
    }
    const s = el.getAttribute("src");
    if (s && isValidMediaUrl(s)) return s.trim();
    const d = el.getAttribute("data-src");
    if (d && isValidMediaUrl(d)) return d.trim();
    if (el.tagName === "VIDEO") {
      const p = el.getAttribute("poster");
      if (p && isValidMediaUrl(p)) return p.trim();
    }
    return null;
  }

  function generatePreviewUrl(thumb) {
    if (!thumb || typeof thumb !== "string") return null;
    if (thumb.endsWith("/preview.mp4")) return thumb;
    const i = thumb.lastIndexOf("/");
    if (i === -1) return null;
    return thumb.substring(0, i + 1) + "preview.mp4";
  }

  function extractVideoMetadataFromSearch() {
    const t0 = performance.now();
    log(`Extracting metadata from query results...`);

    const containers = document.querySelectorAll(".thumbnail.group");
    log(`Found ${containers.length} containers`);

    const items = [];
    const seenUrls = new Set();

    containers.forEach((container) => {
      try {
        let mediaAnchor = null;
        const anchors = container.querySelectorAll("a[href]");
        for (const a of anchors) {
          if (a.querySelector("video") || a.querySelector("img")) {
            mediaAnchor = a;
            break;
          }
        }
        if (!mediaAnchor) return;

        let rawUrl = mediaAnchor.getAttribute("href");
        if (!rawUrl) return;

        if (rawUrl.startsWith("/")) {
          rawUrl = window.location.origin + rawUrl;
        }

        const cleanUrl = rawUrl.split("#")[0].split("?")[0];
        if (seenUrls.has(cleanUrl)) return;
        seenUrls.add(cleanUrl);

        // Extract Title
        let title = "";
        const innerTitleLink = container.querySelector(
          ".text-sm.truncate a.text-secondary",
        );
        if (innerTitleLink) {
          title = innerTitleLink.innerText.trim();
        } else {
          const parent = container.parentElement;
          if (parent) {
            const siblingTitle = parent.querySelector(".text-sm.truncate a");
            if (siblingTitle) title = siblingTitle.innerText.trim();
          }
          if (!title) {
            const img = container.querySelector("img");
            if (img) title = img.getAttribute("alt") || "";
          }
        }

        // Extract Thumbnail & Preview
        let thumbnail = null;
        let preview = null;

        const imgEl = container.querySelector("img");
        if (imgEl) thumbnail = getSrcOrDataSrc(imgEl);

        const videoEl = container.querySelector("video");
        if (videoEl) {
          const vSrc = getSrcOrDataSrc(videoEl);
          if (vSrc && vSrc.includes("preview.mp4")) preview = vSrc;
        }

        if (!preview && thumbnail) preview = generatePreviewUrl(thumbnail);

        // Extract JAV Info
        const javInfo = extractJavInfo(cleanUrl, title);
        if (!javInfo.videoId) return;

        const id = generateIdFromUrl(cleanUrl, javInfo.videoId);

        items.push({
          id: id,
          url: cleanUrl,
          code: javInfo.code,
          episode: javInfo.episode,
          video_id: javInfo.videoId,
          title: title || null,
          thumbnail: thumbnail || null,
          preview: preview || null,
          details: null,
          release_date: null,
          genres: [],
        });
      } catch (e) {
        log(`Error parsing container:`, e);
      }
    });

    log(
      `Extracted ${items.length} items in ${(performance.now() - t0).toFixed(2)}ms`,
    );
    return { items, urls: items.map((i) => i.url) };
  }

  // --- Infinite Scroll Logic ---
  async function waitForNewItems(initialCount, timeoutMs) {
    return new Promise((resolve) => {
      const startTime = Date.now();
      const checkInterval = setInterval(() => {
        const currentCount =
          document.querySelectorAll(".thumbnail.group").length;
        if (currentCount > initialCount) {
          clearInterval(checkInterval);
          resolve(true);
        } else if (Date.now() - startTime >= timeoutMs) {
          clearInterval(checkInterval);
          resolve(false);
        }
      }, 500);
    });
  }

  async function performScrollDiscovery() {
    log("Starting scroll discovery...");
    let scrollsPerformed = 0;

    while (scrollsPerformed < MAX_SCROLLS) {
      const currentCount = document.querySelectorAll(".thumbnail.group").length;
      log(`Scroll ${scrollsPerformed + 1}: Current items: ${currentCount}`);

      // Scroll to bottom
      window.scrollTo(0, document.body.scrollHeight);

      // Wait for new items or timeout
      const loaded = await waitForNewItems(currentCount, SCROLL_TIMEOUT_MS);

      if (loaded) {
        scrollsPerformed++;
        log(`New items loaded. Total scrolls: ${scrollsPerformed}`);
        // Small delay to let DOM settle before next scroll
        await new Promise((r) => setTimeout(r, 1000));
      } else {
        log("No new items loaded within timeout. Stopping scroll.");
        break;
      }
    }
    log(`Scroll discovery finished after ${scrollsPerformed} scrolls.`);
  }

  // --- Panel UI Logic ---
  let panelElement = null;

  function createPanel(state) {
    if (panelElement) panelElement.remove();
    panelElement = document.createElement("div");
    panelElement.id = "missav-query-panel";
    panelElement.style.cssText = `
      position: fixed !important; top: 10px !important; right: 10px !important;
      background: rgba(0, 0, 0, 0.95) !important; color: white !important;
      padding: 15px !important; border-radius: 8px !important; z-index: 2147483647 !important;
      font-family: Arial, sans-serif !important; min-width: 300px !important;
      border: 2px solid #2196F3 !important;
    `;
    document.body.appendChild(panelElement);
    updatePanelContent(state);
  }

  function updatePanelContent(state) {
    if (!panelElement) return;
    const statusColor = state.isRunning ? "#4CAF50" : "#f44336";
    const statusText = state.isRunning ? "RUNNING" : "STOPPED";

    panelElement.innerHTML = `
      <div style="margin-bottom:10px; display:flex; justify-content:space-between;">
        <h3 style="margin:0; color:#2196F3;">MissAV Query Scraper</h3>
        <span style="background:${statusColor}; padding:2px 6px; border-radius:4px; font-size:11px;">${statusText}</span>
      </div>
      <div style="font-size:13px; line-height:1.6;">
        <div><strong>Query:</strong> ${state.code || "N/A"}</div>
        <div><strong>Videos Found:</strong> ${state.collectedCount || 0}</div>
        <div><strong>Pending Ingest:</strong> ${state.pendingIngestCount || 0}</div>
      </div>
      <button id="missav-query-toggle-btn" style="width:100%; margin-top:10px; padding:8px; background:${state.isRunning ? "#f44336" : "#4CAF50"}; color:white; border:none; border-radius:4px; cursor:pointer;">
        ${state.isRunning ? "Stop" : "Start Scraping"}
      </button>
    `;

    document.getElementById("missav-query-toggle-btn").onclick = () => {
      chrome.runtime.sendMessage({ action: "toggleState" });
    };
  }

  async function initializeQueryProcess(query) {
    log(`Initializing query process for: ${query}`);

    createPanel({ isRunning: true, code: query });

    // 1. Perform scroll discovery
    await performScrollDiscovery();

    // 2. Extract all items found
    const { items } = extractVideoMetadataFromSearch();

    // 3. Send to background
    chrome.runtime.sendMessage({
      action: "extractedVideos",
      items,
      pageNum: 1, // Query search doesn't have pages in the traditional sense
    });

    // Update UI to show completion
    chrome.runtime.sendMessage({ action: "getProcessingState" }, (response) => {
      if (response && response.state) {
        updatePanelContent(response.state);
      }
    });
  }

  // --- Message Listeners ---
  chrome.runtime.onMessage.addListener((message, sender, sendResponse) => {
    if (message.action === "initializeQueryProcess") {
      initializeQueryProcess(message.query);
      sendResponse({ success: true });
    } else if (
      message.action === "updatePanel" ||
      message.action === "forceShowPanel"
    ) {
      if (!panelElement) createPanel(message.state);
      else updatePanelContent(message.state);
      sendResponse({ success: true });
    }
    return true;
  });

  // Auto-start if running state persists
  window.addEventListener("load", () => {
    setTimeout(() => {
      chrome.runtime.sendMessage(
        { action: "getProcessingState" },
        (response) => {
          if (response && response.state && response.state.isRunning) {
            // Check if we are on a query search page
            const path = window.location.pathname;
            const segments = path.split("/").filter((s) => s);
            const lastSegment = segments[segments.length - 1];

            if (
              path.includes("/en/search/") &&
              lastSegment &&
              !lastSegment.endsWith("-")
            ) {
              // Decode the query from URL
              const query = decodeURIComponent(lastSegment);
              createPanel(response.state);
              initializeQueryProcess(query);
            }
          }
        },
      );
    }, 500);
  });
})();
