(function () {
  if (document.getElementById("pto-panel")) return;
  // ============================================================
  // DEBUG CONFIGURATION
  // ============================================================
  const DEBUG = true;
  function log(...args) {
    if (DEBUG) console.log("[PTO-CS]", ...args);
  }
  function logWarn(...args) {
    if (DEBUG) console.warn("[PTO-CS]", ...args);
  }
  function logError(...args) {
    console.error("[PTO-CS]", ...args);
  }
  // ============================================================
  // CONFIGURATION
  // ============================================================
  const DELAY_BETWEEN_TABS_MS = 800;
  const DELAY_FOR_PAGE_LOAD_MS = 2000;
  const EXCLUDED_FORUM_TEXT = "Non-Pinay Videos";
  // ============================================================
  // PAGE STRUCTURE STRATEGIES
  // ============================================================

  // ✅ NEW: Strategy for standard XenForo Struct Item Layout (Popular Today, New Posts, etc.)
  const StructItemStrategy = {
    name: "StructItem (Standard XF)",
    getRows() {
      // Targets the specific structure found in nsfwph.org popular/new posts
      return document.querySelectorAll(".structItem.structItem--thread");
    },
    getForumName(row) {
      // Forum name is usually in .structItem-minor -> .mc-fl-feedSourceLink or similar
      const forumLink =
        row.querySelector(".mc-fl-feedSourceLink") ||
        row.querySelector(".structItem-parts a[href^='/forums/']");
      return forumLink ? forumLink.textContent.trim() : "";
    },
    getTitleLink(row) {
      // Title is in .structItem-title -> a
      return row.querySelector(".structItem-title a");
    },
    getNextButton() {
      return document.querySelector(
        "a.pageNav-jump--next, a.pageNavSimple-el--next",
      );
    },
    isValidRow(row) {
      const titleLink = this.getTitleLink(row);
      return titleLink && titleLink.getAttribute("href");
    },
    getTimestamp(row) {
      // Try data-fl-date first (often present in custom builds), then time.u-dt
      if (row.dataset.flDate) {
        return parseInt(row.dataset.flDate, 10);
      }
      const timeEl = row.querySelector("time.u-dt");
      if (timeEl && timeEl.dataset.timestamp) {
        return parseInt(timeEl.dataset.timestamp, 10);
      }
      return null;
    },
  };

  const Structure1Strategy = {
    name: "Structure1 (Block Rows)",
    getRows() {
      return document.querySelectorAll("li.block-row.js-inlineModContainer");
    },
    getForumName(row) {
      const forumLink = row.querySelector(
        '.contentRow-minor a[href^="/forums/"]',
      );
      return forumLink ? forumLink.textContent.trim() : "";
    },
    getTitleLink(row) {
      return row.querySelector("h3.contentRow-title a");
    },
    getNextButton() {
      return document.querySelector(
        "a.pageNav-jump--next, a.pageNavSimple-el--next",
      );
    },
    isValidRow(row) {
      const titleLink = this.getTitleLink(row);
      return titleLink && titleLink.getAttribute("href");
    },
    getTimestamp(row) {
      const timeEl = row.querySelector("time.u-dt");
      if (timeEl && timeEl.dataset.timestamp) {
        return parseInt(timeEl.dataset.timestamp, 10);
      }
      return null;
    },
  };
  const Structure2Strategy = {
    name: "Structure2 (Article Previews)",
    getRows() {
      return document.querySelectorAll(
        "article.message--articlePreview.js-inlineModContainer",
      );
    },
    getForumName(row) {
      const forumLink =
        row.querySelector('.labelLink a[href^="/forums/"]') ||
        row.querySelector(".articlePreview-headline .labelLink a");
      return forumLink ? forumLink.textContent.trim() : "";
    },
    getTitleLink(row) {
      return row.querySelector(".articlePreview-title a:not(.labelLink)");
    },
    getNextButton() {
      return document.querySelector(
        "a.pageNav-jump--next, a.pageNavSimple-el--next",
      );
    },
    isValidRow(row) {
      const titleLink = this.getTitleLink(row);
      return titleLink && titleLink.getAttribute("href");
    },
    getTimestamp(row) {
      const timeEl = row.querySelector("time.u-dt");
      if (timeEl && timeEl.dataset.timestamp) {
        return parseInt(timeEl.dataset.timestamp, 10);
      }
      return null;
    },
  };
  const DataListStrategy = {
    name: "DataList (Quick Search Results)",
    getRows() {
      return document.querySelectorAll(".dataList-row");
    },
    getForumName(row) {
      return "";
    },
    getTitleLink(row) {
      const cells = row.querySelectorAll("td.dataList-cell");
      if (cells.length >= 2) {
        const links = cells[1].querySelectorAll("a[href^='/threads/']");
        for (const link of links) {
          if (link.textContent.trim()) {
            return link;
          }
        }
        return links.length > 0 ? links[0] : null;
      }
      return null;
    },
    getNextButton() {
      return null;
    },
    isValidRow(row) {
      const titleLink = this.getTitleLink(row);
      return titleLink && titleLink.getAttribute("href");
    },
    getTimestamp(row) {
      const timeEl = row.querySelector("time.u-dt");
      if (timeEl && timeEl.dataset.timestamp) {
        return parseInt(timeEl.dataset.timestamp, 10);
      }
      return null;
    },
  };
  const StrategyRegistry = {
    // ✅ UPDATED: Added StructItemStrategy to the list
    strategies: [
      StructItemStrategy,
      Structure1Strategy,
      Structure2Strategy,
      DataListStrategy,
    ],
    detect() {
      // ✅ UPDATED: Check for StructItem first as it's the most common modern XF layout
      const structItems = StructItemStrategy.getRows();
      if (structItems.length > 0) {
        log(
          `📋 Detected page structure: ${StructItemStrategy.name} (${structItems.length} items)`,
        );
        return StructItemStrategy;
      }

      const dataListRows = DataListStrategy.getRows();
      if (dataListRows.length > 0) {
        log(
          `📋 Detected page structure: ${DataListStrategy.name} (${dataListRows.length} rows)`,
        );
        return DataListStrategy;
      }
      const blockRows = Structure1Strategy.getRows();
      if (blockRows.length > 0) {
        log(`📋 Detected page structure: ${Structure1Strategy.name}`);
        return Structure1Strategy;
      }
      const articleRows = Structure2Strategy.getRows();
      if (articleRows.length > 0) {
        log(`📋 Detected page structure: ${Structure2Strategy.name}`);
        return Structure2Strategy;
      }
      log("⚠️ No rows detected, defaulting to StructItem");
      return StructItemStrategy;
    },
    setStrategy(strategyName) {
      const strategy = this.strategies.find((s) =>
        s.name.includes(strategyName),
      );
      if (strategy) {
        log(`🔧 Manual strategy set to: ${strategy.name}`);
        return strategy;
      }
      return this.detect();
    },
  };
  // ============================================================
  // STATE
  // ============================================================
  let isRunning = false;
  let openedCount = 0;
  let skippedDuplicates = 0;
  let skippedExcluded = 0;
  let skippedByDate = 0;
  let targetCount = 10;
  let useTargetLimit = false;
  let autoCloseIfReacted = false;
  let currentStrategy = null;
  let hasProcessedDataList = false;
  let currentPanelType = "structured";
  let daysBackFilter = 0;
  let autoTriggerReaction = false;
  // ============================================================
  // STORAGE HELPERS (Consolidated to chrome.storage.local)
  // ============================================================
  /**
   * Loads all panel settings from chrome.storage.local
   */
  async function loadPanelSettings() {
    try {
      const result = await chrome.storage.local.get([
        "pto_useTargetLimit",
        "pto_targetCount",
        "pto_daysBackFilter",
        "pto_autoCloseIfReacted",
        "pto_autoTriggerReaction", // ✅ NEW
      ]);
      useTargetLimit = result.pto_useTargetLimit ?? false;
      targetCount = result.pto_targetCount ?? 10;
      daysBackFilter = result.pto_daysBackFilter ?? 0;
      autoCloseIfReacted = result.pto_autoCloseIfReacted ?? false;
      autoTriggerReaction = result.pto_autoTriggerReaction ?? false; // ✅ NEW
      log(
        `📂 Loaded settings: limit=${useTargetLimit}, count=${targetCount}, days=${daysBackFilter}, autoclose=${autoCloseIfReacted}, autoReaction=${autoTriggerReaction}`,
      );
    } catch (e) {
      logWarn("Failed to load settings:", e);
    }
  }
  /**
   * Saves current panel settings to chrome.storage.local
   */
  async function savePanelSettings() {
    try {
      await chrome.storage.local.set({
        pto_useTargetLimit: useTargetLimit,
        pto_targetCount: targetCount,
        pto_daysBackFilter: daysBackFilter,
        pto_autoCloseIfReacted: autoCloseIfReacted,
        pto_autoTriggerReaction: autoTriggerReaction, // ✅ NEW
      });
      log(`💾 Saved settings to chrome.storage.local`);
    } catch (e) {
      logWarn("Failed to save settings:", e);
    }
  }
  // ============================================================
  // DATE FILTERING HELPER
  // ============================================================
  function isWithinDaysBack(timestamp, daysBack) {
    if (!timestamp || daysBack === 0) {
      return true; // No filter or no timestamp
    }
    const now = Date.now() / 1000; // Convert to seconds
    const cutoffTime = now - daysBack * 24 * 60 * 60; // daysBack days in seconds
    return timestamp >= cutoffTime;
  }
  // ============================================================
  // COMMUNICATION WITH BACKGROUND WORKER
  // ============================================================
  async function checkAndOpenTab(url) {
    log("📡 [REQ] Sending CHECK_AND_OPEN to background:", url);

    // ✅ SAFETY CHECK: Ensure chrome.runtime is available
    if (!chrome || !chrome.runtime || !chrome.runtime.sendMessage) {
      logWarn("⚠️ [REQ] chrome.runtime not available. Skipping message send.");
      return { opened: false, error: "Extension context not ready" };
    }

    let threadTimestamp = null;
    if (isThreadsPage()) {
      const timeEl = document.querySelector(".p-body-header time.u-dt");
      if (timeEl && timeEl.dataset.timestamp) {
        threadTimestamp = parseInt(timeEl.dataset.timestamp, 10);
        log(`📅 Found thread timestamp in header: ${threadTimestamp}`);
      }
    }

    return new Promise((resolve) => {
      try {
        chrome.runtime.sendMessage(
          {
            type: "CHECK_AND_OPEN",
            url,
            threadTimestamp,
          },
          (response) => {
            if (chrome.runtime.lastError) {
              logWarn("📡 Message error:", chrome.runtime.lastError.message);
              resolve({
                opened: false,
                error: chrome.runtime.lastError.message,
              });
            } else {
              log("📡 [RES] Response received:", response);
              resolve(
                response || {
                  opened: false,
                  error: "No response from background",
                },
              );
            }
          },
        );
      } catch (e) {
        logError("❌ Failed to send message:", e);
        resolve({ opened: false, error: e.message });
      }
    });
  }

  async function getStats() {
    if (!chrome || !chrome.runtime || !chrome.runtime.sendMessage) {
      return {};
    }

    return new Promise((resolve) => {
      try {
        chrome.runtime.sendMessage({ type: "GET_STATS" }, (response) => {
          resolve(response || {});
        });
      } catch (e) {
        logError("❌ Failed to get stats:", e);
        resolve({});
      }
    });
  }
  // ============================================================
  // PANEL DETECTION & CREATION
  // ============================================================
  function isThreadsPage() {
    return (
      /\/threads\/\d+/.test(window.location.href) ||
      /\/posts\/\d+/.test(window.location.href)
    );
  }
  async function createPanel() {
    // ✅ Load settings first
    await loadPanelSettings();
    const panel = document.createElement("div");
    panel.id = "pto-panel";
    if (isThreadsPage()) {
      currentPanelType = "threads";
      panel.innerHTML = await loadThreadsPanelHTML();
      setupThreadsPanel(panel);
    } else {
      currentPanelType = "structured";
      panel.innerHTML = await loadStructuredPanelHTML();
      setupStructuredPanel(panel);
    }
    document.body.appendChild(panel);
  }
  async function loadStructuredPanelHTML() {
    // In production, this would fetch from panel-structured.html
    // For now, we'll use inline HTML
    return `
      <div class="pto-panel-content">
        <h4>🔗 Thread Opener <span class="pto-debug-toggle" style="cursor:pointer;font-size:11px;color:#666;margin-left:6px;">[debug]</span></h4>
        <div class="pto-row">
          <label>Page Structure:</label>
          <span class="pto-structure-name" style="color:#0f3460;font-weight:bold;font-size:11px;">Detecting...</span>
        </div>
        <div class="pto-row">
          <label>Current Page Available:</label>
          <span class="pto-available-count" style="color:#e94560;font-weight:bold;">-</span>
        </div>
        <div class="pto-row">
          <label>Use Target Limit:</label>
          <label class="switch">
            <input type="checkbox" class="pto-limit-toggle" ${useTargetLimit ? "checked" : ""}>
            <span class="slider"></span>
          </label>
        </div>
        <div class="pto-row pto-target-row" style="display:${useTargetLimit ? "flex" : "none"};">
          <label>Target Tabs:</label>
          <input type="number" class="pto-target-input" value="${targetCount}" min="1" max="100" />
        </div>
        <div class="pto-row">
          <label>Days Back Filter:</label>
          <select class="pto-days-back-select" style="width:80px;padding:6px;border-radius:5px;border:1px solid #444;background:#16213e;color:#fff;font-size:13px;">
            <option value="0" ${daysBackFilter === 0 ? "selected" : ""}>All</option>
            <option value="1" ${daysBackFilter === 1 ? "selected" : ""}>1 Day</option>
            <option value="3" ${daysBackFilter === 3 ? "selected" : ""}>3 Days</option>
            <option value="7" ${daysBackFilter === 7 ? "selected" : ""}>7 Days</option>
            <option value="14" ${daysBackFilter === 14 ? "selected" : ""}>14 Days</option>
            <option value="30" ${daysBackFilter === 30 ? "selected" : ""}>30 Days</option>
          </select>
        </div>
        <div class="pto-row">
          <label>Auto-Close If Reacted:</label>
          <label class="switch">
            <input type="checkbox" class="pto-autoclose-toggle" ${autoCloseIfReacted ? "checked" : ""}>
            <span class="slider"></span>
          </label>
        </div>
        <div class="pto-row">
          <span class="pto-status">Ready</span>
        </div>
        <pre class="pto-debug-log" style="display:none;"></pre>
        <button class="pto-start-btn">Start Opening</button>
        <button class="pto-stop-btn" style="display:none; background:#d9534f;">Stop</button>
      </div>
    `;
  }
  async function loadThreadsPanelHTML() {
    return `
      <div class="pto-panel-content">
        <h4>📖 Opened Thread</h4>
        <div class="pto-thread-info">
          <div class="pto-section">
            <h5>🎥 Videos Detected</h5>
            <div class="pto-video-list"></div>
          </div>
          <div class="pto-section">
            <h5>BBCode Blocks</h5>
            <div class="pto-bbcode-list"></div>
          </div>
          <div class="pto-section">
            <h5>Reactions</h5>
            <div class="pto-reaction-info"></div>
            <div class="pto-reaction-actions"></div>
          </div>
        </div>
        <div class="pto-row">
          <label>Auto-Trigger First Reaction:</label>
          <label class="switch">
            <input type="checkbox" class="pto-auto-reaction-toggle" ${autoTriggerReaction ? "checked" : ""}>
            <span class="slider"></span>
          </label>
        </div>
        <div class="pto-row">
          <span class="pto-status">Analyzing thread...</span>
        </div>
      </div>
    `;
  }
  function setupStructuredPanel(panel) {
    panel
      .querySelector(".pto-start-btn")
      .addEventListener("click", startProcess);
    panel.querySelector(".pto-stop-btn").addEventListener("click", stopProcess);
    panel.querySelector(".pto-debug-toggle").addEventListener("click", () => {
      const logEl = panel.querySelector(".pto-debug-log");
      logEl.style.display = logEl.style.display === "none" ? "block" : "none";
    });
    panel
      .querySelector(".pto-limit-toggle")
      .addEventListener("change", async (e) => {
        useTargetLimit = e.target.checked;
        const targetRow = panel.querySelector(".pto-target-row");
        targetRow.style.display = useTargetLimit ? "flex" : "none";
        updateAvailableCount();
        await savePanelSettings(); // ✅ Save immediately
      });
    panel
      .querySelector(".pto-days-back-select")
      .addEventListener("change", async (e) => {
        daysBackFilter = parseInt(e.target.value, 10);
        log(`📅 Days back filter set to: ${daysBackFilter} days`);
        updateAvailableCount();
        await savePanelSettings(); // ✅ Save immediately
      });
    panel
      .querySelector(".pto-autoclose-toggle")
      .addEventListener("change", async (e) => {
        autoCloseIfReacted = e.target.checked;
        log(
          `🔄 Auto-close if reacted: ${autoCloseIfReacted ? "ENABLED" : "DISABLED"}`,
        );
        await savePanelSettings(); // ✅ Save immediately
      });
    panel
      .querySelector(".pto-target-input")
      .addEventListener("change", async (e) => {
        targetCount = parseInt(e.target.value, 10);
        await savePanelSettings(); // ✅ Save immediately
      });
    setTimeout(() => {
      currentStrategy = StrategyRegistry.detect();
      updateStructureDisplay();
      updateAvailableCount();
    }, 500);
  }
  function setupThreadsPanel(panel) {
    // Fire and forget, or handle promise if needed
    analyzeThreadContent(panel).catch((err) => {
      logError("Failed to analyze thread:", err);
      updateStatus("Error analyzing thread");
    });
    // ✅ NEW: Auto-reaction toggle listener
    const autoReactionToggle = panel.querySelector(".pto-auto-reaction-toggle");
    if (autoReactionToggle) {
      autoReactionToggle.addEventListener("change", async (e) => {
        autoTriggerReaction = e.target.checked;
        log(
          `🔄 Auto-trigger reaction: ${autoTriggerReaction ? "ENABLED" : "DISABLED"}`,
        );
        await savePanelSettings();
        // If enabled and no reaction yet, trigger immediately
        if (autoTriggerReaction) {
          const reactionInfo = await getReactionInfo();
          if (
            !reactionInfo.hasReaction &&
            reactionInfo.requiredReactions.length > 0
          ) {
            const firstReaction = reactionInfo.requiredReactions[0];
            log(`🎯 Auto-triggering first reaction: ${firstReaction.title}`);
            await triggerReaction(firstReaction.href, firstReaction.id);
          }
        }
      });
    }
  }
  // ============================================================
  // THREADS PANEL FUNCTIONALITY
  // ============================================================
  async function analyzeThreadContent(panel) {
    updateStatus("Analyzing thread content...");
    try {
      // Get reaction info (includes video detection now)
      const reactionInfo = await getReactionInfo();
      // ✅ NEW: Extract and display video information
      updateVideoInfo(panel, reactionInfo);
      updateBbCodeBlocks(panel, null);
      updateReactionInfo(panel, reactionInfo);
      const reactionsToShow = reactionInfo.hasReaction
        ? reactionInfo.requiredReactions.filter(
            (r) => r.id !== reactionInfo.currentReaction.id,
          )
        : reactionInfo.requiredReactions;
      showReactionButtons(panel, reactionsToShow, reactionInfo.currentReaction);
      // Auto-trigger first reaction if enabled
      if (
        autoTriggerReaction &&
        !reactionInfo.hasReaction &&
        reactionInfo.requiredReactions.length > 0
      ) {
        const firstReaction = reactionInfo.requiredReactions[0];
        log(
          `🎯 [AUTO-REACT] Triggering first reaction: ${firstReaction.title}`,
        );
        updateStatus(`Auto-triggering: ${firstReaction.title}...`);
        await sleep(500);
        await triggerReaction(firstReaction.href, firstReaction.id);
        return;
      }
      // Update status
      if (reactionInfo.hasReaction) {
        updateStatus(`Ready (Reacted: ${reactionInfo.currentReaction.title})`);
      } else {
        updateStatus("Ready (Select a reaction above)");
      }
    } catch (error) {
      logError("❌ [UI] Error during thread analysis:", error);
      updateStatus("Error analyzing thread");
    }
  }
  /**
   * Dynamically waits for the .reactTooltip to appear using MutationObserver.
   * This is significantly faster and more reliable than a static setTimeout.
   */
  async function findReactTooltipDynamic(triggerBtn, maxWaitMs = 5000) {
    if (!triggerBtn) {
      logWarn(`⚠️ [TOOLTIP-DYNAMIC] No trigger button provided.`);
      return null;
    }
    return new Promise((resolve) => {
      // 1. Check if it already exists (edge case)
      const existingTooltip = document.querySelector(".reactTooltip");
      if (existingTooltip) {
        log(`✅ [TOOLTIP-DYNAMIC] Tooltip already present in DOM.`);
        resolve(existingTooltip);
        return;
      }
      // 2. Setup MutationObserver to watch for DOM changes
      const observer = new MutationObserver((mutations, obs) => {
        const tooltip = document.querySelector(".reactTooltip");
        if (tooltip) {
          log(`✅ [TOOLTIP-DYNAMIC] Tooltip detected via MutationObserver!`);
          obs.disconnect(); // Stop watching
          clearTimeout(timeoutId); // Clear safety net
          resolve(tooltip);
        }
      });
      // Start observing the entire document body for child list changes
      observer.observe(document.body, {
        childList: true,
        subtree: true,
      });
      // 3. Trigger the hover events (same sequence as before)
      const rect = triggerBtn.getBoundingClientRect();
      const x = rect.left + rect.width / 2;
      const y = rect.top + rect.height / 2;
      const eventTypes = [
        "mouseenter",
        "mouseover",
        "mousemove",
        "pointerenter",
        "pointerover",
      ];
      eventTypes.forEach((type) => {
        const evt = new MouseEvent(type, {
          bubbles: true,
          cancelable: true,
          view: window,
          clientX: x,
          clientY: y,
        });
        triggerBtn.dispatchEvent(evt);
      });
      log(
        `⚡ [TOOLTIP-DYNAMIC] Hover events dispatched. Watching for DOM mutation...`,
      );
      // 4. Safety Net: If tooltip doesn't appear within maxWaitMs, give up
      const timeoutId = setTimeout(() => {
        observer.disconnect();
        logWarn(
          `⚠️ [TOOLTIP-DYNAMIC] Timeout after ${maxWaitMs}ms. Tooltip did not appear.`,
        );
        resolve(null);
      }, maxWaitMs);
    });
  }
  async function getReactionInfo() {
    const mainPost =
      document.querySelector(".js-post:first-of-type") ||
      document.querySelector(".message:first-of-type");
    let hasReaction = false;
    let currentReaction = null;
    let availableReactions = [];
    let requiredReactions = [];

    // ✅ UPDATED: Detect both Video and Iframe elements
    const videoElements = document.querySelectorAll("video");
    const iframeElements = document.querySelectorAll("iframe");
    const hasMediaElement =
      videoElements.length > 0 || iframeElements.length > 0;

    log(`🔍 [THREAD-ANALYSIS] Main post element found: ${!!mainPost}`);
    log(
      `🎥 [THREAD-ANALYSIS] Found ${videoElements.length} videos and ${iframeElements.length} iframes`,
    );

    // Extract media details for UI
    let mediaDetails = [];

    // Process Videos
    videoElements.forEach((video, index) => {
      const src =
        video.src || video.querySelector("source")?.src || "Unknown source";
      const poster = video.poster || "";
      const duration = video.duration || 0;
      const width = video.videoWidth || 0;
      const height = video.videoHeight || 0;

      const parentBlock =
        video.closest(".bbCodeBlock") ||
        video.closest(".message-body") ||
        video.parentElement;
      const context = parentBlock
        ? parentBlock.classList.contains("bbCodeBlock")
          ? "BBCode Block"
          : "Message Body"
        : "Unknown";

      mediaDetails.push({
        index: index + 1,
        type: "video",
        src: src.substring(0, 100),
        poster: poster,
        duration: duration,
        dimensions: `${width}x${height}`,
        context: context,
        element: video,
      });
    });

    // ✅ NEW: Process Iframes
    iframeElements.forEach((iframe, index) => {
      const src = iframe.src || "Unknown source";
      const parentBlock =
        iframe.closest(".bbCodeBlock") ||
        iframe.closest(".message-body") ||
        iframe.parentElement;
      const context = parentBlock
        ? parentBlock.classList.contains("bbCodeBlock")
          ? "BBCode Block"
          : "Message Body"
        : "Unknown";

      mediaDetails.push({
        index: index + 1,
        type: "iframe",
        src: src.substring(0, 100),
        poster: "",
        duration: 0,
        dimensions: "N/A",
        context: context,
        element: iframe,
      });
    });

    if (!mainPost) {
      return {
        hasReaction,
        currentReaction,
        availableReactions,
        requiredReactions,
        hasMedia: hasMediaElement,
        mediaCount: videoElements.length + iframeElements.length,
        mediaDetails: mediaDetails,
      };
    }

    // Check if user has already reacted
    const reactedButton = mainPost.querySelector("a.reaction.has-reaction");
    if (reactedButton) {
      hasReaction = true;
      currentReaction = {
        id: reactedButton.dataset.reactionId,
        title: reactedButton.querySelector("img")?.alt || "Unknown",
      };
      log(
        `✅ [THREAD-ANALYSIS] Existing reaction detected: ID=${currentReaction.id}`,
      );
    }

    // Find tooltip or fallback to action bar
    let triggerBtn = mainPost.querySelector("a.reaction:not(.has-reaction)");
    if (!triggerBtn && reactedButton) {
      triggerBtn = reactedButton;
      log(`ℹ️ [THREAD-ANALYSIS] Using reacted button to trigger tooltip`);
    }

    const reactTooltip = await findReactTooltipDynamic(triggerBtn, 5000);
    if (reactTooltip) {
      const reactionLinks = reactTooltip.querySelectorAll("a.reaction");
      reactionLinks.forEach((link) => {
        const img = link.querySelector("img");
        if (img) {
          availableReactions.push({
            id: link.dataset.reactionId,
            title: img.alt,
            href: link.href,
            element: link,
          });
        }
      });
      log(
        `ℹ️ [THREAD-ANALYSIS] Scraped ${availableReactions.length} reactions from tooltip`,
      );
    } else {
      logWarn(
        `⚠️ [THREAD-ANALYSIS] Tooltip failed. Falling back to action bar scraping.`,
      );
      const actionBarBtns = mainPost.querySelectorAll(
        ".actionBar-action--reaction.reaction",
      );
      actionBarBtns.forEach((btn) => {
        const img = btn.querySelector("img");
        if (img) {
          availableReactions.push({
            id: btn.dataset.reactionId,
            title: img.alt,
            href:
              btn.href ||
              `${window.location.origin}/posts/${btn.dataset.checkHidePostId}/react?reaction_id=${btn.dataset.reactionId}`,
            element: btn,
          });
        }
      });
      log(
        `ℹ️ [THREAD-ANALYSIS] Fallback scraped ${availableReactions.length} reactions from action bar`,
      );
    }

    // Get hidden content requirements
    const mainArticle = document.querySelector(".message--article");
    if (mainArticle) {
      const hiddenBlocks = mainArticle.querySelectorAll(
        ".bbCodeBlock--hide.hideBlock--hidden",
      );
      if (hiddenBlocks.length > 0) {
        hiddenBlocks.forEach((block) => {
          const reactions = block.querySelectorAll(
            ".reaction[data-reaction-id]",
          );
          reactions.forEach((reaction) => {
            const id = reaction.dataset.reactionId;
            const title = reaction.querySelector("img")?.alt || "Unknown";
            if (!requiredReactions.some((r) => r.id === id)) {
              const match = availableReactions.find((a) => a.id === id);
              requiredReactions.push({
                id: id,
                title: title,
                href: match ? match.href : "#",
              });
            }
          });
        });
        log(
          `🔒 [THREAD-ANALYSIS] Hidden content requires: [${requiredReactions.map((r) => r.title).join(", ")}]`,
        );
      }
    }

    if (requiredReactions.length === 0 && availableReactions.length > 0) {
      requiredReactions = [...availableReactions];
    }

    log(
      `📊 [THREAD-ANALYSIS] Summary: hasReaction=${hasReaction}, media=${mediaDetails.length}, required=${requiredReactions.length}, available=${availableReactions.length}`,
    );

    return {
      hasReaction,
      currentReaction,
      availableReactions,
      requiredReactions,
      hasMedia: hasMediaElement,
      mediaCount: videoElements.length + iframeElements.length,
      mediaDetails: mediaDetails,
    };
  }
  function updateVideoInfo(panel, reactionInfo) {
    const container = panel.querySelector(".pto-video-list");
    if (!container) return;

    if (!reactionInfo.hasMedia || reactionInfo.mediaCount === 0) {
      container.innerHTML =
        '<p style="color:#aaa;font-size:12px;">No videos or iframes detected</p>';
      return;
    }

    let html = "";
    reactionInfo.mediaDetails.forEach((media, index) => {
      const isVideo = media.type === "video";
      const icon = isVideo ? "🎥" : "🌐";
      const title = isVideo ? `Video #${media.index}` : `Embed #${media.index}`;

      // Format duration for videos only
      let durationStr = "N/A";
      if (isVideo && media.duration > 0) {
        const minutes = Math.floor(media.duration / 60);
        const seconds = Math.floor(media.duration % 60);
        durationStr = `${minutes}:${seconds.toString().padStart(2, "0")}`;
      }

      html += `
        <div class="pto-video-item" style="margin-bottom:8px;padding:8px;background:#16213e;border-radius:4px;border-left: 3px solid #4caf50;">
          <div style="font-size:11px;color:#4caf50;margin-bottom:4px;font-weight:bold;">
            ${icon} ${title}
          </div>
          <div style="font-size:10px;color:#ffd700;margin-bottom:4px;">
            📍 Location: ${escapeHtml(media.context)}
          </div>
          ${isVideo ? `<div style="font-size:10px;color:#aaa;margin-bottom:4px;">⏱️ Duration: ${durationStr} | 📐 Size: ${media.dimensions}</div>` : ""}
          <div style="font-size:9px;color:#888;word-break:break-all;line-height:1.3;">
            🔗 ${escapeHtml(media.src)}
          </div>
          ${isVideo && media.poster ? `<div style="margin-top:6px;"><img src="${escapeHtml(media.poster)}" style="max-width:100%;border-radius:3px;cursor:pointer;" onclick="window.open('${escapeHtml(media.src)}', '_blank')" title="Click to open video"></div>` : ""}
        </div>
      `;
    });
    container.innerHTML = html;
  }
  function updateBbCodeBlocks(panel, bbCodeBlocks) {
    const container = panel.querySelector(".pto-bbcode-list");
    if (!container) return;
    // ✅ FIX: Re-query specifically for hidden blocks within .message--article
    // This ensures we only show what the analysis found, not every block on the page
    const mainArticle = document.querySelector(".message--article");
    let targetBlocks = [];
    if (mainArticle) {
      // Select only the hidden blocks that are actually requiring a reaction
      targetBlocks = Array.from(
        mainArticle.querySelectorAll(".bbCodeBlock--hide.hideBlock--hidden"),
      );
    }
    if (targetBlocks.length === 0) {
      container.innerHTML =
        '<p style="color:#aaa;font-size:12px;">No hidden BBCode blocks requiring reaction</p>';
      return;
    }
    let html = "";
    targetBlocks.forEach((block, index) => {
      // Get the text content to show a preview
      const content = block.textContent.substring(0, 150);
      // Extract required reactions for this specific block
      const reactions = block.querySelectorAll(".reaction[data-reaction-id]");
      const reqTitles = Array.from(reactions)
        .map((r) => r.querySelector("img")?.alt || "Unknown")
        .join(", ");
      html += `
            <div class="pto-bbcode-item" style="margin-bottom:8px;padding:8px;background:#16213e;border-radius:4px;border-left: 3px solid #e94560;">
                <div style="font-size:11px;color:#e94560;margin-bottom:4px;font-weight:bold;">
                    Hidden Block #${index + 1}
                </div>
                <div style="font-size:10px;color:#ffd700;margin-bottom:4px;">
                    🔒 Requires: ${reqTitles}
                </div>
                <div style="font-size:10px;color:#aaa;word-break:break-word;line-height:1.4;">
                    ${escapeHtml(content)}...
                </div>
            </div>
        `;
    });
    container.innerHTML = html;
  }
  function updateReactionInfo(panel, reactionInfo) {
    const container = panel.querySelector(".pto-reaction-info");
    if (!container) return;
    if (reactionInfo.hasReaction) {
      container.innerHTML = `
        <div style="padding:8px;background:#16213e;border-radius:4px;">
          <div style="font-size:12px;color:#4caf50;">✓ Already reacted with: ${reactionInfo.currentReaction.title}</div>
        </div>
      `;
    } else {
      container.innerHTML = `
        <div style="padding:8px;background:#16213e;border-radius:4px;">
          <div style="font-size:12px;color:#ffa500;">⚠ No reaction yet</div>
          <div style="font-size:10px;color:#aaa;margin-top:4px;">Required: ${reactionInfo.requiredReactions.map((r) => r.title).join(", ")}</div>
        </div>
      `;
    }
  }
  function showReactionButtons(
    panel,
    availableReactions,
    currentReaction = null,
  ) {
    const container = panel.querySelector(".pto-reaction-actions");
    if (!container) return;
    if (availableReactions.length === 0) {
      const message = currentReaction
        ? '<p style="color:#aaa;font-size:12px;">No other reactions available</p>'
        : '<p style="color:#aaa;font-size:12px;">No reactions available</p>';
      container.innerHTML = message;
      return;
    }
    let html =
      '<div style="display:flex;gap:8px;flex-wrap:wrap;margin-top:8px;">';
    availableReactions.forEach((reaction) => {
      html += `
        <button class="pto-reaction-btn" data-reaction-id="${reaction.id}" data-href="${reaction.href}" 
                style="padding:6px 12px;background:#0f3460;color:#fff;border:none;border-radius:4px;cursor:pointer;font-size:11px;">
          ${reaction.title}
        </button>
      `;
    });
    html += "</div>";
    container.innerHTML = html;
    // Add click handlers
    container.querySelectorAll(".pto-reaction-btn").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const reactionId = btn.dataset.reactionId;
        const href = btn.dataset.href;
        await triggerReaction(href, reactionId);
      });
    });
  }
  async function triggerReaction(href, reactionId) {
    log(`🎯 Triggering reaction: ${reactionId} via ${href}`);
    updateStatus("Triggering reaction...");
    try {
      // Find the actual reaction button in the page and click it
      const reactionButton = document.querySelector(
        `a.reaction[data-reaction-id="${reactionId}"]:not(.has-reaction)`,
      );
      if (reactionButton) {
        reactionButton.click();
        log("✅ Reaction button clicked");
        updateStatus("Reaction triggered! Refreshing...");
        // Wait a bit then refresh to see the result
        setTimeout(() => {
          window.location.reload();
        }, 1500);
      } else {
        // Fallback: try to navigate to the reaction URL
        log("⚠️ Button not found, trying direct navigation");
        window.location.href = href;
      }
    } catch (error) {
      logError("❌ Failed to trigger reaction:", error);
      updateStatus("Failed to trigger reaction");
    }
  }
  // ============================================================
  // STRUCTURED PANEL FUNCTIONS (existing logic)
  // ============================================================
  function updateStructureDisplay() {
    const el = document.querySelector(".pto-structure-name");
    if (el && currentStrategy) {
      el.textContent = currentStrategy.name;
    }
  }
  function countAvailableRows() {
    if (!currentStrategy) {
      currentStrategy = StrategyRegistry.detect();
    }
    const dataListRows = Array.from(DataListStrategy.getRows());
    const dataListAvailable = dataListRows.filter(
      (row) =>
        DataListStrategy.isValidRow(row) &&
        !DataListStrategy.getForumName(row).includes(EXCLUDED_FORUM_TEXT) &&
        isWithinDaysBack(DataListStrategy.getTimestamp(row), daysBackFilter),
    ).length;

    // ✅ UPDATED: Use currentStrategy which might now be StructItemStrategy
    const rows = currentStrategy.getRows();
    let available = 0;
    let excluded = 0;
    let filteredByDate = 0;
    rows.forEach((row) => {
      const forumName = currentStrategy.getForumName(row);
      const timestamp = currentStrategy.getTimestamp(row);
      if (forumName.includes(EXCLUDED_FORUM_TEXT)) {
        excluded++;
      } else if (!isWithinDaysBack(timestamp, daysBackFilter)) {
        filteredByDate++;
      } else if (currentStrategy.isValidRow(row)) {
        available++;
      }
    });
    const totalAvailable = dataListAvailable + available;
    const totalExcluded = excluded;
    const totalFilteredByDate = filteredByDate;
    return {
      total: rows.length + dataListRows.length,
      available: totalAvailable,
      excluded: totalExcluded,
      filteredByDate: totalFilteredByDate,
      dataListAvailable: dataListAvailable,
      mainStrategyAvailable: available,
    };
  }
  function updateAvailableCount() {
    const countEl = document.querySelector(".pto-available-count");
    if (!countEl) return;
    const counts = countAvailableRows();
    let displayText = `${counts.available}`;
    if (counts.excluded > 0) {
      displayText += ` (excl: ${counts.excluded})`;
    }
    if (daysBackFilter > 0 && counts.filteredByDate > 0) {
      displayText += ` | 📅 ${counts.filteredByDate} older`;
    }
    countEl.textContent = displayText;
  }
  function appendDebugLog(msg) {
    if (!DEBUG) return;
    const logEl = document.querySelector(".pto-debug-log");
    if (!logEl) return;
    const time = new Date().toLocaleTimeString("en-US", {
      hour12: false,
      fractionalSecondDigits: 3,
    });
    logEl.textContent += `[${time}] ${msg}\n`;
    logEl.scrollTop = logEl.scrollHeight;
  }
  function highlightRow(rowElement) {
    const prev = document.querySelector(".pto-active-row");
    if (prev) prev.classList.remove("pto-active-row");
    if (rowElement) {
      rowElement.classList.add("pto-active-row");
      rowElement.scrollIntoView({ behavior: "smooth", block: "center" });
    }
  }
  function clearHighlight() {
    const active = document.querySelector(".pto-active-row");
    if (active) active.classList.remove("pto-active-row");
  }
  // ============================================================
  // CORE LOGIC (existing)
  // ============================================================
  async function startProcess() {
    currentStrategy = StrategyRegistry.detect();
    updateStructureDisplay();
    hasProcessedDataList = false;
    if (useTargetLimit) {
      const input = document.querySelector(".pto-target-input");
      targetCount = parseInt(input.value, 10);
      if (!targetCount || targetCount <= 0) {
        alert("Please enter a valid target count.");
        return;
      }
    } else {
      const counts = countAvailableRows();
      targetCount = counts.available;
      if (targetCount === 0) {
        alert("No available threads to open on this page.");
        return;
      }
    }
    isRunning = true;
    openedCount = 0;
    skippedDuplicates = 0;
    skippedExcluded = 0;
    skippedByDate = 0;
    toggleButtons(true);
    const logEl = document.querySelector(".pto-debug-log");
    if (logEl) logEl.textContent = "";
    const stats = await getStats();
    log("▶️ Starting process", {
      targetCount,
      useTargetLimit,
      autoCloseIfReacted,
      daysBackFilter,
      strategy: currentStrategy.name,
      backgroundStats: stats,
    });
    appendDebugLog(
      `START | target=${targetCount} | limit=${useTargetLimit} | autoclose=${autoCloseIfReacted} | daysBack=${daysBackFilter} | strategy=${currentStrategy.name} | bg_opened=${stats.openedCount} | bg_pending=${stats.pendingCount}`,
    );
    updateStatus(
      `Starting... Target: ${targetCount}${useTargetLimit ? " (limited)" : " (all available)"}${autoCloseIfReacted ? " [Auto-Close ON]" : ""}${daysBackFilter > 0 ? ` [Last ${daysBackFilter}d]` : ""}`,
    );
    // First, process data list rows if they exist
    const dataListRows = DataListStrategy.getRows();
    if (dataListRows.length > 0) {
      log(`📋 Processing ${dataListRows.length} data list rows first...`);
      appendDebugLog(`DATALIST | Processing ${dataListRows.length} rows`);
      updateStatus(
        `Processing data list rows... (${openedCount}/${targetCount})`,
      );
      await processDataListRows();
      hasProcessedDataList = true;
    }
    // Then process main strategy rows
    if (isRunning && (!useTargetLimit || openedCount < targetCount)) {
      await processCurrentPage();
    }
  }
  function stopProcess() {
    isRunning = false;
    clearHighlight();
    const summary = `Stopped. Opened: ${openedCount} | Dupes: ${skippedDuplicates} | Excluded: ${skippedExcluded} | By Date: ${skippedByDate}`;
    log("⏹️ Process stopped:", summary);
    appendDebugLog(`STOP | ${summary}`);
    updateStatus(summary);
    toggleButtons(false);
  }
  async function processDataListRows() {
    if (!isRunning) return;
    const rows = DataListStrategy.getRows();
    log(`📄 Processing data list: ${rows.length} rows found`);
    appendDebugLog(`DATALIST | ${rows.length} rows`);
    for (let i = 0; i < rows.length; i++) {
      if (!isRunning || (useTargetLimit && openedCount >= targetCount)) break;
      const row = rows[i];
      highlightRow(row);
      const forumName = DataListStrategy.getForumName(row);
      if (forumName.includes(EXCLUDED_FORUM_TEXT)) {
        skippedExcluded++;
        log(`🚫 DataList Row ${i}: Excluded forum "${forumName}"`);
        appendDebugLog(`SKIP-DL[${i}] | excluded: ${forumName}`);
        continue;
      }
      // Check date filter
      const timestamp = DataListStrategy.getTimestamp(row);
      if (!isWithinDaysBack(timestamp, daysBackFilter)) {
        skippedByDate++;
        log(
          `📅 DataList Row ${i}: Filtered by date (older than ${daysBackFilter} days)`,
        );
        appendDebugLog(`DATE-DL[${i}] | filtered by date`);
        continue;
      }
      const titleLink = DataListStrategy.getTitleLink(row);
      if (!titleLink) {
        logWarn(`⚠️ DataList Row ${i}: No title link found`);
        appendDebugLog(`WARN-DL[${i}] | no title link`);
        continue;
      }
      let href = titleLink.getAttribute("href");
      if (!href) {
        logWarn(`⚠️ DataList Row ${i}: Empty href`);
        appendDebugLog(`WARN-DL[${i}] | empty href`);
        continue;
      }
      if (href.startsWith("/")) {
        href = window.location.origin + href;
      }
      const titleText = titleLink.textContent.substring(0, 35);
      log(`🔗 DataList Row ${i}: Checking "${titleText}..." → ${href}`);
      appendDebugLog(`CHECK-DL[${i}] | ${titleText}`);
      updateStatus(
        `Checking DL ${openedCount + skippedDuplicates + skippedExcluded + skippedByDate + 1}: ${titleText}...`,
      );
      const result = await checkAndOpenTab(href);
      if (result.opened) {
        openedCount++;
        log(
          `✅ [OPENED-DL] ${openedCount}/${targetCount}: tabId=${result.tabId}`,
        );
        appendDebugLog(
          `OPEN-DL[${i}] | #${openedCount}/${targetCount} | tab=${result.tabId}`,
        );
        updateStatus(`Opened ${openedCount}/${targetCount}: ${titleText}...`);
      } else if (result.duplicate) {
        skippedDuplicates++;
        log(`⏭️ [DUPE-SKIP-DL] Reason: ${result.reason} | "${titleText}..."`);
        appendDebugLog(`DUPE-DL[${i}] | ${result.reason} | ${titleText}`);
        updateStatus(`⏭️ Dupe (${result.reason}): ${titleText}...`);
      } else {
        logError(`❌ [ERROR-DL] ${result.error}`);
        appendDebugLog(`ERR-DL[${i}] | ${result.error}`);
        updateStatus(`❌ Error: ${result.error || "Unknown"}`);
      }
      await sleep(DELAY_BETWEEN_TABS_MS);
    }
    log(`✅ Data list processing complete. Opened: ${openedCount}`);
    appendDebugLog(`DATALIST | Complete | opened=${openedCount}`);
  }
  async function processCurrentPage() {
    if (!isRunning || (useTargetLimit && openedCount >= targetCount)) {
      if (useTargetLimit && openedCount >= targetCount) {
        clearHighlight();
        const summary = `✅ Done! Opened: ${openedCount} | Dupes: ${skippedDuplicates} | Excluded: ${skippedExcluded} | By Date: ${skippedByDate}`;
        log("✅ Target reached:", summary);
        appendDebugLog(`DONE | ${summary}`);
        updateStatus(summary);
        stopProcess();
      }
      return;
    }
    const rows = currentStrategy.getRows();
    log(
      `📄 Processing page: ${rows.length} rows found (${currentStrategy.name})`,
    );
    appendDebugLog(`PAGE | ${rows.length} rows | ${currentStrategy.name}`);
    for (let i = 0; i < rows.length; i++) {
      const row = rows[i];
      if (!isRunning || (useTargetLimit && openedCount >= targetCount)) break;
      highlightRow(row);
      const forumName = currentStrategy.getForumName(row);
      if (forumName.includes(EXCLUDED_FORUM_TEXT)) {
        skippedExcluded++;
        log(`🚫 Row ${i}: Excluded forum "${forumName}"`);
        appendDebugLog(`SKIP[${i}] | excluded: ${forumName}`);
        continue;
      }
      // Check date filter
      const timestamp = currentStrategy.getTimestamp(row);
      if (!isWithinDaysBack(timestamp, daysBackFilter)) {
        skippedByDate++;
        log(
          `📅 Row ${i}: Filtered by date (older than ${daysBackFilter} days)`,
        );
        appendDebugLog(`DATE[${i}] | filtered by date`);
        continue;
      }
      const titleLink = currentStrategy.getTitleLink(row);
      if (!titleLink) {
        logWarn(`⚠️ Row ${i}: No title link found`);
        appendDebugLog(`WARN[${i}] | no title link`);
        continue;
      }
      let href = titleLink.getAttribute("href");
      if (!href) {
        logWarn(`⚠️ Row ${i}: Empty href`);
        appendDebugLog(`WARN[${i}] | empty href`);
        continue;
      }
      if (href.startsWith("/")) {
        href = window.location.origin + href;
      }
      const titleText = titleLink.textContent.substring(0, 35);
      log(`🔗 Row ${i}: Checking "${titleText}..." → ${href}`);
      appendDebugLog(`CHECK[${i}] | ${titleText}`);
      updateStatus(
        `Checking ${openedCount + skippedDuplicates + skippedExcluded + skippedByDate + 1}: ${titleText}...`,
      );
      const result = await checkAndOpenTab(href);
      if (result.opened) {
        openedCount++;
        log(`✅ [OPENED] ${openedCount}/${targetCount}: tabId=${result.tabId}`);
        appendDebugLog(
          `OPEN[${i}] | #${openedCount}/${targetCount} | tab=${result.tabId}`,
        );
        updateStatus(`Opened ${openedCount}/${targetCount}: ${titleText}...`);
      } else if (result.duplicate) {
        skippedDuplicates++;
        log(`⏭️ [DUPE-SKIP] Reason: ${result.reason} | "${titleText}..."`);
        appendDebugLog(`DUPE[${i}] | ${result.reason} | ${titleText}`);
        updateStatus(`⏭️ Dupe (${result.reason}): ${titleText}...`);
      } else {
        logError(`❌ [ERROR] ${result.error}`);
        appendDebugLog(`ERR[${i}] | ${result.error}`);
        updateStatus(`❌ Error: ${result.error || "Unknown"}`);
      }
      await sleep(DELAY_BETWEEN_TABS_MS);
    }
    if (isRunning && (!useTargetLimit || openedCount < targetCount)) {
      const nextBtn = currentStrategy.getNextButton();
      if (nextBtn) {
        log(`📃 Navigating to next page... (${openedCount}/${targetCount})`);
        appendDebugLog(
          `NEXT | moving to next page | ${openedCount}/${targetCount}`,
        );
        updateStatus(`Next page... (${openedCount}/${targetCount})`);
        await sleep(500);
        nextBtn.click();
        await waitForPageLoad();
        log("📃 New page loaded");
        appendDebugLog(`LOADED | new page ready`);
        currentStrategy = StrategyRegistry.detect();
        updateStructureDisplay();
        updateAvailableCount();
        await processCurrentPage();
      } else {
        const summary = `⚠️ No more pages. Opened: ${openedCount} | Dupes: ${skippedDuplicates} | Excluded: ${skippedExcluded} | By Date: ${skippedByDate}`;
        log("⚠️ Pagination ended:", summary);
        appendDebugLog(`END | ${summary}`);
        updateStatus(summary);
        stopProcess();
      }
    }
  }
  // ============================================================
  // UTILITIES
  // ============================================================
  function sleep(ms) {
    return new Promise((resolve) => setTimeout(resolve, ms));
  }
  function waitForPageLoad() {
    return new Promise((resolve) => {
      let checks = 0;
      const checkInterval = setInterval(() => {
        checks++;
        // ✅ UPDATED: Also check for structItemContainer
        const rows1 = document.querySelectorAll(
          "li.block-row.js-inlineModContainer",
        );
        const rows2 = document.querySelectorAll(
          "article.message--articlePreview.js-inlineModContainer",
        );
        const rows3 = document.querySelectorAll(
          ".structItem.structItem--thread",
        );

        if (rows1.length > 0 || rows2.length > 0 || rows3.length > 0) {
          log(`📃 Page load confirmed after ${checks} checks`);
          clearInterval(checkInterval);
          resolve();
        }
      }, 500);
      setTimeout(() => {
        clearInterval(checkInterval);
        logWarn(`📃 Page load timeout after ${checks} checks`);
        resolve();
      }, DELAY_FOR_PAGE_LOAD_MS * 2);
    });
  }
  function updateStatus(msg) {
    // Try to find the status element within the pto-panel specifically
    const panel = document.getElementById("pto-panel");
    if (panel) {
      const el = panel.querySelector(".pto-status");
      if (el) {
        el.textContent = msg;
        // Optional: Change color based on status
        if (msg.includes("Error")) {
          el.style.color = "#ff4d4d";
        } else if (msg.includes("Ready")) {
          el.style.color = "#4caf50"; // Green for ready
        } else {
          el.style.color = "#aaa"; // Default gray
        }
      }
    }
  }
  function toggleButtons(running) {
    const startBtn = document.querySelector(".pto-start-btn");
    const stopBtn = document.querySelector(".pto-stop-btn");
    if (startBtn) startBtn.style.display = running ? "none" : "inline-block";
    if (stopBtn) stopBtn.style.display = running ? "inline-block" : "none";
  }
  function escapeHtml(text) {
    const div = document.createElement("div");
    div.textContent = text;
    return div.innerHTML;
  }
  // Initialize
  createPanel();
})();
