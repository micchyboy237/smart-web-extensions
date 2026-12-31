/**
 * Extracts videoId, code, and episode from a JAV URL or text.
 */
function extractJavInfo(url, text) {
  const threePartWithSuffix = /\b([a-z]+\d*-[a-z]+)-(\d+)(-[a-z0-9-]+)?\b/i;
  const twoPartWithSuffix = /\b([a-z0-9]+)-(\d+)(-[a-z0-9-]+)?\b/i;
  const lettersThenDigits = /\b([a-z]+)(\d{3,6})\b/i;
  const digitsThenLetters = /\b(\d+[a-z]+)(\d{3,6})\b/i;

  let match = null;
  let patternUsed = "";

  // --- Try URL first ---
  match = url.match(threePartWithSuffix);
  if (match) patternUsed = "threePartWithSuffix (URL)";
  if (!match) {
    match = url.match(twoPartWithSuffix);
    if (match) patternUsed = "twoPartWithSuffix (URL)";
  }
  if (!match) {
    match = url.match(lettersThenDigits);
    if (match) patternUsed = "lettersThenDigits (URL)";
  }
  if (!match) {
    match = url.match(digitsThenLetters);
    if (match) patternUsed = "digitsThenLetters (URL)";
  }

  // --- Text fallback ---
  if (!match && text) {
    match =
      text.match(threePartWithSuffix) ||
      text.match(twoPartWithSuffix) ||
      text.match(lettersThenDigits) ||
      text.match(digitsThenLetters);
    if (match) patternUsed = "text fallback";
  }

  if (match) {
    let videoId, code, episode;
    if (patternUsed.includes("threePart") || patternUsed.includes("twoPart")) {
      videoId = match[0].toLowerCase();
      code = match[1].toLowerCase();
      episode = match[2];
    } else if (patternUsed.includes("lettersThenDigits")) {
      videoId = match[0].toLowerCase();
      code = match[1].toLowerCase();
      episode = match[2];
    } else if (patternUsed.includes("digitsThenLetters")) {
      videoId = match[0].toLowerCase();
      code = match[1].toLowerCase();
      episode = match[2];
    } else {
      videoId = match[0].toLowerCase();
      code = match[1] ? match[1].toLowerCase() : null;
      episode = match[2] || null;
    }
    return { videoId, code, episode };
  }

  return { videoId: null, code: null, episode: null };
}

/**
 * Generates a stable, deterministic ID from a URL.
 */
function generateIdFromUrl(url, videoId) {
  if (!url && !videoId) return "unknown-" + Date.now();

  const input = url || videoId;
  try {
    let normalized;
    if (url) {
      try {
        const urlObj = new URL(url);
        normalized = urlObj.origin + urlObj.pathname;
      } catch (e) {
        normalized = url;
      }
    } else {
      normalized = videoId;
    }

    // FNV-1a hash (32-bit)
    let hash = 0x811c9dc5;
    for (let i = 0; i < normalized.length; i++) {
      hash ^= normalized.charCodeAt(i);
      hash = (hash * 0x01000193) >>> 0;
    }
    return "jav-" + hash.toString(36);
  } catch (e) {
    return "jav-fallback-" + Date.now();
  }
}
