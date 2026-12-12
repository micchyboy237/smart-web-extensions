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
// ✅ UPDATED: Accept message object instead of just URL
async function handleCheckAndOpen(message) {
  const url = message.url;
  const threadTimestamp = message.threadTimestamp; // ✅ NEW: Get timestamp from message
  const normalized = normalizeUrl(url);
  log("🔍 [DUPE-CHECK] Normalizing URL:", { original: url, normalized });
  // --- Check 1: Pending opens (race condition guard) ---
  if (pendingOpens.has(normalized)) {
    log(
      "🚫 [DUPE-DETECTED] Reason: PENDING (Already being opened by another process)",
    );
    log("   -> URL:", normalized);
    return { opened: false, duplicate: true, reason: "pending" };
  }
  try {
    // --- Check 2: Already open in any tab ---
    log("🔎 [DUPE-CHECK] Querying all open tabs...");
    const tabs = await chrome.tabs.query({});
    log(`   -> Found ${tabs.length} total tabs.`);
    let matchedTabId = null;
    let matchReason = "";
    const isDuplicate = tabs.some((tab) => {
      if (!tab.url) {
        return false;
      }
      const tabNormalized = normalizeUrl(tab.url);
      if (tabNormalized === normalized) {
        matchedTabId = tab.id;
        matchReason = "EXACT_MATCH";
        log("   -> ✅ MATCH FOUND! Tab ID:", tab.id, "| URL:", tab.url);
        return true;
      }
      return false;
    });
    if (isDuplicate) {
      log("🚫 [DUPE-DETECTED] Reason: OPEN_TAB (" + matchReason + ")");
      log("   -> Conflicting Tab ID:", matchedTabId);
      return {
        opened: false,
        duplicate: true,
        reason: "open_tab",
        matchedTabId,
      };
    } else {
      log("✅ [DUPE-CHECK] No duplicates found. Proceeding to open.");
    }
    // ✅ NEW: Check Date Filter BEFORE opening tab if timestamp is available
    if (threadTimestamp) {
      const settings = await chrome.storage.local.get(["pto_daysBackFilter"]);
      const daysBack = settings.pto_daysBackFilter || 0;
      if (daysBack > 0) {
        const now = Date.now() / 1000;
        const cutoffTime = now - daysBack * 24 * 60 * 60;
        if (threadTimestamp < cutoffTime) {
          log(
            `🚫 [DATE-FILTER] Thread is too old. Timestamp: ${threadTimestamp}, Cutoff: ${cutoffTime}`,
          );
          return {
            opened: false,
            duplicate: false,
            reason: "filtered_by_date",
            message: `Thread is older than ${daysBack} days`,
          };
        }
      }
    }
    // --- Open new tab ---
    log("🆕 [ACTION] Opening new tab:", normalized);
    pendingOpens.add(normalized);
    log("   -> Added to pendingOpens. Current size:", pendingOpens.size);
    // Open in background (active: false)
    const newTab = await chrome.tabs.create({ url, active: false });
    openedCount++;
    log(
      "✅ [SUCCESS] Tab created. ID:",
      newTab.id,
      "| Total Opened:",
      openedCount,
    );
    // --- Setup Auto-Close Listener ---
    const onUpdatedListener = async (tabId, changeInfo, tab) => {
      if (tabId === newTab.id && changeInfo.status === "complete") {
        log("🔄 [LOAD] Tab", tabId, "finished loading. Checking auto-close...");
        // Remove listener once handled
        chrome.tabs.onUpdated.removeListener(onUpdatedListener);
        pendingOpens.delete(normalized);
        log("   -> Removed from pendingOpens. Remaining:", pendingOpens.size);
        // Check if auto-close is enabled in storage
        const settings = await chrome.storage.local.get(
          "pto_autoCloseIfReacted",
        );
        if (settings.pto_autoCloseIfReacted) {
          log(`   -> Auto-Close is ENABLED. Injecting check script...`);
          await checkAndCloseIfReacted(newTab.id, normalized);
        } else {
          log(
            `   -> Auto-Close is DISABLED. Keeping tab open regardless of content.`,
          );
        }
      }
    };
    chrome.tabs.onUpdated.addListener(onUpdatedListener);
    // Safety net: remove from pending after 15s regardless
    setTimeout(() => {
      if (pendingOpens.has(normalized)) {
        pendingOpens.delete(normalized);
        chrome.tabs.onUpdated.removeListener(onUpdatedListener);
        logWarn(
          "⏰ [TIMEOUT] Safety timeout: removed from pendingOpens:",
          normalized,
        );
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
 *
 * Updated Decision Logic:
 * 0. Check date filter first - Close tab if older than Days Back Filter
 * 1. No Reaction + Auto-React Enabled -> Trigger Reaction & Wait -> Re-evaluate
 * 2. Has Reaction -> Close tab (already interacted)
 * 3. No Reaction + (Has Video OR Has Iframe) -> Keep tab open (media content)
 * 4. No Reaction + No Media -> Close tab (considered "useless"/empty)
 */
async function checkAndCloseIfReacted(tabId, url) {
  try {
    if (!/\/threads\/\d+/.test(url) && !/\/posts\/\d+/.test(url)) {
      log("ℹ️ [AUTO-CLOSE] Skipping reaction check: Not a thread/post URL");
      return;
    }

    log(`🔍 [AUTO-CLOSE] Starting analysis for tab ${tabId}...`);

    // Get settings
    const settings = await chrome.storage.local.get([
      "pto_autoCloseIfReacted",
      "pto_autoTriggerReaction",
      "pto_daysBackFilter",
    ]);

    const shouldAutoReact = settings.pto_autoTriggerReaction;
    const daysBack = settings.pto_daysBackFilter || 0;

    // Helper to perform the actual content check
    const performContentCheck = async () => {
      const results = await chrome.scripting.executeScript({
        target: { tabId: tabId },
        func: () => {
          let threadTimestamp = null;
          const timeElement = document.querySelector("time[data-timestamp]");
          if (timeElement && timeElement.dataset.timestamp) {
            threadTimestamp = parseInt(timeElement.dataset.timestamp, 10);
          }

          // Check for Video elements
          const videoElements = document.querySelectorAll("video");
          const hasVideoElement = videoElements.length > 0;

          // Check for Iframe elements (often used for embedded videos)
          const iframeElements = document.querySelectorAll("iframe");
          const hasIframe = iframeElements.length > 0;

          // Check for Reactions
          const mainPost =
            document.querySelector(".js-post:first-of-type") ||
            document.querySelector(".message:first-of-type");

          let hasReaction = false;
          if (mainPost) {
            if (mainPost.querySelector("a.reaction.has-reaction")) {
              hasReaction = true;
            }
            // Fallback check for specific reaction buttons that might not have 'has-reaction' class yet
            if (!hasReaction) {
              const btn = mainPost.querySelector(
                'a.reaction[data-xf-init="reaction"]',
              );
              if (btn && !btn.classList.contains("reaction--imageHidden")) {
                // Note: In some XF versions, unreacted buttons don't have specific classes
                // other than being present. We assume if we found a button, we can react.
                // But for "Has Reaction" status, we strictly look for .has-reaction or similar active state.
                // For this logic, we stick to the explicit 'has-reaction' class or data attribute if available.
                // If the site uses a different method, this might need adjustment.
                // Let's assume standard XF: .has-reaction is the key.
              }
            }
          }

          return {
            threadTimestamp: threadTimestamp,
            hasReaction: hasReaction,
            hasVideo: hasVideoElement,
            hasIframe: hasIframe,
            pageTitle: document.title,
          };
        },
      });

      if (results && results[0] && results[0].result) {
        return results[0].result;
      }
      return null;
    };

    // Initial Check
    let checkResult = await performContentCheck();
    if (!checkResult) {
      logWarn(
        `⚠️ [AUTO-CLOSE] Script returned no results for tab ${tabId}. Keeping open.`,
      );
      return;
    }

    log(`📋 [AUTO-CLOSE] Initial detection:`, {
      hasReaction: checkResult.hasReaction,
      hasVideo: checkResult.hasVideo,
      hasIframe: checkResult.hasIframe,
    });

    // --- Step 0: Date Filter ---
    if (checkResult.threadTimestamp && daysBack > 0) {
      const now = Date.now() / 1000;
      const cutoffTime = now - daysBack * 24 * 60 * 60;
      if (checkResult.threadTimestamp < cutoffTime) {
        log(`🚫 [AUTO-CLOSE] DECISION: CLOSE | Reason: FILTERED_BY_DATE`);
        chrome.tabs.remove(tabId);
        return;
      }
    }

    // --- Step 1: Handle Auto-Reaction First ---
    if (!checkResult.hasReaction && shouldAutoReact) {
      log(`⏳ [AUTO-CLOSE] No reaction found. Triggering auto-reaction...`);

      // Inject script to trigger reaction
      await chrome.scripting.executeScript({
        target: { tabId: tabId },
        func: () => {
          const mainPost =
            document.querySelector(".js-post:first-of-type") ||
            document.querySelector(".message:first-of-type");

          if (mainPost) {
            // Find the first available reaction button that isn't already reacted
            const reactionBtn = mainPost.querySelector(
              "a.reaction:not(.has-reaction)",
            );
            if (reactionBtn) {
              reactionBtn.click();
              console.log("[PTO-AUTO-REACT] Clicked reaction button");
            }
          }
        },
      });

      // Wait for reaction to process and DOM to update
      // We use a progressive wait strategy to handle slow connections
      let reactionDetected = false;
      const maxRetries = 5;
      const retryDelay = 1000; // 1 second between retries

      for (let i = 0; i < maxRetries; i++) {
        await new Promise((resolve) => setTimeout(resolve, retryDelay));
        log(
          `🔄 [AUTO-CLOSE] Re-checking for reaction (Attempt ${i + 1}/${maxRetries})...`,
        );

        const reCheck = await performContentCheck();
        if (reCheck && reCheck.hasReaction) {
          reactionDetected = true;
          checkResult = reCheck; // Update with latest data
          log(`✅ [AUTO-CLOSE] Reaction detected after wait.`);
          break;
        }
      }

      if (!reactionDetected) {
        log(
          `⚠️ [AUTO-CLOSE] Auto-reaction may have failed or delayed. Proceeding with current state.`,
        );
      }
    }

    // --- Final Decision Logic ---

    // If has reaction (either initially or after auto-react): Close
    if (checkResult.hasReaction) {
      log(`🚫 [AUTO-CLOSE] DECISION: CLOSE | Reason: HAS_REACTION`);
      chrome.tabs.remove(tabId);
      return;
    }

    // If no reaction: Check for media content
    const hasMedia = checkResult.hasVideo || checkResult.hasIframe;

    if (hasMedia) {
      log(
        `✅ [AUTO-CLOSE] DECISION: KEEP_OPEN | Reason: HAS_MEDIA (Video/Iframe)`,
      );
      // Keep tab open
    } else {
      // No reaction, no video, no iframe -> Considered "Useless"
      log(
        `🚫 [AUTO-CLOSE] DECISION: CLOSE | Reason: USELESS (No reaction, no media)`,
      );
      chrome.tabs.remove(tabId);
    }
  } catch (e) {
    logError(`💥 [AUTO-CLOSE] Error during check for tab ${tabId}:`, e.message);
    // Safety fallback: Keep tab open on error
    logWarn(`⚠️ [AUTO-CLOSE] Keeping tab ${tabId} open due to error.`);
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
