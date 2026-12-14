// Shared behaviour for the landing page and every guide page: theme toggle,
// Cmd+K / "/" instant docs search, tabs & steppers, confidence-multiplication
// simulator, interactive .groundtruth.yml config builder, lightweight syntax
// highlighting, mobile sidebar drawer, copy buttons, heading permalinks, Q&A
// deep-linking, and TOC scrollspy. Zero external dependencies.
(function () {
  "use strict";

  var THEME_KEY = "gt-theme";
  var DEFAULT_MODELS = {
    anthropic: "claude-sonnet-5",
    openai: "gpt-5.4-mini",
    gemini: "gemini-flash-latest",
    ollama: "qwen2.5-coder",
    groq: "openai/gpt-oss-120b",
    openrouter: "anthropic/claude-sonnet-5",
    nvidia_nim: "nvidia/nemotron-3-ultra-550b-a55b",
    azure: "your-deployment",
    custom: "your-model-id"
  };

  function getSavedTheme() {
    try {
      var saved = localStorage.getItem(THEME_KEY);
      if (saved === "dark" || saved === "light") return saved;
    } catch (e) {}
    return null;
  }

  function getSystemTheme() {
    if (window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches) {
      return "dark";
    }
    return "light";
  }

  function applyTheme(theme, persist) {
    document.documentElement.dataset.theme = theme;
    if (persist) {
      try { localStorage.setItem(THEME_KEY, theme); } catch (e) {}
    }
    updateThemeButtons(theme);
  }

  function sunIconSvg() {
    return '<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" aria-hidden="true">' +
      '<circle cx="8" cy="8" r="3.2"/>' +
      '<path d="M8 1.4v1.4M8 13.2v1.4M1.4 8h1.4M13.2 8h1.4M3.3 3.3l1 1M11.7 11.7l1 1M12.7 3.3l-1 1M4.3 11.7l-1 1"/>' +
      "</svg>";
  }

  function moonIconSvg() {
    return '<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' +
      '<path d="M13.4 9.9A5.6 5.6 0 0 1 6.1 2.6a5.6 5.6 0 1 0 7.3 7.3z"/>' +
      "</svg>";
  }

  function copyIconSvg() {
    return '<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' +
      '<rect x="5.5" y="5.5" width="8" height="8" rx="1.5"/>' +
      '<path d="M3.5 10.5H3A1.5 1.5 0 0 1 1.5 9V3A1.5 1.5 0 0 1 3 1.5h6A1.5 1.5 0 0 1 10.5 3v.5"/>' +
      "</svg>";
  }

  function checkIconSvg() {
    return '<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' +
      '<polyline points="3.2 8.5 6.5 11.8 12.8 4.4"/>' +
      "</svg>";
  }

  function searchIconSvg() {
    return '<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" aria-hidden="true">' +
      '<circle cx="7" cy="7" r="4.6"/>' +
      '<path d="M10.5 10.5L14 14"/>' +
      "</svg>";
  }

  function updateThemeButtons(theme) {
    var buttons = document.querySelectorAll("[data-theme-toggle]");
    var isDark = theme === "dark";
    var label = isDark ? "Switch to light theme" : "Switch to dark theme";
    var icon = isDark ? sunIconSvg() : moonIconSvg();
    buttons.forEach(function (btn) {
      btn.innerHTML = icon;
      btn.setAttribute("aria-label", label);
      btn.setAttribute("title", label);
      btn.setAttribute("aria-pressed", isDark ? "true" : "false");
    });
  }

  // Apply saved/system theme immediately to avoid flash before paint.
  var initialTheme = getSavedTheme() || getSystemTheme();
  document.documentElement.dataset.theme = initialTheme;

  function initThemeToggle() {
    var current = document.documentElement.dataset.theme || getSystemTheme();
    updateThemeButtons(current);

    document.querySelectorAll("[data-theme-toggle]").forEach(function (btn) {
      btn.addEventListener("click", function () {
        var nowDark = document.documentElement.dataset.theme === "dark";
        applyTheme(nowDark ? "light" : "dark", true);
      });
    });

    if (window.matchMedia) {
      var mq = window.matchMedia("(prefers-color-scheme: dark)");
      var onChange = function (e) {
        if (!getSavedTheme()) {
          applyTheme(e.matches ? "dark" : "light", false);
        }
      };
      if (mq.addEventListener) mq.addEventListener("change", onChange);
      else if (mq.addListener) mq.addListener(onChange);
    }
  }

  // ---- Syntax highlighting & pre toolbar ----
  function escapeHtml(str) {
    return String(str)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;");
  }

  function normalizeLang(raw) {
    if (!raw) return "";
    var l = String(raw).toLowerCase().trim();
    var map = {
      yml: "yaml",
      yaml: "yaml",
      sh: "bash",
      shell: "bash",
      zsh: "bash",
      console: "bash",
      bash: "bash",
      json: "json",
      jsonc: "json",
      diff: "diff",
      patch: "diff",
      py: "python",
      python: "python",
      ts: "ts",
      typescript: "ts",
      js: "js",
      javascript: "js",
      go: "go",
      golang: "go"
    };
    return map[l] || l;
  }

  function detectLang(codeEl) {
    if (!codeEl) return "";
    var dataLang = codeEl.getAttribute("data-lang");
    if (dataLang) return normalizeLang(dataLang);
    var cls = codeEl.className || "";
    var m = cls.match(/(?:^|\s)(?:language-|lang-)([A-Za-z0-9_+-]+)/);
    return m ? normalizeLang(m[1]) : "";
  }

  function highlightTokenStream(text, rules) {
    // Combine rules into one regex for a strict single pass over raw text.
    var parts = rules.map(function (r) { return "(" + r.re + ")"; });
    var master = new RegExp(parts.join("|"), "gm");
    var out = "";
    var lastIndex = 0;
    var match;

    while ((match = master.exec(text)) !== null) {
      if (match.index > lastIndex) {
        out += escapeHtml(text.slice(lastIndex, match.index));
      }
      var groupOffset = 1;
      var rendered = "";
      for (var i = 0; i < rules.length; i++) {
        var r = rules[i];
        var fullMatch = match[groupOffset];
        if (fullMatch !== undefined) {
          if (r.render) {
            rendered = r.render(match, groupOffset);
          } else {
            rendered = '<span class="' + r.cls + '">' + escapeHtml(fullMatch) + "</span>";
          }
          break;
        }
        groupOffset += 1 + (r.groups || 0);
      }
      out += rendered || escapeHtml(match[0]);
      lastIndex = master.lastIndex;
      if (match[0].length === 0) {
        master.lastIndex++;
      }
    }
    if (lastIndex < text.length) {
      out += escapeHtml(text.slice(lastIndex));
    }
    return out;
  }

  function highlightSource(text, lang) {
    if (lang === "diff") {
      return text.split("\n").map(function (line) {
        var esc = escapeHtml(line);
        if (/^(?:diff --git|index |---|\+\+\+|@@)/.test(line)) {
          return '<span class="tok-kw">' + esc + "</span>";
        }
        if (line.charAt(0) === "+") return '<span class="tok-add">' + esc + "</span>";
        if (line.charAt(0) === "-") return '<span class="tok-del">' + esc + "</span>";
        return esc;
      }).join("\n");
    }

    if (lang === "yaml") {
      return highlightTokenStream(text, [
        { re: "#[^\\n]*", cls: "tok-com" },
        { re: "\\$\\{\\{[^}]*\\}\\}", cls: "tok-fn" },
        { re: "\"(?:\\\\.|[^\"\\\\])*\"|'(?:''|[^'])*'", cls: "tok-str" },
        {
          re: "^([ \\t]*(?:-\\s+)?)([A-Za-z0-9_.-]+)(?=\\s*:)",
          groups: 2,
          render: function (m, g) {
            return escapeHtml(m[g + 1]) + '<span class="tok-key">' + escapeHtml(m[g + 2]) + "</span>";
          }
        },
        {
          re: "(^|[\\s:,\\[({])(true|false|null|~|-?\\d+(?:\\.\\d+)?)(?=$|[\\s,\\])}#])",
          groups: 2,
          render: function (m, g) {
            return escapeHtml(m[g + 1]) + '<span class="tok-num">' + escapeHtml(m[g + 2]) + "</span>";
          }
        }
      ]);
    }

    if (lang === "bash") {
      return highlightTokenStream(text, [
        {
          re: "(^|\\s)(#[^\\n]*)",
          groups: 2,
          render: function (m, g) {
            return escapeHtml(m[g + 1]) + '<span class="tok-com">' + escapeHtml(m[g + 2]) + "</span>";
          }
        },
        { re: "\"(?:\\\\.|[^\"\\\\])*\"|'[^']*'", cls: "tok-str" },
        { re: "\\$\\{?[A-Za-z_][A-Za-z0-9_]*\\}?", cls: "tok-fn" },
        {
          re: "(^|\\s)(--?[A-Za-z0-9][A-Za-z0-9_-]*)",
          groups: 2,
          render: function (m, g) {
            return escapeHtml(m[g + 1]) + '<span class="tok-flag">' + escapeHtml(m[g + 2]) + "</span>";
          }
        },
        { re: "\\b(?:groundtruth|git|pip|python3?|docker|curl|export|cd|npm|npx|ruff|pytest|if|then|else|fi|for|do|done)\\b", cls: "tok-kw" },
        { re: "\\b\\d+(?:\\.\\d+)?\\b", cls: "tok-num" }
      ]);
    }

    if (lang === "json") {
      return highlightTokenStream(text, [
        { re: "//[^\\n]*|/\\*[\\s\\S]*?\\*/", cls: "tok-com" },
        { re: "\"(?:\\\\.|[^\"\\\\])*\"(?=\\s*:)", cls: "tok-key" },
        { re: "\"(?:\\\\.|[^\"\\\\])*\"", cls: "tok-str" },
        { re: "\\b(?:true|false|null)\\b|-?\\d+(?:\\.\\d+)?(?:[eE][+-]?\\d+)?", cls: "tok-num" }
      ]);
    }

    if (lang === "python") {
      return highlightTokenStream(text, [
        { re: "#[^\\n]*", cls: "tok-com" },
        { re: "\"\"\"[\\s\\S]*?\"\"\"|'''[\\s\\S]*?'''|[frbuFRBU]{0,2}\"(?:\\\\.|[^\"\\\\])*\"|[frbuFRBU]{0,2}'(?:\\\\.|[^'\\\\])*'", cls: "tok-str" },
        { re: "@[A-Za-z_][A-Za-z0-9_.]*", cls: "tok-fn" },
        { re: "\\b(?:def|class|return|if|elif|else|for|while|in|not|and|or|is|import|from|as|with|try|except|finally|raise|pass|break|continue|yield|async|await|lambda|True|False|None)\\b", cls: "tok-kw" },
        { re: "\\b\\d+(?:\\.\\d+)?\\b", cls: "tok-num" }
      ]);
    }

    if (lang === "ts" || lang === "js") {
      return highlightTokenStream(text, [
        { re: "//[^\\n]*|/\\*[\\s\\S]*?\\*/", cls: "tok-com" },
        { re: "`(?:\\\\.|[^`\\\\])*`|\"(?:\\\\.|[^\"\\\\])*\"|'(?:\\\\.|[^'\\\\])*'", cls: "tok-str" },
        { re: "\\b(?:const|let|var|function|return|if|else|for|while|of|in|import|export|from|default|type|interface|async|await|try|catch|throw|new|class|extends|true|false|null|undefined)\\b", cls: "tok-kw" },
        { re: "\\b\\d+(?:\\.\\d+)?\\b", cls: "tok-num" }
      ]);
    }

    if (lang === "go") {
      return highlightTokenStream(text, [
        { re: "//[^\\n]*|/\\*[\\s\\S]*?\\*/", cls: "tok-com" },
        { re: "`[^`]*`|\"(?:\\\\.|[^\"\\\\])*\"", cls: "tok-str" },
        { re: "\\b(?:package|import|func|return|if|else|for|range|switch|case|default|type|struct|interface|var|const|defer|go|chan|select|map|true|false|nil)\\b", cls: "tok-kw" },
        { re: "\\b\\d+(?:\\.\\d+)?\\b", cls: "tok-num" }
      ]);
    }

    return escapeHtml(text);
  }

  function highlightCodeElement(codeEl, force) {
    if (!codeEl) return "";
    var lang = detectLang(codeEl);
    if (!lang) return "";
    if (!force && codeEl.firstElementChild) return lang;
    var supported = { yaml: 1, bash: 1, json: 1, diff: 1, python: 1, ts: 1, js: 1, go: 1 };
    if (supported[lang]) {
      codeEl.innerHTML = highlightSource(codeEl.textContent, lang);
    }
    return lang;
  }

  function ensurePreTools(pre) {
    var tools = pre.querySelector(".pre-tools");
    if (!tools) {
      tools = document.createElement("div");
      tools.className = "pre-tools";
      pre.appendChild(tools);
    }
    return tools;
  }

  function enhanceCodeBlocks() {
    document.querySelectorAll("pre").forEach(function (pre) {
      var code = pre.querySelector("code");
      var lang = highlightCodeElement(code, false);
      var tools = ensurePreTools(pre);
      if (code) {
        var wrap = document.createElement("button");
        wrap.className = "wrap-btn";
        wrap.type = "button";
        wrap.textContent = "Wrap";
        wrap.setAttribute("aria-label", "Wrap long lines");
        wrap.setAttribute("aria-pressed", "true");
        wrap.addEventListener("click", function () {
          wrap.setAttribute("aria-pressed", String(!code.classList.toggle("nowrap")));
        });
        tools.appendChild(wrap);
      }

      if (lang && !tools.querySelector(".code-lang")) {
        var pill = document.createElement("span");
        pill.className = "code-lang";
        pill.textContent = lang;
        tools.prepend(pill);
      }

      if (!pre.querySelector(".copy-btn")) {
        var target = code || pre;
        var btn = document.createElement("button");
        btn.type = "button";
        btn.className = "copy-btn";
        btn.innerHTML = copyIconSvg() + "<span>Copy</span>";
        btn.addEventListener("click", function () {
          var text = target.textContent;
          var announce = function () {
            btn.innerHTML = checkIconSvg() + "<span>Copied</span>";
            btn.disabled = true;
            setTimeout(function () {
              btn.innerHTML = copyIconSvg() + "<span>Copy</span>";
              btn.disabled = false;
            }, 1600);
          };
          try {
            if (navigator.clipboard && navigator.clipboard.writeText) {
              navigator.clipboard.writeText(text).then(announce, function () {});
            } else {
              var ta = document.createElement("textarea");
              ta.value = text;
              ta.setAttribute("readonly", "");
              ta.style.position = "fixed";
              ta.style.opacity = "0";
              document.body.appendChild(ta);
              ta.select();
              if (document.execCommand("copy")) announce();
              document.body.removeChild(ta);
            }
          } catch (err) {}
        });
        tools.appendChild(btn);
      }
    });
  }

  // ---- Anchors & Q&A details ----
  function openDetailsForHash() {
    if (!location.hash) return;
    var target = null;
    try { target = document.getElementById(decodeURIComponent(location.hash.slice(1))); } catch (e) {}
    if (!target) target = document.getElementById(location.hash.slice(1));
    var details = target && target.closest ? target.closest("details") : null;
    if (!details) return;
    details.open = true;
    setTimeout(function () { details.scrollIntoView({ block: "start" }); }, 0);
  }

  // Keep the current section visible even when a deep link targets a table row
  // far below its heading. The mobile picker and desktop rail use the same links.
  function buildScrollspy() {
    var links = Array.from(document.querySelectorAll(".toc a[href^='#']"));
    if (!links.length) return;
    var headings = links.map(function (link) { return document.getElementById(link.hash.slice(1)); });
    var header = document.querySelector(".topbar");
    var bar = document.createElement("div");
    bar.className = "section-bar";
    var picker = document.createElement("select");
    picker.setAttribute("aria-label", "On this page");
    picker.add(new Option("On this page", "#main"));
    links.forEach(function (link) { picker.add(new Option(link.textContent, link.hash)); });
    picker.addEventListener("change", function () {
      location.hash = picker.value;
    });
    bar.appendChild(picker);
    header.appendChild(bar);

    var active = -2;
    function update() {
      var top = header.getBoundingClientRect().bottom + 30;
      var index = headings.length - 1;
      if (window.scrollY + window.innerHeight < document.documentElement.scrollHeight - 1) {
        while (index >= 0 && headings[index].getBoundingClientRect().top > top) index--;
      }
      picker.selectedIndex = index + 1;
      if (active === index) return;
      if (active >= 0) links[active].removeAttribute("aria-current");
      if (index >= 0) links[index].setAttribute("aria-current", "location");
      active = index;
    }
    document.addEventListener("scroll", update, { passive: true });
    window.addEventListener("resize", update);
    window.addEventListener("pageshow", update);
    update();
  }

  function adaptReferenceContent() {
    // The first cell names the row. Repeat the remaining column labels when
    // the table is too narrow to read in columns. Keep native headers for AT.
    document.querySelectorAll(".tablewrap table").forEach(function (table) {
      var headers = table.tHead.rows[0].cells;
      Array.from(table.tBodies[0].rows).forEach(function (row) {
        Array.from(row.cells).slice(1).forEach(function (cell) {
          var label = document.createElement("span");
          label.className = "column-label";
          label.setAttribute("aria-hidden", "true");
          label.textContent = headers[cell.cellIndex].textContent;
          cell.prepend(label);
        });
      });
      table.classList.add("responsive-table");
    });

    var notes = document.querySelector(".stage-notes");
    if (notes) {
      var narrow = window.matchMedia("(max-width: 1120px)");
      function showSteps() { notes.open = narrow.matches; }
      narrow.addEventListener("change", showSteps);
      showSteps();
    }
  }

  // ---- Mobile sidebar drawer ----
  function initMobileSidebar() {
    var sidebar = document.querySelector(".sidebar");
    var toggles = document.querySelectorAll("[data-sidebar-toggle]");
    if (!sidebar || !toggles.length) return;

    var backdrop = document.querySelector(".sidebar-backdrop");
    if (!backdrop) {
      backdrop = document.createElement("div");
      backdrop.className = "sidebar-backdrop";
      document.body.appendChild(backdrop);
    }

    function setOpen(open) {
      document.querySelectorAll("main, .toc, .section-bar, .site-footer").forEach(function (el) {
        el.inert = open;
      });
      document.body.classList.toggle("sidebar-open", open);
      toggles.forEach(function (btn) {
        btn.setAttribute("aria-expanded", open ? "true" : "false");
      });
      if (open) sidebar.querySelector("a").focus();
      else if (sidebar.contains(document.activeElement)) toggles[0].focus();

    }

    toggles.forEach(function (btn) {
      btn.setAttribute("aria-expanded", "false");
      btn.addEventListener("click", function () {
        setOpen(!document.body.classList.contains("sidebar-open"));
      });
    });

    window.matchMedia("(max-width: 960px)").addEventListener("change", function () {
      if (document.body.classList.contains("sidebar-open")) setOpen(false);
    });
    backdrop.addEventListener("click", function () { setOpen(false); });
    sidebar.querySelectorAll("a").forEach(function (a) {
      a.addEventListener("click", function () { setOpen(false); });
    });
    document.addEventListener("keydown", function (e) {
      if (e.key === "Escape" && document.body.classList.contains("sidebar-open")) {
        setOpen(false);
      }
    });
  }

  // ---- Tabs & Stepper ----
  function initTabs() {
    document.querySelectorAll("[data-tabs]").forEach(function (root) {
      var tabs = Array.prototype.slice.call(root.querySelectorAll("[data-tab]"));
      var panels = Array.prototype.slice.call(root.querySelectorAll("[data-panel]"));
      var prevBtn = root.querySelector("[data-step-prev]");
      var nextBtn = root.querySelector("[data-step-next]");
      var statusEl = root.querySelector("[data-step-status]");
      if (!tabs.length || !panels.length) return;

      var activeIndex = 0;
      tabs.forEach(function (tab, i) {
        if (tab.classList.contains("is-active") || tab.getAttribute("aria-selected") === "true") {
          activeIndex = i;
        }
      });

      function activate(index, focusTab) {
        if (index < 0) index = 0;
        if (index >= tabs.length) index = tabs.length - 1;
        activeIndex = index;
        var targetId = tabs[index].getAttribute("data-tab");

        tabs.forEach(function (tab, i) {
          var isOn = i === index;
          tab.classList.toggle("is-active", isOn);
          tab.setAttribute("aria-selected", isOn ? "true" : "false");
          tab.setAttribute("tabindex", isOn ? "0" : "-1");
        });

        panels.forEach(function (panel, i) {
          var panelId = panel.getAttribute("data-panel");
          var isOn = targetId ? panelId === targetId : i === index;
          panel.classList.toggle("is-active", isOn);
          panel.hidden = !isOn;
        });

        if (prevBtn) prevBtn.disabled = index === 0;
        if (nextBtn) nextBtn.disabled = index === tabs.length - 1;
        if (statusEl) statusEl.textContent = "Step " + (index + 1) + " of " + tabs.length;
        if (focusTab) tabs[index].focus();
      }

      tabs.forEach(function (tab, i) {
        tab.addEventListener("click", function () { activate(i, false); });
        tab.addEventListener("keydown", function (e) {
          if (e.key === "ArrowRight") {
            e.preventDefault();
            activate((i + 1) % tabs.length, true);
          } else if (e.key === "ArrowLeft") {
            e.preventDefault();
            activate((i - 1 + tabs.length) % tabs.length, true);
          }
        });
      });

      if (prevBtn) {
        prevBtn.addEventListener("click", function () { activate(activeIndex - 1, false); });
      }
      if (nextBtn) {
        nextBtn.addEventListener("click", function () { activate(activeIndex + 1, false); });
      }

      activate(activeIndex, false);
    });
  }

  // ---- Interactive Confidence-Multiplication Simulator ----
  function initGateSim() {
    document.querySelectorAll("[data-gate-sim]").forEach(function (sim) {
      var proposerEl = sim.querySelector("[data-sim-proposer]");
      var skepticEl = sim.querySelector("[data-sim-skeptic]");
      var thresholdEl = sim.querySelector("[data-sim-threshold]");
      var realEl = sim.querySelector("[data-sim-real]");
      var actionableEl = sim.querySelector("[data-sim-actionable]");
      if (!proposerEl || !skepticEl || !thresholdEl) return;

      var proposerValEl = sim.querySelector("[data-sim-proposer-val]");
      var skepticValEl = sim.querySelector("[data-sim-skeptic-val]");
      var thresholdValEl = sim.querySelector("[data-sim-threshold-val]");
      var productEl = sim.querySelector("[data-sim-product]");
      var averageEl = sim.querySelector("[data-sim-average]");
      var productVerdictEl = sim.querySelector("[data-sim-product-verdict]");
      var averageVerdictEl = sim.querySelector("[data-sim-average-verdict]");
      var productBarEl = sim.querySelector("[data-sim-product-bar]");
      var averageBarEl = sim.querySelector("[data-sim-average-bar]");
      var reasonEl = sim.querySelector("[data-sim-reason]");
      var presetBtns = sim.querySelectorAll("[data-sim-preset]");

      function clamp01(val) {
        var n = parseFloat(val);
        if (isNaN(n)) return 0;
        return Math.max(0, Math.min(1, n));
      }

      function applyVerdict(verdictEl, barEl, score, posted) {
        if (verdictEl) {
          verdictEl.textContent = posted ? "POSTED" : "DROPPED";
          verdictEl.classList.toggle("is-posted", posted);
          verdictEl.classList.toggle("is-dropped", !posted);
        }
        if (barEl) {
          barEl.style.width = (score * 100).toFixed(1) + "%";
          barEl.classList.toggle("is-posted", posted);
          barEl.classList.toggle("is-dropped", !posted);
        }
      }

      function update() {
        var p = clamp01(proposerEl.value);
        var s = clamp01(skepticEl.value);
        var t = clamp01(thresholdEl.value);
        var isReal = realEl ? !!realEl.checked : true;
        var isActionable = actionableEl ? !!actionableEl.checked : true;

        var product = (isReal && isActionable) ? p * s : 0.0;
        var average = (p + s) / 2;

        if (proposerValEl) proposerValEl.textContent = p.toFixed(2);
        if (skepticValEl) skepticValEl.textContent = s.toFixed(2);
        if (thresholdValEl) thresholdValEl.textContent = t.toFixed(2);
        if (productEl) productEl.textContent = product.toFixed(2);
        if (averageEl) averageEl.textContent = average.toFixed(2);

        var productPosted = product >= t;
        var averagePosted = average >= t;
        applyVerdict(productVerdictEl, productBarEl, product, productPosted);
        applyVerdict(averageVerdictEl, averageBarEl, average, averagePosted);

        if (reasonEl) {
          if (!isReal) {
            reasonEl.textContent = "Zeroed by skeptic veto (not real), even though averaging scores " + average.toFixed(2) + ".";
          } else if (!isActionable) {
            reasonEl.textContent = "Zeroed by skeptic veto (not worth fixing), blocking low-value nitpicks.";
          } else if (productPosted) {
            reasonEl.textContent = p.toFixed(2) + " × " + s.toFixed(2) + " = " + product.toFixed(2) + " clears min_confidence " + t.toFixed(2) + ".";
          } else {
            reasonEl.textContent = p.toFixed(2) + " × " + s.toFixed(2) + " = " + product.toFixed(2) + " falls below " + t.toFixed(2) + " — either model's doubt blocks noise.";
          }
        }
      }

      [proposerEl, skepticEl, thresholdEl].forEach(function (el) {
        el.addEventListener("input", function () {
          presetBtns.forEach(function (b) { b.classList.remove("is-active"); });
          update();
        });
      });
      [realEl, actionableEl].forEach(function (el) {
        if (!el) return;
        el.addEventListener("change", function () {
          presetBtns.forEach(function (b) { b.classList.remove("is-active"); });
          update();
        });
      });

      presetBtns.forEach(function (btn) {
        btn.addEventListener("click", function () {
          if (btn.hasAttribute("data-p")) proposerEl.value = btn.getAttribute("data-p");
          if (btn.hasAttribute("data-s")) skepticEl.value = btn.getAttribute("data-s");
          if (btn.hasAttribute("data-threshold")) thresholdEl.value = btn.getAttribute("data-threshold");
          if (realEl && btn.hasAttribute("data-real")) {
            realEl.checked = btn.getAttribute("data-real") !== "false" && btn.getAttribute("data-real") !== "0";
          }
          if (actionableEl && btn.hasAttribute("data-act")) {
            actionableEl.checked = btn.getAttribute("data-act") !== "false" && btn.getAttribute("data-act") !== "0";
          }
          presetBtns.forEach(function (b) { b.classList.toggle("is-active", b === btn); });
          update();
        });
      });

      update();
    });
  }

  // ---- Interactive .groundtruth.yml Config Builder ----
  // Keep the text field authoritative, including when the catalog is offline.
  function modelPicker(input, choices) {
    var list = document.createElement("div");
    list.id = input.id + "-list";
    list.className = "cfg-list";
    list.setAttribute("role", "listbox");
    list.setAttribute("aria-label", input.labels[0].textContent);
    input.parentNode.appendChild(list);
    input.setAttribute("role", "combobox");
    input.setAttribute("aria-controls", list.id);
    input.setAttribute("aria-autocomplete", "list");
    var active = -1;

    function close() {
      active = -1;
      list.hidden = true;
      input.setAttribute("aria-expanded", "false");
      input.removeAttribute("aria-activedescendant");
    }
    function select(option) {
      input.value = option.dataset.value;
      input.dispatchEvent(new Event("change", { bubbles: true }));
      close();
    }
    function show(query) {
      close();
      list.replaceChildren();
      choices().forEach(function (model) {
        if (query && !(model.id + " " + model.name).toLowerCase().includes(query)) return;
        var option = document.createElement("div");
        option.id = list.id + "-" + list.childElementCount;
        option.setAttribute("role", "option");
        option.dataset.value = model.id;
        option.textContent = model.id;
        if (model.analysis) {
          var tag = document.createElement("small");
          tag.textContent = "Artificial Analysis";
          option.appendChild(tag);
        }
        list.appendChild(option);
      });
      if (!list.childElementCount) return;
      list.hidden = false;
      list.scrollTop = 0;
      input.setAttribute("aria-expanded", "true");
    }

    close();
    list.addEventListener("mousedown", function (e) { e.preventDefault(); });
    list.addEventListener("click", function (e) {
      var option = e.target.closest("[role=option]");
      if (option) select(option);
    });
    input.addEventListener("blur", close);
    input.addEventListener("focus", function () { show(""); });
    input.addEventListener("click", function () { if (list.hidden) show(""); });
    input.addEventListener("input", function () { show(input.value.trim().toLowerCase()); });
    input.addEventListener("keydown", function (e) {
      if (e.isComposing) return;
      if (e.key === "Escape") close();
      if (e.key === "Enter" && active >= 0) {
        e.preventDefault();
        select(list.children[active]);
      }
      if (e.key !== "ArrowDown" && e.key !== "ArrowUp") return;
      if (list.hidden) show("");
      if (list.hidden) return;
      e.preventDefault();
      if (active >= 0) list.children[active].setAttribute("aria-selected", "false");
      var count = list.childElementCount;
      active = e.key === "ArrowDown" ? (active + 1) % count : (active <= 0 ? count : active) - 1;
      var option = list.children[active];
      option.setAttribute("aria-selected", "true");
      input.setAttribute("aria-activedescendant", option.id);
      option.scrollIntoView({ block: "nearest" });
    });
  }

  function initConfigBuilder() {
    document.querySelectorAll("[data-config-builder]").forEach(function (builder) {
      var providerEl = builder.querySelector("[data-cfg-provider]");
      var modelEl = builder.querySelector("[data-cfg-model]");
      var verifierEl = builder.querySelector("[data-cfg-verifier]");
      var minConfEl = builder.querySelector("[data-cfg-min-conf]");
      var concurrencyEl = builder.querySelector("[data-cfg-concurrency]");
      var proofsEl = builder.querySelector("[data-cfg-proofs]");
      var excludesEl = builder.querySelector("[data-cfg-excludes]");
      var failOnEl = builder.querySelector("[data-cfg-fail-on]");
      var sarifEl = builder.querySelector("[data-cfg-sarif]");
      var incrementalEl = builder.querySelector("[data-cfg-incremental]");
      var outEl = builder.querySelector("[data-cfg-output]");
      var cliOutEl = builder.querySelector("[data-cfg-cli-output]");
      if (!outEl && !cliOutEl) return;

      // Remember a custom model independently for each provider.
      var models = Object.assign({}, DEFAULT_MODELS);
      var selectedProvider = providerEl.value;

      function modelId(provider, raw) {
        var id = raw.trim() || DEFAULT_MODELS[provider];
        if (provider === "custom") return id;
        return id.startsWith(provider + "/") ? id : provider + "/" + id;
      }

      var catalog = window.GROUNDTRUTH_MODELS || {};
      var verifiers = Object.keys(catalog).flatMap(function (provider) {
        return catalog[provider].map(function (model) {
          return Object.assign({}, model, { id: modelId(provider, model.id) });
        });
      });
      if (verifiers.length) {
        var source = builder.querySelector("[data-cfg-source]");
        source.innerHTML = verifiers.length + ' model IDs from <a href="https://models.dev/">Models.dev</a>. ';
        if (verifiers.some(function (m) { return m.analysis; })) {
          source.innerHTML += 'Matches from <a href="https://artificialanalysis.ai/">Artificial Analysis</a> appear first for each provider. ';
        }
        source.append("Search by name or enter any ID.");
        modelPicker(modelEl, function () { return catalog[providerEl.value] || []; });
        modelPicker(verifierEl, function () { return verifiers; });
      }

      function showProviderHelp() {
        var provider = providerEl.value;
        var help = {
          azure: "Enter your Azure deployment name.",
          ollama: "Use a local tag from ollama list.",
          custom: "Enter the exact ID. Set GROUNDTRUTH_BASE_URL and GROUNDTRUTH_API_KEY in your environment."
        };
        builder.querySelector("#cfg-help").textContent = help[provider] ||
          (catalog[provider] ? catalog[provider].length + " suggestions · Type to filter" : "");
      }
      showProviderHelp();

      function update() {
        var provider = providerEl ? providerEl.value.trim() : "anthropic";
        var fullModel = modelId(provider, modelEl.value);
        var match = (catalog[provider] || []).find(function (m) {
          return m.analysis && modelId(provider, m.id) === fullModel;
        });
        var help = builder.querySelector("#cfg-help");
        var link = help.querySelector("a");
        if (link) link.remove();
        if (match) {
          link = document.createElement("a");
          link.href = "https://artificialanalysis.ai/models/" + encodeURIComponent(match.analysis);
          link.textContent = " · View on Artificial Analysis";
          help.appendChild(link);
        }
        var verifier = verifierEl ? verifierEl.value.trim() : "";
        var minConf = minConfEl ? parseFloat(minConfEl.value) : 0.7;
        if (isNaN(minConf)) minConf = 0.7;
        var concurrency = concurrencyEl ? parseInt(concurrencyEl.value, 10) : 4;
        if (isNaN(concurrency)) concurrency = 4;
        var proofs = proofsEl ? !!proofsEl.checked : true;
        builder.querySelector('output[for="cfg-min-conf"]').value = minConf.toFixed(2);
        builder.querySelector('output[for="cfg-concurrency"]').value = concurrency;
        var failOn = failOnEl ? failOnEl.value.trim() : "";
        var sarifActive = false;
        var sarifPath = "results.sarif";
        if (sarifEl) {
          if (sarifEl.type === "checkbox") sarifActive = !!sarifEl.checked;
          else if (sarifEl.value.trim()) {
            sarifActive = true;
            sarifPath = sarifEl.value.trim();
          }
        }
        var incremental = incrementalEl ? !!incrementalEl.checked : false;

        if (outEl) {
          var lines = [
            "# .groundtruth.yml",
            "model: " + JSON.stringify(fullModel)
          ];
          if (verifier && verifier !== "same" && verifier !== "none") {
            lines.push("verify_model: " + JSON.stringify(verifier));
          }
          lines.push("min_confidence: " + Number(minConf.toFixed(2)));
          lines.push("max_concurrency: " + Math.max(1, Math.min(16, concurrency)));
          lines.push("proofs: " + (proofs ? "true" : "false"));
          lines.push("use_default_excludes: " + excludesEl.checked);
          outEl.textContent = lines.join("\n");
          if (outEl.tagName === "CODE") {
            if (!outEl.className) outEl.className = "language-yaml";
            highlightCodeElement(outEl, true);
          }
        }

        if (cliOutEl) {
          var flags = ["groundtruth review", "  --base main", "  --head HEAD"];
          if (incremental) flags.push('  --since "$BEFORE_SHA"');
          if (sarifActive) flags.push("  --sarif " + sarifPath);
          if (failOn && failOn !== "none" && failOn !== "off") flags.push("  --fail-on " + failOn);
          if (!proofs) flags.push("  --no-proofs");
          flags.push("  --format text");
          cliOutEl.textContent = flags.join(" \\\n");
          if (cliOutEl.tagName === "CODE") {
            if (!cliOutEl.className) cliOutEl.className = "language-bash";
            highlightCodeElement(cliOutEl, true);
          }
        }
      }

      providerEl.addEventListener("change", function () {
        models[selectedProvider] = modelEl.value.trim() || DEFAULT_MODELS[selectedProvider];
        selectedProvider = providerEl.value;
        modelEl.value = models[selectedProvider];
        showProviderHelp();
        update();
      });

      [modelEl, verifierEl, minConfEl, concurrencyEl, proofsEl, excludesEl, failOnEl, sarifEl, incrementalEl].forEach(function (el) {
        if (!el) return;
        el.addEventListener("input", update);
        el.addEventListener("change", update);
      });

      update();
    });
  }

  // ---- Cmd+K / "/" Instant Docs Search ----
  function initSearch() {
    var isGuide = !!document.querySelector(".doc-layout");
    var indexUrl = document.querySelector("script[data-index]").dataset.index;

    if (!/Mac|iPhone|iPad/.test(navigator.platform)) {
      document.querySelector(".search-trigger kbd").textContent = "Ctrl K";
    }
    var modal = document.getElementById("gt-search-modal");
    var inputEl = null;
    var resultsEl = null;
    var entriesCache = null;
    var loadError = null;
    var loadingPromise = null;
    var currentItems = [];
    var selectedIdx = 0;
    var lastFocused = null;

    function resolveUrl(url) {
      if (!url) return "#";
      if (/^(https?:)?\//.test(url) || url.charAt(0) === "#") return url;
      if (isGuide) {
        return url.indexOf("guide/") === 0 ? url.slice(6) : "../" + url;
      }
      return url;
    }

    function ensureModal() {
      if (modal) {
        inputEl = modal.querySelector("input");
        resultsEl = modal.querySelector(".search-results");
        return;
      }
      modal = document.createElement("div");
      modal.id = "gt-search-modal";
      modal.className = "search-modal";
      modal.hidden = true;
      modal.setAttribute("role", "dialog");
      modal.setAttribute("aria-modal", "true");
      modal.setAttribute("aria-label", "Search documentation");

      modal.innerHTML =
        '<div class="search-backdrop" data-search-close></div>' +
        '<div class="search-dialog">' +
        '  <div class="search-input-wrap">' +
        searchIconSvg() +
        '    <input type="search" role="combobox" aria-expanded="true" aria-controls="gt-results" aria-autocomplete="list" placeholder="Search docs, flags, and settings…" autocomplete="off" spellcheck="false" aria-label="Search documentation">' +
        '    <button type="button" data-search-close aria-label="Esc – Close search"><kbd>Esc</kbd></button>' +
        "  </div>" +
        '  <div class="search-results" role="listbox" id="gt-results" aria-label="Results"></div>' +
        '  <div class="search-footer">' +
        "    <span><kbd>&uarr;</kbd><kbd>&darr;</kbd> navigate &middot; <kbd>Enter</kbd> open</span>" +
        "    <span><kbd>Esc</kbd> close</span>" +
        "  </div>" +
        "</div>";

      document.body.appendChild(modal);
      inputEl = modal.querySelector("input");
      resultsEl = modal.querySelector(".search-results");

      modal.querySelectorAll("[data-search-close]").forEach(function (btn) {
        btn.addEventListener("click", closeSearch);
      });
      inputEl.addEventListener("input", renderResults);
      modal.addEventListener("keydown", onInputKeydown);
    }

    function fetchIndex() {
      if (entriesCache) return Promise.resolve(entriesCache);
      if (loadingPromise) return loadingPromise;

      loadingPromise = new Promise(function (resolve) {
        var script = document.createElement("script");
        script.src = indexUrl;
        script.onload = function () {
          var data = window.GROUNDTRUTH_SEARCH_INDEX;
          entriesCache = Array.isArray(data) ? data : (data && Array.isArray(data.items) ? data.items : []);
          loadError = null;
          resolve(entriesCache);
          script.remove();
        };
        script.onerror = function () {
          loadError = new Error("Could not load " + indexUrl);
          resolve(null);
          script.remove();
        };
        document.head.appendChild(script);
      });

      return loadingPromise;
    }

    function appendHighlighted(container, text, tokens) {
      if (!text) return;
      if (!tokens.length) {
        container.appendChild(document.createTextNode(text));
        return;
      }
      var escapedTokens = tokens.map(function (t) {
        return t.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
      });
      var re = new RegExp("(" + escapedTokens.join("|") + ")", "gi");
      var last = 0;
      var m;
      while ((m = re.exec(text)) !== null) {
        if (m.index > last) {
          container.appendChild(document.createTextNode(text.slice(last, m.index)));
        }
        var mark = document.createElement("mark");
        mark.textContent = m[0];
        container.appendChild(mark);
        last = re.lastIndex;
        if (m[0].length === 0) break;
      }
      if (last < text.length) {
        container.appendChild(document.createTextNode(text.slice(last)));
      }
    }

    function scoreEntry(entry, tokens, fullQuery) {
      var title = String(entry.title || "");
      var section = String(entry.section || entry.heading || "");
      var group = String(entry.group || entry.category || "");
      var snippet = String(entry.snippet || entry.text || "");
      var content = String(entry.content || "");

      if (!tokens.length) return 1;

      var tLow = title.toLowerCase();
      var sLow = section.toLowerCase();
      var gLow = group.toLowerCase();
      var bLow = snippet.toLowerCase();
      var cLow = content.toLowerCase();
      var combined = tLow + " " + sLow + " " + gLow + " " + bLow + " " + cLow;

      for (var i = 0; i < tokens.length; i++) {
        if (combined.indexOf(tokens[i]) === -1) return 0;
      }

      var score = 0;
      if (tLow === fullQuery) score += 40;
      if (tLow.indexOf(fullQuery) === 0) score += 25;
      else if (tLow.indexOf(fullQuery) !== -1) score += 16;
      if (sLow.indexOf(fullQuery) !== -1) score += 12;
      if (cLow.indexOf(fullQuery) !== -1) score += 5;

      tokens.forEach(function (tok) {
        if (tLow.indexOf(tok) !== -1) score += 10;
        if (sLow.indexOf(tok) !== -1) score += 7;
        if (gLow.indexOf(tok) !== -1) score += 4;
        if (bLow.indexOf(tok) !== -1) score += 2;
        if (cLow.indexOf(tok) !== -1) score += 3;
        // Config keys and CLI flags are most useful when their exact token matches.
        var escaped = tok.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
        if (new RegExp("(?:^|[^a-z0-9_])" + escaped + "(?:$|[^a-z0-9_])", "i").test(tLow + " " + sLow + " " + bLow + " " + cLow)) score += 8;
      });
      return score;
    }

    function updateSelection(newIdx) {
      var nodes = resultsEl.querySelectorAll(".search-item");
      if (!nodes.length) return;
      selectedIdx = (newIdx + nodes.length) % nodes.length;
      nodes.forEach(function (node, i) {
        var on = i === selectedIdx;
        node.classList.toggle("is-selected", on);
        node.setAttribute("aria-selected", on ? "true" : "false");
        if (on) {
          inputEl.setAttribute("aria-activedescendant", node.id);
          node.scrollIntoView({ block: "nearest" });
        }
      });
    }

    function renderResults() {
      if (!resultsEl) return;
      resultsEl.innerHTML = "";
      resultsEl.scrollTop = 0;
      inputEl.removeAttribute("aria-activedescendant");

      if (loadError) {
        var errBox = document.createElement("div");
        errBox.className = "search-empty";
        errBox.textContent = "Search index could not be loaded (" + loadError.message + ").";
        resultsEl.appendChild(errBox);
        return;
      }

      if (!entriesCache) {
        var loading = document.createElement("div");
        loading.className = "search-empty";
        loading.textContent = "Loading search index...";
        resultsEl.appendChild(loading);
        return;
      }

      var raw = (inputEl.value || "").trim();
      var fullQuery = raw.toLowerCase();
      var tokens = fullQuery ? fullQuery.split(/\s+/).filter(Boolean) : [];

      var ranked = [];
      entriesCache.forEach(function (entry) {
        var sc = scoreEntry(entry, tokens, fullQuery);
        if (sc > 0) ranked.push({ entry: entry, score: sc });
      });

      if (tokens.length) {
        ranked.sort(function (a, b) { return b.score - a.score; });
      } else {
        ranked.sort(function (a, b) { return (b.entry.popular || 0) - (a.entry.popular || 0); });
      }
      currentItems = ranked.slice(0, tokens.length ? 12 : 8).map(function (r) { return r.entry; });

      if (!currentItems.length) {
        var empty = document.createElement("div");
        empty.className = "search-empty";
        empty.textContent = 'No matches for "' + raw + '". Try another term such as verify_model, sarif, or AST.';
        resultsEl.appendChild(empty);
        return;
      }

      selectedIdx = 0;
      currentItems.forEach(function (entry, idx) {
        var link = document.createElement("a");
        link.className = "search-item" + (idx === 0 ? " is-selected" : "");
        link.href = resolveUrl(entry.url);
        link.setAttribute("role", "option");
        link.id = "gt-result-" + idx;
        link.tabIndex = -1;
        if (idx === 0) inputEl.setAttribute("aria-activedescendant", link.id);
        link.setAttribute("aria-selected", idx === 0 ? "true" : "false");

        var head = document.createElement("div");
        head.className = "search-item-head";

        var titleSpan = document.createElement("span");
        titleSpan.className = "search-item-title";
        var displayTitle = entry.section && entry.section !== entry.title
          ? entry.title + " — " + entry.section
          : (entry.title || entry.section || "");
        appendHighlighted(titleSpan, displayTitle, tokens);
        head.appendChild(titleSpan);

        if (entry.group || entry.category) {
          var groupSpan = document.createElement("span");
          groupSpan.className = "search-group";
          groupSpan.textContent = entry.group || entry.category;
          head.appendChild(groupSpan);
        }
        link.appendChild(head);

        if (entry.snippet || entry.text) {
          var snip = document.createElement("div");
          snip.className = "search-snippet";
          var excerpt = entry.snippet || entry.text;
          if (tokens.length && entry.content && !excerpt.toLowerCase().includes(tokens[0])) {
            var match = entry.content.toLowerCase().indexOf(tokens[0]);
            if (match >= 0) {
              var start = Math.max(0, match - 40);
              if (start) start = entry.content.lastIndexOf(" ", start) + 1;
              excerpt = (start ? "…" : "") + entry.content.slice(start, start + 145);
              if (start + 145 < entry.content.length) excerpt += "…";
            }
          }
          appendHighlighted(snip, excerpt, tokens);
          link.appendChild(snip);
        }

        link.addEventListener("mousemove", function () { updateSelection(idx); });
        link.addEventListener("click", function () { closeSearch(); });
        resultsEl.appendChild(link);
      });
    }

    function onInputKeydown(e) {
      if (e.target === inputEl && e.key === "ArrowDown") {
        e.preventDefault();
        updateSelection(selectedIdx + 1);
      } else if (e.key === "ArrowUp") {
        e.preventDefault();
        updateSelection(selectedIdx - 1);
      } else if (e.target === inputEl && e.key === "Enter") {
        e.preventDefault();
        var query = inputEl.value;
        fetchIndex().then(function () {
          if (modal.hidden || inputEl.value !== query) return;
          var sel = resultsEl.querySelector(".search-item.is-selected");
          if (sel) {
            closeSearch();
            location.href = sel.href;
          }
        });
      } else if (e.key === "Tab") {
        var focusable = modal.querySelectorAll('input, button');
        if (!focusable.length) return;
        var first = focusable[0];
        var last = focusable[focusable.length - 1];
        if (e.shiftKey && (document.activeElement === first || document.activeElement === inputEl)) {
          e.preventDefault();
          last.focus();
        } else if (!e.shiftKey && document.activeElement === last) {
          e.preventDefault();
          first.focus();
        }
      } else if (e.key === "Escape") {
        e.preventDefault();
        closeSearch();
      }
    }

    function openSearch() {
      ensureModal();
      if (document.body.classList.contains("sidebar-open")) document.querySelector("[data-sidebar-toggle]").click();
      lastFocused = document.activeElement;
      modal.hidden = false;
      renderResults();
      inputEl.focus();
      inputEl.select();
      fetchIndex().then(function () {
        if (!modal.hidden) renderResults();
      });
    }

    function closeSearch() {
      if (!modal || modal.hidden) return;
      modal.hidden = true;
      if (lastFocused && typeof lastFocused.focus === "function") {
        lastFocused.focus();
      }
    }

    function isEditableTarget(el) {
      if (!el) return false;
      var tag = el.tagName;
      return tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT" || el.isContentEditable;
    }

    document.querySelectorAll("[data-search-open]").forEach(function (btn) {
      btn.addEventListener("click", function (e) {
        e.preventDefault();
        openSearch();
      });
    });

    document.addEventListener("keydown", function (e) {
      if ((e.metaKey || e.ctrlKey) && e.key && e.key.toLowerCase() === "k") {
        e.preventDefault();
        if (modal && !modal.hidden) closeSearch();
        else openSearch();
        return;
      }
      if (e.key === "/" && !e.metaKey && !e.ctrlKey && !e.altKey && !isEditableTarget(e.target)) {
        if (!modal || modal.hidden) {
          e.preventDefault();
          openSearch();
        }
        return;
      }
      if (e.key === "Escape" && modal && !modal.hidden) {
        e.preventDefault();
        closeSearch();
      }
    });
  }

  function initReviewPreview() {
    var preview = document.querySelector(".review-preview");
    if (!preview) return;
    var image = preview.querySelector("img");
    var still = image.getAttribute("src");
    var toggle = preview.querySelector("[data-motion]");
    var motion = window.matchMedia("(prefers-reduced-motion: reduce)");
    var observer;
    var playing = false;

    function show(animate) {
      if (observer) observer.disconnect();
      playing = animate;
      image.src = playing ? image.dataset.animation : still;
      toggle.classList.toggle("playing", playing);
      toggle.textContent = playing ? "Full thread" : "Play animation";
    }

    toggle.hidden = false;
    toggle.addEventListener("click", function () { show(!playing); });
    image.addEventListener("error", function () {
      if (playing) {
        show(false);
        toggle.hidden = true;
      }
    });
    motion.addEventListener("change", function () {
      if (motion.matches) show(false);
    });
    // Start when the thread enters view, so the reader sees the question first.
    if (!motion.matches && "IntersectionObserver" in window) {
      observer = new IntersectionObserver(function (entries) {
        if (entries.some(function (entry) { return entry.intersectionRatio >= 0.45; })) show(true);
      }, { threshold: 0.45 });
      observer.observe(image);
    }
  }

  document.addEventListener("DOMContentLoaded", function () {
    initReviewPreview();
    initThemeToggle();
    enhanceCodeBlocks();
    document.querySelectorAll("pre code, .tablewrap").forEach(function (region) {
      region.tabIndex = 0;
    });
    adaptReferenceContent();
    openDetailsForHash();
    buildScrollspy();
    initMobileSidebar();
    initTabs();
    initGateSim();
    initConfigBuilder();
    initSearch();
  });
  window.addEventListener("hashchange", openDetailsForHash);
})();
