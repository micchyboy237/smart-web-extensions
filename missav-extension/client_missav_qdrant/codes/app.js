// ============================================================
// TopicWizard Web Client — Mock Data & Visualization Engine
// Uses Apache ECharts for all chart rendering
// ============================================================

// ---- Color Palette (matches topic wizard convention) ----
const TOPIC_COLORS = [
  "#f87171",
  "#fb923c",
  "#fbbf24",
  "#a3e635",
  "#34d399",
  "#2dd4bf",
  "#38bdf8",
  "#818cf8",
  "#a78bfa",
  "#c084fc",
  "#f472b6",
  "#fb7185",
  "#fda4af",
  "#86efac",
  "#5eead4",
  "#7dd3fc",
  "#c4b5fd",
  "#e879f9",
  "#f0abfc",
  "#fecdd3",
];

// ============================================================
// MOCK DATA GENERATION
// ============================================================
function generateMockData() {
  const NUM_TOPICS = 20;
  const VOCAB_SIZE = 300;
  const NUM_DOCS = 5000;
  const NUM_GROUPS = 8;

  // --- Topic Names & Top Words ---
  const topicNames = [
    "armenians_azerbaijan_conflict",
    "sale_price_shipping",
    "christians_bible_christianity",
    "encryption_chip_clipper_nsa",
    "israel_israeli_jews_jewish",
    "hockey_nhl_bruins_leafs",
    "windows_dos_os_ms",
    "gun_guns_firearms_weapons",
    "disk_drive_scsi_drives",
    "graphics_program_3d_window",
    "braves_cubs_mets_phillies",
    "bike_car_cars_riding",
    "mac_software_hardware_ibm",
    "modem_modems_fax_serial",
    "atheism_atheist_religion",
    "mail_address_send_email",
    "file_files_format_ftp",
    "monitor_card_vga_ram",
    "baseball_pitching_pitcher_hitter",
    "turks_armenians_kurdish",
  ];

  const topicWords = [
    [
      "armenians",
      "armenian",
      "azerbaijan",
      "azerbaijani",
      "karabagh",
      "soviet",
      "russia",
      "moscow",
      "caucasus",
      "refugees",
      "soldiers",
      "attack",
      "peace",
      "republic",
      "nagorno",
    ],
    [
      "sale",
      "price",
      "shipping",
      "offer",
      "buy",
      "sell",
      "cost",
      "deal",
      "market",
      "order",
      "payment",
      "discount",
      "product",
      "retail",
      "wholesale",
    ],
    [
      "christians",
      "christian",
      "bible",
      "christianity",
      "church",
      "faith",
      "gospel",
      "prayer",
      "worship",
      "salvation",
      "jesus",
      "scripture",
      "theology",
      "congregation",
      "sermon",
    ],
    [
      "encryption",
      "chip",
      "clipper",
      "nsa",
      "crypto",
      "key",
      "secure",
      "algorithm",
      "privacy",
      "warrant",
      "escrow",
      "decrypt",
      "cipher",
      "classified",
      "surveillance",
    ],
    [
      "israel",
      "israeli",
      "jews",
      "jewish",
      "palestine",
      "tel_aviv",
      "jerusalem",
      "knesset",
      "zionist",
      "settlement",
      "hamas",
      "gaza",
      "west_bank",
      "diplomatic",
      "treaty",
    ],
    [
      "hockey",
      "nhl",
      "bruins",
      "leafs",
      "puck",
      "rink",
      "goalie",
      "slapshot",
      "playoff",
      "stanley_cup",
      "faceoff",
      "penalty",
      "powerplay",
      "overtime",
      "checking",
    ],
    [
      "windows",
      "dos",
      "os",
      "ms",
      "microsoft",
      "nt",
      "registry",
      "dll",
      "boot",
      "kernel",
      "driver",
      "patch",
      "service_pack",
      "taskbar",
      "explorer",
    ],
    [
      "gun",
      "guns",
      "firearms",
      "weapons",
      "rifle",
      "pistol",
      "ammunition",
      "second_amendment",
      "concealed",
      "holster",
      "trigger",
      "barrel",
      "caliber",
      "magazine",
      "safety",
    ],
    [
      "disk",
      "drive",
      "scsi",
      "drives",
      "controller",
      "partition",
      "format",
      "raid",
      "sector",
      "cylinder",
      "firmware",
      "bus",
      "adapter",
      "cache",
      " spindle",
    ],
    [
      "graphics",
      "program",
      "3d",
      "window",
      "render",
      "polygon",
      "texture",
      "shader",
      "viewport",
      "framebuffer",
      "rasterize",
      "aliasing",
      "z_buffer",
      "lighting",
      "mesh",
    ],
    [
      "braves",
      "cubs",
      "mets",
      "phillies",
      "inning",
      "home_run",
      "double_play",
      "bullpen",
      "manager",
      "lineup",
      "batting_average",
      "era",
      "wildcard",
      "division",
      "postseason",
    ],
    [
      "bike",
      "car",
      "cars",
      "riding",
      "motorcycle",
      "highway",
      "traffic",
      "lane",
      "intersection",
      "pedestrian",
      "speed_limit",
      "seatbelt",
      "dashboard",
      "steering",
      "brake",
    ],
    [
      "mac",
      "software",
      "hardware",
      "ibm",
      "apple",
      "processor",
      "ram",
      "rom",
      "floppy",
      "desktop",
      "laptop",
      "peripheral",
      "interface",
      "compatibility",
      "upgrade",
    ],
    [
      "modem",
      "modems",
      "fax",
      "serial",
      "baud",
      "dialup",
      "handshake",
      "protocol",
      "parity",
      "rs232",
      "connector",
      "cable",
      "transmission",
      "signal",
      "noise",
    ],
    [
      "atheism",
      "atheist",
      "atheists",
      "religion",
      "god",
      "belief",
      "secular",
      "humanist",
      "agnostic",
      "skeptic",
      "dogma",
      "faith",
      "reason",
      "empiricism",
      "materialism",
    ],
    [
      "mail",
      "address",
      "send",
      "email",
      "smtp",
      "inbox",
      "outbox",
      "attachment",
      "cc",
      "bcc",
      "reply",
      "forward",
      "spam",
      "filter",
      "mailbox",
    ],
    [
      "file",
      "files",
      "format",
      "ftp",
      "directory",
      "path",
      "extension",
      "binary",
      "ascii",
      "compress",
      "archive",
      "backup",
      "restore",
      "permission",
      "inode",
    ],
    [
      "monitor",
      "card",
      "vga",
      "ram",
      "resolution",
      "refresh_rate",
      "color_depth",
      "crt",
      "lcd",
      "pixel",
      "aspect_ratio",
      "interlace",
      "sync",
      "bandwidth",
      "dac",
    ],
    [
      "baseball",
      "pitching",
      "pitcher",
      "hitter",
      "strike",
      "ball",
      "count",
      "mound",
      "catcher",
      "umpire",
      "fastball",
      "curveball",
      "slider",
      "changeup",
      "no_hitter",
    ],
    [
      "turks",
      "armenians",
      "kurdish",
      "ottoman",
      "genocide",
      "diaspora",
      "istanbul",
      "ankara",
      "yerevan",
      "treaty",
      "republic",
      "nationalism",
      "ethnicity",
      "minority",
      "autonomy",
    ],
  ];

  // --- Generate UMAP positions for topics (clustered by semantic similarity) ---
  function generateTopicPositions() {
    const clusters = [
      { cx: -3, cy: 2, count: 4 }, // Politics/Conflict cluster
      { cx: 2, cy: 3, count: 3 }, // Tech/Hardware cluster
      { cx: -1, cy: -2, count: 4 }, // Sports cluster
      { cx: 3, cy: -1, count: 3 }, // Religion/Philosophy cluster
      { cx: 0, cy: 0, count: 3 }, // Misc/Tech cluster
      { cx: -4, cy: -1, count: 3 }, // Communications cluster
    ];
    const positions = [];
    let idx = 0;
    for (const cl of clusters) {
      for (let i = 0; i < cl.count && idx < NUM_TOPICS; i++, idx++) {
        positions.push({
          x: cl.cx + (Math.random() - 0.5) * 2.5,
          y: cl.cy + (Math.random() - 0.5) * 2.5,
        });
      }
    }
    return positions;
  }

  const topicPositions = generateTopicPositions();

  // --- Topic importance scores ---
  const topicImportance = Array.from(
    { length: NUM_TOPICS },
    () => Math.round((0.5 + Math.random() * 4.5) * 100) / 100,
  );

  // --- Word embeddings (UMAP 2D) ---
  const allWords = [...new Set(topicWords.flat())];
  const wordEmbeddings = allWords.map((w) => ({
    word: w,
    x: (Math.random() - 0.5) * 12,
    y: (Math.random() - 0.5) * 12,
  }));

  // Build word → index map
  const wordIndexMap = {};
  allWords.forEach((w, i) => (wordIndexMap[w] = i));

  // --- Topic-term matrix φ (sparse) ---
  const phi = Array.from({ length: NUM_TOPICS }, (_, t) => {
    const row = new Float32Array(VOCAB_SIZE);
    const words = topicWords[t];
    words.forEach((w, wi) => {
      const idx = wordIndexMap[w];
      if (idx !== undefined) {
        row[idx] = (10 - wi) * (0.6 + Math.random() * 0.4);
      }
    });
    // Add some noise words
    for (let j = 0; j < 8; j++) {
      const randIdx = Math.floor(Math.random() * VOCAB_SIZE);
      if (row[randIdx] === 0) row[randIdx] = Math.random() * 2;
    }
    return row;
  });

  // --- Document-topic matrix Θ ---
  const docTopics = Array.from({ length: NUM_DOCS }, () => {
    const row = new Float32Array(NUM_TOPICS);
    // Assign 1-3 dominant topics per document
    const numDom = 1 + Math.floor(Math.random() * 3);
    const domTopics = [];
    while (domTopics.length < numDom) {
      const t = Math.floor(Math.random() * NUM_TOPICS);
      if (!domTopics.includes(t)) domTopics.push(t);
    }
    domTopics.forEach((t) => {
      row[t] = 0.15 + Math.random() * 0.55;
    });
    // Small random noise for other topics
    for (let t = 0; t < NUM_TOPICS; t++) {
      if (row[t] === 0) row[t] = Math.random() * 0.03;
    }
    // Normalize
    const sum = Array.from(row).reduce((a, b) => a + b, 0);
    for (let t = 0; t < NUM_TOPICS; t++) row[t] /= sum;
    return row;
  });

  // --- Document UMAP positions ---
  const docPositions = Array.from({ length: NUM_DOCS }, (_, d) => {
    // Place docs near their dominant topic's position
    let maxT = 0,
      maxV = 0;
    for (let t = 0; t < NUM_TOPICS; t++) {
      if (docTopics[d][t] > maxV) {
        maxV = docTopics[d][t];
        maxT = t;
      }
    }
    return {
      x: topicPositions[maxT].x + (Math.random() - 0.5) * 3,
      y: topicPositions[maxT].y + (Math.random() - 0.5) * 3,
      dominantTopic: maxT,
    };
  });

  // --- Sample documents ---
  const sampleDocs = [
    {
      id: 17850,
      title: "FrameMaker Dialog Keyboard Focus Behavior",
      content:
        'I have noticed in FrameMaker 3.1X on both the SGI and SUN platforms that certain dialogs, such as "Column Layout..." for example, respond to keyboard traversal even though the pointer is NOT in the dialog window and even though the window manager keyboard focus policy is POINTER. How is this done? I would like to emulate this behavior in my application. It seems a reasonable behavior since when a dialog is popped up from a menu or button, the user expects to be able to navigate it immediately without having to click into it first. The X11 documentation mentions something about override redirect windows but I cannot find a clear explanation of how the focus traversal actually works in this case.',
    },
    {
      id: 42103,
      title: "Armenian-Azerbaijani Conflict Escalation",
      content:
        "Reports coming out of Nagorno-Karabakh indicate a significant escalation in hostilities between Armenian and Azerbaijani forces. Civilian casualties have been reported in several villages along the disputed border region. The Soviet-era administrative boundaries continue to serve as the primary reference point for territorial claims, though neither side has shown willingness to compromise. International mediators from Moscow have called for an immediate ceasefire, but diplomatic efforts have so far yielded little progress. Refugees are fleeing toward Yerevan as fighting intensifies in the southern corridor.",
    },
    {
      id: 88421,
      title: "NSA Clipper Chip Encryption Proposal Debate",
      content:
        "The Clinton administration's proposal to mandate the use of the Clipper encryption chip in all telecommunications devices has sparked intense debate among cryptographers and civil liberties advocates. The key escrow system would allow law enforcement agencies to obtain decryption keys with proper warrants, but critics argue this creates an inherent vulnerability that could be exploited by malicious actors. Several prominent researchers have published analyses demonstrating potential weaknesses in the Skipjack algorithm underlying the chip. Privacy organizations have filed formal objections with Congress.",
    },
    {
      id: 55217,
      title: "Boston Bruins Playoff Performance Analysis",
      content:
        "The Boston Bruins entered the playoffs as the third seed in the Eastern Conference after a strong regular season. Their power play conversion rate of 24.3% ranked fifth in the league, while their penalty kill operated at 82.1% efficiency. Goaltender performance has been the team's strongest asset, with a save percentage of .921 through 78 games. The coaching staff has emphasized a forechecking system designed to create turnovers in the offensive zone, which has resulted in 156 odd-man rushes this season.",
    },
    {
      id: 31098,
      title: "SCSI Drive Controller Compatibility Issues",
      content:
        "We are experiencing intermittent failures with our Adaptec SCSI controller when connected to multiple Seagate ST31200N drives in a RAID-5 configuration. The controller firmware version is 3.2B and the drives are running firmware revision 0004. Error logs show SCSI bus resets occurring approximately every 4-6 hours under heavy write load. We have tried replacing cables, terminating resistors, and adjusting the SCSI ID assignments without success. Has anyone encountered similar issues with this particular combination of hardware?",
    },
  ];

  // --- Groups ---
  const groupNames = [
    "comp.graphics",
    "comp.windows.x",
    "comp.sys.pc.hardware",
    "sci.crypt",
    "rec.motorcycles",
    "rec.audio",
    "sci.politics.misc",
    "soc.religion.christian",
  ];

  // Assign docs to groups
  const docGroups = Array.from({ length: NUM_DOCS }, () =>
    Math.floor(Math.random() * NUM_GROUPS),
  );

  // Group-topic matrix G[i][j] = sum of Θ[doc][j] for docs in group i
  const groupTopicMatrix = Array.from(
    { length: NUM_GROUPS },
    () => new Float32Array(NUM_TOPICS),
  );
  for (let d = 0; d < NUM_DOCS; d++) {
    const g = docGroups[d];
    for (let t = 0; t < NUM_TOPICS; t++) {
      groupTopicMatrix[g][t] += docTopics[d][t];
    }
  }

  // Group UMAP positions
  const groupPositions = groupNames.map((_, gi) => {
    // Find dominant topic for this group
    let maxT = 0,
      maxV = 0;
    for (let t = 0; t < NUM_TOPICS; t++) {
      if (groupTopicMatrix[gi][t] > maxV) {
        maxV = groupTopicMatrix[gi][t];
        maxT = t;
      }
    }
    return {
      x: topicPositions[maxT].x + (Math.random() - 0.5) * 2,
      y: topicPositions[maxT].y + (Math.random() - 0.5) * 2,
      dominantTopic: maxT,
    };
  });

  // Group word clouds (top words per group)
  const groupWordClouds = groupNames.map((name, gi) => {
    // Collect words weighted by group-topic * topic-word
    const wordScores = {};
    for (let t = 0; t < NUM_TOPICS; t++) {
      const gtWeight = groupTopicMatrix[gi][t];
      for (let v = 0; v < VOCAB_SIZE; v++) {
        if (phi[t][v] > 0) {
          const w = allWords[v] || `word_${v}`;
          wordScores[w] = (wordScores[w] || 0) + gtWeight * phi[t][v];
        }
      }
    }
    return Object.entries(wordScores)
      .sort((a, b) => b[1] - a[1])
      .slice(0, 30)
      .map(([word, score]) => ({ word, score }));
  });

  return {
    NUM_TOPICS,
    NUM_DOCS,
    NUM_GROUPS,
    VOCAB_SIZE,
    topicNames,
    topicWords,
    topicPositions,
    topicImportance,
    allWords,
    wordEmbeddings,
    wordIndexMap,
    phi,
    docTopics,
    docPositions,
    sampleDocs,
    groupNames,
    docGroups,
    groupTopicMatrix,
    groupPositions,
    groupWordClouds,
  };
}

// ============================================================
// GLOBAL STATE
// ============================================================
const DATA = generateMockData();
let charts = {}; // Store ECharts instances
let selectedTopic = 0;
let selectedDoc = 0;
let selectedWord = null;

// ============================================================
// UTILITY FUNCTIONS
// ============================================================
function resizeAllCharts() {
  Object.values(charts).forEach((chart) => chart && chart.resize());
}

function getTopicColor(topicIdx) {
  return TOPIC_COLORS[topicIdx % TOPIC_COLORS.length];
}

// ============================================================
// NAVIGATION
// ============================================================
document.querySelectorAll(".nav-item").forEach((item) => {
  item.addEventListener("click", () => {
    document
      .querySelectorAll(".nav-item")
      .forEach((i) => i.classList.remove("active"));
    document
      .querySelectorAll(".page")
      .forEach((p) => p.classList.remove("active"));
    item.classList.add("active");
    const pageId = "page-" + item.dataset.page;
    document.getElementById(pageId).classList.add("active");
    // Resize charts after tab switch (container may have been hidden)
    setTimeout(resizeAllCharts, 50);
  });
});

// ============================================================
// SEARCH & FILTER LOGIC
// ============================================================
function initFilters() {
  // 1. Global Search
  const searchInput = document.getElementById("global-search");
  searchInput.addEventListener("input", (e) => {
    const query = e.target.value.toLowerCase();
    if (query.length < 2) return;

    // Simple console log for demo; in a real app, this would highlight results
    const topicMatch = DATA.topicNames.findIndex((n) => n.includes(query));
    if (topicMatch !== -1) {
      console.log(`Found topic: ${DATA.topicNames[topicMatch]}`);
      // Optional: Auto-navigate to topics page and select it
      document.querySelector('[data-page="topics"]').click();
      document.getElementById("topic-selector").value = topicMatch;
      selectedTopic = topicMatch;
      updateTopicWordChart(selectedTopic);
      updateWordCloud(selectedTopic);
    }
  });

  // 2. Topic Importance Filter
  const highImpFilter = document.getElementById("filter-high-importance");
  highImpFilter.addEventListener("change", () => {
    updateInterTopicMap();
  });

  // 3. Word Density Filter
  const densitySlider = document.getElementById("word-density-slider");
  const densityVal = document.getElementById("density-val");

  densitySlider.addEventListener("input", (e) => {
    const val = parseInt(e.target.value);
    // Invert logic: 1 = 100% (show all), 10 = 10% (show few)
    const percent = Math.round((11 - val) * 10);
    densityVal.textContent = `${percent}%`;
    updateWordMap();
  });
}

// ============================================================
// TOPICS PAGE
// ============================================================
function initTopicsPage() {
  // Populate topic selector
  const sel = document.getElementById("topic-selector");
  DATA.topicNames.forEach((name, i) => {
    const opt = document.createElement("option");
    opt.value = i;
    opt.textContent = `${i}_${name}`;
    sel.appendChild(opt);
  });
  sel.addEventListener("change", (e) => {
    selectedTopic = parseInt(e.target.value);
    updateTopicWordChart(selectedTopic);
    updateWordCloud(selectedTopic);
  });

  // Inter-Topic Map
  const mapChart = echarts.init(
    document.getElementById("chart-inter-topic-map"),
  );
  charts.interTopicMap = mapChart;
  updateInterTopicMap(); // Initial render with filter logic

  // Hover info
  mapChart.on("mouseover", function (params) {
    const t = params.dataIndex;
    document.getElementById("topic-hover-info").textContent =
      `Topic ${t}: ${DATA.topicNames[t]} (importance: ${DATA.topicImportance[t].toFixed(2)})`;
  });

  // Click to select topic
  mapChart.on("click", function (params) {
    selectedTopic = params.dataIndex;
    sel.value = selectedTopic;
    updateTopicWordChart(selectedTopic);
    updateWordCloud(selectedTopic);
  });

  // Topic-Word Plot
  const twChart = echarts.init(document.getElementById("chart-topic-word"));
  charts.topicWord = twChart;
  updateTopicWordChart(selectedTopic);

  // Initial Word Cloud
  updateWordCloud(selectedTopic);
}

function updateInterTopicMap() {
  const chart = charts.interTopicMap;
  if (!chart) return;

  const showHighOnly = document.getElementById(
    "filter-high-importance",
  ).checked;

  const filteredData = DATA.topicPositions
    .map((p, i) => {
      if (showHighOnly && DATA.topicImportance[i] < 2.0) return null;
      return [p.x, p.y, i];
    })
    .filter((d) => d !== null);

  const option = {
    tooltip: {
      trigger: "item",
      backgroundColor: "#222636",
      borderColor: "#3e4460",
      textStyle: { color: "#e8eaf0", fontSize: 13 },
      formatter: function (params) {
        const t = params.data[2];
        return (
          `<strong>${DATA.topicNames[t]}</strong><br/>` +
          `Importance: ${DATA.topicImportance[t].toFixed(2)}<br/>` +
          `Position: (${params.data[0].toFixed(2)}, ${params.data[1].toFixed(2)})`
        );
      },
    },
    xAxis: { show: false },
    yAxis: { show: false },
    series: [
      {
        type: "scatter",
        symbolSize: function (data) {
          return 12 + DATA.topicImportance[data[2]] * 18;
        },
        itemStyle: {
          color: function (params) {
            return getTopicColor(params.data[2]);
          },
          shadowBlur: 12,
          shadowColor: function (params) {
            return getTopicColor(params.data[2]) + "60";
          },
        },
        label: {
          show: true,
          formatter: function (params) {
            return String(params.data[2]);
          },
          color: "#fff",
          fontSize: 11,
          fontWeight: "bold",
        },
        emphasis: {
          scale: 1.5,
          label: { fontSize: 14 },
        },
        data: filteredData,
      },
    ],
  };
  chart.setOption(option);
}

function updateTopicWordChart(topicIdx) {
  const chart = charts.topicWord;
  if (!chart) return;

  const words = DATA.topicWords[topicIdx].slice(0, 15);
  const scores = words.map((_, wi) => (10 - wi) * (0.6 + Math.random() * 0.4));
  // Global prevalence (random mock)
  const globalPrev = words.map(() => Math.random() * 5);

  chart.setOption({
    tooltip: {
      trigger: "axis",
      axisPointer: { type: "shadow" },
      backgroundColor: "#222636",
      borderColor: "#3e4460",
      textStyle: { color: "#e8eaf0" },
    },
    legend: {
      data: ["Topic Importance", "Global Prevalence"],
      textStyle: { color: "#9ca3b8", fontSize: 12 },
      top: 0,
      right: 10,
    },
    grid: { left: 100, right: 30, top: 40, bottom: 30 },
    xAxis: {
      type: "value",
      axisLine: { lineStyle: { color: "#2e3348" } },
      splitLine: { lineStyle: { color: "#2e334840" } },
      axisLabel: { color: "#6b7289" },
    },
    yAxis: {
      type: "category",
      data: words.slice().reverse(),
      axisLine: { lineStyle: { color: "#2e3348" } },
      axisLabel: { color: "#9ca3b8", fontSize: 12 },
      splitLine: { show: false },
    },
    series: [
      {
        name: "Topic Importance",
        type: "bar",
        data: scores.slice().reverse(),
        itemStyle: {
          color: getTopicColor(topicIdx),
          borderRadius: [0, 4, 4, 0],
        },
        barWidth: 14,
      },
      {
        name: "Global Prevalence",
        type: "bar",
        data: globalPrev.slice().reverse(),
        itemStyle: { color: "#6b728960", borderRadius: [0, 4, 4, 0] },
        barWidth: 14,
        barGap: "-100%",
      },
    ],
  });
}

function updateWordCloud(topicIdx) {
  const container = document.getElementById("wordcloud-area");
  const label = document.getElementById("wc-topic-label");
  label.textContent = DATA.topicNames[topicIdx];

  const words = DATA.topicWords[topicIdx];
  container.innerHTML = "";

  words.forEach((word, i) => {
    const span = document.createElement("span");
    span.className = "wordcloud-word";
    span.textContent = word;
    // Size based on rank
    const fontSize = Math.max(12, 32 - i * 2);
    const opacity = Math.max(0.4, 1 - i * 0.06);
    span.style.fontSize = fontSize + "px";
    span.style.color = getTopicColor(topicIdx);
    span.style.opacity = opacity;
    span.style.fontWeight = i < 3 ? "700" : i < 8 ? "600" : "400";
    container.appendChild(span);
  });
}

// ============================================================
// WORDS PAGE
// ============================================================
function initWordsPage() {
  // Word Map
  const wmChart = echarts.init(document.getElementById("chart-word-map"));
  charts.wordMap = wmChart;
  updateWordMap(); // Initial render with filter logic

  // Click word
  wmChart.on("click", function (params) {
    selectedWord = params.data[2];
    document.getElementById("selected-word-label").textContent = selectedWord;
    document.getElementById("assoc-word-label").textContent = selectedWord;
    updateWordTopicChart(selectedWord);
    updateAssociations(selectedWord);
  });

  // Word-Topic Chart (initial empty state)
  const wtChart = echarts.init(document.getElementById("chart-word-topic"));
  charts.wordTopic = wtChart;
  wtChart.setOption({
    title: {
      text: "Select a word on the map",
      textStyle: { color: "#6b7289", fontSize: 14, fontWeight: "normal" },
      left: "center",
      top: "middle",
    },
  });
}

function updateWordMap() {
  const chart = charts.wordMap;
  if (!chart) return;

  const densityVal = parseInt(
    document.getElementById("word-density-slider").value,
  );
  // Filter logic: higher slider value = fewer words shown
  const filteredWords = DATA.wordEmbeddings.filter(
    (_, i) => i % densityVal === 0,
  );

  const option = {
    tooltip: {
      trigger: "item",
      backgroundColor: "#222636",
      borderColor: "#3e4460",
      textStyle: { color: "#e8eaf0" },
      formatter: function (params) {
        return `<strong>${params.data[2]}</strong>`;
      },
    },
    xAxis: { show: false },
    yAxis: { show: false },
    series: [
      {
        type: "scatter",
        symbolSize: 8,
        itemStyle: { color: "#818cf8", opacity: 0.7 },
        emphasis: {
          scale: 2.5,
          itemStyle: { color: "#fbbf24", opacity: 1 },
        },
        data: filteredWords.map((w) => [w.x, w.y, w.word]),
        label: {
          show: false,
          formatter: "{@[2]}",
          color: "#fbbf24",
          fontSize: 12,
          fontWeight: "bold",
        },
      },
    ],
  };
  chart.setOption(option);
}

function updateWordTopicChart(word) {
  const chart = charts.wordTopic;
  if (!chart) return;

  const idx = DATA.wordIndexMap[word];
  if (idx === undefined) return;

  // Get topic scores for this word across all topics
  const topicScores = DATA.phi
    .map((row, t) => ({
      topic: t,
      name: DATA.topicNames[t],
      score: row[idx] || 0,
    }))
    .filter((d) => d.score > 0.5)
    .sort((a, b) => b.score - a.score)
    .slice(0, 12);

  chart.setOption({
    tooltip: {
      trigger: "axis",
      axisPointer: { type: "shadow" },
      backgroundColor: "#222636",
      borderColor: "#3e4460",
      textStyle: { color: "#e8eaf0" },
    },
    grid: { left: 120, right: 30, top: 20, bottom: 30 },
    xAxis: {
      type: "value",
      axisLine: { lineStyle: { color: "#2e3348" } },
      splitLine: { lineStyle: { color: "#2e334840" } },
      axisLabel: { color: "#6b7289" },
    },
    yAxis: {
      type: "category",
      data: topicScores.map((d) => d.name).reverse(),
      axisLine: { lineStyle: { color: "#2e3348" } },
      axisLabel: { color: "#9ca3b8", fontSize: 11 },
      splitLine: { show: false },
    },
    series: [
      {
        type: "bar",
        data: topicScores.map((d) => d.score).reverse(),
        itemStyle: {
          color: function (params) {
            return getTopicColor(
              topicScores[topicScores.length - 1 - params.dataIndex].topic,
            );
          },
          borderRadius: [0, 4, 4, 0],
        },
        barWidth: 16,
      },
    ],
  });
}

function updateAssociations(word) {
  const container = document.getElementById("associations-area");
  const idx = DATA.wordIndexMap[word];
  if (idx === undefined) return;

  // Find nearest words by Euclidean distance in embedding space
  const target = DATA.wordEmbeddings[idx];
  const distances = DATA.wordEmbeddings
    .map((w, i) => ({
      word: w.word,
      dist: Math.sqrt((w.x - target.x) ** 2 + (w.y - target.y) ** 2),
      idx: i,
    }))
    .filter((d) => d.word !== word)
    .sort((a, b) => a.dist - b.dist)
    .slice(0, 12);

  container.innerHTML = "";
  distances.forEach((d) => {
    const chip = document.createElement("span");
    chip.className = "assoc-chip";
    chip.innerHTML = `${d.word} <span class="assoc-score">${d.dist.toFixed(2)}</span>`;
    chip.addEventListener("click", () => {
      selectedWord = d.word;
      document.getElementById("selected-word-label").textContent = selectedWord;
      document.getElementById("assoc-word-label").textContent = selectedWord;
      updateWordTopicChart(selectedWord);
      updateAssociations(selectedWord);
    });
    container.appendChild(chip);
  });
}

// ============================================================
// DOCUMENTS PAGE
// ============================================================
function initDocumentsPage() {
  // Document Map
  const dmChart = echarts.init(document.getElementById("chart-doc-map"));
  charts.docMap = dmChart;

  // Sample subset for performance (show 800 docs)
  const sampleSize = 800;
  const sampledDocs = DATA.docPositions.slice(0, sampleSize);

  dmChart.setOption({
    tooltip: {
      trigger: "item",
      backgroundColor: "#222636",
      borderColor: "#3e4460",
      textStyle: { color: "#e8eaf0" },
      formatter: function (params) {
        const t = params.data[2];
        return `Doc #${params.data[3]}<br/>Dominant: Topic ${t}<br/>${DATA.topicNames[t]}`;
      },
    },
    xAxis: { show: false },
    yAxis: { show: false },
    series: [
      {
        type: "scatter",
        symbolSize: 5,
        itemStyle: {
          color: function (params) {
            return getTopicColor(params.data[2]);
          },
          opacity: 0.6,
        },
        emphasis: { scale: 3, itemStyle: { opacity: 1 } },
        data: sampledDocs.map((d, i) => [d.x, d.y, d.dominantTopic, i]),
      },
    ],
  });

  // Populate doc selector
  const sel = document.getElementById("doc-selector");
  DATA.sampleDocs.forEach((doc, i) => {
    const opt = document.createElement("option");
    opt.value = i;
    opt.textContent = `#${doc.id} — ${doc.title}`;
    sel.appendChild(opt);
  });
  sel.addEventListener("change", (e) => {
    selectedDoc = parseInt(e.target.value);
    updateDocTopicChart(selectedDoc);
    updateDocViewer(selectedDoc);
  });

  // Doc-Topic Chart
  const dtChart = echarts.init(document.getElementById("chart-doc-topic"));
  charts.docTopic = dtChart;
  updateDocTopicChart(selectedDoc);

  // Doc Viewer
  updateDocViewer(selectedDoc);
}

function updateDocTopicChart(docIdx) {
  const chart = charts.docTopic;
  if (!chart) return;

  const theta = Array.from(DATA.docTopics[docIdx]);
  const sorted = theta
    .map((v, t) => ({ topic: t, value: v }))
    .sort((a, b) => b.value - a.value)
    .slice(0, 12);

  chart.setOption({
    tooltip: {
      trigger: "axis",
      axisPointer: { type: "shadow" },
      backgroundColor: "#222636",
      borderColor: "#3e4460",
      textStyle: { color: "#e8eaf0" },
      formatter: function (params) {
        const d = params[0];
        return `${DATA.topicNames[d.dataIndex]}<br/>Importance: ${(d.value * 100).toFixed(1)}%`;
      },
    },
    grid: { left: 120, right: 30, top: 20, bottom: 30 },
    xAxis: {
      type: "value",
      axisLabel: {
        color: "#6b7289",
        formatter: (v) => (v * 100).toFixed(0) + "%",
      },
      axisLine: { lineStyle: { color: "#2e3348" } },
      splitLine: { lineStyle: { color: "#2e334840" } },
    },
    yAxis: {
      type: "category",
      data: sorted.map((d) => DATA.topicNames[d.topic]).reverse(),
      axisLine: { lineStyle: { color: "#2e3348" } },
      axisLabel: { color: "#9ca3b8", fontSize: 11 },
      splitLine: { show: false },
    },
    series: [
      {
        type: "bar",
        data: sorted.map((d) => d.value).reverse(),
        itemStyle: {
          color: function (params) {
            return getTopicColor(
              sorted[sorted.length - 1 - params.dataIndex].topic,
            );
          },
          borderRadius: [0, 4, 4, 0],
        },
        barWidth: 16,
      },
    ],
  });
}

function updateDocViewer(docIdx) {
  const container = document.getElementById("doc-viewer-area");
  const label = document.getElementById("doc-viewer-label");
  const doc = DATA.sampleDocs[docIdx];
  label.textContent = `Document #${doc.id}`;

  // Highlight topic-relevant words
  const dominantTopics = Array.from(DATA.docTopics[docIdx])
    .map((v, t) => ({ topic: t, value: v }))
    .sort((a, b) => b.value - a.value)
    .slice(0, 3);

  const highlightWords = new Set();
  dominantTopics.forEach((dt) => {
    DATA.topicWords[dt.topic]
      .slice(0, 5)
      .forEach((w) => highlightWords.add(w.toLowerCase()));
  });

  let html = `<div style="margin-bottom:12px"><strong style="color:var(--text-primary);font-size:17px">${doc.title}</strong></div>`;
  const sentences = doc.content.split(/(?<=[.!?])\s+/);
  html += sentences
    .map((sent) => {
      const words = sent.split(/\s+/);
      const highlighted = words
        .map((w) => {
          const clean = w.replace(/[^a-zA-Z_]/g, "").toLowerCase();
          if (highlightWords.has(clean)) {
            return `<span class="highlight">${w}</span>`;
          }
          return w;
        })
        .join(" ");
      return `<p style="margin-bottom:10px">${highlighted}</p>`;
    })
    .join("");

  container.innerHTML = html;
}

// ============================================================
// GROUPS PAGE
// ============================================================
function initGroupsPage() {
  // Group Map
  const gmChart = echarts.init(document.getElementById("chart-group-map"));
  charts.groupMap = gmChart;

  gmChart.setOption({
    tooltip: {
      trigger: "item",
      backgroundColor: "#222636",
      borderColor: "#3e4460",
      textStyle: { color: "#e8eaf0" },
      formatter: function (params) {
        const gi = params.dataIndex;
        const dt = DATA.groupPositions[gi].dominantTopic;
        return (
          `<strong>${DATA.groupNames[gi]}</strong><br/>` +
          `Dominant: Topic ${dt} (${DATA.topicNames[dt]})`
        );
      },
    },
    xAxis: { show: false },
    yAxis: { show: false },
    series: [
      {
        type: "scatter",
        symbolSize: function (data) {
          const gi = data[2];
          const total = Array.from(DATA.groupTopicMatrix[gi]).reduce(
            (a, b) => a + b,
            0,
          );
          return 20 + total * 3;
        },
        itemStyle: {
          color: function (params) {
            const dt = DATA.groupPositions[params.dataIndex].dominantTopic;
            return getTopicColor(dt);
          },
          shadowBlur: 10,
          shadowColor: "rgba(108,99,255,0.2)",
        },
        label: {
          show: true,
          formatter: function (params) {
            return DATA.groupNames[params.dataIndex].split(".").pop();
          },
          color: "#fff",
          fontSize: 11,
          fontWeight: "600",
        },
        emphasis: { scale: 1.4 },
        data: DATA.groupPositions.map((p, i) => [p.x, p.y, i]),
      },
    ],
  });

  // Hover to show group wordcloud
  gmChart.on("mouseover", function (params) {
    const gi = params.dataIndex;
    document.getElementById("group-wc-label").textContent = DATA.groupNames[gi];
    updateGroupWordCloud(gi);
  });

  // Group-Topic Stacked Bar
  const gtChart = echarts.init(document.getElementById("chart-group-topic"));
  charts.groupTopic = gtChart;

  const seriesData = [];
  for (let t = 0; t < DATA.NUM_TOPICS; t++) {
    seriesData.push({
      name: `T${t}`,
      type: "bar",
      stack: "total",
      emphasis: { focus: "series" },
      itemStyle: { color: getTopicColor(t) },
      data: Array.from({ length: DATA.NUM_GROUPS }, (_, gi) =>
        parseFloat(DATA.groupTopicMatrix[gi][t].toFixed(2)),
      ),
    });
  }

  gtChart.setOption({
    tooltip: {
      trigger: "axis",
      axisPointer: { type: "shadow" },
      backgroundColor: "#222636",
      borderColor: "#3e4460",
      textStyle: { color: "#e8eaf0" },
    },
    legend: {
      show: false, // Too many topics for legend
    },
    grid: { left: 80, right: 20, top: 20, bottom: 40 },
    xAxis: {
      type: "category",
      data: DATA.groupNames.map((n) => n.split(".").pop()),
      axisLine: { lineStyle: { color: "#2e3348" } },
      axisLabel: { color: "#9ca3b8", fontSize: 11, rotate: 30 },
      splitLine: { show: false },
    },
    yAxis: {
      type: "value",
      axisLine: { lineStyle: { color: "#2e3348" } },
      splitLine: { lineStyle: { color: "#2e334840" } },
      axisLabel: { color: "#6b7289" },
    },
    series: seriesData,
  });

  // Initial group wordcloud
  updateGroupWordCloud(0);
}

function updateGroupWordCloud(groupIdx) {
  const container = document.getElementById("group-wordcloud-area");
  const words = DATA.groupWordClouds[groupIdx];
  container.innerHTML = "";

  words.forEach((item, i) => {
    const span = document.createElement("span");
    span.className = "wordcloud-word";
    span.textContent = item.word;
    const fontSize = Math.max(11, 28 - i * 0.8);
    const opacity = Math.max(0.35, 1 - i * 0.03);
    span.style.fontSize = fontSize + "px";
    span.style.color = getTopicColor(i % DATA.NUM_TOPICS);
    span.style.opacity = opacity;
    span.style.fontWeight = i < 5 ? "700" : i < 12 ? "600" : "400";
    container.appendChild(span);
  });
}

// ============================================================
// INITIALIZATION
// ============================================================
window.addEventListener("DOMContentLoaded", () => {
  initFilters(); // Initialize search and filters
  initTopicsPage();
  initWordsPage();
  initDocumentsPage();
  initGroupsPage();

  // Handle window resize
  window.addEventListener("resize", () => {
    resizeAllCharts();
  });
});
