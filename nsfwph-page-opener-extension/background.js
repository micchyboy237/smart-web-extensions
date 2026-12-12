// ============================================================
// DEBUG CONFIGURATION
// ============================================================
const DEBUG = true;
function log(...args) {
  if (DEBUG) console.log("[PTO-BG]", ...args);
}
function logWarn(...args) {
  if (DEBUG) console.warn("[PTO-BG]", ...args);
}
function logError(...args) {
  console.error("[PTO-BG]", ...args);
}
// ============================================================
// STATE
// ============================================================
let openedCount = 0;
const pendingOpens = new Set();
// ============================================================
// MESSAGE HANDLER
// ============================================================
chrome.runtime.onMessage.addListener((message, sender, sendResponse) => {
  if (message.type === "CHECK_AND_OPEN") {
    log("📨 Received CHECK_AND_OPEN:", message.url);
    // ✅ UPDATED: Pass the entire message object to handle additional data like timestamp
    handleCheckAndOpen(message)
      .then((result) => {
        log("📤 Sending response:", result);
        sendResponse(result);
      })
      .catch((err) => {
        logError("❌ Error in CHECK_AND_OPEN:", err.message);
        sendResponse({ opened: false, error: err.message });
      });
    return true; // Keep channel open for async response
  }
  if (message.type === "GET_STATS") {
    const stats = {
      openedCount,
      pendingCount: pendingOpens.size,
      pendingUrls: [...pendingOpens],
    };
    log("📊 Stats requested:", stats);
    sendResponse(stats);
    return false;
  }
  return false;
});
// ============================================================
// CORE LOGIC
// ============================================================
async function handleCheckAndOpen(message) {
  const url = message.url;
  const threadTimestamp = message.threadTimestamp;
  const normalized = normalizeUrl(url);
  log("🔍 [DUPE-CHECK] Normalizing URL:", { original: url, normalized });

  if (pendingOpens.has(normalized)) {
    log("🚫 [DUPE-DETECTED] Reason: PENDING");
    return { opened: false, duplicate: true, reason: "pending" };
  }
  try {
    log("🔎 [DUPE-CHECK] Querying all open tabs...");
    const tabs = await chrome.tabs.query({});
    log(`   -> Found ${tabs.length} total tabs.`);

    let matchedTabId = null;
    const isDuplicate = tabs.some((tab) => {
      if (!tab.url) return false;
      const tabNormalized = normalizeUrl(tab.url);
      if (tabNormalized === normalized) {
        matchedTabId = tab.id;
        return true;
      }
      return false;
    });

    if (isDuplicate) {
      log("🚫 [DUPE-DETECTED] Reason: OPEN_TAB");
      return {
        opened: false,
        duplicate: true,
        reason: "open_tab",
        matchedTabId,
      };
    } else {
      log("✅ [DUPE-CHECK] No duplicates found. Proceeding to open.");
    }

    if (threadTimestamp) {
      const settings = await chrome.storage.local.get(["pto_daysBackFilter"]);
      const daysBack = settings.pto_daysBackFilter || 0;
      if (daysBack > 0) {
        const now = Date.now() / 1000;
        const cutoffTime = now - daysBack * 24 * 60 * 60;
        if (threadTimestamp < cutoffTime) {
          log(`🚫 [DATE-FILTER] Thread is too old.`);
          return {
            opened: false,
            duplicate: false,
            reason: "filtered_by_date",
          };
        }
      }
    }

    log("🆕 [ACTION] Opening new tab:", normalized);
    pendingOpens.add(normalized);

    const newTab = await chrome.tabs.create({ url, active: false });
    openedCount++;
    log("✅ [SUCCESS] Tab created. ID:", newTab.id);

    // --- Setup Auto-Close Listener ---
    let hasHandledAutoClose = false;

    const onUpdatedListener = async (tabId, changeInfo, tab) => {
      if (
        tabId === newTab.id &&
        changeInfo.status === "complete" &&
        !hasHandledAutoClose
      ) {
        hasHandledAutoClose = true;
        log("🔄 [LOAD] Tab", tabId, "finished loading. Checking auto-close...");

        chrome.tabs.onUpdated.removeListener(onUpdatedListener);
        pendingOpens.delete(normalized);

        const settings = await chrome.storage.local.get(
          "pto_autoCloseIfReacted",
        );
        if (settings.pto_autoCloseIfReacted) {
          log(`   -> Auto-Close is ENABLED. Injecting check script...`);
          // Small delay to ensure DOM is fully ready
          setTimeout(() => {
            checkAndCloseIfReacted(newTab.id, normalized).catch((err) => {
              logError(`💥 [AUTO-CLOSE] Unhandled error:`, err);
            });
          }, 500);
        } else {
          log(`   -> Auto-Close is DISABLED.`);
        }
      }
    };

    chrome.tabs.onUpdated.addListener(onUpdatedListener);

    // ✅ UPDATED SAFETY NET: Force check if onUpdated doesn't fire
    setTimeout(async () => {
      if (pendingOpens.has(normalized)) {
        pendingOpens.delete(normalized);
        chrome.tabs.onUpdated.removeListener(onUpdatedListener);
        logWarn(
          "⏰ [TIMEOUT] Safety timeout reached. Forcing auto-close check...",
        );

        const settings = await chrome.storage.local.get(
          "pto_autoCloseIfReacted",
        );
        if (settings.pto_autoCloseIfReacted && !hasHandledAutoClose) {
          hasHandledAutoClose = true;
          log(`   -> Forcing check for tab ${newTab.id}...`);
          checkAndCloseIfReacted(newTab.id, normalized).catch((err) => {
            logError(`💥 [AUTO-CLOSE] Unhandled error in forced check:`, err);
          });
        }
      }
    }, 15000);

    return { opened: true, duplicate: false, tabId: newTab.id };
  } catch (err) {
    pendingOpens.delete(normalized);
    logError("💥 [ERROR] Failed to open tab:", {
      url: normalized,
      error: err.message,
    });
    throw new Error(`Failed to open tab: ${err.message}`);
  }
}
/**
 * Injects a lightweight script to check for reactions and closes the tab if appropriate.
 * Handles slow connections via progressive backoff and DOM readiness checks.
 */
async function checkAndCloseIfReacted(tabId, url) {
  try {
    if (!/\/threads\/\d+/.test(url) && !/\/posts\/\d+/.test(url)) {
      log("ℹ️ [AUTO-CLOSE] Skipping: Not a thread/post URL");
      return;
    }

    log(`🔍 [AUTO-CLOSE] Starting analysis for tab ${tabId}...`);

    const settings = await chrome.storage.local.get([
      "pto_autoCloseIfReacted",
      "pto_autoTriggerReaction",
      "pto_daysBackFilter",
    ]);

    const shouldAutoReact = settings.pto_autoTriggerReaction;
    const daysBack = settings.pto_daysBackFilter || 0;

    // Helper: Check if DOM is ready and extract data
    const performContentCheck = async () => {
      try {
        const results = await chrome.scripting.executeScript({
          target: { tabId: tabId },
          func: () => {
            // 1. Check if main post exists (DOM Readiness)
            const mainPost =
              document.querySelector(".js-post:first-of-type") ||
              document.querySelector(".message:first-of-type");

            if (!mainPost) {
              return { domReady: false };
            }

            let threadTimestamp = null;
            const timeElement = document.querySelector("time[data-timestamp]");
            if (timeElement && timeElement.dataset.timestamp) {
              threadTimestamp = parseInt(timeElement.dataset.timestamp, 10);
            }

            // 2. Check Reaction Status
            let hasReaction = false;
            if (mainPost.querySelector("a.reaction.has-reaction")) {
              hasReaction = true;
            }

            // 3. Check Media in BBCode Blocks
            const bbCodeBlocks = document.querySelectorAll(".bbCodeBlock");
            let hasMediaInBbCode = false;
            let mediaCount = 0;

            bbCodeBlocks.forEach((block) => {
              const videos = block.querySelectorAll("video");
              const iframes = block.querySelectorAll("iframe");
              if (videos.length > 0 || iframes.length > 0) {
                hasMediaInBbCode = true;
                mediaCount += videos.length + iframes.length;
              }
            });

            return {
              domReady: true,
              threadTimestamp: threadTimestamp,
              hasReaction: hasReaction,
              hasMediaInBbCode: hasMediaInBbCode,
              mediaCount: mediaCount,
            };
          },
        });

        if (results && results[0] && results[0].result) {
          return results[0].result;
        }
        return null;
      } catch (e) {
        logError(`💥 [AUTO-CLOSE] Error in performContentCheck:`, e.message);
        return null;
      }
    };

    // --- Step 0: Initial Check with DOM Wait ---
    let checkResult = null;
    let domWaitRetries = 10;

    // Wait for DOM to be ready (up to 5 seconds)
    while (domWaitRetries > 0) {
      checkResult = await performContentCheck();
      if (checkResult && checkResult.domReady) break;

      log(
        `⏳ [AUTO-CLOSE] Waiting for DOM to be ready... (${11 - domWaitRetries}/10)`,
      );
      await new Promise((resolve) => setTimeout(resolve, 500));
      domWaitRetries--;
    }

    if (!checkResult || !checkResult.domReady) {
      logWarn(
        `⚠️ [AUTO-CLOSE] DOM did not become ready in time for tab ${tabId}. Keeping open.`,
      );
      return;
    }

    log(`📋 [AUTO-CLOSE] Initial detection:`, {
      hasReaction: checkResult.hasReaction,
      hasMediaInBbCode: checkResult.hasMediaInBbCode,
    });

    // --- Step 1: Date Filter ---
    if (checkResult.threadTimestamp && daysBack > 0) {
      const now = Date.now() / 1000;
      const cutoffTime = now - daysBack * 24 * 60 * 60;
      if (checkResult.threadTimestamp < cutoffTime) {
        log(`🚫 [AUTO-CLOSE] DECISION: CLOSE | Reason: FILTERED_BY_DATE`);
        chrome.tabs.remove(tabId);
        return;
      }
    }

    // --- Step 2: Handle Auto-Reaction with Progressive Backoff ---
    if (!checkResult.hasReaction && shouldAutoReact) {
      log(`⏳ [AUTO-CLOSE] No reaction found. Triggering auto-reaction...`);

      // Trigger Reaction
      try {
        await chrome.scripting.executeScript({
          target: { tabId: tabId },
          func: () => {
            const mainPost =
              document.querySelector(".js-post:first-of-type") ||
              document.querySelector(".message:first-of-type");

            if (mainPost) {
              const reactionBtn = mainPost.querySelector(
                "a.reaction:not(.has-reaction)",
              );
              if (reactionBtn) {
                reactionBtn.click();
              }
            }
          },
        });
      } catch (e) {
        logError(`💥 [AUTO-CLOSE] Error triggering reaction:`, e.message);
      }

      // Wait for reaction to register using Progressive Backoff
      let reactionDetected = false;
      const maxRetries = 8;

      for (let i = 0; i < maxRetries; i++) {
        // Progressive delay: 500ms, 500ms, 1000ms, 1000ms, 1500ms, 1500ms, 2000ms, 2000ms
        const delay = 500 + Math.floor(i / 2) * 500;
        await new Promise((resolve) => setTimeout(resolve, delay));

        log(
          `🔄 [AUTO-CLOSE] Re-checking reaction (Attempt ${i + 1}/${maxRetries})...`,
        );

        const reCheck = await performContentCheck();
        if (reCheck && reCheck.hasReaction) {
          reactionDetected = true;
          checkResult = reCheck;
          log(`✅ [AUTO-CLOSE] Reaction detected after ${delay}ms wait.`);
          break;
        }
      }

      if (!reactionDetected) {
        log(
          `⚠️ [AUTO-CLOSE] Auto-reaction failed to register. Proceeding with current state.`,
        );
      }
    }

    // --- Final Decision Logic ---

    // 1. If has reaction: Close
    if (checkResult.hasReaction) {
      log(`🚫 [AUTO-CLOSE] DECISION: CLOSE | Reason: HAS_REACTION`);
      chrome.tabs.remove(tabId);
      return;
    }

    // 2. If no reaction: Check for media in BBCode
    if (checkResult.hasMediaInBbCode) {
      log(
        `✅ [AUTO-CLOSE] DECISION: KEEP_OPEN | Reason: HAS_MEDIA_IN_BBCODE (${checkResult.mediaCount} items)`,
      );
    } else {
      // 3. No reaction AND No media in BBCode -> Useless
      log(
        `🚫 [AUTO-CLOSE] DECISION: CLOSE | Reason: USELESS (No reaction, no media in BBCode)`,
      );
      chrome.tabs.remove(tabId);
    }
  } catch (e) {
    logError(
      `💥 [AUTO-CLOSE] Critical Error during check for tab ${tabId}:`,
      e.message,
    );
    logWarn(`⚠️ [AUTO-CLOSE] Keeping tab ${tabId} open due to critical error.`);
  }
}

// ============================================================
// URL NORMALIZATION
// ============================================================
function normalizeUrl(u) {
  try {
    const parsed = new URL(u);
    // Include hash fragment — XF uses #profile-post-XXXXX to identify specific posts
    return parsed.origin + parsed.pathname + parsed.hash;
  } catch {
    logWarn("⚠️ Could not parse URL, returning raw:", u);
    return u;
  }
}
