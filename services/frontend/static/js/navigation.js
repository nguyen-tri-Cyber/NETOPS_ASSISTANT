/**
 * navigation.js — NetOps Assistant Tab Navigation, Theme & Session Control
 * Lines: < 100 lines
 */

function toggleTheme() {
  const current = document.documentElement.getAttribute("data-theme") || "light";
  const next = current === "light" ? "dark" : "light";
  document.documentElement.setAttribute("data-theme", next);
  const icon = document.getElementById("theme-icon");
  if (icon) {
    icon.innerHTML = next === "dark" 
      ? '<circle cx="12" cy="12" r="5"></circle><line x1="12" y1="1" x2="12" y2="3"></line><line x1="12" y1="21" x2="12" y2="23"></line><line x1="4.22" y1="4.22" x2="5.64" y2="5.64"></line><line x1="18.36" y1="18.36" x2="19.78" y2="19.78"></line><line x1="1" y1="12" x2="3" y2="12"></line><line x1="21" y1="12" x2="23" y2="12"></line><line x1="4.22" y1="19.78" x2="5.64" y2="18.36"></line><line x1="18.36" y1="5.64" x2="19.78" y2="4.22"></line>'
      : '<path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z"></path>';
  }
}

function resetChat() {
  const box = document.getElementById("content-box");
  const hero = document.getElementById("hero-section");
  if (box && hero) {
    box.innerHTML = "";
    box.appendChild(hero);
    hero.style.display = "block";
    switchVisualTab(currentActiveTab || 'overview');
  }
  const q = document.getElementById("question");
  if (q) { q.value = ""; q.focus(); }
  activeTurnId = null;
}

function switchVisualTab(tabName) {
  currentActiveTab = tabName;
  if (typeof document === "undefined") return;

  if (document.querySelectorAll) {
    document.querySelectorAll(".nav-tab").forEach(t => t.classList.remove("active"));
    document.querySelectorAll(".turn-tab-pill").forEach(p => {
      if (p.getAttribute("data-tab") === tabName) p.classList.add("active");
      else p.classList.remove("active");
    });
  }
  const btn = document.getElementById(`tab-btn-${tabName}`);
  if (btn) btn.classList.add("active");

  const heroOverview = document.getElementById("hero-view-overview");
  const heroTopology = document.getElementById("hero-view-topology");
  const heroTelemetry = document.getElementById("hero-view-telemetry");

  if (heroOverview) heroOverview.style.display = (tabName === 'overview') ? 'block' : 'none';
  if (heroTopology) heroTopology.style.display = (tabName === 'topology') ? 'block' : 'none';
  if (heroTelemetry) heroTelemetry.style.display = (tabName === 'telemetry') ? 'block' : 'none';

  if (heroTelemetry && tabName === 'telemetry' && typeof drawLatencyChart === "function") {
    setTimeout(() => drawLatencyChart("hero-chart-canvas", [10.8, 11.5, 12.4, 11.9, 13.2, 12.0, 12.4]), 50);
  }

  if (document.querySelectorAll) {
    document.querySelectorAll(".tab-content-panel").forEach(p => {
      p.style.display = p.id.endsWith(`-view-${tabName}`) ? 'flex' : 'none';
    });
  }

  if (tabName === 'telemetry' && activeTurnId && typeof drawLatencyChart === "function") {
    setTimeout(() => drawLatencyChart(`${activeTurnId}-chart-canvas`, [11.2, 12.4, 13.8, 12.1]), 50);
  }
}
