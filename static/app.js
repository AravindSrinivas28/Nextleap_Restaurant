(function () {
  "use strict";

  const CUISINES = [
    "North Indian",
    "Chinese",
    "Italian",
    "Japanese",
    "Continental",
    "South Indian",
    "Mexican",
    "Thai",
  ];

  /** Metro rows (not always present as a literal ``city`` in Parquet). */
  const LOCATION_METRO_OPTIONS = [
    { value: "Bangalore", label: "Bangalore — all areas" },
    { value: "Bengaluru", label: "Bengaluru — all areas" },
  ];

  const SUGGESTION_COPY = {
    lower_min_rating: {
      title: "Relax your rating",
      body: "Try lowering the minimum star rating to see more venues.",
      link: "Adjust filters",
    },
    relax_cuisine_or_try_other_types: {
      title: "Try another cuisine",
      body: "Broaden or swap cuisine tags — Italian, Japanese, or Fusion often unlock more matches.",
      link: "Explore cuisines",
    },
    verify_city_spelling_or_alias: {
      title: "Check city spelling",
      body: "Try a common spelling or metro name for your area.",
      link: "",
    },
    widen_area_or_drop_area_filter: {
      title: "Widen your area",
      body: "Drop the neighborhood or try a broader city name.",
      link: "Adjust filters",
    },
  };

  const el = (id) => document.getElementById(id);
  const screens = {
    prefs: el("screen-prefs"),
    loading: el("screen-loading"),
    results: el("screen-results"),
    empty: el("screen-empty"),
  };

  let minRating = 4.0;
  let budgetBands = null;

  function getLocationValue() {
    const custom = el("location-custom").value.trim();
    if (custom) return custom;
    return el("location").value.trim();
  }

  function showScreen(name) {
    Object.values(screens).forEach((s) => s.classList.remove("active"));
    screens[name].classList.add("active");
    const titles = {
      prefs: "Set Your Cravings",
      loading: "Finding Best Bites…",
      results: "Top Matches",
      empty: "Keep Exploring",
    };
    el("screen-title").textContent = titles[name] || "Savor Pulse";
  }

  function toast(msg) {
    const t = el("toast");
    t.textContent = msg;
    t.classList.add("visible");
    clearTimeout(t._h);
    t._h = setTimeout(() => t.classList.remove("visible"), 4500);
  }

  function updateHeaderLocation() {
    const loc = getLocationValue() || "Your city";
    el("header-location").textContent = loc.length > 28 ? loc.slice(0, 26) + "…" : loc;
  }

  function renderStars() {
    const full = Math.floor(minRating);
    const half = minRating - full >= 0.5 ? 1 : 0;
    let s = "";
    for (let i = 0; i < 5; i++) {
      if (i < full) s += "★";
      else if (i === full && half) s += "★";
      else s += "☆";
    }
    el("rating-stars").textContent = s;
  }

  function setBudgetHelp() {
    const v = document.querySelector('input[name="budget"]:checked')?.value;
    if (!budgetBands || !v) return;
    const b = budgetBands[v];
    if (b)
      el("budget-help").textContent =
        "Average ₹" + Math.round(b.min) + " – ₹" + Math.round(b.max) + " per person (approx.).";
  }

  async function loadBudgetBands() {
    try {
      const r = await fetch("/api/v1/budget-bands");
      if (r.ok) {
        budgetBands = await r.json();
        setBudgetHelp();
      }
    } catch (_) {
      el("budget-help").textContent = "";
    }
  }

  async function loadLocations() {
    const sel = el("location");
    try {
      const r = await fetch("/api/v1/locations");
      if (!r.ok) {
        sel.innerHTML =
          '<option value="">Could not load areas (check dataset)</option>';
        return;
      }
      const data = await r.json();
      const list = data.locations || [];
      const metroLc = new Set(LOCATION_METRO_OPTIONS.map((m) => m.value.toLowerCase()));
      const frag = document.createDocumentFragment();
      const opt0 = document.createElement("option");
      opt0.value = "";
      opt0.textContent = "Choose an area…";
      frag.appendChild(opt0);

      const ogMetro = document.createElement("optgroup");
      ogMetro.label = "Metro";
      LOCATION_METRO_OPTIONS.forEach(({ value, label }) => {
        const o = document.createElement("option");
        o.value = value;
        o.textContent = label;
        ogMetro.appendChild(o);
      });
      frag.appendChild(ogMetro);

      const og = document.createElement("optgroup");
      og.label = "Neighborhoods (" + list.length + ")";
      list.forEach((name) => {
        if (metroLc.has(String(name).toLowerCase())) return;
        const o = document.createElement("option");
        o.value = name;
        o.textContent = name;
        og.appendChild(o);
      });
      frag.appendChild(og);

      sel.innerHTML = "";
      sel.appendChild(frag);
    } catch (_) {
      sel.innerHTML = '<option value="">Network error loading areas</option>';
    }
    updateHeaderLocation();
  }

  function buildCuisineChips() {
    const row = el("cuisine-chips");
    row.innerHTML = "";
    CUISINES.forEach((c) => {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.textContent = c;
      btn.dataset.cuisine = c;
      btn.addEventListener("click", () => {
        btn.classList.toggle("selected");
      });
      row.appendChild(btn);
    });
    const pick = (label) =>
      Array.from(row.querySelectorAll("button")).find((b) => b.dataset.cuisine === label);
    pick("North Indian")?.classList.add("selected");
    pick("Chinese")?.classList.add("selected");
  }

  function selectedCuisines() {
    return Array.from(el("cuisine-chips").querySelectorAll("button.selected")).map((b) => b.dataset.cuisine);
  }

  function buildPayload() {
    const location = getLocationValue();
    const budget = document.querySelector('input[name="budget"]:checked')?.value || "medium";
    const notes = el("notes").value.trim();
    return {
      location,
      budget,
      min_rating: minRating,
      cuisines: selectedCuisines(),
      notes: notes || null,
    };
  }

  function escapeHtml(s) {
    const d = document.createElement("div");
    d.textContent = s;
    return d.innerHTML;
  }

  function costLabel(est) {
    if (est == null || Number.isNaN(Number(est))) return "";
    return "₹" + Math.round(Number(est)) + " for two (est.)";
  }

  function renderResults(data) {
    const meta = data.meta || {};
    const recs = data.recommendations || [];
    const fb = meta.llm_fallback;

    el("results-summary").textContent =
      data.summary || "Here are strong matches for your budget and cuisine.";

    const badges = el("results-badges");
    badges.innerHTML = "";
    if (!fb) {
      const b = document.createElement("span");
      b.className = "badge badge-ai";
      b.textContent = "✨ AI optimized";
      badges.appendChild(b);
    }
    const budget = document.querySelector('input[name="budget"]:checked')?.value || "medium";
    const b2 = document.createElement("span");
    b2.className = "badge badge-budget";
    const band = budgetBands && budgetBands[budget];
    b2.textContent = band
      ? "₹" + Math.round(band.min) + "–" + Math.round(band.max) + " budget"
      : budget + " budget";
    badges.appendChild(b2);

    const ban = el("fallback-banner");
    if (fb) {
      ban.hidden = false;
      ban.textContent =
        "Showing default ranking; AI unavailable. We've still ranked venues using your filters and ratings.";
    } else {
      ban.hidden = true;
      ban.textContent = "";
    }

    const wrap = el("results-cards");
    wrap.innerHTML = "";
    recs.forEach((r) => {
      const card = document.createElement("article");
      card.className = "result-card";
      const initial = (r.name && r.name[0]) ? escapeHtml(r.name[0].toUpperCase()) : "🍽";
      const hero =
        '<div class="result-hero" aria-hidden="true">' + initial + "</div>";
      const tags = (r.cuisines || [])
        .slice(0, 4)
        .map((t) => "<span>" + escapeHtml(String(t)) + "</span>")
        .join("");
      const rating =
        r.rating != null ? "★ " + Number(r.rating).toFixed(1) : "—";
      const cost = costLabel(r.estimated_cost);
      const expl = r.explanation
        ? '<div class="ai-block"><div class="label">Why we picked this</div><p>' +
          escapeHtml(r.explanation) +
          "</p></div>"
        : "";
      card.innerHTML =
        hero +
        '<div class="result-body">' +
        '<div class="result-title-row">' +
        '<h3 class="result-name">' +
        escapeHtml(r.name) +
        "</h3>" +
        '<span class="result-meta">' +
        rating +
        "</span>" +
        (cost ? '<span class="result-meta">' + escapeHtml(cost) + "</span>" : "") +
        "</div>" +
        (tags ? '<div class="cuisine-tags">' + tags + "</div>" : "") +
        expl +
        '<button type="button" class="btn-gradient btn-menu-placeholder">View menu & book</button>' +
        "</div>";
      const menuBtn = card.querySelector(".btn-menu-placeholder");
      menuBtn.addEventListener("click", () =>
        toast("Menu links are not in the dataset — search the web for this restaurant.")
      );
      wrap.appendChild(card);
    });

    showScreen("results");
  }

  function renderEmpty(data) {
    const meta = data.meta || {};
    const fb = meta.llm_fallback;
    const eban = el("empty-fallback-banner");
    if (fb) {
      eban.hidden = false;
      eban.textContent =
        "Showing default ranking; AI unavailable. Our sensory concierge is resting — try adjusting filters for more options.";
    } else {
      eban.hidden = true;
    }

    const box = el("empty-suggestions");
    box.innerHTML = "";
    const sugs = data.suggestions || [];
    sugs.forEach((code) => {
      const c = typeof code === "string" ? code : code.code;
      const copy = SUGGESTION_COPY[c] || { title: "Suggestion", body: "", link: "" };
      const card = document.createElement("div");
      card.className = "suggestion-card card";
      card.innerHTML =
        "<div><strong>" +
        escapeHtml(copy.title) +
        "</strong>" +
        "<p style='margin:8px 0 0;font-size:0.88rem;color:var(--color-muted)'>" +
        escapeHtml(copy.body) +
        "</p>" +
        (copy.link
          ? "<p style='margin:10px 0 0'><button type='button' class='suggest-cta btn-empty-back-inline'>" +
            escapeHtml(copy.link) +
            " ›</button></p>"
          : "") +
        "</div>";
      box.appendChild(card);
    });

    box.querySelectorAll(".btn-empty-back-inline").forEach((b) =>
      b.addEventListener("click", () => showScreen("prefs"))
    );

    if (sugs.some((s) => s === "verify_city_spelling_or_alias")) {
      const quick = document.createElement("div");
      quick.className = "quick-chips";
      ["Manhattan", "Brooklyn", "Queens"].forEach((c) => {
        const btn = document.createElement("button");
        btn.type = "button";
        btn.textContent = c;
        btn.addEventListener("click", () => {
          el("location-custom").value = c;
          el("location").value = "";
          updateHeaderLocation();
        });
        quick.appendChild(btn);
      });
      box.appendChild(quick);
    }

    const tip = document.createElement("div");
    tip.className = "banner-fallback";
    tip.style.fontStyle = "italic";
    tip.innerHTML = "✨ Concierge tip: try a shorter note or one fewer cuisine to widen the net.";
    box.appendChild(tip);

    showScreen("empty");
  }

  async function submitRecommend() {
    const payload = buildPayload();
    if (!payload.location) {
      toast("Please choose an area from the list or type a custom location.");
      if (el("location-custom").value.trim()) {
        el("location-custom").focus();
      } else {
        el("location").focus();
      }
      return;
    }
    updateHeaderLocation();
    el("prefs-status").textContent = "";
    el("loading-flavor").textContent =
      "Analyzing your flavor profile: " +
      (payload.cuisines && payload.cuisines.length ? payload.cuisines.join(", ") : "any cuisine") +
      ", " +
      payload.budget +
      " budget.";
    showScreen("loading");

    try {
      const r = await fetch("/api/v1/recommend", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });

      if (r.status === 503) {
        const j = await r.json().catch(() => ({}));
        const d = j.detail;
        const msg =
          typeof d === "object" && d && d.message
            ? d.message
            : "Dataset not available. Run build and set ZOMATO_REC_PARQUET_PATH.";
        toast(msg);
        showScreen("prefs");
        return;
      }

      const data = await r.json();

      if (!r.ok) {
        const det = data.detail;
        const msg =
          typeof det === "string"
            ? det
            : Array.isArray(det)
              ? det.map((e) => e.msg || e).join(" ")
              : "Request failed";
        toast(msg);
        showScreen("prefs");
        return;
      }

      const recs = data.recommendations || [];
      if (recs.length === 0) {
        renderEmpty(data);
        return;
      }
      renderResults(data);
    } catch (e) {
      toast("Network error. Is the API running?");
      showScreen("prefs");
    }
  }

  el("rating-minus").addEventListener("click", () => {
    minRating = Math.max(0, Math.round((minRating - 0.5) * 10) / 10);
    el("rating-value").textContent = minRating.toFixed(1);
    renderStars();
  });
  el("rating-plus").addEventListener("click", () => {
    minRating = Math.min(5, Math.round((minRating + 0.5) * 10) / 10);
    el("rating-value").textContent = minRating.toFixed(1);
    renderStars();
  });

  document.querySelectorAll('input[name="budget"]').forEach((inp) =>
    inp.addEventListener("change", setBudgetHelp)
  );

  el("location").addEventListener("change", () => {
    updateHeaderLocation();
    el("location-hint").hidden = getLocationValue().trim().length === 0;
  });
  el("location-custom").addEventListener("input", () => {
    updateHeaderLocation();
    el("location-hint").hidden = getLocationValue().trim().length === 0;
  });

  el("btn-find").addEventListener("click", submitRecommend);
  el("btn-back").addEventListener("click", () => showScreen("prefs"));
  el("btn-empty-back").addEventListener("click", () => showScreen("prefs"));

  el("nav-home").addEventListener("click", () => showScreen("prefs"));

  buildCuisineChips();
  renderStars();
  updateHeaderLocation();
  loadBudgetBands();
  loadLocations();

  el("location-hint").hidden = true;
})();
