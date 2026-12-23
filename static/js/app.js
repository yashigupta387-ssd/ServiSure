/* ServiSure – small progressive-enhancement scripts (no build step). */
(function () {
  "use strict";

  // 0. Dark / light theme. Dark is the default; the choice is kept in localStorage.
  //    Desktop: the sun/moon button at the right of the navbar. Phone: "Appearance" in the side menu.
  var root = document.documentElement;
  var syncThemeControls = function () {
    var dark = root.getAttribute("data-bs-theme") !== "light";
    document.querySelectorAll("[data-theme-toggle]").forEach(function (b) {
      b.setAttribute("aria-pressed", dark ? "true" : "false");
      b.title = dark ? "Switch to light mode" : "Switch to dark mode";
    });
    document.querySelectorAll("[data-theme-set]").forEach(function (b) {
      b.setAttribute("aria-pressed", b.getAttribute("data-theme-set") === (dark ? "dark" : "light") ? "true" : "false");
    });
  };
  var setTheme = function (theme) {
    root.setAttribute("data-bs-theme", theme);
    try { localStorage.setItem("ss-theme", theme); } catch (e) {}
    syncThemeControls();
    if (window.ssThemeCharts) window.ssThemeCharts();
  };
  document.addEventListener("click", function (e) {
    var toggle = e.target.closest("[data-theme-toggle]");
    if (toggle) { setTheme(root.getAttribute("data-bs-theme") === "light" ? "dark" : "light"); return; }
    var set = e.target.closest("[data-theme-set]");
    if (set) setTheme(set.getAttribute("data-theme-set"));
  });
  syncThemeControls();

  // 1. Give Bootstrap classes to plain Django form widgets.
  document.querySelectorAll("form.ss-form input, form.ss-form select, form.ss-form textarea").forEach(function (el) {
    if (el.type === "checkbox" || el.type === "radio") {
      if (!el.closest(".ss-choice-cards, .ss-rating-input, .ss-yesno")) el.classList.add("form-check-input");
      return;
    }
    if (el.type === "hidden" || el.type === "submit") return;
    el.classList.add(el.tagName === "SELECT" ? "form-select" : "form-control");
    if (el.closest(".mb-3") && el.closest(".mb-3").querySelector(".errorlist")) el.classList.add("is-invalid");
  });

  // 2. Confirmation for irreversible actions: <button data-confirm="Are you sure?">
  document.addEventListener("submit", function (e) {
    var btn = e.submitter;
    var msg = (btn && btn.getAttribute("data-confirm")) || e.target.getAttribute("data-confirm");
    if (msg && !window.confirm(msg)) e.preventDefault();
  });

  // 3. Compare up to 3 providers from search results.
  var boxes = document.querySelectorAll(".js-compare");
  var bar = document.getElementById("compareBar");
  if (boxes.length && bar) {
    var max = parseInt(bar.getAttribute("data-max") || "3", 10);
    var count = bar.querySelector(".js-compare-count");
    var link = bar.querySelector(".js-compare-go");
    var update = function () {
      var chosen = Array.prototype.filter.call(boxes, function (b) { return b.checked; });
      boxes.forEach(function (b) { b.disabled = !b.checked && chosen.length >= max; });
      count.textContent = chosen.length;
      link.href = link.getAttribute("data-base") + "?ids=" + chosen.map(function (b) { return b.value; }).join(",");
      link.classList.toggle("disabled", chosen.length < 2);
      bar.classList.toggle("show", chosen.length > 0);
    };
    boxes.forEach(function (b) { b.addEventListener("change", update); });
    var clear = bar.querySelector(".js-compare-clear");
    if (clear) clear.addEventListener("click", function () { boxes.forEach(function (b) { b.checked = false; }); update(); });
    update();
  }

  // 4. Show/hide the extra fields for a status change (final price, reason).
  document.querySelectorAll("[data-toggle-target]").forEach(function (btn) {
    btn.addEventListener("click", function () {
      var target = document.getElementById(btn.getAttribute("data-toggle-target"));
      if (target) { target.classList.toggle("d-none"); var f = target.querySelector("input,textarea"); if (f) f.focus(); }
    });
  });

  // 5. Auto-submit filter forms when a select changes (search sort etc.).
  document.querySelectorAll("[data-autosubmit]").forEach(function (el) {
    el.addEventListener("change", function () { el.form.submit(); });
  });
})();

/* Chart colours follow the theme: axis text, grid lines and doughnut separators. */
window.ssThemeCharts = function () {
  if (!window.Chart) return;
  var css = getComputedStyle(document.documentElement);
  var text = css.getPropertyValue("--ss-ink-500").trim();
  var grid = css.getPropertyValue("--ss-line").trim();
  var surface = css.getPropertyValue("--ss-surface").trim();
  Chart.defaults.color = text;
  Chart.defaults.borderColor = grid;
  Chart.defaults.font.family = css.getPropertyValue("--ss-font").trim() || Chart.defaults.font.family;
  Object.values(Chart.instances || {}).forEach(function (chart) {
    Object.values(chart.options.scales || {}).forEach(function (scale) {
      if (scale.ticks) scale.ticks.color = text;
      if (scale.grid) scale.grid.color = grid;
    });
    if (chart.options.plugins && chart.options.plugins.legend && chart.options.plugins.legend.labels) chart.options.plugins.legend.labels.color = text;
    if (chart.config.type === "doughnut") chart.data.datasets.forEach(function (d) { d.borderColor = surface; });
    chart.update("none");
  });
};
window.ssThemeCharts();

/* Draw a line chart of Trust Score history: ssScoreChart("canvasId", [{t:"01 Jan", s:72.5}, ...]) */
window.ssScoreChart = function (id, points) {
  var el = document.getElementById(id);
  if (!el || !window.Chart || !points || !points.length) return;
  new Chart(el, {
    type: "line",
    data: { labels: points.map(function (p) { return p.t; }),
      datasets: [{ label: "Trust Score", data: points.map(function (p) { return p.s; }), borderColor: "#2E8B57",
        backgroundColor: "rgba(46,139,87,.12)", fill: true, tension: .3, pointRadius: 3, pointBackgroundColor: "#2E8B57" }] },
    options: { responsive: true, maintainAspectRatio: false, plugins: { legend: { display: false } },
      scales: { y: { min: 0, max: 100, ticks: { stepSize: 25 } }, x: { grid: { display: false } } } }
  });
};
