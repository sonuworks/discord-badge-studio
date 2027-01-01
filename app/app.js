(() => {
  "use strict";

  const EYE_OPEN_SVG = `<svg class="ic" viewBox="0 0 24 24"><path d="M1 12s4-8 11-8 11 8 11 8-4 8-11 8-11-8-11-8z"/><circle cx="12" cy="12" r="3"/></svg>`;
  const EYE_OFF_SVG = `<svg class="ic" viewBox="0 0 24 24"><path d="M17.94 17.94A10.07 10.07 0 0 1 12 20c-7 0-11-8-11-8a18.45 18.45 0 0 1 5.06-5.94M9.9 4.24A9.12 9.12 0 0 1 12 4c7 0 11 8 11 8a18.5 18.5 0 0 1-2.16 3.19m-6.72-1.07a3 3 0 1 1-4.24-4.24"/><line x1="1" y1="1" x2="23" y2="23"/></svg>`;
  const AUDIO_VC_SVG = `<svg class="vc-ic" viewBox="0 0 24 24"><path fill="currentColor" d="M11.383 3.079a1 1 0 0 0-.985.158L5.326 7.3H2.5A1.5 1.5 0 0 0 1 8.8v6.4a1.5 1.5 0 0 0 1.5 1.5h2.826l5.072 4.063A1 1 0 0 0 12 20V4a1 1 0 0 0-.617-.921Z"/><path fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" d="M15.5 8.5a5 5 0 0 1 0 7M18.5 5.5a9 9 0 0 1 0 13"/></svg>`;
  const STAGE_VC_SVG = `<svg class="vc-ic" viewBox="0 0 24 24"><path fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" d="M4.9 19.1C1 15.2 1 8.8 4.9 4.9M7.8 16.2c-2.3-2.3-2.3-6.1 0-8.5M16.2 7.8c2.3 2.3 2.3 6.1 0 8.5M19.1 4.9C23 8.8 23 15.2 19.1 19.1"/><circle cx="12" cy="12" r="2" fill="currentColor"/></svg>`;
  const MIC_OFF_SVG = `<svg class="vc-ic-status" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><line x1="2" y1="2" x2="22" y2="22"/><path d="M18.89 13.23A7.12 7.12 0 0 0 19 12v-2"/><path d="M5 10v2a7 7 0 0 0 12 5"/><path d="M15 9.34V5a3 3 0 0 0-5.68-1.33"/><path d="M9 9v3a3 3 0 0 0 5.12 2.12"/><line x1="12" y1="19" x2="12" y2="22"/></svg>`;
  const DEAF_OFF_SVG = `<svg class="vc-ic-status" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><line x1="2" y1="2" x2="22" y2="22"/><path d="M3 14h3a2 2 0 0 1 2 2v3a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-7a9 9 0 0 1 13.8-7.6"/><path d="M21 14v5a2 2 0 0 1-2 2h-1a2 2 0 0 1-2-2v-3a2 2 0 0 1 2-2h3Z"/></svg>`;
  const CAM_ON_SVG = `<svg class="vc-ic-status cam" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polygon points="23 7 16 12 23 17 23 7"/><rect x="1" y="5" width="15" height="14" rx="2" ry="2"/></svg>`;
  const EXPLORER_REFRESH_SEC = 15;

  const state = {
    view: "dashboard",
    overview: null,
    games: null,
    stream: null,
    logs: [],
    logCategory: "all",
    logQuery: "",
    sparkPoints: new Array(28).fill(2),
    guilds: [],
    channels: [],
    channelsGuildId: "",
    selectedGuildId: "",
    selectedGuildName: "",
    selectedChannelId: "",
    explorerSyncInFlight: false,
    explorerCountdown: EXPLORER_REFRESH_SEC,
    vcTimerAnchorMs: 0,
    vcTimerBaseSec: 0,
    standinSelected: new Map(),
    catalogResults: [],
    prevGamesRunning: false,
    prevStreamRunning: false,
    credSyncTimer: null,
    credSyncPendingToken: false,
    credSyncInFlight: false,
    badgeStudio: null,
    bsIntroShown: false,
    hypesquad: null,
    hsBusy: false,
    orbVoid: null,
    ovBusy: false,
    ovPendingQty: 0,
    questsData: null,
    qTab: "available",
    qSort: "suggested",
    qFilter: "all",
    qPollTimer: null,
    authAccounts: { main: null, alt: null },
    dcAuthSlot: "token",
    dcAuthTicket: "",
    dcAuthFingerprint: "",
    tokenInvalid: false,
    bsCategory: "all",
    bsStatus: "all",
    bsQuery: "",
    bsSelectedId: "game_time",
    gamesCompletionUntil: 0,
    gamesCompletionSummary: null,
  };

  const $ = (sel) => document.querySelector(sel);
  const $$ = (sel) => Array.from(document.querySelectorAll(sel));

  function toast(msg, isErr = false, durationMs = 3600) {
    const el = document.createElement("div");
    el.className = "toast" + (isErr ? " err" : "");
    el.textContent = msg;
    $("#toastStack").appendChild(el);
    setTimeout(() => el.remove(), durationMs);
  }

  async function api(url, method = "GET", body = null) {
    const opts = { method, headers: {} };
    if (body !== null) {
      opts.headers["Content-Type"] = "application/json";
      opts.body = JSON.stringify(body);
    }
    try {
      const resp = await fetch(url, opts);
      const raw = await resp.text();
      if (!raw) return { ok: resp.ok };
      try {
        return JSON.parse(raw);
      } catch {
        return { ok: false, error: `Invalid server response (HTTP ${resp.status})` };
      }
    } catch (err) {
      return { ok: false, error: err?.message || "Network connection failed" };
    }
  }

  function fmtHms(sec) {
    const s = Math.max(0, Math.floor(sec || 0));
    const h = String(Math.floor(s / 3600)).padStart(2, "0");
    const m = String(Math.floor((s % 3600) / 60)).padStart(2, "0");
    const r = String(s % 60).padStart(2, "0");
    return `${h}:${m}:${r}`;
  }

  function assetUrl(rel) {
    if (!rel) return "/assets/special/official.svg";
    if (/^https?:\/\//i.test(rel)) return rel;
    return "/" + String(rel).replace(/^\/+/, "");
  }

  function escapeHtml(text) {
    return String(text ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  /* Navigation & Quick Filter */
  function switchView(viewName) {
    state.view = viewName;
    $$(".nav-item").forEach((b) => b.classList.toggle("active", b.dataset.view === viewName));
    $$(".view").forEach((v) => v.classList.toggle("active", v.id === `view-${viewName}`));
    const labels = {
      dashboard: "Dashboard",
      games: "Games Studio",
      "orb-void": "Orb Void",
      quests: "Quests",
      stream: "Streaming Studio",
      profile: "Profile",
      badges: "Badge Studio",
      hypesquad: "HypeSquad",
      console: "Live Console",
      settings: "Configuration",
      support: "Support & Hosting",
    };
    $("#topbarTitle").textContent = labels[viewName] || "Dashboard";
    if (viewName === "dashboard") {
      loadDashboardOrbsAndQuests(false, "all");
    } else if (viewName === "games") {
      loadSchedule();
      searchCatalog();
    } else if (viewName === "orb-void") {
      if (!state.orbVoid) loadOrbVoidStatus(false, "all");
      else renderOrbVoidView();
    } else if (viewName === "quests") {
      if (!state.questsData) loadQuests(false);
      else renderQuestsView();
    } else if (viewName === "badges") {
      if (!state.badgeStudio) loadBadgeStudio(false);
      else renderBadgeStudio();
    } else if (viewName === "hypesquad") {
      if (!state.hypesquad) loadHypeSquadStatus(false);
      else renderHypeSquadView();
    } else if (viewName === "settings") {
      loadSettingsView();
    } else if (viewName === "stream") {
      if (state.overview?.auth_summary?.has_token) {
        if (!state.guilds.length) fetchGuilds(false);
        else refreshExplorerSafe(false);
      }
    } else if (viewName === "profile") {
      if (state.overview?.auth_summary?.has_token && $("#profileResultWrap").classList.contains("hidden")) {
        showMyProfile();
      }
    }
  }

  function showMyProfile() {
    $("#profileUserIdInput").value = "";
    runProfileInspect();
  }

  $$(".nav-item").forEach((btn) => {
    btn.addEventListener("click", () => switchView(btn.dataset.view));
  });

  $("#navFilterInput").addEventListener("input", (e) => {
    const q = e.target.value.trim().toLowerCase();
    $$(".nav-item").forEach((item) => {
      const hay = (item.textContent + " " + (item.dataset.keywords || "")).toLowerCase();
      item.classList.toggle("hidden", Boolean(q) && !hay.includes(q));
    });
  });

  $$("a[data-ext]").forEach((el) => {
    el.addEventListener("click", (ev) => {
      ev.preventDefault();
      api("/api/open-url", "POST", { url: el.dataset.ext });
    });
  });

  $("#btnTopRefresh").addEventListener("click", () => loadOverview(true, true));
  $("#btnTopProfile").addEventListener("click", () => {
    switchView("profile");
    showMyProfile();
  });
  $("#btnDashMyProfile").addEventListener("click", () => {
    switchView("profile");
    showMyProfile();
  });
  /* Dashboard Orb Balance & Quests Completed cards */
  async function loadDashboardOrbsAndQuests(force = false, scope = "all") {
    const orbBtn = $("#btnDashOrbRefresh");
    const qBtn = $("#btnDashQuestRefresh");
    const hasToken = Boolean(state.overview?.auth_summary?.has_token);
    if (!hasToken) {
      if ($("#dashOrbBalance")) $("#dashOrbBalance").textContent = "--";
      if ($("#dashOrbMeta")) $("#dashOrbMeta").textContent = "Configure token in Settings";
      if ($("#dashQuestsCompleted")) $("#dashQuestsCompleted").textContent = "--";
      if ($("#dashQuestsMeta")) $("#dashQuestsMeta").textContent = "Configure token in Settings";
      return;
    }
    if (scope === "all" || scope === "orb") {
      if (orbBtn) { orbBtn.classList.add("is-spinning"); orbBtn.disabled = true; }
      try {
        const res = await api(`/api/orb-void/status?force=${force ? "1" : "0"}&scope=balance`);
        if (res.balance !== null && res.balance !== undefined) {
          if ($("#dashOrbBalance")) $("#dashOrbBalance").textContent = ovFmt(res.balance);
          if ($("#dashOrbMeta")) $("#dashOrbMeta").textContent = "Live from /virtual-currency/balance";
        } else {
          if ($("#dashOrbBalance")) $("#dashOrbBalance").textContent = "--";
          if ($("#dashOrbMeta")) $("#dashOrbMeta").textContent = res.balance_error || "Unavailable";
        }
      } catch {
        if ($("#dashOrbMeta")) $("#dashOrbMeta").textContent = "Could not load balance";
      } finally {
        if (orbBtn) { orbBtn.classList.remove("is-spinning"); orbBtn.disabled = false; }
      }
    }
    if (scope === "all" || scope === "quest") {
      if (qBtn) { qBtn.classList.add("is-spinning"); qBtn.disabled = true; }
      try {
        const res = await api(`/api/quests?force=${force ? "1" : "0"}`);
        if (res.ok) {
          const lifetime = (res.total_quests_completed !== null && res.total_quests_completed !== undefined)
            ? Number(res.total_quests_completed)
            : Number(res.counts?.claimed || 0);
          const avail = Number(res.counts?.available || 0);
          const active = Number(res.counts?.enrolled || 0);
          if ($("#dashQuestsCompleted")) $("#dashQuestsCompleted").textContent = ovFmt(lifetime);
          if ($("#dashQuestsMeta")) $("#dashQuestsMeta").textContent = `${active} active · ${avail} available`;
        } else {
          if ($("#dashQuestsCompleted")) $("#dashQuestsCompleted").textContent = "--";
          if ($("#dashQuestsMeta")) $("#dashQuestsMeta").textContent = res.error || "Unavailable";
        }
      } catch {
        if ($("#dashQuestsMeta")) $("#dashQuestsMeta").textContent = "Could not load quests";
      } finally {
        if (qBtn) { qBtn.classList.remove("is-spinning"); qBtn.disabled = false; }
      }
    }
  }

  $("#btnDashOrbRefresh")?.addEventListener("click", (e) => {
    e.stopPropagation();
    loadDashboardOrbsAndQuests(true, "orb");
  });
  $("#btnDashQuestRefresh")?.addEventListener("click", (e) => {
    e.stopPropagation();
    loadDashboardOrbsAndQuests(true, "quest");
  });
  $("#dashOrbCard")?.addEventListener("click", () => switchView("orb-void"));
  $("#dashQuestCard")?.addEventListener("click", () => switchView("quests"));

  $("#btnTopSettings").addEventListener("click", () => switchView("settings"));

  /* Top-right Cylindrical Login Pill, Account Popover & Official Discord-Style Login Modal */
  async function loadAuthAccounts(force = false) {
    try {
      const res = await api(`/api/auth/accounts?force=${force ? "1" : "0"}`);
      if (res && res.ok) {
        state.authAccounts = { main: res.main || null, alt: res.alt || null };
        renderAuthPill();
      }
    } catch {
      /* ignore transient fetch errors */
    }
  }

  function renderAuthPill() {
    const main = state.authAccounts?.main;
    const alt = state.authAccounts?.alt;
    const isMainOk = Boolean(main && main.logged_in);
    const guestEl = $("#authPillGuest");
    const userEl = $("#authPillUser");
    const pillBtn = $("#btnTopAuthPill");

    if (isMainOk) {
      guestEl?.classList.add("hidden");
      userEl?.classList.remove("hidden");
      pillBtn?.classList.add("is-logged-in");
      const av = $("#authPillAvatar");
      if (av) {
        av.src = main.avatar_url || "https://cdn.discordapp.com/embed/avatars/0.png";
        av.alt = main.display_name || "User";
      }
      if ($("#authPillName")) $("#authPillName").textContent = main.display_name || main.username || "Account";
    } else {
      guestEl?.classList.remove("hidden");
      userEl?.classList.add("hidden");
      pillBtn?.classList.remove("is-logged-in");
    }

    const popList = $("#authPopList");
    if (popList) {
      const rows = [];
      if (isMainOk) {
        rows.push(`
          <div class="auth-pop-acct">
            <img src="${escapeHtml(main.avatar_url || "https://cdn.discordapp.com/embed/avatars/0.png")}" alt="" class="auth-pop-pfp" />
            <div class="auth-pop-meta">
              <div class="auth-pop-name-row">
                <span class="auth-pop-name">${escapeHtml(main.display_name || "Main Account")}</span>
                <span class="auth-role-badge is-main">MAIN</span>
              </div>
              <div class="auth-pop-handle">@${escapeHtml(main.username || main.id || "connected")}</div>
            </div>
          </div>
        `);
      }
      if (alt && alt.logged_in) {
        rows.push(`
          <div class="auth-pop-acct is-alt">
            <img src="${escapeHtml(alt.avatar_url || "https://cdn.discordapp.com/embed/avatars/1.png")}" alt="" class="auth-pop-pfp" />
            <div class="auth-pop-meta">
              <div class="auth-pop-name-row">
                <span class="auth-pop-name">${escapeHtml(alt.display_name || "Alt Viewer")}</span>
                <span class="auth-role-badge is-alt">ALT</span>
              </div>
              <div class="auth-pop-handle">@${escapeHtml(alt.username || alt.id || "connected")}</div>
            </div>
            <button class="auth-pop-logout-ic" type="button" data-auth-logout="alt" title="Log out Alt Viewer" aria-label="Log out Alt Viewer">
              <svg class="ic" viewBox="0 0 24 24">
                <path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4" />
                <polyline points="16 17 21 12 16 7" />
                <line x1="21" y1="12" x2="9" y2="12" />
              </svg>
            </button>
          </div>
        `);
      }
      popList.innerHTML = rows.join("");
      popList.querySelectorAll("[data-auth-logout]").forEach((btn) => {
        btn.addEventListener("click", (e) => {
          e.stopPropagation();
          performLogout(btn.dataset.authLogout || "alt");
        });
      });
    }

    const addAltText = $("#authPopAddAltText");
    if (addAltText) {
      addAltText.textContent = (alt && alt.logged_in) ? "Replace Alt Account" : "Add Alt Account";
    }

    // Mirror both accounts cleanly in Configuration -> Connected Discord Accounts
    const cfgGrid = $("#cfgAccountsGrid");
    if (cfgGrid) {
      const renderSlotCard = (slotKey, slotName, badgeText, info, fallbackIdx) => {
        const isMain = slotKey === "main";
        const modalField = isMain ? "token" : "viewer_token";
        if (info && info.logged_in) {
          return `
            <div class="cfg-acct-card ${isMain ? "is-main" : "is-alt"}">
              <div class="cfg-acct-left">
                <img src="${escapeHtml(info.avatar_url || `https://cdn.discordapp.com/embed/avatars/${fallbackIdx}.png`)}" alt="" class="cfg-acct-pfp" />
                <div class="cfg-acct-meta">
                  <div class="auth-pop-name-row">
                    <span class="cfg-acct-name">${escapeHtml(info.display_name || slotName)}</span>
                    <span class="auth-role-badge ${isMain ? "is-main" : "is-alt"}">${badgeText}</span>
                  </div>
                  <div class="auth-pop-handle">@${escapeHtml(info.username || info.id || "connected")}</div>
                </div>
              </div>
              <div class="cfg-acct-actions">
                <button class="btn-neuo cfg-acct-btn" type="button" data-cfg-login="${modalField}">Replace</button>
                <button class="auth-pop-logout-ic" type="button" data-cfg-logout="${slotKey}" title="Log out ${slotName}" aria-label="Log out ${slotName}">
                  <svg class="ic" viewBox="0 0 24 24">
                    <path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4" />
                    <polyline points="16 17 21 12 16 7" />
                    <line x1="21" y1="12" x2="9" y2="12" />
                  </svg>
                </button>
              </div>
            </div>
          `;
        }
        return `
          <div class="cfg-acct-card is-empty">
            <div class="cfg-acct-left">
              <div class="cfg-acct-empty-icon">
                <svg class="ic" viewBox="0 0 24 24">
                  <path d="M19 21v-2a4 4 0 0 0-4-4H9a4 4 0 0 0-4 4v2" />
                  <circle cx="12" cy="7" r="4" />
                </svg>
              </div>
              <div class="cfg-acct-meta">
                <div class="auth-pop-name-row">
                  <span class="cfg-acct-name">${slotName}</span>
                  <span class="auth-role-badge ${isMain ? "is-main" : "is-alt"}">${badgeText}</span>
                </div>
                <div class="auth-pop-handle">${info && info.token_invalid ? "Token expired (HTTP 401)" : "Not signed in"}</div>
              </div>
            </div>
            <div class="cfg-acct-actions">
              <button class="btn-primary cfg-acct-btn" type="button" data-cfg-login="${modalField}">${isMain ? "Log In" : "Add Alt"}</button>
            </div>
          </div>
        `;
      };

      cfgGrid.innerHTML =
        renderSlotCard("main", "Main Account", "MAIN", main, 0) +
        renderSlotCard("alt", "Alt Viewer", "ALT", alt, 1);

      cfgGrid.querySelectorAll("[data-cfg-login]").forEach((btn) => {
        btn.addEventListener("click", () => openDcAuthModal(btn.dataset.cfgLogin || "token"));
      });
      cfgGrid.querySelectorAll("[data-cfg-logout]").forEach((btn) => {
        btn.addEventListener("click", () => performLogout(btn.dataset.cfgLogout || "alt"));
      });
    }
  }

  function closeAuthPopover() {
    $("#authPopover")?.classList.add("hidden");
    $("#btnTopAuthPill")?.setAttribute("aria-expanded", "false");
  }

  async function performLogout(slot = "main") {
    closeAuthPopover();
    try {
      const res = await api("/api/auth/logout", "POST", { slot });
      if (res && res.ok) {
        state.authAccounts = { main: res.main || null, alt: res.alt || null };
        renderAuthPill();
        toast(slot === "alt" ? "Alt Viewer account logged out." : "Main Discord account logged out.", "info");
        await handleExternalCredentialChange(slot === "main");
        loadDashboardOrbsAndQuests(true, "all");
      }
    } catch (err) {
      toast(`Logout failed: ${err.message}`, "error");
    }
  }

  function dcAuthSetStep(step) {
    $("#dcAuthLoginForm")?.classList.toggle("hidden", step !== "login");
    $("#dcAuthMfaForm")?.classList.toggle("hidden", step !== "mfa");
    $("#dcAuthVerifyBox")?.classList.toggle("hidden", step !== "verify");
    if (step === "login") {
      if ($("#dcAuthTitle")) $("#dcAuthTitle").textContent = "Welcome back!";
      if ($("#dcAuthSubtitle")) $("#dcAuthSubtitle").textContent = "We're so excited to see you again!";
    } else if (step === "mfa") {
      if ($("#dcAuthTitle")) $("#dcAuthTitle").textContent = "Two-Factor Auth";
      if ($("#dcAuthSubtitle")) $("#dcAuthSubtitle").textContent = "Enter the 6-digit code from your authenticator app.";
      setTimeout(() => $("#dcAuthMfaCode")?.focus(), 40);
    } else if (step === "verify") {
      if ($("#dcAuthTitle")) $("#dcAuthTitle").textContent = "Verify Login Location";
      if ($("#dcAuthSubtitle")) $("#dcAuthSubtitle").textContent = "Check your inbox to approve this new session.";
    }
  }

  function openDcAuthModal(slot = "token") {
    closeAuthPopover();
    state.dcAuthSlot = slot === "viewer_token" ? "viewer_token" : "token";
    state.dcAuthTicket = "";
    state.dcAuthFingerprint = "";
    $$(".dc-slot-btn").forEach((b) => b.classList.toggle("active", b.dataset.dcSlot === state.dcAuthSlot));
    $("#dcAuthError")?.classList.add("hidden");
    $("#dcAuthMfaError")?.classList.add("hidden");
    if ($("#dcAuthMfaCode")) $("#dcAuthMfaCode").value = "";
    if ($("#dcAuthJoinSupport")) $("#dcAuthJoinSupport").checked = false;
    dcAuthSetStep("login");
    $("#dcAuthModalBackdrop")?.classList.remove("hidden");
    setTimeout(() => $("#dcAuthEmail")?.focus(), 50);
  }

  function closeDcAuthModal() {
    $("#dcAuthModalBackdrop")?.classList.add("hidden");
    state.dcAuthTicket = "";
    if ($("#dcAuthPassword")) $("#dcAuthPassword").value = "";
    if ($("#dcAuthMfaCode")) $("#dcAuthMfaCode").value = "";
  }

  function openDcLoginCaptcha(sitekey, rqdata, onSolved) {
    const qs = new URLSearchParams({ sitekey: sitekey || "", rqdata: rqdata || "" }).toString();
    const popup = window.open(`/captcha-widget?${qs}`, "dbs_dc_login_captcha", "width=460,height=580,menubar=no,toolbar=no,status=no");
    if (!popup) {
      const errEl = $("#dcAuthError");
      if (errEl) {
        errEl.textContent = "Popup blocked by browser. Allow popups to complete Discord captcha.";
        errEl.classList.remove("hidden");
      }
      return;
    }
    const handler = (ev) => {
      if (ev.origin !== window.location.origin) return;
      if (ev.data && ev.data.type === "dbs_hcaptcha_done" && ev.data.token) {
        window.removeEventListener("message", handler);
        onSolved(ev.data.token);
      }
    };
    window.addEventListener("message", handler);
  }

  async function maybeJoinSupportAfterLogin(slotField, captchaKey = "", captchaRqtoken = "") {
    if (!$("#dcAuthJoinSupport")?.checked) return;
    try {
      const res = await api("/api/auth/join-support", "POST", {
        field: slotField,
        opt_in: true,
        captcha_key: captchaKey,
        captcha_rqtoken: captchaRqtoken,
      });
      if (res.ok) {
        toast("Joined the Discord Badge Studio support server!", "success");
      } else if (res.captcha_required && res.captcha_sitekey) {
        toast("Complete the captcha popup to join the support server.", "info");
        openDcLoginCaptcha(res.captcha_sitekey, res.captcha_rqdata, (token) => {
          maybeJoinSupportAfterLogin(slotField, token, res.captcha_rqtoken || "");
        });
      } else if (res.error) {
        toast(`Support server join skipped: ${res.error}`, "info");
      }
    } catch {
      /* non-fatal */
    }
  }

  async function submitDcModalLogin(captchaKey = "", captchaRqtoken = "", fp = "") {
    const email = ($("#dcAuthEmail")?.value || "").trim();
    const password = $("#dcAuthPassword")?.value || "";
    const errEl = $("#dcAuthError");
    const submitBtn = $("#btnDcAuthSubmit");
    if (!email || !password) {
      if (errEl) { errEl.textContent = "Email and password are required."; errEl.classList.remove("hidden"); }
      return;
    }
    errEl?.classList.add("hidden");
    if (submitBtn) { submitBtn.disabled = true; submitBtn.textContent = "Logging in..."; }
    try {
      const res = await api("/api/settings/discord-login", "POST", {
        email,
        password,
        field: state.dcAuthSlot,
        captcha_key: captchaKey,
        captcha_rqtoken: captchaRqtoken,
        fingerprint: fp || state.dcAuthFingerprint,
      });
      if (res.ok) {
        const joinedSlot = state.dcAuthSlot;
        const wantsSupport = Boolean($("#dcAuthJoinSupport")?.checked);
        toast(`Logged in to ${joinedSlot === "viewer_token" ? "Alt Viewer" : "Main"} account!`, "success");
        if (wantsSupport) await maybeJoinSupportAfterLogin(joinedSlot);
        closeDcAuthModal();
        await loadAuthAccounts(true);
        await handleExternalCredentialChange(joinedSlot === "token");
        loadDashboardOrbsAndQuests(true, "all");
        return;
      }
      if (res.fingerprint) state.dcAuthFingerprint = res.fingerprint;
      if (res.need_captcha && res.captcha_sitekey) {
        toast("Complete the Discord captcha popup to continue.", "info");
        openDcLoginCaptcha(res.captcha_sitekey, res.captcha_rqdata, (token) => {
          submitDcModalLogin(token, res.captcha_rqtoken || "", res.fingerprint || state.dcAuthFingerprint);
        });
        return;
      }
      if (res.need_mfa && res.ticket) {
        state.dcAuthTicket = res.ticket;
        dcAuthSetStep("mfa");
        return;
      }
      if (res.need_email_verify) {
        if ($("#dcAuthVerifyMsg")) $("#dcAuthVerifyMsg").textContent = res.error || "Check your email to verify this new login location, then press continue.";
        dcAuthSetStep("verify");
        return;
      }
      if (errEl) {
        errEl.textContent = res.error || "Sign in failed. Check your credentials.";
        errEl.classList.remove("hidden");
      }
    } catch (err) {
      if (errEl) { errEl.textContent = err.message || "Request failed."; errEl.classList.remove("hidden"); }
    } finally {
      if (submitBtn) { submitBtn.disabled = false; submitBtn.textContent = "Log In"; }
    }
  }

  async function submitDcModalMfa() {
    const code = ($("#dcAuthMfaCode")?.value || "").replace(/\s+/g, "");
    const errEl = $("#dcAuthMfaError");
    const btn = $("#btnDcAuthMfaSubmit");
    if (!code || code.length < 6) {
      if (errEl) { errEl.textContent = "Enter your 6-digit authenticator code."; errEl.classList.remove("hidden"); }
      return;
    }
    errEl?.classList.add("hidden");
    if (btn) { btn.disabled = true; btn.textContent = "Verifying..."; }
    try {
      const res = await api("/api/settings/discord-login/mfa", "POST", {
        code,
        ticket: state.dcAuthTicket,
        field: state.dcAuthSlot,
        fingerprint: state.dcAuthFingerprint,
      });
      if (res.ok) {
        const joinedSlot = state.dcAuthSlot;
        const wantsSupport = Boolean($("#dcAuthJoinSupport")?.checked);
        toast(`Logged in to ${joinedSlot === "viewer_token" ? "Alt Viewer" : "Main"} account!`, "success");
        if (wantsSupport) await maybeJoinSupportAfterLogin(joinedSlot);
        closeDcAuthModal();
        await loadAuthAccounts(true);
        await handleExternalCredentialChange(joinedSlot === "token");
        loadDashboardOrbsAndQuests(true, "all");
        return;
      }
      if (errEl) { errEl.textContent = res.error || "Invalid 2FA code."; errEl.classList.remove("hidden"); }
    } catch (err) {
      if (errEl) { errEl.textContent = err.message || "Verification failed."; errEl.classList.remove("hidden"); }
    } finally {
      if (btn) { btn.disabled = false; btn.textContent = "Verify & Log In"; }
    }
  }

  $("#btnTopAuthPill")?.addEventListener("click", (e) => {
    e.stopPropagation();
    const isMainOk = Boolean(state.authAccounts?.main?.logged_in);
    if (!isMainOk) {
      openDcAuthModal("token");
      return;
    }
    const pop = $("#authPopover");
    const hidden = pop?.classList.toggle("hidden");
    $("#btnTopAuthPill")?.setAttribute("aria-expanded", hidden ? "false" : "true");
  });
  document.addEventListener("click", (e) => {
    if (!$("#authPillWrap")?.contains(e.target)) closeAuthPopover();
  });
  $("#btnAuthPopAddAlt")?.addEventListener("click", () => openDcAuthModal("viewer_token"));
  $("#btnAuthPopLogoutMain")?.addEventListener("click", () => performLogout("main"));
  $("#btnCfgOpenLogin")?.addEventListener("click", () => openDcAuthModal("token"));
  $("#btnDcAuthBack")?.addEventListener("click", () => {
    if (!$("#dcAuthMfaForm")?.classList.contains("hidden") || !$("#dcAuthVerifyBox")?.classList.contains("hidden")) {
      dcAuthSetStep("login");
    } else {
      closeDcAuthModal();
    }
  });
  $("#dcAuthModalBackdrop")?.addEventListener("click", (e) => {
    if (e.target === $("#dcAuthModalBackdrop")) closeDcAuthModal();
  });
  $$(".dc-slot-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      state.dcAuthSlot = btn.dataset.dcSlot || "token";
      $$(".dc-slot-btn").forEach((b) => b.classList.toggle("active", b === btn));
      $("#dcAuthError")?.classList.add("hidden");
    });
  });
  $("#btnDcPwToggle")?.addEventListener("click", () => {
    const pw = $("#dcAuthPassword");
    if (!pw) return;
    pw.type = pw.type === "password" ? "text" : "password";
  });
  $("#dcAuthLoginForm")?.addEventListener("submit", (e) => {
    e.preventDefault();
    submitDcModalLogin();
  });
  $("#dcAuthMfaForm")?.addEventListener("submit", (e) => {
    e.preventDefault();
    submitDcModalMfa();
  });
  $("#btnDcAuthVerifyRetry")?.addEventListener("click", () => {
    dcAuthSetStep("login");
    submitDcModalLogin();
  });
  $("#btnDashGoStream").addEventListener("click", () => switchView("stream"));
  $("#btnDashStartDaily").addEventListener("click", async () => {
    switchView("games");
    $$(".seg-tab").forEach((t) => t.classList.toggle("active", t.dataset.gtab === "daily"));
    $$(".gtab-panel").forEach((p) => p.classList.toggle("active", p.id === "gtab-daily"));
  });

  $("#btnQuickWipeNav").addEventListener("click", () => openResetModal());

  /* Overview & Dashboard Rendering */
  async function loadOverview(notify = false, force = false) {
    try {
      const data = await api(force ? "/api/overview?force=1" : "/api/overview");
      state.overview = data;
      state.games = data.games;
      state.stream = data.stream;
      state.logs = data.logs || [];
      renderAll();
      if (notify) toast("Synced studio state.");
    } catch (err) {
      toast("Failed to load overview: " + err.message, true);
    }
  }

  function renderAll() {
    renderHeaderAndAuth();
    renderDashboard();
    renderGamesStudio();
    renderStreamStudio();
    renderLogs();
  }

  function renderHeaderAndAuth() {
    const auth = state.overview?.auth_summary || {};
    const gRun = Boolean(state.games?.running);
    const sRun = Boolean(state.stream?.running);
    const topBadge = $("#topbarEngineBadge");

    if (sRun) {
      topBadge.textContent = `LIVE ON AIR · ${state.stream.viewers || 0} VIEWERS`;
      topBadge.classList.add("live");
    } else if (gRun) {
      topBadge.textContent = `GAMES ACTIVE · ${(state.games.mode || "").toUpperCase()} (${state.games.processed}/${state.games.total})`;
      topBadge.classList.add("live");
    } else {
      topBadge.textContent = "IDLE · NO ACTIVE PIPELINE";
      topBadge.classList.remove("live");
    }

    const readyCount = [
      auth.has_token,
      auth.has_cookie,
      auth.has_analytics,
      auth.has_viewer_token,
    ].filter(Boolean).length;
    const pct = Math.round((readyCount / 4) * 100);

    $("#dashHealthPct").textContent = `${pct}%`;
    const subParts = [];
    if (!auth.has_token) subParts.push("No Token");
    else if (state.tokenInvalid) subParts.push("Token Invalid (401)");
    else subParts.push("Token OK");
    subParts.push(auth.has_clearance ? "CF Clear" : (auth.has_cookie ? "Base Cookie" : "No Cookie"));
    $("#dashHealthSub").textContent = subParts.join(" · ");

    const circ = 2 * Math.PI * 26;
    $("#dashHealthRing").style.strokeDashoffset = String(circ * (1 - pct / 100));

    const dot = $("#sidebarStatusDot");
    const rText = $("#sidebarReadyText");
    const iText = $("#sidebarInstanceText");
    if (auth.has_token && state.tokenInvalid) {
      dot.classList.add("warn");
      rText.textContent = "401";
      iText.textContent = "TOKEN EXPIRED";
    } else if (auth.has_token && auth.has_cookie) {
      dot.classList.remove("warn");
      rText.textContent = sRun || gRun ? "RUNNING" : "READY";
      iText.textContent = sRun ? "STREAMING V8" : (gRun ? "GAME PIPELINE" : "AUTH VERIFIED");
    } else {
      dot.classList.add("warn");
      rText.textContent = "SETUP";
      iText.textContent = "MISSING AUTH";
    }
  }

  function setDonutSegments(gameEl, streamEl, gameHours, streamHours) {
    const cDonut = 2 * Math.PI * 48;
    const gh = Math.max(0, Number(gameHours) || 0);
    const sh = Math.max(0, Number(streamHours) || 0);
    const total = gh + sh;
    if (total <= 0) {
      gameEl.style.strokeDashoffset = String(cDonut);
      gameEl.style.opacity = "0";
      streamEl.style.strokeDashoffset = String(cDonut);
      streamEl.style.opacity = "0";
      streamEl.style.transform = "rotate(0deg)";
      return;
    }
    const gFrac = gh / total;
    const sFrac = sh / total;
    gameEl.style.opacity = gh > 0 ? "1" : "0";
    gameEl.style.strokeDashoffset = String(cDonut * (1 - gFrac));
    if (sh > 0) {
      streamEl.style.opacity = "1";
      streamEl.style.transform = `rotate(${(gFrac * 360).toFixed(1)}deg)`;
      streamEl.style.strokeDashoffset = String(cDonut * (1 - sFrac));
    } else {
      streamEl.style.opacity = "0";
      streamEl.style.strokeDashoffset = String(cDonut);
    }
  }

  function formatCompactHours(hours) {
    const h = Math.max(0, Number(hours) || 0);
    return h >= 1000 ? `${(h / 1000).toFixed(1)}k` : `${h.toFixed(1)}h`;
  }

  function renderDashboard() {
    const g = state.games;
    const s = state.stream;
    if (!g || !s) return;

    const rl = s.rate_limiter || g.rate_limiter || {};
    const hasLive = Boolean(g.live_api_ok || s.live_api_ok);
    const vt = g.live_game_variety_tier || g.game_variety_tier || {};
    const gt = g.live_game_time_tier || g.game_time_tier || {};
    const st = s.live_streaming_tier || s.streaming_tier || {};

    const varietyVal = Number((g.live_api_ok ? vt.value : g.games_claimed) || 0);
    const gameHoursVal = Number((g.live_api_ok ? gt.value : g.hours_claimed) || 0);
    const streamHoursVal = Number((s.live_api_ok ? st.value : s.total_stream_hours_claimed) || 0);

    if (vt.current_asset) $("#dashVarietyImg").src = assetUrl(vt.current_asset);
    $("#dashVarietyCount").textContent = varietyVal.toLocaleString();
    $("#dashVarietySub").textContent = vt.next_name === "MAX"
      ? `Tier ${vt.current_tier || 0} · ${vt.current_name || "Novice"} (MAX)`
      : `Tier ${vt.current_tier || 0} · Next: ${vt.next_name || "Sampler"} (${vt.next_req || 2})`;

    if (gt.current_asset) $("#dashGameTimeImg").src = assetUrl(gt.current_asset);
    $("#dashGameTimeHours").textContent = `${gameHoursVal.toFixed(1)}h`;
    const gtNext = gt.next_name === "MAX" ? "(MAX)" : `· Next: ${gt.next_name || "Amateur"} (${gt.next_req || 1}h)`;
    $("#dashGameTimeSub").textContent = `Tier ${gt.current_tier || 0} ${gtNext} · ${Number(g.daily?.hours_today || 0).toFixed(2)}/${g.daily?.daily_hours_cap || 24}h today`;

    if (st.current_asset) $("#dashStreamImg").src = assetUrl(st.current_asset);
    $("#dashStreamHours").textContent = `${streamHoursVal.toFixed(1)}h`;
    $("#dashStreamSub").textContent = s.running
      ? `LIVE · ${s.viewers} viewer(s) · Science ${s.science_ok ? "204 OK" : "pending"}`
      : `Tier ${st.current_tier || 0} · ${st.current_name || "Newcomer"}${st.next_name === "MAX" ? " (MAX)" : ""} · Alt ${s.has_viewer_token ? "ready" : "not set"}`;

    const totalCombinedHours = gameHoursVal + streamHoursVal;
    $("#dashDonutTotal").textContent = formatCompactHours(totalCombinedHours);
    setDonutSegments($("#donutGameSeg"), $("#donutStreamSeg"), gameHoursVal, streamHoursVal);

    const appGameHoursVal = Number(g.hours_claimed || 0);
    const appStreamHoursVal = Number(s.total_stream_hours_claimed || 0);
    $("#dashAppDonutTotal").textContent = formatCompactHours(appGameHoursVal + appStreamHoursVal);
    setDonutSegments($("#donutAppGameSeg"), $("#donutAppStreamSeg"), appGameHoursVal, appStreamHoursVal);

    $("#bdVariety").textContent = vt.next_name === "MAX"
      ? `${varietyVal.toLocaleString()} (MAX)`
      : `${varietyVal.toLocaleString()} / ${vt.next_req || 2}`;
    $("#bdLiveGameHours").textContent = g.live_api_ok
      ? `${gameHoursVal.toLocaleString(undefined, { maximumFractionDigits: 1 })}h · Tier ${gt.current_tier || 0}`
      : `${gameHoursVal.toFixed(1)}h (Offline)`;
    $("#bdLiveStreamHours").textContent = s.live_api_ok
      ? `${streamHoursVal.toLocaleString(undefined, { maximumFractionDigits: 1 })}h · Tier ${st.current_tier || 0}`
      : `${streamHoursVal.toFixed(1)}h (Offline)`;
    $("#bdStreamState").textContent = s.stream_connected ? (s.science_ok ? "204 Active" : "Handshaking") : "Offline";
    $("#bdWatcherState").textContent = s.watcher?.stream_watching_media
      ? "Watching Rx"
      : (s.watcher?.running ? "Joining" : (s.has_viewer_token ? "Standby" : "Not Set"));

    $("#bdAppGames").textContent = `${Number(g.games_claimed || 0).toLocaleString()} titles`;
    $("#bdAppGameHours").textContent = `${Number(g.hours_claimed || 0).toLocaleString(undefined, { maximumFractionDigits: 1 })}h`;
    $("#bdAppStreamHours").textContent = `${Number(s.total_stream_hours_claimed || 0).toFixed(1)}h (${s.total_stream_sessions || 0} sess)`;
    $("#bdDailyLeft").textContent = `${g.daily.titles_left_today} / ${g.daily.daily_title_cap} left`;

    const activeWorkers = (g.running ? 1 : 0) + (s.running ? 1 : 0) + (s.watcher?.running ? 1 : 0);
    if ($("#dashActiveWorkers")) $("#dashActiveWorkers").textContent = String(activeWorkers);
    const dailyCap = g.daily?.daily_hours_cap || 24.0;
    const dailyHrs = Number(g.daily?.hours_today || 0);
    const dailyPct = Math.min(100, Math.round((dailyHrs / dailyCap) * 100));
    if ($("#dashDailyUsedPct")) $("#dashDailyUsedPct").textContent = `${dailyPct}%`;
    $("#dashDailyBarFill").style.width = `${dailyPct}%`;
    $("#dashQuotaSummary").textContent = `${dailyHrs.toFixed(2)} / ${dailyCap}h`;

    const rgEl = $("#dashPulseRateGuard");
    const scEl = $("#dashPulseScience");
    const stEl = $("#dashPulseStream");
    if (rl.global_paused && Number(rl.pause_remaining_sec || 0) > 0) {
      rgEl.textContent = `Rate Guard: Wait ${Math.ceil(rl.pause_remaining_sec)}s`;
      rgEl.className = "t-pill warn";
    } else {
      rgEl.textContent = `Rate Guard: ${rl.active_buckets || 0} Buckets OK`;
      rgEl.className = "t-pill ok";
    }
    if (s.running) {
      scEl.textContent = s.science_ok ? "Science: 204 OK" : "Science: Syncing";
      scEl.className = s.science_ok ? "t-pill ok" : "t-pill warn";
      stEl.textContent = s.stream_connected ? `Stream v8: Live (${s.viewers || 0})` : "Stream v8: Connecting";
      stEl.className = s.stream_connected ? "t-pill ok" : "t-pill warn";
    } else if (g.running) {
      scEl.textContent = `Science: ${g.mode === "variety" ? "Variety" : "Game Time"}`;
      scEl.className = "t-pill ok";
      stEl.textContent = "Stream v8: Idle";
      stEl.className = "t-pill";
    } else {
      scEl.textContent = "Science: Ready";
      scEl.className = "t-pill";
      stEl.textContent = "Stream v8: Idle";
      stEl.className = "t-pill";
    }
    if (rl.global_paused && Number(rl.pause_remaining_sec || 0) > 0) {
      $("#dashBreakdownPill").textContent = `RATE GUARD · ${Math.ceil(rl.pause_remaining_sec)}s`;
    } else if (activeWorkers > 0) {
      $("#dashBreakdownPill").textContent = "LIVE";
    } else if (hasLive) {
      $("#dashBreakdownPill").textContent = "LIVE PROFILE";
    } else {
      $("#dashBreakdownPill").textContent = "READY";
    }

    if (g.catalog_count > 0) {
      $("#dashCatalogCount").textContent = g.catalog_count.toLocaleString() + " Titles";
    }
    const caps = [
      s.has_crypto ? "AESGCM" : "NO-CRYPTO",
      s.has_dave ? "DAVE-MLS" : "NO-DAVE",
      s.has_ffmpeg ? "FFMPEG" : "SILENCE-ONLY",
    ];
    $("#dashHeroCaps").textContent = caps.join(" · ");

    drawSparkline();
  }

  function drawSparkline() {
    const canvas = $("#dashSparkCanvas");
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    const wrap = canvas.parentElement;
    const w = (wrap ? wrap.clientWidth - 16 : canvas.clientWidth) || 380;
    const h = (wrap ? wrap.clientHeight - 12 : canvas.clientHeight) || 120;
    if (canvas.width !== w) canvas.width = w;
    if (canvas.height !== h) canvas.height = h;
    ctx.clearRect(0, 0, w, h);

    ctx.strokeStyle = "rgba(255, 255, 255, 0.04)";
    ctx.lineWidth = 1;
    [0.25, 0.5, 0.75].forEach((f) => {
      const gy = Math.round(h * f) + 0.5;
      ctx.beginPath();
      ctx.moveTo(0, gy);
      ctx.lineTo(w, gy);
      ctx.stroke();
    });

    const pts = state.sparkPoints;
    const maxV = Math.max(8, ...pts);
    const step = w / Math.max(1, pts.length - 1);

    const grad = ctx.createLinearGradient(0, 0, 0, h);
    grad.addColorStop(0, "rgba(74, 222, 128, 0.38)");
    grad.addColorStop(1, "rgba(74, 222, 128, 0.0)");

    ctx.beginPath();
    pts.forEach((val, idx) => {
      const x = idx * step;
      const y = h - 8 - ((val / maxV) * (h - 18));
      if (idx === 0) ctx.moveTo(x, y);
      else ctx.lineTo(x, y);
    });
    ctx.strokeStyle = "#4ade80";
    ctx.lineWidth = 2.2;
    ctx.stroke();

    ctx.lineTo(w, h);
    ctx.lineTo(0, h);
    ctx.closePath();
    ctx.fillStyle = grad;
    ctx.fill();
  }

  /* Games Studio */
  function renderTierStrip(el, summary) {
    if (!el || !summary) return;
    el.innerHTML = summary.tiers.map((t) => {
      const cls = t.unlocked ? "unlocked" : (t.is_next ? "next" : "");
      return `<div class="tier-chip ${cls}" title="Tier ${t.tier}: ${t.name} (${t.req}${t.unit})">
        <img src="${assetUrl(t.asset)}" alt="${escapeHtml(t.name)}" />
        <span>${t.req}${t.unit === "h" ? "h" : ""}</span>
      </div>`;
    }).join("");
  }

  function renderGamesStudio() {
    const g = state.games;
    if (!g) return;
    const gt = g.live_game_time_tier || g.game_time_tier;
    const vt = g.live_game_variety_tier || g.game_variety_tier;
    const liveSuffix = g.live_api_ok ? " (LIVE API)" : " (APP)";

    $("#gamesTimeCurrentImg").src = assetUrl(gt.current_asset);
    $("#gamesTimeTitle").textContent = `Tier ${gt.current_tier} · ${gt.current_name}${liveSuffix}`;
    $("#gamesTimeMeta").textContent = gt.next_name === "MAX"
      ? `${Number(gt.value).toLocaleString()}h total · Maximum Eternal Tier Unlocked`
      : `${Number(gt.value).toLocaleString()}h / ${gt.next_req}h to ${gt.next_name}`;
    $("#gamesTimeBar").style.width = `${gt.percent}%`;
    $("#gamesTimePct").textContent = `${gt.percent}%`;
    renderTierStrip($("#gamesTimeStrip"), gt);

    $("#gamesVarietyCurrentImg").src = assetUrl(vt.current_asset);
    $("#gamesVarietyTitle").textContent = `Tier ${vt.current_tier} · ${vt.current_name}${liveSuffix}`;
    $("#gamesVarietyMeta").textContent = vt.next_name === "MAX"
      ? `${Number(vt.value).toLocaleString()} titles · Maximum Universalist Tier Unlocked`
      : `${Number(vt.value).toLocaleString()} / ${vt.next_req} games to ${vt.next_name}`;
    $("#gamesVarietyBar").style.width = `${vt.percent}%`;
    $("#gamesVarietyPct").textContent = `${vt.percent}%`;
    renderTierStrip($("#gamesVarietyStrip"), vt);

    const showCompleted = !g.running && state.gamesCompletionUntil > Date.now() && state.gamesCompletionSummary;
    $("#btnGamesStop").classList.toggle("hidden", !g.running);
    $("#gamesJobBanner").classList.toggle("hidden", !g.running && !showCompleted);
    const jobPill = $("#gamesJobBanner .pill-live");
    if (g.running) {
      state.gamesCompletionUntil = 0;
      if (jobPill) jobPill.textContent = "RUNNING";
      $("#gamesJobTitle").textContent = `${g.mode.toUpperCase()} · ${g.current_title || "Active"}`;
      $("#gamesJobSub").textContent = `${g.processed} / ${g.total}`;
      const jp = g.total > 0 ? Math.round((g.processed / g.total) * 100) : 0;
      $("#gamesJobBar").style.width = `${jp}%`;
    } else if (showCompleted) {
      if (jobPill) jobPill.textContent = "COMPLETED";
      $("#gamesJobTitle").textContent = state.gamesCompletionSummary.title;
      $("#gamesJobSub").textContent = state.gamesCompletionSummary.sub;
      $("#gamesJobBar").style.width = "100%";
    }

    $("#dailyResetDate").textContent = g.daily.date;
    $("#dailyMeterLabel").textContent = `${g.daily.titles_today} / ${g.daily.daily_title_cap} titles · ${g.daily.hours_today.toFixed(2)} / ${g.daily.daily_hours_cap}h`;
    const dp = Math.min(100, Math.round((g.daily.hours_today / g.daily.daily_hours_cap) * 100));
    $("#dailyMeterFill").style.width = `${dp}%`;

    const procsBox = $("#standinProcsBox");
    if (g.standins && g.standins.length) {
      $("#standinIpcLabel").textContent = g.discord_ipc_ready ? "DISCORD DESKTOP CONNECTED" : "DISCORD IPC WAITING";
      procsBox.innerHTML = g.standins.map((p) => `
        <div class="proc-row">
          <div>
            <strong>${escapeHtml(p.name)}</strong>
            <div class="cat-exe">${escapeHtml(p.exe)} · PID ${p.pid || "?"}</div>
          </div>
          <span class="pill-live">${p.alive ? "RUNNING · " + fmtHms(g.standin_elapsed_sec) : "STOPPED"}</span>
        </div>
      `).join("");
    } else {
      $("#standinIpcLabel").textContent = "IPC IDLE";
      procsBox.innerHTML = `<div class="empty-note">No stand-in processes running.</div>`;
    }
  }

  $$(".seg-tab").forEach((tab) => {
    tab.addEventListener("click", () => {
      $$(".seg-tab").forEach((t) => t.classList.toggle("active", t === tab));
      $$(".gtab-panel").forEach((p) => p.classList.toggle("active", p.id === `gtab-${tab.dataset.gtab}`));
    });
  });

  async function loadSchedule() {
    try {
      const res = await api("/api/games/schedule");
      const s = res.schedule;
      $("#schedStatusBadge").textContent = s.schedule_installed ? "INSTALLED" : "NOT SCHEDULED";
      $("#schedDetailsBox").textContent = s.schedule_details || "No active daily schedule configured.";
    } catch { }
  }

  let catalogTimer = null;
  async function searchCatalog() {
    const q = $("#standinSearchInput").value.trim();
    const res = await api(`/api/games/catalog?q=${encodeURIComponent(q)}&limit=50`);
    state.catalogResults = res.titles || [];
    const box = $("#standinCatalogList");
    if (!state.catalogResults.length) {
      box.innerHTML = `<div class="empty-note">No matching detectable games found.</div>`;
      return;
    }
    box.innerHTML = state.catalogResults.map((t) => {
      const sel = state.standinSelected.has(t.id) ? "selected" : "";
      return `<div class="cat-item ${sel}" data-gid="${escapeHtml(t.id)}">
        <span>${escapeHtml(t.name)}</span>
        <span class="cat-exe">${escapeHtml(t.executable)}</span>
      </div>`;
    }).join("");
    $$(".cat-item").forEach((row) => {
      row.addEventListener("click", () => {
        const gid = row.dataset.gid;
        const item = state.catalogResults.find((x) => x.id === gid);
        if (!item) return;
        if (state.standinSelected.has(gid)) state.standinSelected.delete(gid);
        else state.standinSelected.set(gid, item);
        renderStandinSelected();
        searchCatalog();
      });
    });
  }

  function renderStandinSelected() {
    $("#standinSelectedCount").textContent = `${state.standinSelected.size} selected`;
    $("#standinSelectedChips").innerHTML = Array.from(state.standinSelected.values()).map((t) => `
      <span class="chip">${escapeHtml(t.name)} <button data-rm="${escapeHtml(t.id)}">x</button></span>
    `).join("");
    $$("[data-rm]").forEach((b) => {
      b.addEventListener("click", () => {
        state.standinSelected.delete(b.dataset.rm);
        renderStandinSelected();
        searchCatalog();
      });
    });
  }

  $("#standinSearchInput").addEventListener("input", () => {
    clearTimeout(catalogTimer);
    catalogTimer = setTimeout(searchCatalog, 180);
  });

  $("#btnStartDaily").addEventListener("click", async () => {
    const hpt = parseFloat($("#dailyHoursPerTitle").value || "0.5");
    const cnt = parseInt($("#dailyTitleCount").value || "0", 10);
    const res = await api("/api/games/daily/start", "POST", { hours_per_title: hpt, title_count: cnt });
    if (res.ok) toast("Started Daily 24h Game Time batch.");
    else toast(res.error || "Failed to start", true);
  });

  $("#btnInstallSched").addEventListener("click", async () => {
    const t = $("#schedTimeInput").value || "09:00";
    const res = await api("/api/games/schedule/install", "POST", { time: t });
    if (res.ok) {
      toast(`Daily task scheduled at ${t}`);
      loadSchedule();
    } else toast(res.error || "Failed to install schedule", true);
  });

  $("#btnRemoveSched").addEventListener("click", async () => {
    const res = await api("/api/games/schedule/remove", "POST", {});
    if (res.ok) {
      toast("Daily schedule removed");
      loadSchedule();
    } else toast(res.error || "Failed to remove schedule", true);
  });

  $("#btnStartStandins").addEventListener("click", async () => {
    const ids = Array.from(state.standinSelected.keys());
    const hrs = parseFloat($("#standinHoursInput").value || "1.0");
    const res = await api("/api/games/standins/start", "POST", { title_ids: ids, hours: hrs });
    if (res.ok) toast("Launched harmless stand-in executables.");
    else toast(res.error || "Failed to launch stand-ins", true);
  });

  $("#btnStartVariety").addEventListener("click", async () => {
    const count = parseInt($("#varietyCountInput").value || "25", 10);
    const hours = parseFloat($("#varietyHoursInput").value || "1");
    const shuffle = $("#varietyShuffleToggle").checked;
    const res = await api("/api/games/variety/start", "POST", { count, hours_per_game: hours, shuffle });
    if (res.ok) toast(`Started Game Variety batch (${count} titles).`);
    else toast(res.error || "Failed to start variety", true);
  });

  $("#btnGenFingerprint").addEventListener("click", async () => {
    const val = $("#gamesFingerprintInput").value.trim();
    const res = await api("/api/games/fingerprint", "POST", { value: val });
    if (res.ok) {
      $("#gamesFingerprintInput").value = res.fingerprint;
      toast("Executable fingerprint saved.");
    } else toast(res.error || "Failed to save fingerprint", true);
  });

  $("#btnGamesStop").addEventListener("click", async () => {
    await api("/api/games/stop", "POST", {});
    toast("Stopping active game pipeline...");
  });

  /* Streaming Studio */
  function renderStreamStudio() {
    const s = state.stream;
    if (!s) return;
    const st = s.live_streaming_tier || s.streaming_tier;
    const liveHrs = s.live_api_ok ? Number(st.value).toFixed(2) : Number(s.total_stream_hours_claimed || 0).toFixed(2);
    const liveSuffix = s.live_api_ok ? " (LIVE API)" : " (APP)";

    $("#streamCurrentImg").src = assetUrl(st.current_asset);
    $("#streamTierTitle").textContent = `Tier ${st.current_tier} · ${st.current_name}${liveSuffix}`;
    $("#streamTierMeta").textContent = st.next_name === "MAX"
      ? `${liveHrs}h total · Maximum Phenomenon Tier Unlocked`
      : `${liveHrs}h · Next: ${st.next_name} (${st.next_req}h)`;
    $("#streamTierBar").style.width = `${st.percent}%`;
    $("#streamTierPct").textContent = `${st.percent}%`;
    renderTierStrip($("#streamTierStrip"), st);

    $("#streamFullGallery").innerHTML = st.tiers.map((t) => `
      <div class="gallery-card ${t.unlocked ? "unlocked" : ""}">
        <img src="${assetUrl(t.asset)}" alt="${escapeHtml(t.name)}" />
        <div>
          <div class="gallery-name">Tier ${t.tier} · ${escapeHtml(t.name)}</div>
          <div class="gallery-req">${t.req.toLocaleString()} hours</div>
        </div>
      </div>
    `).join("");

    $("#btnStreamStart").classList.toggle("hidden", s.running);
    $("#btnStreamStop").classList.toggle("hidden", !s.running);
    $("#btnStreamRejoin").classList.toggle("hidden", !s.running);
    $("#streamLiveCorner").classList.toggle("hidden", !s.stream_connected);

    $("#streamMediaSourceLabel").textContent = s.video_file || "Opus Silence Fallback";
    if (s.preview_thumb) {
      $("#streamPreviewImg").src = s.preview_thumb;
      $("#streamPreviewImg").classList.remove("hidden");
      $("#streamPreviewPlaceholder").classList.add("hidden");
    } else {
      $("#streamPreviewImg").classList.add("hidden");
      $("#streamPreviewPlaceholder").classList.remove("hidden");
    }

    $("#nodeGateway").classList.toggle("on", Boolean(s.gateway_ready));
    const gwSub = s.gateway_ready ? `UID ${s.gateway_user_id || "ok"}` : "op 41 + op 2";
    $("#nodeGatewaySub").textContent = gwSub;
    $("#nodeGatewaySub").title = gwSub;

    $("#nodeVoice").classList.toggle("on", Boolean(s.voice_connected));
    const vcSub = s.voice_connected ? (s.voice_endpoint || "UDP Connected") : "op 4 flags: 2";
    $("#nodeVoiceSub").textContent = vcSub;
    $("#nodeVoiceSub").title = vcSub;

    $("#nodeStreamRtc").classList.toggle("on", Boolean(s.stream_connected && s.stream_msid));
    const rtcSub = (s.stream_connected && s.stream_msid)
      ? (s.dave_ready ? `DAVE v${s.dave_protocol_version} Active` : `MSID ${s.stream_msid.slice(0, 8)}...`)
      : (s.running && s.voice_connected ? "Handshaking RTC..." : "DAVE MLS + H.264");
    $("#nodeStreamRtcSub").textContent = rtcSub;
    $("#nodeStreamRtcSub").title = s.stream_msid ? `MSID ${s.stream_msid}` : rtcSub;

    $("#nodeScience").classList.toggle("on", Boolean(s.science_ok));
    const sciSub = s.science_ok
      ? "HTTP 204 Accepted"
      : (!s.stream_msid && s.running ? "Wait Stream RTC" : `Status ${s.science_status || "Pending"}`);
    $("#nodeScienceSub").textContent = sciSub;
    $("#nodeScienceSub").title = sciSub;

    const w = s.watcher || {};
    $("#nodeWatcher").classList.toggle("on", Boolean(w.stream_watching_media));
    const wtSub = w.stream_watching_media
      ? `${w.username || "Alt"} Watching Rx`
      : (w.voice_ready ? "Voice v8 Joined" : (s.has_viewer_token ? "Alt Standby" : "No Alt Token"));
    $("#nodeWatcherSub").textContent = wtSub;
    $("#nodeWatcherSub").title = wtSub;

    $("#streamCycleTimerMeta").textContent = s.stream_connected
      ? `CYCLE: ${fmtHms(s.cycle_elapsed_seconds)} / 10:00:00 (REMAINING ${fmtHms(s.cycle_remaining_seconds)})`
      : "CYCLE CAP: 10h 00m (AUTO FLUSH)";

    $("#stCountedTime").textContent = fmtHms(s.counted_stream_seconds);
    $("#stWallTime").textContent = fmtHms(s.wall_elapsed_seconds);
    $("#stViewerCount").textContent = String(s.viewers || 0);
    $("#stPixelDemand").textContent = String(s.sfu_pixel_demand || 0);

    $("#stStreamKey").textContent = s.stream_key || "—";
    $("#stRegion").textContent = s.stream_region ? `${s.stream_region} (RTC ${s.rtc_channel_id || "-"})` : "—";
    $("#stVoiceMsid").textContent = s.voice_msid || "—";
    $("#stStreamMsid").textContent = s.stream_msid || "—";
    $("#stDaveState").textContent = s.dave_protocol_version ? `v${s.dave_protocol_version} · ${s.dave_ready ? "Ratchet Ready" : "Negotiating"} · Sci:${s.dave_telemetry_sent ? "Sent" : "Wait"}` : "—";
    $("#stScienceStatus").textContent = s.science_ok
      ? "204 OK (Server Tracking)"
      : (s.running ? (s.science_status ? `HTTP ${s.science_status} (retrying)` : (s.stream_msid ? "Sending /science..." : "Waiting for Stream RTC")) : "Idle");

    const c = s.consent || {};
    if (c.checked) {
      $("#stConsentState").textContent = `Personalization: ${c.personalization ? "ON" : "OFF"} · Usage: ${c.usage_statistics ? "ON" : "OFF"}`;
      $("#btnGrantConsent").classList.toggle("hidden", Boolean(c.personalization && c.usage_statistics));
    }
    $("#stBadgeBaseline").textContent = s.badge_baseline_hours !== null && s.badge_baseline_hours !== undefined
      ? `${Number(s.badge_baseline_hours).toFixed(2)}h (badge_id 19)`
      : "—";

    $("#watcherStatePill").textContent = w.stream_watching_media ? "RX LIVE" : (w.running ? "CONNECTING" : "STANDBY");
    $("#wtAccount").textContent = w.username ? `${w.username} (${w.user_id})` : (s.has_viewer_token ? "Ready to Launch" : "Not configured in Settings");
    $("#wtVoiceState").textContent = w.voice_ready ? `Ready (DAVE: ${w.voice_dave_ready ? "ON" : "WAIT"})` : "—";
    $("#wtStreamState").textContent = w.stream_watching_media ? `Receiving (DAVE: ${w.stream_dave_ready ? "ON" : "WAIT"})` : "—";
    $("#wtStrategy").textContent = `#${w.strategy_idx || 0}`;

    const allViewers = Array.from(new Set([...(s.channel_members || []), ...(s.stream_viewer_ids || []), ...(w.user_id ? [w.user_id] : [])]));
    $("#stViewerIdsBox").innerHTML = allViewers.length
      ? allViewers.map((uid) => `<span class="chip">${escapeHtml(uid)}</span>`).join("")
      : `<span class="empty-chip">None detected yet</span>`;

    if (s.guild_id && (s.running || !state.selectedGuildId)) {
      state.selectedGuildId = String(s.guild_id);
      if (s.guild_name) state.selectedGuildName = String(s.guild_name);
    }
    if (s.channel_id && (s.running || !state.selectedChannelId)) {
      state.selectedChannelId = String(s.channel_id);
    }
    if (!$("#streamGuildInput").value && s.guild_id) $("#streamGuildInput").value = s.guild_id;
    if (!$("#streamChannelInput").value && s.channel_id) $("#streamChannelInput").value = s.channel_id;
    if (s.running && s.guild_id) $("#streamGuildInput").value = s.guild_id;
    if (s.running && s.channel_id) $("#streamChannelInput").value = s.channel_id;

    const exp = s.explorer || {};
    state.vcTimerBaseSec = Number(s.voice_elapsed_seconds ?? exp.voice_elapsed_seconds ?? 0);
    state.vcTimerAnchorMs = Date.now();

    if (state.view === "stream" && state.overview?.auth_summary?.has_token && state.selectedGuildId) {
      if (!state.guilds.length && !state.explorerSyncInFlight) {
        fetchGuilds(false);
      } else if (state.channelsGuildId !== state.selectedGuildId && !state.explorerSyncInFlight) {
        selectGuild(state.selectedGuildId, state.selectedGuildName || "Selected Server", false);
      }
    }
    renderGuildList();
    renderChannelList();
    updateExplorerSyncBadge();
  }

  function formatDiscordTimer(sec) {
    const s = Math.max(0, Math.floor(sec || 0));
    const h = Math.floor(s / 3600);
    const m = Math.floor((s % 3600) / 60);
    const r = s % 60;
    if (h > 0) return `${h}:${String(m).padStart(2, "0")}:${String(r).padStart(2, "0")}`;
    return `${String(m).padStart(2, "0")}:${String(r).padStart(2, "0")}`;
  }

  function liveVcSeconds() {
    const s = state.stream;
    if (!s || !s.running || (!s.voice_connected && !s.stream_connected)) return 0;
    const extra = state.vcTimerAnchorMs ? Math.max(0, (Date.now() - state.vcTimerAnchorMs) / 1000) : 0;
    return Math.max(0, state.vcTimerBaseSec + extra);
  }

  function updateExplorerSyncBadge() {
    const badge = $("#explorerSyncBadge");
    if (!badge) return;
    const s = state.stream || {};
    const rl = s.rate_limiter || {};
    if (rl.global_paused && Number(rl.pause_remaining_sec || 0) > 0) {
      badge.textContent = `RATE GUARD · WAIT ${Math.ceil(rl.pause_remaining_sec)}s`;
      badge.className = "sync-badge warn";
      return;
    }
    const isConn = Boolean(s.running && (s.voice_connected || s.stream_connected));
    badge.className = isConn ? "sync-badge live" : "sync-badge";
    if (state.explorerSyncInFlight) {
      badge.textContent = isConn ? "LIVE · SYNCING..." : "SYNCING...";
      return;
    }
    badge.textContent = isConn
      ? `LIVE WS + ${state.explorerCountdown}s`
      : `AUTO · ${state.explorerCountdown}s`;
  }

  async function fetchGuilds(notify = false) {
    if (!state.guilds.length) {
      $("#guildListBox").innerHTML = `<div class="empty-note">Refreshing servers...</div>`;
    }
    const res = await api(notify ? "/api/stream/guilds?force=1" : "/api/stream/guilds");
    if (!res.ok) {
      if (!state.guilds.length) {
        $("#guildListBox").innerHTML = `<div class="empty-note">${escapeHtml(res.error || "Failed")}</div>`;
      }
      if (notify) toast(res.error || "Failed to refresh servers", true);
      return;
    }
    state.guilds = res.guilds || [];
    if (!state.selectedGuildId && state.stream?.guild_id) {
      state.selectedGuildId = String(state.stream.guild_id);
    }
    renderGuildList();
    if (state.selectedGuildId) {
      const stillThere = state.guilds.find((g) => g.id === state.selectedGuildId);
      if (stillThere) {
        selectGuild(stillThere.id, stillThere.name, notify);
      } else if (state.selectedGuildId) {
        selectGuild(state.selectedGuildId, state.selectedGuildName || state.selectedGuildId, notify);
      }
    }
    if (notify) toast(`Refreshed ${state.guilds.length} server(s).`);
  }

  async function refreshExplorerSafe(force = false) {
    if (state.explorerSyncInFlight) return;
    if (!state.overview?.auth_summary?.has_token) return;
    state.explorerSyncInFlight = true;
    updateExplorerSyncBadge();
    try {
      const gid = state.selectedGuildId || state.stream?.guild_id || "";
      const cid = state.selectedChannelId || state.stream?.channel_id || "";
      const url = `/api/stream/explorer/refresh?guild_id=${encodeURIComponent(gid)}&channel_id=${encodeURIComponent(cid)}${force ? "&force=1" : ""}`;
      const res = await api(url);
      if (res.ok) {
        if (Array.isArray(res.guilds) && res.guilds.length) {
          state.guilds = res.guilds;
        }
        if (gid && Array.isArray(res.channels)) {
          state.channels = res.channels;
          state.channelsGuildId = gid;
        }
        if (state.stream) {
          if (res.explorer) state.stream.explorer = res.explorer;
          if (res.rate_limiter) state.stream.rate_limiter = res.rate_limiter;
        }
        renderGuildList();
        renderChannelList();
      }
    } catch (err) {
      console.error("explorer refresh error:", err);
    } finally {
      state.explorerSyncInFlight = false;
      state.explorerCountdown = EXPLORER_REFRESH_SEC;
      updateExplorerSyncBadge();
    }
  }

  function renderGuildList() {
    const q = ($("#guildFilterInput").value || "").trim().toLowerCase();
    const s = state.stream || {};
    const isConn = Boolean(s.running && (s.voice_connected || s.stream_connected));
    const connGid = isConn ? String(s.guild_id || "") : "";
    let list = state.guilds.filter((g) => !q || g.name.toLowerCase().includes(q) || g.id.includes(q));
    if (state.selectedGuildId) {
      const selIdx = list.findIndex((g) => g.id === state.selectedGuildId);
      if (selIdx > 0) {
        const picked = list[selIdx];
        list = [picked, ...list.slice(0, selIdx), ...list.slice(selIdx + 1)];
      }
    }
    const box = $("#guildListBox");
    if (!state.guilds.length) return;
    if (!list.length) {
      box.innerHTML = `<div class="empty-note">No servers match filter.</div>`;
      return;
    }
    box.innerHTML = list.map((g) => {
      const av = g.icon_url
        ? `<img src="${escapeHtml(g.icon_url)}" class="guild-av" alt="" />`
        : `<div class="guild-fallback">${escapeHtml(g.name.slice(0, 2).toUpperCase())}</div>`;
      const isSelected = g.id === state.selectedGuildId;
      const isLiveGuild = Boolean(connGid && g.id === connGid);
      const cls = isLiveGuild ? "connected" : (isSelected ? "active" : "");
      const dot = isLiveGuild ? `<span class="guild-live-dot" title="Connected Voice Session"></span>` : "";
      return `<div class="exp-item ${cls}" data-gid="${escapeHtml(g.id)}" data-gname="${escapeHtml(g.name)}">${av}<span class="guild-name-txt">${escapeHtml(g.name)}</span>${dot}</div>`;
    }).join("");
    $$("#guildListBox .exp-item").forEach((el) => {
      el.addEventListener("click", () => selectGuild(el.dataset.gid, el.dataset.gname, true));
    });
  }

  async function selectGuild(gid, gname, forceFetch = false) {
    state.selectedGuildId = gid;
    const matchGuild = state.guilds.find((g) => g.id === gid);
    const resolvedName = gname || matchGuild?.name || state.selectedGuildName || gid;
    state.selectedGuildName = resolvedName;
    $("#streamGuildInput").value = gid;
    $("#selectedGuildHeader").textContent = `VOICE CHANNELS · ${resolvedName.toUpperCase()}`;
    renderGuildList();
    if (state.channelsGuildId !== gid) {
      $("#channelListBox").innerHTML = `<div class="empty-note">Loading voice channels...</div>`;
    }
    const res = await api(`/api/stream/channels?guild_id=${encodeURIComponent(gid)}${forceFetch ? "&force=1" : ""}`);
    if (!res.ok) {
      $("#channelListBox").innerHTML = `<div class="empty-note">${escapeHtml(res.error || "Failed")}</div>`;
      return;
    }
    state.channels = res.channels || [];
    state.channelsGuildId = gid;
    renderChannelList();
  }

  function renderVcUserRow(u) {
    const av = escapeHtml(u.avatar_url || "/assets/username.png");
    const clanHtml = u.clan_tag
      ? `<span class="vc-clan-pill">${u.clan_badge_url ? `<img src="${escapeHtml(u.clan_badge_url)}" alt="" />` : ""}${escapeHtml(u.clan_tag)}</span>`
      : "";
    const roleTag = u.is_self
      ? `<span class="vc-role-tag">YOU</span>`
      : (u.is_alt_watcher ? `<span class="vc-role-tag">ALT</span>` : "");
    const actHtml = u.activity_text
      ? `<div class="vc-user-act">${escapeHtml(u.activity_text)}</div>`
      : "";
    const liveHtml = u.self_stream ? `<span class="vc-live-pill">LIVE</span>` : "";
    const camHtml = u.self_video ? CAM_ON_SVG : "";
    const muteHtml = (u.mute || u.self_mute)
      ? `<span title="${u.mute ? "Server Muted" : "Muted"}" class="${u.mute ? "server" : ""}">${MIC_OFF_SVG.replace('class="vc-ic-status"', `class="vc-ic-status${u.mute ? " server" : ""}"`)}</span>`
      : "";
    const deafHtml = (u.deaf || u.self_deaf)
      ? `<span title="${u.deaf ? "Server Deafened" : "Deafened"}">${DEAF_OFF_SVG.replace('class="vc-ic-status"', `class="vc-ic-status${u.deaf ? " server" : ""}"`)}</span>`
      : "";
    const avCls = (!u.self_mute && !u.mute && u.is_self) || u.self_stream ? "vc-user-av speaking" : "vc-user-av";
    return `<div class="vc-user-row">
      <img class="${avCls}" src="${av}" alt="" onerror="this.src='/assets/username.png'" />
      <div class="vc-user-main">
        <div class="vc-user-name-row">
          <span class="vc-user-name">${escapeHtml(u.display_name || u.username || u.id)}</span>
          ${clanHtml}
          ${roleTag}
        </div>
        ${actHtml}
      </div>
      <div class="vc-user-icons">
        ${liveHtml}
        ${camHtml}
        ${muteHtml}
        ${deafHtml}
      </div>
    </div>`;
  }

  function renderChannelList() {
    const box = $("#channelListBox");
    const s = state.stream || {};
    const exp = s.explorer || {};
    const isConn = Boolean(s.running && (s.voice_connected || s.stream_connected));
    const connGuild = String(s.guild_id || "");
    const connCid = isConn && connGuild === state.selectedGuildId ? String(s.channel_id || "") : "";
    const activeCid = connCid || state.selectedChannelId || "";

    if (!state.channels.length) {
      if (connCid && s.channel_name) {
        const usersHtml = (exp.channel_users || []).map(renderVcUserRow).join("");
        box.innerHTML = `<div class="vc-channel-block connected">
          <div class="exp-item connected" data-cid="${escapeHtml(connCid)}">
            ${AUDIO_VC_SVG}
            <span class="ch-name">${escapeHtml(s.channel_name)}</span>
            <span class="vc-timer" id="vcConnectedTimer">${formatDiscordTimer(liveVcSeconds())}</span>
          </div>
          ${usersHtml ? `<div class="vc-users-tree">${usersHtml}</div>` : ""}
        </div>`;
      }
      return;
    }

    let ordered = [...state.channels];
    if (activeCid) {
      const idx = ordered.findIndex((c) => c.id === activeCid);
      if (idx > 0) {
        ordered = [ordered[idx], ...ordered.slice(0, idx), ...ordered.slice(idx + 1)];
      }
    }
    const counts = exp.channel_counts || {};
    const vcUsers = Array.isArray(exp.channel_users) ? exp.channel_users : [];
    const showUsersForCid = isConn && connGuild === state.selectedGuildId ? connCid : (exp.guild_id === state.selectedGuildId ? String(exp.channel_id || "") : "");

    box.innerHTML = ordered.map((c) => {
      const isSelected = c.id === activeCid;
      const isLiveChan = Boolean(connCid && c.id === connCid);
      const vcIcon = c.type === "stage" ? STAGE_VC_SVG : AUDIO_VC_SVG;
      const count = Number(counts[c.id] || 0);
      const rightMeta = isLiveChan
        ? `<span class="vc-timer" id="vcConnectedTimer">${formatDiscordTimer(liveVcSeconds())}</span>`
        : (count > 0
          ? `<span class="vc-count-pill">${count} in VC</span>`
          : `<span class="ch-meta">${Math.round((c.bitrate || 64000) / 1000)}kbps</span>`);
      const showTree = isSelected && (c.id === showUsersForCid) && vcUsers.length > 0;
      const treeHtml = showTree
        ? `<div class="vc-users-tree">${vcUsers.map(renderVcUserRow).join("")}</div>`
        : "";
      const rowCls = isLiveChan ? "connected" : (isSelected ? "active" : "");
      return `<div class="vc-channel-block ${isLiveChan ? "connected" : ""}">
        <div class="exp-item ${rowCls}" data-cid="${escapeHtml(c.id)}">
          ${vcIcon}
          <span class="ch-name">${escapeHtml(c.name)}</span>
          ${rightMeta}
        </div>
        ${treeHtml}
      </div>`;
    }).join("");

    $$("#channelListBox .exp-item").forEach((el) => {
      el.addEventListener("click", () => {
        state.selectedChannelId = el.dataset.cid;
        $("#streamChannelInput").value = el.dataset.cid;
        renderChannelList();
      });
    });
  }

  $("#btnFetchGuilds").addEventListener("click", () => fetchGuilds(true));
  $("#guildFilterInput").addEventListener("input", renderGuildList);

  $("#btnStreamCheckConsent").addEventListener("click", async () => {
    const res = await api("/api/stream/consent/check", "POST", {});
    if (res.ok) {
      await loadOverview(false);
      toast("Verified Discord consent & Streaming badge baseline.");
    } else toast(res.error || "Check failed", true);
  });

  $("#btnGrantConsent").addEventListener("click", async () => {
    const res = await api("/api/stream/consent/grant", "POST", {});
    if (res.ok) {
      await loadOverview(false);
      toast("Enabled Personalization & Usage Statistics on Discord.");
    } else toast(res.error || "Failed", true);
  });

  $("#btnStreamStart").addEventListener("click", async () => {
    const gid = $("#streamGuildInput").value.trim();
    const rawCh = $("#streamChannelInput").value.trim();
    const match = rawCh.match(/(\d{17,20})\s*$/);
    const cid = match ? match[1] : rawCh;
    const res = await api("/api/stream/start", "POST", {
      guild_id: gid,
      channel_id: cid,
      guild_name: state.selectedGuildName,
    });
    if (res.ok) toast("Launching Go Live Voice v8 + Alt Watcher...");
    else toast(res.error || "Failed to start stream", true);
  });

  $("#btnStreamStop").addEventListener("click", async () => {
    await api("/api/stream/stop", "POST", {});
    toast("Flushing video_stream_ended & stopping stream...");
  });

  $("#btnStreamRejoin").addEventListener("click", async () => {
    await api("/api/stream/rejoin", "POST", {});
    toast("Triggered voice channel rejoin.");
  });

  /* Profile & Badges */
  async function runProfileInspect() {
    const uid = $("#profileUserIdInput").value.trim();
    const btn = $("#btnInspectProfile");
    btn.disabled = true;
    try {
      const rep = await api(`/api/profile?user_id=${encodeURIComponent(uid)}`);
      if (!rep.ok) {
        if (rep.token_invalid) { state.tokenInvalid = true; renderHeaderAndAuth(); }
        toast(rep.error || "Profile fetch failed", true);
        return;
      }
      state.tokenInvalid = false;
      $("#profileEmptyCard").classList.add("hidden");
      $("#profileResultWrap").classList.remove("hidden");

      const u = rep.user;
      const bannerEl = $("#pBannerEl");
      bannerEl.style.backgroundImage = u.banner_url ? `url("${u.banner_url}")` : "";
      $("#pAvatarImg").src = u.avatar_url || "/assets/username.png";
      $("#pGlobalName").textContent = u.global_name || u.username;
      $("#pUsername").textContent = `@${u.username}`;
      $("#pUserId").textContent = `ID: ${u.id}`;
      const legEl = $("#pLegacy");
      const metaBadges = [];
      if (u.legacy_username) metaBadges.push(`Legacy: ${u.legacy_username}`);
      if (u.clan_tag) metaBadges.push(`Tag: ${u.clan_tag}`);
      if (typeof u.mutual_friends_count === "number") metaBadges.push(`${u.mutual_friends_count} Mutual Friends`);
      if (typeof u.mutual_guilds_count === "number") metaBadges.push(`${u.mutual_guilds_count} Mutual Servers`);
      if (metaBadges.length) {
        legEl.textContent = metaBadges.join(" · ");
        legEl.classList.remove("hidden");
      } else {
        legEl.classList.add("hidden");
      }

      $("#pBadgesHeader").textContent = `EQUIPPED PROFILE BADGES (${rep.equipped_badges.length})`;
      $("#pEquippedGrid").innerHTML = rep.equipped_badges.length
        ? rep.equipped_badges.map((b) => `
          <div class="eq-badge">
            <img src="${assetUrl(b.asset)}" alt="${escapeHtml(b.id)}" />
            <div>
              <div class="eq-bid">${escapeHtml(b.id)}</div>
              <div class="eq-bdesc">${escapeHtml(b.description)}</div>
            </div>
          </div>
        `).join("")
        : `<div class="empty-note">No public badges equipped on profile.</div>`;

      const cards = [
        {
          title: "Account Longevity",
          asset: rep.longevity.asset,
          sub: `${rep.longevity.age_str} · Tier ${rep.longevity.tier} (${rep.longevity.tier_name})`,
          pct: rep.longevity.percent,
          footL: rep.longevity.created_str,
          footR: rep.longevity.next_name === "MAX" ? "10+ Years MAX" : `${rep.longevity.days_remaining}d to ${rep.longevity.next_name}`,
        },
        {
          title: `Nitro (${rep.nitro.label})`,
          asset: rep.nitro.asset,
          sub: rep.nitro.active ? `Tier ${rep.nitro.tier} · ${rep.nitro.tier_name}` : "Not subscribed",
          pct: rep.nitro.active ? rep.nitro.percent : 0,
          footL: rep.nitro.active ? `Since ${rep.nitro.since}` : "—",
          footR: rep.nitro.active ? `Next: ${rep.nitro.next_unlock}` : "—",
        },
        {
          title: "Server Booster",
          asset: rep.boost.asset,
          sub: rep.boost.active ? `Tier ${rep.boost.tier} · ${rep.boost.tier_name}` : "No active boosts",
          pct: rep.boost.active ? rep.boost.percent : 0,
          footL: rep.boost.active ? `Since ${rep.boost.since}` : "—",
          footR: rep.boost.active ? `Next: ${rep.boost.next_unlock}` : "—",
        },
        {
          title: `Game Variety ${rep.game_variety.live_from_api ? "(LIVE API)" : (rep.game_variety.inferred_from_badge ? "(TIER DETECTED)" : "")}`,
          asset: rep.game_variety.asset,
          sub: `${rep.game_variety.display_value || (rep.game_variety.value + " games")} · Tier ${rep.game_variety.tier} (${rep.game_variety.tier_name})`,
          pct: rep.game_variety.percent,
          footL: rep.game_variety.equipped ? "Equipped on profile" : "Not equipped",
          footR: rep.game_variety.next_name === "MAX" ? "MAX" : `Next: ${rep.game_variety.next_name} (${rep.game_variety.next_req})`,
        },
        {
          title: `Game Time ${rep.game_time.live_from_api ? "(LIVE API)" : (rep.game_time.inferred_from_badge ? "(TIER DETECTED)" : "")}`,
          asset: rep.game_time.asset,
          sub: `${rep.game_time.display_value || (rep.game_time.value + "h")} · Tier ${rep.game_time.tier} (${rep.game_time.tier_name})`,
          pct: rep.game_time.percent,
          footL: rep.game_time.equipped ? "Equipped on profile" : "Not equipped",
          footR: rep.game_time.next_name === "MAX" ? "MAX" : `Next: ${rep.game_time.next_name} (${rep.game_time.next_req}h)`,
        },
        {
          title: `Streaming ${rep.streaming.live_from_api ? "(LIVE API)" : (rep.streaming.inferred_from_badge ? "(TIER DETECTED)" : "")}`,
          asset: rep.streaming.asset,
          sub: `${rep.streaming.display_value || (rep.streaming.value + "h")} · Tier ${rep.streaming.tier} (${rep.streaming.tier_name})`,
          pct: rep.streaming.percent,
          footL: rep.streaming.equipped ? "Equipped on profile" : "Not equipped",
          footR: rep.streaming.next_name === "MAX" ? "MAX" : `Next: ${rep.streaming.next_name} (${rep.streaming.next_req}h)`,
        },
      ];

      $("#pProgressCards").innerHTML = cards.map((c) => `
        <div class="neuo-card p-prog-card">
          <div class="p-prog-top">
            <img src="${assetUrl(c.asset)}" alt="${escapeHtml(c.title)}" />
            <div>
              <div class="p-prog-title">${escapeHtml(c.title)}</div>
              <div class="p-prog-sub">${escapeHtml(c.sub)}</div>
            </div>
          </div>
          <div class="tier-progress-wrap" style="margin:2px 0">
            <div class="progress-rail"><div class="progress-fill" style="width:${c.pct}%"></div></div>
            <span class="pct-label">${c.pct}%</span>
          </div>
          <div class="p-prog-foot"><span>${escapeHtml(c.footL)}</span><span>${escapeHtml(c.footR)}</span></div>
        </div>
      `).join("");

      $("#pBioBox").textContent = u.bio || "No bio set.";
      $("#pConnectedList").innerHTML = rep.connected_accounts.length
        ? rep.connected_accounts.map((a) => `
          <div class="conn-row">
            <span><strong>${escapeHtml(a.type)}</strong> · ${escapeHtml(a.name)}</span>
            <span class="pill-live">${a.verified ? "VERIFIED" : "UNVERIFIED"}</span>
          </div>
        `).join("")
        : `<div class="empty-note">No connected accounts shown.</div>`;
    } finally {
      btn.disabled = false;
    }
  }

  $("#btnInspectProfile").addEventListener("click", runProfileInspect);
  $("#btnShowMyProfile").addEventListener("click", showMyProfile);
  $("#btnShowMyProfileTop").addEventListener("click", showMyProfile);

  /* Badge Studio (Complete Library, Tiers, Rarity & Sync) */
  state.bsViewMode = "list";
  state.bsSort = "recommended";
  state.bsGuideOpen = true;

  function claimStatusClass(status) {
    if (status === "app_automated") return "claim-auto";
    if (status === "claimable") return "claim-free";
    if (status === "paid") return "claim-paid";
    if (status === "limited_api") return "claim-api";
    if (status === "restricted") return "claim-restricted";
    return "claim-legacy";
  }

  async function loadBadgeStudio(force = false) {
    const btn = $("#btnBadgeStudioSync");
    if (btn && force) btn.disabled = true;

    const showSplash = state.view === "badges" && !state.badgeStudio && !state.bsIntroShown;
    const overlay = $("#bsLoadingOverlay");
    const barFill = $("#bsLoaderBarFill");
    let minDelayPromise = null;

    if (showSplash && overlay) {
      state.bsIntroShown = true;
      overlay.classList.remove("hidden", "fading");
      $("#view-badges").classList.add("bs-is-loading");
      if (barFill) {
        barFill.classList.remove("active");
        void barFill.offsetWidth;
        barFill.classList.add("active");
      }
      minDelayPromise = new Promise((resolve) => setTimeout(resolve, 2400));
    }

    try {
      const fetchPromise = api(force ? "/api/badge-studio?force=1" : "/api/badge-studio");
      const [data] = minDelayPromise
        ? await Promise.all([fetchPromise, minDelayPromise])
        : [await fetchPromise];
      if (!data.ok) {
        toast(data.error || "Failed to load Badge Studio", true);
        return;
      }
      state.badgeStudio = data;
      const ps0 = data.profile_sync || {};
      if (ps0.synced) state.tokenInvalid = false;
      else if (ps0.token_invalid) state.tokenInvalid = true;
      renderHeaderAndAuth();
      renderBadgeStudio();
      if (force) {
        const ps = data.profile_sync || {};
        if (ps.synced) {
          toast(`Synced ${ps.user?.username || "profile"}: ${ps.badges_availed}/${ps.total_user_badges} badges availed.`);
        } else if (ps.error) {
          toast(ps.error, true);
        } else {
          toast("Badge Studio catalog refreshed (configure a token to sync profile).");
        }
      }
    } finally {
      if (showSplash && overlay) {
        overlay.classList.add("fading");
        $("#view-badges").classList.remove("bs-is-loading");
        setTimeout(() => overlay.classList.add("hidden"), 360);
      }
      if (btn) btn.disabled = false;
    }
  }

  function renderBadgeSyncBanner() {
    const ps = state.badgeStudio?.profile_sync || {};
    const avEl = $("#bsSyncAvatar");
    const dotEl = $("#bsAvatarDot");
    const kickerEl = $("#bsSyncKicker");
    const headEl = $("#bsSyncHeadline");
    const subEl = $("#bsSyncSub");
    const goBtn = $("#btnBsGoSettings");
    const lsDot = $("#bsLsDot");
    const lsTxt = $("#bsLsText");

    if (ps.synced) {
      const u = ps.user || {};
      if (avEl) {
        avEl.src = u.avatar_url || "/assets/username.png";
        avEl.classList.remove("hidden");
      }
      if (dotEl) dotEl.classList.remove("hidden");
      if (kickerEl) kickerEl.textContent = `TOKEN SYNCED · @${u.username || "user"}`;
      if (headEl) {
        headEl.textContent = `${u.global_name || u.username || "Account"} has availed ${ps.badges_availed} of ${ps.total_user_badges} user badges and unlocked ${ps.tiers_unlocked} / ${ps.total_tiers} tiers`;
      }
      if (subEl) {
        const remClaim = Math.max(0, (ps.claimable_total || 0) - (ps.claimable_availed || 0));
        subEl.textContent = `${remClaim} still-claimable profile badge(s) left to unlock · Live API progression synced`;
      }
      if (goBtn) goBtn.classList.add("hidden");
      $("#bsStatAvailed").textContent = `${ps.badges_availed} / ${ps.total_user_badges}`;
      $("#bsStatTiers").textContent = `${ps.tiers_unlocked} / ${ps.total_tiers}`;
      $("#bsStatClaimable").textContent = `${ps.claimable_availed} / ${ps.claimable_total}`;
      if (lsDot) lsDot.classList.remove("warn");
      if (lsTxt) lsTxt.textContent = "Up to date";
    } else {
      if (avEl) avEl.classList.add("hidden");
      if (dotEl) dotEl.classList.add("hidden");
      if (kickerEl) {
        kickerEl.textContent = ps.token_invalid
          ? "TOKEN INVALID OR EXPIRED (401)"
          : (ps.has_token ? "SYNC PAUSED OR PENDING" : "NO TOKEN CONFIGURED");
      }
      if (headEl) {
        headEl.textContent = ps.token_invalid
          ? "Your Main Discord Token was rejected by Discord (HTTP 401)"
          : (ps.has_token
            ? (ps.error || "Token present. Click Live Sync to inspect live badges.")
            : "Explore the complete Discord badge encyclopedia, tiers, rarity & guides");
      }
      if (subEl) {
        subEl.textContent = ps.token_invalid
          ? "Open Configuration to paste a fresh Main Discord Token, then click Validate and Save."
          : "Add and validate a main Discord token in Configuration to see how many listed badges and tiers your profile has unlocked.";
      }
      if (goBtn) goBtn.classList.toggle("hidden", Boolean(ps.synced));
      const cat = state.badgeStudio?.catalog || [];
      const uCat = cat.filter((b) => b.category !== "bot_app");
      const totalTiers = uCat.reduce((acc, b) => acc + ((b.tiers && b.tiers.length) || 0), 0);
      const hsGroupIds = new Set(["hypesquad_house_1", "hypesquad_house_2", "hypesquad_house_3"]);
      const nonHsClaim = uCat.filter((b) => b.claimable && !hsGroupIds.has(b.id)).length;
      const claimCount = nonHsClaim + (uCat.some((b) => hsGroupIds.has(b.id) && b.claimable) ? 1 : 0);
      $("#bsStatAvailed").textContent = `0 / ${uCat.length}`;
      $("#bsStatTiers").textContent = `0 / ${totalTiers}`;
      $("#bsStatClaimable").textContent = `0 / ${claimCount}`;
      if (lsDot) lsDot.classList.add("warn");
      if (lsTxt) lsTxt.textContent = ps.token_invalid ? "Invalid (401)" : (ps.rate_limited ? "Rate Guard" : (ps.has_token ? "Pending" : "No token"));
    }
  }

  function updateRailCounts() {
    const d = state.badgeStudio || {};
    const cat = d.catalog || [];
    const counts = {
      all: cat.length,
      progression: cat.filter((b) => b.category === "progression").length,
      general: cat.filter((b) => b.category === "general").length,
      staff: cat.filter((b) => b.category === "staff").length,
      legacy: cat.filter((b) => b.category === "legacy").length,
      bot_app: cat.filter((b) => b.category === "bot_app").length,
      reference: (d.server_badges?.length || 0) + (d.special_flairs?.length || 0) + (d.hall_of_fame?.length || 0) + (d.guild_tags?.length || 0),
    };
    $$("[data-cnt]").forEach((el) => {
      const k = el.dataset.cnt;
      if (Object.prototype.hasOwnProperty.call(counts, k)) el.textContent = String(counts[k]);
    });
  }

  function renderBadgeReferenceView(q) {
    const d = state.badgeStudio || {};
    const wrap = $("#bsRefWorkspace");
    const matchText = (txt) => !q || String(txt || "").toLowerCase().includes(q);
    const srv = (d.server_badges || []).filter((x) => matchText(`${x.name} ${x.how}`));
    const flairs = (d.special_flairs || []).filter((x) => matchText(`${x.name} ${x.how}`));
    const hof = (d.hall_of_fame || []).filter((x) => matchText(`${x.name} ${x.era} ${x.note}`));
    const tags = (d.guild_tags || []).filter((x) => matchText(`${x.id} ${x.group}`));

    wrap.innerHTML = `
      <div class="bs-glass-panel">
        <div class="panel-head"><h3>Server Badges (${srv.length})</h3><span class="mono-meta">GUILD EMBLEMS</span></div>
        <div class="bs-ref-grid">
          ${srv.map((item) => `
            <div class="bs-ref-card">
              <img src="${assetUrl(item.asset)}" alt="${escapeHtml(item.name)}" />
              <div>
                <div class="bs-card-name">${escapeHtml(item.name)}</div>
                <div class="bs-pill-row" style="margin:4px 0;">
                  <span class="bs-pill ${item.obtainable ? "claim-free" : "claim-legacy"}">${item.obtainable ? "OBTAINABLE" : "RETIRED / RESTRICTED"}</span>
                </div>
                <div class="cat-exe">${escapeHtml(item.how)}</div>
              </div>
            </div>
          `).join("") || `<div class="empty-note">No matching server badges.</div>`}
        </div>
      </div>

      <div class="bs-glass-panel">
        <div class="panel-head"><h3>Special Message &amp; App Flairs (${flairs.length})</h3><span class="mono-meta">CHAT TAGS</span></div>
        <div class="bs-ref-grid">
          ${flairs.map((item) => `
            <div class="bs-ref-card">
              <img src="${assetUrl(item.asset)}" alt="${escapeHtml(item.name)}" />
              <div>
                <div class="bs-card-name">${escapeHtml(item.name)}</div>
                <div class="bs-pill-row" style="margin:4px 0;">
                  <span class="bs-pill ${item.obtainable ? "claim-free" : "claim-legacy"}">${item.obtainable ? "OBTAINABLE" : "RESERVED / RETIRED"}</span>
                </div>
                <div class="cat-exe">${escapeHtml(item.how)}</div>
              </div>
            </div>
          `).join("") || `<div class="empty-note">No matching flairs.</div>`}
        </div>
      </div>

      <div class="bs-glass-panel">
        <div class="panel-head"><h3>Hall of Fame &amp; Historical Art (${hof.length})</h3><span class="mono-meta">MEZOTV ARCHIVE</span></div>
        <div class="bs-ref-grid">
          ${hof.map((item) => `
            <div class="bs-ref-card">
              <img src="${assetUrl(item.asset)}" alt="${escapeHtml(item.name)}" />
              <div>
                <div class="bs-card-name">${escapeHtml(item.name)}</div>
                <div class="cat-exe">${escapeHtml(item.era)} · ${escapeHtml(item.note)}</div>
              </div>
            </div>
          `).join("") || `<div class="empty-note">No matching archive items.</div>`}
        </div>
      </div>

      <div class="bs-glass-panel">
        <div class="panel-head"><h3>Server Tag Icons (${tags.length})</h3><span class="mono-meta">GUILD PACKS &amp; LEGACY</span></div>
        <div class="bs-tags-grid">
          ${tags.map((t) => `
            <div class="bs-tag-tile" title="${escapeHtml(t.group)} (#${t.id})">
              <img src="${assetUrl(t.asset)}" alt="Tag ${t.id}" />
              <span>#${t.id}</span>
              <span>${escapeHtml(t.group.split(" ")[0])}</span>
            </div>
          `).join("") || `<div class="empty-note">No matching tag icons.</div>`}
        </div>
      </div>
    `;
  }

  function renderBadgeInspector(badge) {
    const panel = $("#bsDetailPanel");
    if (!panel || !badge) {
      if (panel) panel.innerHTML = `<div class="empty-note">Select a badge to inspect its tiers, rarity, and claim steps.</div>`;
      return;
    }
    const ps = state.badgeStudio?.profile_sync || {};
    const st = (ps.unlocked_map && ps.unlocked_map[badge.id]) || {};
    const iconPath = (st.unlocked && st.current_asset) ? st.current_asset : badge.asset;
    const tiers = badge.tiers || [];
    const unlockedTier = Number(st.current_tier || 0);
    const topBadgeLabel = ps.synced
      ? (st.unlocked ? "Availed" : (st.group_claimed ? "Switchable" : (badge.claimable ? "Claimable" : "Locked")))
      : badge.claim_status_label;
    const topBadgeCls = ps.synced
      ? (st.unlocked ? "availed" : (st.group_claimed ? "locked" : (badge.claimable ? "claimable" : "locked")))
      : "locked";

    const progPct = tiers.length
      ? (unlockedTier >= tiers.length ? 100 : Number(st.progress_pct || 0))
      : (st.unlocked ? 100 : 0);

    const progBlock = (ps.synced && (tiers.length || st.unlocked))
      ? `
        <div class="bs-det-box">
          <div class="spark-quota-row">
            <span style="font-size:12.5px;font-weight:700;color:#f8fafc;">Your Live Progress</span>
            <span class="mono-meta">${escapeHtml(st.value_display || "0")} · ${Math.round(progPct)}%</span>
          </div>
          <div class="bs-prog-rail">
            <div class="bs-prog-fill" style="width:${Math.min(100, Math.max(0, progPct))}%"></div>
          </div>
          <div class="cat-exe">${escapeHtml(st.next_display || (st.unlocked ? "Unlocked on your profile" : ""))}</div>
        </div>
      `
      : "";

    let tiersHtml = "";
    if (tiers.length) {
      tiersHtml = `
        <div>
          <div class="col-label" style="margin-bottom:8px;">ALL ${tiers.length} PROGRESSION TIERS</div>
          <div class="bs-tiers-grid">
            ${tiers.map((t) => {
        const isDone = ps.synced && unlockedTier >= t.tier;
        const isNext = ps.synced && unlockedTier > 0 && t.tier === unlockedTier + 1;
        const cls = isDone ? "done" : (isNext ? "next" : "");
        return `
                <div class="bs-tier-row ${cls}">
                  <img src="${assetUrl(t.asset)}" alt="${escapeHtml(t.name)}" />
                  <div>
                    <div class="bs-tier-row-name">T${t.tier} · ${escapeHtml(t.name)}</div>
                    <div class="bs-tier-row-req">${escapeHtml(t.req_label)}${isDone ? " · UNLOCKED" : (isNext ? " · NEXT" : "")}</div>
                  </div>
                </div>
              `;
      }).join("")}
          </div>
        </div>
      `;
    }

    const actionBtn = badge.app_action_view
      ? `<button class="btn-accent" id="btnBsQuickAction" data-target-view="${escapeHtml(badge.app_action_view)}">${escapeHtml(badge.app_action_label || "Open Studio")}</button>`
      : "";

    panel.innerHTML = `
      <div class="bs-det-hero">
        <div class="bs-det-hero-left">
          <div class="bs-det-icon">
            <img src="${assetUrl(iconPath)}" alt="${escapeHtml(badge.name)}" />
          </div>
          <div style="min-width:0;">
            <h3 style="font-size:18px;font-weight:800;color:#f8fafc;">${escapeHtml(badge.name)}</h3>
            <div class="cat-exe" style="margin-top:2px;">${escapeHtml(badge.category_label)} · ${escapeHtml(badge.flag)}</div>
          </div>
        </div>
        <span class="bs-status-chip ${topBadgeCls}">${escapeHtml(topBadgeLabel)}</span>
      </div>

      <p style="font-size:12.5px;color:var(--text-muted);line-height:1.5;margin:0;">${escapeHtml(badge.summary)}</p>

      <div class="bs-det-meta-grid">
        <div class="bs-det-box bs-det-stat-card">
          <div class="bs-det-mini-ic"><svg class="ic" viewBox="0 0 24 24"><path d="m12 2 9 4.5-9 4.5-9-4.5 9-4.5Z" /><path d="m3 12 9 4.5 9-4.5" /><path d="m3 17.5 9 4.5 9-4.5" /></svg></div>
          <div>
            <div class="b-k">Estimated Rarity</div>
            <div class="b-v" style="font-size:12px;">${escapeHtml(badge.rarity_pct)}</div>
            <div class="cat-exe" style="margin-top:2px;">${escapeHtml(badge.rarity_note || "")}</div>
          </div>
        </div>
        <div class="bs-det-box bs-det-stat-card">
          <div class="bs-det-mini-ic"><svg class="ic" viewBox="0 0 24 24"><polygon points="12 2 15 8.5 22 9.3 17 14 18.2 21 12 17.5 5.8 21 7 14 2 9.3 9 8.5 12 2" /></svg></div>
          <div>
            <div class="b-k">Classification &amp; Claimable</div>
            <div class="b-v" style="font-size:12px;">${escapeHtml(badge.rarity_tier)}</div>
            <div class="cat-exe" style="margin-top:2px;">${escapeHtml(badge.claim_status_label)} · ${tiers.length ? `${tiers.length} Tiers` : "Single"}</div>
          </div>
        </div>
      </div>

      ${progBlock}

      <div>
        <button class="bs-accordion-btn" id="btnBsToggleGuide" type="button">
          <span>How to Claim / Eligibility</span>
          <span>${state.bsGuideOpen ? "v" : ">"}</span>
        </button>
        <div class="bs-det-box bs-accordion-body ${state.bsGuideOpen ? "" : "hidden"}" id="bsGuideBody">
          <ol class="bs-guide-list">
            ${(badge.how_to_claim || []).map((step) => `<li>${escapeHtml(step)}</li>`).join("")}
          </ol>
        </div>
      </div>

      ${actionBtn}
      ${tiersHtml}
    `;

    const qBtn = $("#btnBsQuickAction");
    if (qBtn) qBtn.addEventListener("click", () => switchView(qBtn.dataset.targetView));
    const gBtn = $("#btnBsToggleGuide");
    if (gBtn) {
      gBtn.addEventListener("click", () => {
        state.bsGuideOpen = !state.bsGuideOpen;
        renderBadgeInspector(badge);
      });
    }
  }

  function formatChipForBadge(b, st, synced) {
    const tiers = b.tiers || [];
    const curT = Number(st.current_tier || 0);
    if (synced && st.unlocked) {
      const lbl = tiers.length ? `Availed · T${curT}/${tiers.length}` : "Availed";
      const cls = b.category === "progression" && b.id === "gifting" ? "availed-amber" : "availed";
      return { lbl, cls };
    }
    if (synced && st.group_claimed) return { lbl: "Switchable", cls: "locked" };
    if (b.claim_status === "app_automated") return { lbl: "App Automated", cls: "claimable" };
    if (b.claimable) return { lbl: b.claim_status === "paid" ? "Claimable (Paid)" : "Still Claimable", cls: "claimable" };
    return { lbl: synced ? "Locked · Legacy" : "Unclaimable", cls: "locked" };
  }

  function renderBadgeStudio() {
    if (!state.badgeStudio) return;
    renderBadgeSyncBanner();
    updateRailCounts();

    const q = state.bsQuery.trim().toLowerCase();
    const isRef = state.bsCategory === "reference";
    $("#bsMainWorkspace").classList.toggle("hidden", isRef);
    $("#bsRefWorkspace").classList.toggle("hidden", !isRef);

    if ($("#bsCatSelect")) $("#bsCatSelect").value = state.bsCategory;

    if (isRef) {
      renderBadgeReferenceView(q);
      return;
    }

    const ps = state.badgeStudio.profile_sync || {};
    const unlockedMap = ps.unlocked_map || {};
    let list = (state.badgeStudio.catalog || []).filter((b) => {
      if (state.bsCategory !== "all" && b.category !== state.bsCategory) return false;
      const st = unlockedMap[b.id] || {};
      if (state.bsStatus === "claimable" && (!b.claimable || st.group_claimed)) return false;
      if (state.bsStatus === "app_automated" && b.claim_status !== "app_automated") return false;
      if (state.bsStatus === "unlocked" && !st.unlocked) return false;
      if (state.bsStatus === "locked" && st.unlocked) return false;
      if (state.bsStatus === "legacy" && b.claim_status !== "legacy") return false;
      if (q) {
        const tierNames = (b.tiers || []).map((t) => `${t.name} ${t.req_label}`).join(" ");
        const hay = `${b.name} ${b.category_label} ${b.summary} ${b.rarity_tier} ${b.rarity_pct} ${b.flag} ${(b.how_to_claim || []).join(" ")} ${tierNames}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });

    if (state.bsSort === "unlocked_first") {
      list = [...list].sort((a, b) => Number(Boolean(unlockedMap[b.id]?.unlocked)) - Number(Boolean(unlockedMap[a.id]?.unlocked)));
    } else if (state.bsSort === "tiers_desc") {
      list = [...list].sort((a, b) => ((b.tiers?.length || 0) - (a.tiers?.length || 0)));
    } else if (state.bsSort === "name_asc") {
      list = [...list].sort((a, b) => a.name.localeCompare(b.name));
    }

    $("#bsFoundCount").textContent = `${list.length} Badge${list.length === 1 ? "" : "s"} Found`;

    const grid = $("#bsCardGrid");
    grid.classList.toggle("list-mode", state.bsViewMode === "list");
    grid.classList.toggle("grid-mode", state.bsViewMode === "grid");

    if (!list.length) {
      grid.innerHTML = `<div class="empty-note">No badges matched your active filter.</div>`;
      renderBadgeInspector(null);
      return;
    }

    const selected = list.find((b) => b.id === state.bsSelectedId) || list[0];
    state.bsSelectedId = selected.id;

    if (state.bsViewMode === "list") {
      grid.innerHTML = list.map((b) => {
        const st = unlockedMap[b.id] || {};
        const isUnlocked = Boolean(ps.synced && st.unlocked);
        const iconPath = (isUnlocked && st.current_asset) ? st.current_asset : b.asset;
        const chip = formatChipForBadge(b, st, ps.synced);
        return `
          <div class="bs-list-row ${b.id === selected.id ? "active" : ""}" data-bsid="${escapeHtml(b.id)}">
            <div class="bs-row-left">
              <div class="bs-icon-frame"><img src="${assetUrl(iconPath)}" alt="${escapeHtml(b.name)}" /></div>
              <div class="bs-card-title-wrap">
                <div class="bs-card-name">${escapeHtml(b.name)}</div>
                <div class="bs-card-cat">${escapeHtml(b.category_label)}</div>
              </div>
            </div>
            <span class="bs-status-chip ${chip.cls}">${escapeHtml(chip.lbl)}</span>
          </div>
        `;
      }).join("");
    } else {
      grid.innerHTML = list.map((b) => {
        const st = unlockedMap[b.id] || {};
        const tiers = b.tiers || [];
        const isUnlocked = Boolean(ps.synced && st.unlocked);
        const iconPath = (isUnlocked && st.current_asset) ? st.current_asset : b.asset;
        const chip = formatChipForBadge(b, st, ps.synced);
        return `
          <div class="bs-badge-card ${b.id === selected.id ? "active" : ""}" data-bsid="${escapeHtml(b.id)}">
            <div class="bs-card-top">
              <div class="bs-icon-frame"><img src="${assetUrl(iconPath)}" alt="${escapeHtml(b.name)}" /></div>
              <div class="bs-card-title-wrap">
                <div class="bs-card-name">${escapeHtml(b.name)}</div>
                <div class="bs-card-cat">${escapeHtml(b.category_label)}</div>
              </div>
            </div>
            <div class="bs-pill-row">
              <span class="bs-status-chip ${chip.cls}">${escapeHtml(chip.lbl)}</span>
              <span class="bs-pill">${tiers.length ? `${tiers.length} Tiers` : "Single"}</span>
            </div>
            <div class="bs-card-foot">
              <span>${escapeHtml(b.rarity_pct)}</span>
              <span>${ps.synced ? escapeHtml(st.value_display || "—") : (b.claimable ? "Claimable" : "Historic")}</span>
            </div>
          </div>
        `;
      }).join("");
    }

    $$("[data-bsid]").forEach((row) => {
      row.addEventListener("click", () => {
        state.bsSelectedId = row.dataset.bsid;
        const found = list.find((x) => x.id === state.bsSelectedId);
        $$("[data-bsid]").forEach((el) => el.classList.toggle("active", el === row));
        renderBadgeInspector(found);
      });
    });

    renderBadgeInspector(selected);
  }

  function setBsCategory(cat) {
    state.bsCategory = cat || "all";
    $$("#bsCatPills .bs-rail-item").forEach((b) => b.classList.toggle("active", b.dataset.bcat === state.bsCategory));
    if ($("#bsCatSelect")) $("#bsCatSelect").value = state.bsCategory;
    renderBadgeStudio();
  }

  $("#btnBadgeStudioSync").addEventListener("click", () => loadBadgeStudio(true));
  $("#btnBsGoSettings").addEventListener("click", () => switchView("settings"));
  $("#bsSearchInput").addEventListener("input", (e) => {
    state.bsQuery = e.target.value;
    renderBadgeStudio();
  });
  $("#bsCatSelect").addEventListener("change", (e) => setBsCategory(e.target.value));
  $("#bsSortSelect").addEventListener("change", (e) => {
    state.bsSort = e.target.value;
    renderBadgeStudio();
  });
  $("#btnBsViewList").addEventListener("click", () => {
    state.bsViewMode = "list";
    $("#btnBsViewList").classList.add("active");
    $("#btnBsViewGrid").classList.remove("active");
    renderBadgeStudio();
  });
  $("#btnBsViewGrid").addEventListener("click", () => {
    state.bsViewMode = "grid";
    $("#btnBsViewGrid").classList.add("active");
    $("#btnBsViewList").classList.remove("active");
    renderBadgeStudio();
  });
  $$("#bsCatPills .bs-rail-item").forEach((btn) => {
    btn.addEventListener("click", () => setBsCategory(btn.dataset.bcat));
  });
  $$("#bsStatusPills .bs-chk-row").forEach((btn) => {
    btn.addEventListener("click", () => {
      $$("#bsStatusPills .bs-chk-row").forEach((b) => b.classList.toggle("active", b === btn));
      state.bsStatus = btn.dataset.bstatus;
      renderBadgeStudio();
    });
  });

  /* HypeSquad Houses */
  const DEFAULT_HYPESQUAD_HOUSES = [
    {
      house_id: 1,
      badge_id: "hypesquad_house_1",
      name: "House of Bravery",
      short_name: "Bravery",
      asset: "/assets/hype-squad-bravery.svg",
      accent: "#9b84ec",
      tagline: "Courage, Boldness & Action",
      traits: ["Bold", "Fearless", "Action-First"],
      description:
        "The universe needs people to lead the charge when it gets dark. Bravery is home to bold, high-energy personalities who step up first, champion their communities, and never back down.",
    },
    {
      house_id: 2,
      badge_id: "hypesquad_house_2",
      name: "House of Brilliance",
      short_name: "Brilliance",
      asset: "/assets/hype-squad-brilliance.svg",
      accent: "#f47b67",
      tagline: "Wit, Discipline & Strategy",
      traits: ["Strategic", "Sharp", "Driven"],
      description:
        "Success takes patience, precision, and a sharp mind. Brilliance attracts natural problem-solvers and quick-witted strategists who inspire others through creativity and focus.",
    },
    {
      house_id: 3,
      badge_id: "hypesquad_house_3",
      name: "House of Balance",
      short_name: "Balance",
      asset: "/assets/hype-squad-balance.svg",
      accent: "#45ddc0",
      tagline: "Harmony, Empathy & Poise",
      traits: ["Calm", "Empathetic", "Steady"],
      description:
        "Even the loudest rooms need a steady anchor. Balance is made up of approachable, level-headed voices who bring people together, keep harmony intact, and adapt to any moment.",
    },
  ];

  async function loadHypeSquadStatus(force = false) {
    try {
      const res = await api(`/api/hypesquad/status?force=${force ? "1" : "0"}`);
      state.hypesquad = res;
      renderHypeSquadView();
    } catch (err) {
      toast(`HypeSquad sync failed: ${err.message}`, "error");
    }
  }

  function renderHypeSquadView() {
    const hs = state.hypesquad || {};
    const houses = (hs.houses && hs.houses.length) ? hs.houses : DEFAULT_HYPESQUAD_HOUSES;
    const activeId = hs.active_house_id ? Number(hs.active_house_id) : null;
    const activeHouse = houses.find((h) => h.house_id === activeId) || null;
    const hasToken = Boolean(hs.has_token);
    const tokenInvalid = Boolean(hs.token_invalid);
    const canAct = hasToken && !tokenInvalid;

    const avEl = $("#hsSyncAvatar");
    const fbEl = $("#hsFallbackIcon");
    const kickerEl = $("#hsBannerKicker");
    const titleEl = $("#hsBannerTitle");
    const subEl = $("#hsBannerSub");
    const goBtn = $("#btnHsGoSettings");
    const leaveBtn = $("#btnHsLeaveHouse");

    if (hs.synced && hs.user) {
      if (avEl) {
        avEl.src = hs.user.avatar_url || "/assets/username.png";
        avEl.classList.remove("hidden");
      }
      if (fbEl) fbEl.classList.add("hidden");
      if (kickerEl) kickerEl.textContent = `TOKEN SYNCED · @${hs.user.username || "user"}`;
      if (activeHouse) {
        if (titleEl) titleEl.textContent = `Already in ${activeHouse.name}`;
        if (subEl) subEl.textContent = `Your profile currently displays the HypeSquad ${activeHouse.short_name} badge. You can switch to another house below or leave at any time.`;
      } else {
        if (titleEl) titleEl.textContent = "No HypeSquad House claimed yet";
        if (subEl) subEl.textContent = "Choose any of the three HypeSquad Houses below to claim your badge instantly (no quiz required).";
      }
    } else if (tokenInvalid) {
      if (avEl) avEl.classList.add("hidden");
      if (fbEl) fbEl.classList.remove("hidden");
      if (kickerEl) kickerEl.textContent = "TOKEN INVALID OR EXPIRED (401)";
      if (titleEl) titleEl.textContent = "Main Discord Token expired or invalid. Update it in Configuration";
      if (subEl) subEl.textContent = "Discord rejected the saved token (HTTP 401). Paste a fresh token in Configuration to view or switch HypeSquad Houses.";
    } else if (hasToken) {
      if (avEl) avEl.classList.add("hidden");
      if (fbEl) fbEl.classList.remove("hidden");
      if (kickerEl) kickerEl.textContent = hs.rate_limited ? "RATE GUARD PAUSED" : "SYNC PENDING";
      if (titleEl) titleEl.textContent = hs.error || "Token present. Click Refresh Status or pick a House below";
      if (subEl) subEl.textContent = "Instant HypeSquad house assignment uses /api/v9/hypesquad/online via your configured token.";
    } else {
      if (avEl) avEl.classList.add("hidden");
      if (fbEl) fbEl.classList.remove("hidden");
      if (kickerEl) kickerEl.textContent = "NO TOKEN CONFIGURED";
      if (titleEl) titleEl.textContent = "Configure your main Discord token to claim a HypeSquad House";
      if (subEl) subEl.textContent = "Add and validate your token in Configuration, then return here to join Bravery, Brilliance, or Balance in one click.";
    }

    if (goBtn) goBtn.classList.toggle("hidden", canAct);
    if (leaveBtn) {
      leaveBtn.classList.toggle("hidden", !canAct || !activeHouse);
      leaveBtn.disabled = state.hsBusy;
    }

    const grid = $("#hsHousesGrid");
    if (!grid) return;
    grid.innerHTML = houses.map((h) => {
      const isCurrent = activeId === h.house_id;
      const glowRgba = h.house_id === 1
        ? "rgba(155, 132, 236, 0.28)"
        : (h.house_id === 2 ? "rgba(244, 123, 103, 0.28)" : "rgba(69, 221, 192, 0.28)");
      const pillLabel = isCurrent
        ? "CURRENT HOUSE"
        : (activeHouse ? "SWITCHABLE" : "CLAIMABLE");
      const pillCls = isCurrent ? "active" : (activeHouse ? "" : "ready");
      const btnText = isCurrent
        ? "ALREADY IN THIS HOUSE"
        : (activeHouse ? `SWITCH TO ${h.short_name.toUpperCase()}` : `JOIN ${h.short_name.toUpperCase()} & CLAIM`);
      const btnDisabled = (!canAct || isCurrent || state.hsBusy) ? "disabled" : "";
      const btnCls = isCurrent ? "btn-neuo hs-join-btn is-current" : "btn-primary hs-join-btn";

      return `
        <article class="hs-house-card ${isCurrent ? "is-active" : ""}" style="--hs-accent:${h.accent};--hs-glow:${glowRgba};">
          <div class="hs-card-head">
            <span class="hs-house-id-tag">HOUSE ID · 0${h.house_id}</span>
            <span class="hs-state-pill ${pillCls}">${pillLabel}</span>
          </div>
          <div class="hs-emblem-stage">
            <div class="hs-emblem-ring">
              <img src="${assetUrl(h.asset)}" alt="${escapeHtml(h.name)}" />
            </div>
            <div class="hs-house-name">${escapeHtml(h.name)}</div>
            <div class="hs-house-tagline">${escapeHtml(h.tagline)}</div>
          </div>
          <p class="hs-house-desc">${escapeHtml(h.description)}</p>
          <div class="hs-trait-row">
            ${(h.traits || []).map((t) => `<span class="hs-trait-pill">${escapeHtml(t)}</span>`).join("")}
          </div>
          <button class="${btnCls}" type="button" data-hs-join="${h.house_id}" ${btnDisabled}>
            ${escapeHtml(btnText)}
          </button>
        </article>
      `;
    }).join("");

    $$("[data-hs-join]").forEach((btn) => {
      btn.addEventListener("click", () => joinHypeSquadHouse(Number(btn.dataset.hsJoin)));
    });
  }

  async function joinHypeSquadHouse(houseId) {
    if (state.hsBusy || !houseId) return;
    state.hsBusy = true;
    renderHypeSquadView();
    try {
      const res = await api("/api/hypesquad/join", "POST", { house_id: houseId });
      if (!res.ok) {
        toast(res.error || "Failed to join HypeSquad house", "error");
        return;
      }
      state.hypesquad = res;
      toast(res.message || "HypeSquad House updated!", "success");
      renderHypeSquadView();
      if (state.badgeStudio) loadBadgeStudio(true);
    } catch (err) {
      toast(`HypeSquad request failed: ${err.message}`, "error");
    } finally {
      state.hsBusy = false;
      renderHypeSquadView();
    }
  }

  async function leaveHypeSquadHouse() {
    if (state.hsBusy) return;
    state.hsBusy = true;
    renderHypeSquadView();
    try {
      const res = await api("/api/hypesquad/leave", "POST", {});
      if (!res.ok) {
        toast(res.error || "Failed to leave HypeSquad house", "error");
        return;
      }
      state.hypesquad = res;
      toast(res.message || "Left HypeSquad House.", "success");
      renderHypeSquadView();
      if (state.badgeStudio) loadBadgeStudio(true);
    } catch (err) {
      toast(`HypeSquad leave failed: ${err.message}`, "error");
    } finally {
      state.hsBusy = false;
      renderHypeSquadView();
    }
  }

  $("#btnHsRefresh").addEventListener("click", () => loadHypeSquadStatus(true));
  $("#btnHsGoSettings").addEventListener("click", () => switchView("settings"));
  $("#btnHsLeaveHouse").addEventListener("click", leaveHypeSquadHouse);

  /* Orb Void */
  const DEFAULT_ORB_VOID_TIERS = [
    { index: 1, name: "Eclipse", slug: "eclipse", threshold: 1, colors: ["#809aa8"], asset: "/assets/orb-void/eclipse.svg" },
    { index: 2, name: "Meteorite", slug: "meteorite", threshold: 500, colors: ["#5e93ac"], asset: "/assets/orb-void/meteorite.svg" },
    { index: 3, name: "Comet", slug: "comet", threshold: 1000, colors: ["#2e82a8"], asset: "/assets/orb-void/comet.svg" },
    { index: 4, name: "Aurora", slug: "aurora", threshold: 5000, colors: ["#0886dc"], asset: "/assets/orb-void/aurora.svg" },
    { index: 5, name: "Protostar", slug: "protostar", threshold: 10000, colors: ["#10c0af"], asset: "/assets/orb-void/protostar.svg" },
    { index: 6, name: "Supergiant", slug: "supergiant", threshold: 30000, colors: ["#42b534"], asset: "/assets/orb-void/supergiant.svg" },
    { index: 7, name: "Nebula", slug: "nebula", threshold: 100000, colors: ["#926ef5", "#3fbe39"], asset: "/assets/orb-void/nebula.svg" },
    { index: 8, name: "Magnetar", slug: "magnetar", threshold: 200000, colors: ["#f225fe", "#4e3ffd"], asset: "/assets/orb-void/magnetar.svg" },
    { index: 9, name: "Supernova", slug: "supernova", threshold: 350000, colors: ["#fc378e", "#2c9bac", "#821fc3"], asset: "/assets/orb-void/supernova.svg" },
    { index: 10, name: "Quasar", slug: "quasar", threshold: 500000, colors: ["#fd7022", "#feb702", "#fc08d5"], asset: "/assets/orb-void/quasar.svg" },
  ];

  function ovFmt(num) {
    if (num === null || num === undefined || Number.isNaN(Number(num))) return "--";
    return Number(num).toLocaleString("en-US");
  }

  function ovGradientCss(colors) {
    const list = (Array.isArray(colors) && colors.length) ? colors : ["#10b981"];
    if (list.length === 1) return list[0];
    return `linear-gradient(90deg, ${list.join(", ")})`;
  }

  function ovSetSpinning(scope, active) {
    const btns = [];
    if (scope === "all") btns.push($("#btnOvSyncAll"), $("#btnOvRefreshBalance"), $("#btnOvRefreshBadge"), $("#btnOvMiniBal"), $("#btnOvMiniBadge"));
    else if (scope === "balance") btns.push($("#btnOvRefreshBalance"), $("#btnOvMiniBal"));
    else if (scope === "badge") btns.push($("#btnOvRefreshBadge"), $("#btnOvMiniBadge"));
    btns.forEach((b) => {
      if (!b) return;
      b.classList.toggle("is-spinning", active);
      b.disabled = active;
    });
  }

  function ovGetTypedAmount() {
    const el = $("#ovAmountInput");
    if (!el) return 0;
    const raw = String(el.value || "").trim();
    if (!raw || !/^\d+$/.test(raw)) return 0;
    const n = Number(raw);
    return Number.isSafeInteger(n) && n > 0 ? n : 0;
  }

  function ovSetAmount(val) {
    const el = $("#ovAmountInput");
    if (!el) return;
    el.value = val > 0 ? String(Math.floor(val)) : "";
    renderOrbVoidPreview();
  }

  async function loadOrbVoidStatus(force = false, scope = "all") {
    ovSetSpinning(scope, true);
    try {
      const res = await api(`/api/orb-void/status?force=${force ? "1" : "0"}&scope=${encodeURIComponent(scope)}`);
      state.orbVoid = res;
      renderOrbVoidView();
      if (force) {
        if (res.token_invalid) toast("Saved Discord token is invalid (HTTP 401).", "error");
        else if (scope === "balance") toast(res.balance_ok ? `Orb balance synced: ${ovFmt(res.balance)}` : (res.balance_error || "Failed to refresh balance."), res.balance_ok ? "success" : "error");
        else if (scope === "badge") toast(res.badge_ok ? `Void badge synced: ${ovFmt(res.thrown)} thrown` : (res.badge_error || "Failed to refresh badge."), res.badge_ok ? "success" : "error");
        else if (res.has_token) toast("Orb Void balance & badge progress synced.", "success");
      }
    } catch (err) {
      toast(`Orb Void sync failed: ${err.message}`, "error");
    } finally {
      ovSetSpinning(scope, false);
    }
  }

  function renderOrbVoidPreview() {
    const ov = state.orbVoid || {};
    const tiers = (ov.tiers && ov.tiers.length) ? ov.tiers : DEFAULT_ORB_VOID_TIERS;
    const hasToken = Boolean(ov.has_token);
    const tokenInvalid = Boolean(ov.token_invalid);
    const balance = (ov.balance !== null && ov.balance !== undefined) ? Number(ov.balance) : null;
    const thrown = Number(ov.thrown || 0);
    const typed = ovGetTypedAmount();

    const clearBtn = $("#btnOvClear");
    if (clearBtn) clearBtn.classList.toggle("hidden", !String($("#ovAmountInput")?.value || "").trim());

    const rawStr = String($("#ovAmountInput")?.value || "").trim();
    const msgEl = $("#ovValidationMsg");
    const throwBtn = $("#btnOvThrow");
    let valid = false;
    let msg = "";
    let msgType = "";

    if (!hasToken) {
      msg = "Set your main Discord token in Configuration to throw Orbs.";
      msgType = "warn";
    } else if (tokenInvalid) {
      msg = "Discord rejected the saved token (HTTP 401). Sign in again in Configuration.";
      msgType = "err";
    } else if (balance === 0 && rawStr) {
      msg = "Your Orb balance is 0. Earn Orbs in Discord before throwing.";
      msgType = "err";
    } else if (rawStr && !/^\d+$/.test(rawStr)) {
      msg = "Enter a positive whole number of Orbs.";
      msgType = "err";
    } else if (typed > 0 && balance !== null && typed > balance) {
      msg = `Exceeds your available balance of ${ovFmt(balance)} Orbs.`;
      msgType = "err";
    } else if (typed > 0) {
      valid = true;
      const proj = thrown + typed;
      const curTier = [...tiers].reverse().find((t) => thrown >= t.threshold) || null;
      const newTier = [...tiers].reverse().find((t) => proj >= t.threshold) || null;
      if (newTier && (!curTier || newTier.threshold > curTier.threshold)) {
        msg = `Ready: unlocks ${newTier.name} tier (${ovFmt(newTier.threshold)} Orbs).`;
        msgType = "ok";
      } else {
        msg = `Ready: adds ${ovFmt(typed)} Orbs toward your next Void tier.`;
        msgType = "ok";
      }
    }

    if (msgEl) {
      msgEl.textContent = msg;
      msgEl.className = `ov-validation-msg${msgType ? ` is-${msgType}` : ""}`;
    }
    if (throwBtn) throwBtn.disabled = !valid || state.ovBusy;

    // Outcome strip
    const balAfter = (balance !== null) ? Math.max(0, balance - typed) : null;
    const totalAfter = thrown + typed;
    const projTier = [...tiers].reverse().find((t) => totalAfter >= t.threshold) || null;
    if ($("#ovPrevBalAfter")) $("#ovPrevBalAfter").textContent = (hasToken && balance !== null) ? ovFmt(balAfter) : "--";
    if ($("#ovPrevThrownAfter")) $("#ovPrevThrownAfter").textContent = hasToken ? ovFmt(totalAfter) : "--";
    const ptEl = $("#ovPrevTierAfter");
    if (ptEl) {
      if (!hasToken) {
        ptEl.textContent = "--";
        ptEl.style.color = "";
      } else if (projTier) {
        ptEl.textContent = projTier.name;
        ptEl.style.color = projTier.colors[0] || "#34d399";
      } else {
        ptEl.textContent = "Unranked";
        ptEl.style.color = "var(--text-muted)";
      }
    }

    // Progress bar (total tiers unlocked out of 10 + live tier preview)
    const curTierObj = [...tiers].reverse().find((t) => thrown >= t.threshold) || null;
    const nextTierObj = tiers.find((t) => thrown < t.threshold) || tiers[tiers.length - 1];
    const unlockedBase = tiers.filter((t) => thrown >= t.threshold).length;
    const unlockedPreview = tiers.filter((t) => totalAfter >= t.threshold).length;
    const basePct = (unlockedBase / tiers.length) * 100;
    const prevPct = Math.max(basePct, (unlockedPreview / tiers.length) * 100);

    if ($("#ovProgFrom")) $("#ovProgFrom").textContent = curTierObj ? `${curTierObj.name} (Tier ${curTierObj.index}/10)` : "Unranked (0/10)";
    if ($("#ovProgTo")) $("#ovProgTo").textContent = tiers.find((t) => thrown < t.threshold) ? `${nextTierObj.name} (${ovFmt(nextTierObj.threshold)})` : "Quasar MAX";
    if ($("#ovProgPct")) $("#ovProgPct").textContent = `${Math.round(typed > 0 ? prevPct : basePct)}%`;

    const fillBase = $("#ovProgFillBase");
    const fillPrev = $("#ovProgFillPreview");
    if (fillBase) {
      fillBase.style.width = `${basePct}%`;
      fillBase.style.background = "";
    }
    if (fillPrev) {
      fillPrev.style.width = `${prevPct}%`;
      fillPrev.style.background = "";
    }

    const capEl = $("#ovProgCaption");
    if (capEl) {
      if (!hasToken) {
        capEl.textContent = "Configure your Discord token to load live Orb balance and Void badge progress.";
      } else if (!tiers.find((t) => thrown < t.threshold)) {
        capEl.textContent = `Maximum tier achieved: Quasar (${ovFmt(thrown)} Orbs thrown).`;
      } else {
        const rem = Math.max(0, nextTierObj.threshold - totalAfter);
        const earnShort = (balance !== null) ? Math.max(0, rem - Math.max(0, balance - typed)) : null;
        if (typed > 0 && rem === 0) {
          capEl.textContent = `Throwing ${ovFmt(typed)} Orbs completes ${nextTierObj.name}!`;
        } else if (typed > 0) {
          capEl.textContent = `After throwing ${ovFmt(typed)}, ${ovFmt(rem)} more to throw for ${nextTierObj.name}.`;
        } else if (earnShort !== null && earnShort > 0) {
          capEl.textContent = `${ovFmt(rem)} more to throw (${ovFmt(earnShort)} more to earn) for ${nextTierObj.name}.`;
        } else if (earnShort === 0) {
          capEl.textContent = `${ovFmt(rem)} more to throw (you have enough Orbs!) for ${nextTierObj.name}.`;
        } else {
          capEl.textContent = `${ovFmt(rem)} more Orbs to throw for ${nextTierObj.name}.`;
        }
      }
    }
  }

  function renderOrbVoidView() {
    const ov = state.orbVoid || {};
    const tiers = (ov.tiers && ov.tiers.length) ? ov.tiers : DEFAULT_ORB_VOID_TIERS;
    const hasToken = Boolean(ov.has_token);
    const tokenInvalid = Boolean(ov.token_invalid);
    const balance = (ov.balance !== null && ov.balance !== undefined) ? Number(ov.balance) : null;
    const thrown = Number(ov.thrown || 0);

    // Status pill
    const pill = $("#ovStatusPill");
    if (pill) {
      if (!hasToken) {
        pill.textContent = "NO TOKEN";
        pill.className = "ov-status-pill is-warn";
      } else if (tokenInvalid) {
        pill.textContent = "TOKEN INVALID";
        pill.className = "ov-status-pill is-err";
      } else if (ov.rollout_gated) {
        pill.textContent = "ROLLOUT GATED";
        pill.className = "ov-status-pill is-warn";
      } else if (ov.balance_ok && ov.badge_ok) {
        pill.textContent = "LIVE SYNCED";
        pill.className = "ov-status-pill is-ok";
      } else {
        pill.textContent = "PARTIAL SYNC";
        pill.className = "ov-status-pill is-warn";
      }
    }

    // Notice banner (hidden during normal live state for a clean UI)
    const banner = $("#ovNoticeBanner");
    const nTitle = $("#ovNoticeTitle");
    const nSub = $("#ovNoticeSub");
    const goSettings = $("#btnOvGoSettings");
    if (!hasToken) {
      if (banner) banner.className = "ov-banner is-info";
      if (nTitle) nTitle.textContent = "Configure your main Discord token to use Orb Void";
      if (nSub) nSub.textContent = "Sign in via Configuration -> Sign In with Discord (recommended) or save your token to check live balance and Void badge progress.";
      if (goSettings) goSettings.classList.remove("hidden");
    } else if (tokenInvalid) {
      if (banner) banner.className = "ov-banner is-err";
      if (nTitle) nTitle.textContent = "Discord rejected your saved token (HTTP 401)";
      if (nSub) nSub.textContent = "Your session token is expired or revoked. Sign in again inside Configuration to resume live syncing.";
      if (goSettings) goSettings.classList.remove("hidden");
    } else if (ov.rollout_gated) {
      if (banner) banner.className = "ov-banner is-warn";
      if (nTitle) nTitle.textContent = "Void badge rollout restriction detected";
      if (nSub) nSub.textContent = ov.rollout_note || "This feature is currently limited to select accounts by Discord.";
      if (goSettings) goSettings.classList.add("hidden");
    } else {
      if (banner) banner.className = "ov-banner hidden";
      if (goSettings) goSettings.classList.add("hidden");
    }

    // Top Hero Void Badge Track (Game Time Badge Track layout)
    const cur = ov.current_tier || null;
    const nxt = ov.next_tier || null;
    const trackMainImg = $("#ovTrackMainImg");
    if (trackMainImg) {
      trackMainImg.src = cur ? cur.asset : "/assets/orb-void/eclipse.svg";
      trackMainImg.classList.toggle("is-dim", !cur);
    }
    const trackTitle = $("#ovTrackTitle");
    if (trackTitle) {
      if (!hasToken) trackTitle.textContent = "Connect Account to Track Void Badge";
      else if (cur) trackTitle.textContent = `Tier ${cur.index} · ${cur.name} (LIVE API)`;
      else trackTitle.textContent = "Unranked · Eclipse Next (LIVE API)";
    }
    const trackSub = $("#ovTrackSub");
    if (trackSub) {
      if (!hasToken) trackSub.textContent = "Configure your Discord token to load live Void badge progress";
      else if (!nxt) trackSub.textContent = `${ovFmt(thrown)} Orbs thrown · Maximum Quasar Tier Unlocked`;
      else trackSub.textContent = `${ovFmt(thrown)} Orbs thrown · Next: ${nxt.name} (${ovFmt(nxt.needed)} more)`;
    }
    const trackChips = $("#ovTrackChips");
    if (trackChips) {
      const compactNum = (n) => (n >= 1000 ? `${n / 1000}K` : String(n));
      trackChips.innerHTML = tiers.map((t) => {
        const unlocked = Boolean(t.unlocked || (hasToken && thrown >= t.threshold));
        const isCurrent = Boolean(t.is_current);
        const needed = Math.max(0, t.threshold - thrown);
        const glow = (t.colors && t.colors[0]) ? t.colors[0] : "#10b981";
        return `
          <button class="ov-track-chip ${unlocked ? "is-unlocked" : ""} ${isCurrent ? "is-current" : ""}" type="button" data-ov-chip-need="${needed}" data-ov-chip-unlocked="${unlocked ? "1" : "0"}" style="--ov-glow:${escapeHtml(glow)};" title="${escapeHtml(t.name)} · ${ovFmt(t.threshold)} Orbs">
            <img src="${escapeHtml(t.asset)}" alt="${escapeHtml(t.name)}" class="ov-track-chip-img ${unlocked ? "" : "is-dim"}" />
            <span class="ov-track-chip-val mono">${compactNum(t.threshold)}</span>
          </button>
        `;
      }).join("");
      trackChips.querySelectorAll(".ov-track-chip").forEach((chip) => {
        chip.addEventListener("click", () => {
          if (chip.dataset.ovChipUnlocked === "1") return;
          const need = Number(chip.dataset.ovChipNeed || 0);
          if (need <= 0) return;
          ovSetAmount(need);
          toast(`Prefilled ${ovFmt(need)} Orbs.`, "info");
        });
      });
    }

    // KPIs
    if ($("#ovKpiBalance")) $("#ovKpiBalance").textContent = (hasToken && balance !== null) ? ovFmt(balance) : "--";
    if ($("#ovKpiBalanceMeta")) {
      if (!hasToken) $("#ovKpiBalanceMeta").textContent = "Waiting for token";
      else if (ov.balance_ok) $("#ovKpiBalanceMeta").textContent = "Live from /virtual-currency/balance";
      else $("#ovKpiBalanceMeta").textContent = ov.balance_error || "Could not read balance";
    }

    if ($("#ovKpiThrown")) $("#ovKpiThrown").textContent = hasToken ? ovFmt(thrown) : "--";
    if ($("#ovKpiThrownMeta")) {
      if (!hasToken) $("#ovKpiThrownMeta").textContent = "Waiting for token";
      else if (!ov.badge_ok) $("#ovKpiThrownMeta").textContent = ov.badge_error || "Could not read badge progress";
      else if (ov.badge_hidden) $("#ovKpiThrownMeta").textContent = "Badge hidden on profile (ID 23)";
      else if (ov.badge_found) $("#ovKpiThrownMeta").textContent = ov.badge_info_label || "Visible on profile (ID 23)";
      else $("#ovKpiThrownMeta").textContent = "Not unlocked yet (ID 23)";
    }

    if ($("#ovKpiCurrentChip")) $("#ovKpiCurrentChip").textContent = cur ? `TIER ${cur.index}/10` : "UNRANKED";
    if ($("#ovKpiCurrentName")) $("#ovKpiCurrentName").textContent = cur ? cur.name : "None yet";
    if ($("#ovKpiCurrentMeta")) $("#ovKpiCurrentMeta").textContent = cur ? `${ovFmt(cur.threshold)} Orb milestone` : "Throw 1 Orb for Eclipse";
    const curImg = $("#ovKpiCurrentImg");
    if (curImg) {
      curImg.src = cur ? cur.asset : "/assets/orb-void/eclipse.svg";
      curImg.classList.toggle("is-dim", !cur);
    }

    const best = ov.best_affordable_tier || cur || null;
    if ($("#ovKpiReachChip")) $("#ovKpiReachChip").textContent = ov.best_affordable_tier ? "UPGRADEABLE" : (cur ? "CURRENT" : "NEED ORBS");
    if ($("#ovKpiReachName")) $("#ovKpiReachName").textContent = hasToken ? (best ? best.name : "Unranked") : "--";
    if ($("#ovKpiReachMeta")) {
      if (!hasToken || balance === null) $("#ovKpiReachMeta").textContent = "Balance + Thrown combined";
      else if (ov.upcoming_tier) $("#ovKpiReachMeta").textContent = `${ovFmt(ov.upcoming_tier.shortfall)} more for ${ov.upcoming_tier.name}`;
      else $("#ovKpiReachMeta").textContent = "Enough for Quasar (MAX)";
    }
    const reachImg = $("#ovKpiReachImg");
    if (reachImg) {
      reachImg.src = best ? best.asset : "/assets/orb-void/eclipse.svg";
      reachImg.classList.toggle("is-dim", !best);
    }

    // Last sync timestamp
    if ($("#ovLastSync")) {
      if (hasToken && ov.synced_at) {
        const d = new Date(Number(ov.synced_at) * 1000);
        $("#ovLastSync").textContent = `Synced ${d.toLocaleTimeString([], { hour12: false })}`;
      } else {
        $("#ovLastSync").textContent = "Not synced";
      }
    }

    // Diagnostics
    const dBal = $("#ovDiagBalance");
    if (dBal) {
      if (!hasToken) dBal.innerHTML = `<span class="ov-dot"></span>No Token`;
      else if (ov.balance_ok) dBal.innerHTML = `<span class="ov-dot is-ok"></span>HTTP ${ov.balance_status || 200} OK`;
      else dBal.innerHTML = `<span class="ov-dot is-err"></span>HTTP ${ov.balance_status || "ERR"}`;
    }
    const dBadge = $("#ovDiagBadge");
    if (dBadge) {
      if (!hasToken) dBadge.innerHTML = `<span class="ov-dot"></span>No Token`;
      else if (ov.badge_ok) dBadge.innerHTML = `<span class="ov-dot is-ok"></span>HTTP ${ov.badge_status || 200} OK`;
      else dBadge.innerHTML = `<span class="ov-dot is-err"></span>HTTP ${ov.badge_status || "ERR"}`;
    }
    if ($("#ovDiagHidden")) {
      $("#ovDiagHidden").textContent = !hasToken ? "--" : (!ov.badge_found ? "Not unlocked" : (ov.badge_hidden ? "Hidden" : "Visible"));
    }
    if ($("#ovDiagSink")) $("#ovDiagSink").textContent = ov.sink_id || "1586948886608478208";

    // History
    const hist = Array.isArray(ov.history) ? ov.history : [];
    if ($("#ovHistoryCount")) $("#ovHistoryCount").textContent = String(hist.length);
    const hList = $("#ovHistoryList");
    if (hList) {
      if (!hist.length) {
        hList.innerHTML = `<div class="ov-history-empty">No Void transfers dispatched in this session yet.</div>`;
      } else {
        hList.innerHTML = hist.map((item) => `
          <div class="ov-hist-item ${item.ok ? "is-ok" : "is-err"}">
            <div class="ov-hist-top">
              <span class="mono ov-hist-amt">${ovFmt(item.amount)} Orbs</span>
              <span class="ov-hist-tag ${item.ok ? "is-ok" : "is-err"}">${item.ok ? `HTTP ${item.status}` : `HTTP ${item.status || "ERR"}`}</span>
            </div>
            <div class="ov-hist-msg">${escapeHtml(item.message || "")}</div>
            <div class="ov-hist-time mono">${escapeHtml(item.time || "")}</div>
          </div>
        `).join("");
      }
    }

    // 10-tier Roadmap Grid
    const unlockedCount = tiers.filter((t) => t.unlocked || thrown >= t.threshold).length;
    if ($("#ovTiersSummary")) $("#ovTiersSummary").textContent = `${unlockedCount} / 10 unlocked`;
    const grid = $("#ovTiersGrid");
    if (grid) {
      grid.innerHTML = tiers.map((t) => {
        const unlocked = Boolean(t.unlocked || (hasToken && thrown >= t.threshold));
        const isCurrent = Boolean(t.is_current);
        const needed = Math.max(0, t.threshold - thrown);
        const affordable = !unlocked && hasToken && balance !== null && balance >= needed;
        const glow = (t.colors && t.colors[0]) ? t.colors[0] : "#10b981";
        let stateLbl = "LOCKED";
        let stateCls = "is-locked";
        if (isCurrent) { stateLbl = "CURRENT"; stateCls = "is-current"; }
        else if (unlocked) { stateLbl = "UNLOCKED"; stateCls = "is-unlocked"; }
        else if (affordable) { stateLbl = "REACHABLE"; stateCls = "is-reach"; }
        const canFill = !unlocked && hasToken && balance !== null && balance > 0;
        return `
          <button class="ov-tier-card ${stateCls}" type="button" data-ov-tier-needed="${needed}" data-ov-tier-unlocked="${unlocked ? "1" : "0"}" style="--ov-glow:${escapeHtml(glow)};" ${canFill ? "" : "title='" + escapeHtml(t.name) + " (" + ovFmt(t.threshold) + " Orbs)'"}>
            <div class="ov-tier-top">
              <span class="ov-tier-idx mono">#${t.index}</span>
              <span class="ov-tier-pill ${stateCls}">${stateLbl}</span>
            </div>
            <div class="ov-tier-emblem">
              <div class="ov-tier-pedestal"></div>
              <img src="${escapeHtml(t.asset)}" alt="${escapeHtml(t.name)}" class="ov-tier-img ${unlocked ? "" : "is-dim"}" />
            </div>
            <div class="ov-tier-name">${escapeHtml(t.name)}</div>
            <div class="ov-tier-req mono">${ovFmt(t.threshold)} Orbs</div>
            <div class="ov-tier-sub">${unlocked ? "Milestone reached" : (affordable ? `Prefill ${ovFmt(needed)} Orbs` : `Need ${ovFmt(needed)} more`)}</div>
          </button>
        `;
      }).join("");

      grid.querySelectorAll(".ov-tier-card").forEach((card) => {
        card.addEventListener("click", () => {
          if (card.dataset.ovTierUnlocked === "1") return;
          const need = Number(card.dataset.ovTierNeeded || 0);
          if (need <= 0) return;
          const bal = (state.orbVoid?.balance !== null && state.orbVoid?.balance !== undefined) ? Number(state.orbVoid.balance) : null;
          if (bal !== null && need > bal) {
            ovSetAmount(need);
            toast(`Need ${ovFmt(need)} Orbs for that tier (you have ${ovFmt(bal)}).`, "info");
          } else {
            ovSetAmount(need);
            toast(`Prefilled ${ovFmt(need)} Orbs.`, "info");
          }
        });
      });
    }

    renderOrbVoidPreview();
  }

  function openOrbVoidModal() {
    const qty = ovGetTypedAmount();
    const ov = state.orbVoid || {};
    if (qty <= 0) return;
    state.ovPendingQty = qty;
    const balance = (ov.balance !== null && ov.balance !== undefined) ? Number(ov.balance) : null;
    const thrown = Number(ov.thrown || 0);
    const tiers = (ov.tiers && ov.tiers.length) ? ov.tiers : DEFAULT_ORB_VOID_TIERS;
    const projTier = [...tiers].reverse().find((t) => (thrown + qty) >= t.threshold) || null;
    if ($("#ovModalAmount")) $("#ovModalAmount").textContent = `${ovFmt(qty)} Orbs`;
    if ($("#ovModalBalAfter")) $("#ovModalBalAfter").textContent = balance !== null ? `${ovFmt(Math.max(0, balance - qty))} Orbs` : "--";
    if ($("#ovModalThrownAfter")) $("#ovModalThrownAfter").textContent = `${ovFmt(thrown + qty)} Orbs`;
    if ($("#ovModalTier")) $("#ovModalTier").textContent = projTier ? `${projTier.name} (${ovFmt(projTier.threshold)})` : "Unranked";
    $("#orbVoidModalBackdrop")?.classList.remove("hidden");
  }

  function closeOrbVoidModal() {
    state.ovPendingQty = 0;
    $("#orbVoidModalBackdrop")?.classList.add("hidden");
  }

  async function confirmOrbVoidThrow() {
    const qty = state.ovPendingQty;
    if (qty <= 0 || state.ovBusy) return;
    state.ovBusy = true;
    const cBtn = $("#btnOvModalConfirm");
    if (cBtn) { cBtn.disabled = true; cBtn.textContent = "Sending..."; }
    renderOrbVoidPreview();
    try {
      const res = await api("/api/orb-void/throw", "POST", { quantity: qty, confirm: true });
      if (res.ok) {
        state.orbVoid = res;
        ovSetAmount(0);
        toast(res.message || `Sent ${ovFmt(qty)} Orbs into the Void!`, "success");
      } else {
        if (state.orbVoid && Array.isArray(res.history)) state.orbVoid.history = res.history;
        if (res.rollout_gated && state.orbVoid) state.orbVoid.rollout_gated = true;
        if (res.token_invalid && state.orbVoid) state.orbVoid.token_invalid = true;
        toast(res.error || "Orb Void transfer failed.", "error");
      }
      renderOrbVoidView();
      closeOrbVoidModal();
    } catch (err) {
      toast(`Orb Void request failed: ${err.message}`, "error");
    } finally {
      state.ovBusy = false;
      if (cBtn) { cBtn.disabled = false; cBtn.textContent = "Confirm & Send"; }
      renderOrbVoidPreview();
    }
  }

  $("#btnOvRefreshBalance")?.addEventListener("click", () => loadOrbVoidStatus(true, "balance"));
  $("#btnOvMiniBal")?.addEventListener("click", () => loadOrbVoidStatus(true, "balance"));
  $("#btnOvRefreshBadge")?.addEventListener("click", () => loadOrbVoidStatus(true, "badge"));
  $("#btnOvMiniBadge")?.addEventListener("click", () => loadOrbVoidStatus(true, "badge"));
  $("#btnOvSyncAll")?.addEventListener("click", () => loadOrbVoidStatus(true, "all"));
  $("#btnOvGoSettings")?.addEventListener("click", () => switchView("settings"));
  $("#ovAmountInput")?.addEventListener("input", renderOrbVoidPreview);
  $("#btnOvClear")?.addEventListener("click", () => ovSetAmount(0));
  $("#btnOvThrow")?.addEventListener("click", openOrbVoidModal);
  $("#btnOvModalCancel")?.addEventListener("click", closeOrbVoidModal);
  $("#btnOvModalConfirm")?.addEventListener("click", confirmOrbVoidThrow);
  $("#orbVoidModalBackdrop")?.addEventListener("click", (e) => {
    if (e.target === $("#orbVoidModalBackdrop")) closeOrbVoidModal();
  });
  $$("[data-ov-preset]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const add = Number(btn.dataset.ovPreset || 0);
      const cur = ovGetTypedAmount();
      const bal = (state.orbVoid?.balance !== null && state.orbVoid?.balance !== undefined) ? Number(state.orbVoid.balance) : null;
      const nextVal = bal !== null ? Math.min(bal, cur + add) : (cur + add);
      ovSetAmount(nextVal > 0 ? nextVal : add);
    });
  });
  $("#btnOvPresetNext")?.addEventListener("click", () => {
    const ov = state.orbVoid || {};
    const nt = ov.next_tier;
    if (!nt) { toast("You have already reached Quasar (max tier)!", "info"); return; }
    ovSetAmount(nt.needed);
  });
  $("#btnOvPresetMax")?.addEventListener("click", () => {
    const bal = (state.orbVoid?.balance !== null && state.orbVoid?.balance !== undefined) ? Number(state.orbVoid.balance) : 0;
    if (bal <= 0) { toast("Your Orb balance is 0 or not synced yet.", "error"); return; }
    ovSetAmount(bal);
  });
  $("#btnOvCopySink")?.addEventListener("click", async () => {
    const val = $("#ovDiagSink")?.textContent?.trim() || "1586948886608478208";
    try {
      await navigator.clipboard.writeText(val);
      toast("Copied Void Sink ID.", "success");
    } catch {
      toast("Could not copy Sink ID.", "error");
    }
  });

  /* Quests (Discord Style) */
  function qTaskLabel(t) {
    switch (t) {
      case "WATCH_VIDEO": return "VIDEO";
      case "WATCH_VIDEO_ON_MOBILE": return "MOBILE VIDEO";
      case "PLAY_ON_DESKTOP": return "DESKTOP PLAY";
      case "STREAM_ON_DESKTOP": return "STREAM";
      case "PLAY_ACTIVITY": return "ACTIVITY";
      default: return t ? t.replaceAll("_", " ") : "QUEST";
    }
  }

  function qFmtDuration(sec) {
    const s = Math.max(0, Math.round(Number(sec || 0)));
    if (s >= 60) {
      const m = Math.floor(s / 60);
      const r = s % 60;
      return r > 0 ? `${m}m ${r}s` : `${m}m`;
    }
    return `${s}s`;
  }

  function qSyncPolling() {
    const active = Boolean(state.questsData?.active_job?.running);
    if (active && !state.qPollTimer) {
      state.qPollTimer = setInterval(() => {
        if (state.view === "quests" || state.questsData?.active_job?.running) {
          const isStandin = state.questsData?.active_job?.task_type === "PLAY_ON_DESKTOP";
          loadQuests(isStandin, true);
        }
      }, 10000);
    } else if (!active && state.qPollTimer) {
      clearInterval(state.qPollTimer);
      state.qPollTimer = null;
    }
  }

  async function loadQuests(force = false, silent = false) {
    const refBtn = $("#btnQRefresh");
    if (refBtn && !silent) {
      refBtn.classList.add("is-spinning");
      refBtn.disabled = true;
    }
    try {
      const res = await api(`/api/quests?force=${force ? "1" : "0"}`);
      state.questsData = res;
      renderQuestsView();
      qSyncPolling();
      if (force && !silent) {
        if (res.token_invalid) toast("Saved Discord token is invalid (HTTP 401).", "error");
        else if (res.ok && res.has_token) toast(`Synced ${res.counts?.total || 0} quests.`, "success");
        else if (!res.ok) toast(res.error || "Failed to load quests.", "error");
      }
    } catch (err) {
      if (!silent) toast(`Quests sync failed: ${err.message}`, "error");
    } finally {
      if (refBtn && !silent) {
        refBtn.classList.remove("is-spinning");
        refBtn.disabled = false;
      }
    }
  }

  function qFilteredList() {
    const all = Array.isArray(state.questsData?.quests) ? [...state.questsData.quests] : [];
    let list = all.filter((q) => {
      if (state.qTab === "available") return true;
      if (state.qTab === "enrolled") return q.enrolled && !q.claimed && !q.expired;
      if (state.qTab === "claimed") return q.claimed;
      return true;
    });

    if (state.qFilter === "orbs") list = list.filter((q) => Number(q.orb_amount || 0) > 0);
    else if (state.qFilter === "video") list = list.filter((q) => q.task_type === "WATCH_VIDEO" || q.task_type === "WATCH_VIDEO_ON_MOBILE");
    else if (state.qFilter === "play") list = list.filter((q) => q.task_type === "PLAY_ON_DESKTOP");
    else if (state.qFilter === "activity") list = list.filter((q) => q.task_type === "PLAY_ACTIVITY");
    else if (state.qFilter === "stream") list = list.filter((q) => q.task_type === "STREAM_ON_DESKTOP");

    const claimedRank = (x) => (x.claimed ? 1 : 0);
    if (state.qSort === "ending") {
      list.sort((a, b) => claimedRank(a) - claimedRank(b) || (a.expires_ts || 9e12) - (b.expires_ts || 9e12));
    } else if (state.qSort === "orbs") {
      list.sort((a, b) => claimedRank(a) - claimedRank(b) || (b.orb_amount || 0) - (a.orb_amount || 0));
    } else if (state.qSort === "shortest") {
      list.sort((a, b) => claimedRank(a) - claimedRank(b) || (a.target_seconds || 9e9) - (b.target_seconds || 9e9));
    } else {
      list.sort((a, b) => {
        const score = (x) => (x.claimed ? 0 : (x.completed ? 4 : x.enrolled ? 3 : x.orb_amount > 0 ? 2 : 1));
        return score(b) - score(a);
      });
    }
    return list;
  }

  function renderQuestsView() {
    const data = state.questsData || {};
    const hasToken = Boolean(data.has_token);
    const tokenInvalid = Boolean(data.token_invalid);
    const counts = data.counts || { available: 0, enrolled: 0, claimed: 0 };

    if ($("#qCountAvailable")) $("#qCountAvailable").textContent = String(counts.available || 0);
    if ($("#qCountEnrolled")) $("#qCountEnrolled").textContent = String(counts.enrolled || 0);
    if ($("#qCountClaimed")) $("#qCountClaimed").textContent = String(counts.claimed || 0);
    if ($("#qOrbBalance")) $("#qOrbBalance").textContent = (data.orb_balance !== null && data.orb_balance !== undefined) ? ovFmt(data.orb_balance) : "--";

    const titles = {
      available: "Available Quests",
      enrolled: "Active Quests",
      claimed: "Claimed Quests",
    };
    if ($("#qHeading")) $("#qHeading").textContent = titles[state.qTab] || "Available Quests";
    $$(".q-tab").forEach((t) => t.classList.toggle("active", t.dataset.qTab === state.qTab));

    // Notice banner
    const banner = $("#qNoticeBanner");
    const nTitle = $("#qNoticeTitle");
    const nSub = $("#qNoticeSub");
    const goSettings = $("#btnQGoSettings");
    if (!hasToken) {
      banner?.classList.remove("hidden");
      if (banner) banner.className = "ov-banner is-info";
      if (nTitle) nTitle.textContent = "Configure your Discord token to load Quests";
      if (nSub) nSub.textContent = "Sign in via Configuration -> Sign In with Discord (recommended) to inspect and complete active Quests.";
      goSettings?.classList.remove("hidden");
    } else if (tokenInvalid) {
      banner?.classList.remove("hidden");
      if (banner) banner.className = "ov-banner is-err";
      if (nTitle) nTitle.textContent = "Discord rejected your saved token (HTTP 401)";
      if (nSub) nSub.textContent = "Sign in again inside Configuration to resume syncing Discord Quests.";
      goSettings?.classList.remove("hidden");
    } else if (data.ok === false && data.error) {
      banner?.classList.remove("hidden");
      if (banner) banner.className = "ov-banner is-warn";
      if (nTitle) nTitle.textContent = "Could not load Quests";
      if (nSub) nSub.textContent = data.error;
      goSettings?.classList.add("hidden");
    } else {
      banner?.classList.add("hidden");
      goSettings?.classList.add("hidden");
    }

    // Active job banner (synced with live quest progress so header & card always match)
    const job = data.active_job;
    const jobBanner = $("#qActiveBanner");
    if (job && job.running) {
      jobBanner?.classList.remove("hidden");
      const matchedQ = (data.quests || []).find((x) => x.id === job.quest_id);
      const liveDone = Math.max(Number(job.progress || 0), Number(matchedQ?.progress_seconds || 0));
      const tgt = Math.max(1, Number(matchedQ?.target_seconds || job.target || 1));
      const pct = Math.max(0, Math.min(100, (liveDone / tgt) * 100));
      if ($("#qActiveTitle")) $("#qActiveTitle").textContent = `${job.quest_name} (${qTaskLabel(job.task_type)})`;
      if ($("#qActiveSub")) $("#qActiveSub").textContent = job.status_text || `Synced ${Math.round(liveDone)}/${tgt}s`;
      if ($("#qActiveFill")) $("#qActiveFill").style.width = `${pct}%`;
      if ($("#qActivePct")) $("#qActivePct").textContent = `${Math.round(pct)}%`;
    } else {
      jobBanner?.classList.add("hidden");
    }

    // Cards grid
    const grid = $("#qGrid");
    if (!grid) return;
    if (!hasToken || tokenInvalid) {
      grid.innerHTML = `<div class="q-empty">Connect your Discord account to browse active Quests and rewards.</div>`;
      return;
    }
    const list = qFilteredList();
    if (!list.length) {
      grid.innerHTML = `<div class="q-empty">No quests match the current tab and filter. Try switching filters or pressing Refresh.</div>`;
      return;
    }

    const activeId = job && job.running ? job.quest_id : "";
    grid.innerHTML = list.map((q) => {
      const isRunning = activeId === q.id;
      const done = isRunning ? Math.max(Number(job.progress || 0), Number(q.progress_seconds || 0)) : Number(q.progress_seconds || 0);
      const tgt = Math.max(0, Number(q.target_seconds || 0));
      const pct = tgt > 0 ? Math.max(0, Math.min(100, (done / tgt) * 100)) : (q.completed ? 100 : 0);

      const heroBg = q.hero_url
        ? `background-image: linear-gradient(180deg, rgba(8,10,14,0.12) 0%, rgba(11,13,18,0.92) 94%), url('${escapeHtml(q.hero_url)}');`
        : `background: linear-gradient(135deg, ${escapeHtml(q.primary_color || "#5865f2")}33 0%, #10141c 100%);`;

      let actionBtns = "";
      if (q.claimed) {
        actionBtns = `<button class="q-btn q-btn-done" type="button" disabled>Claimed</button>`;
      } else if (q.completed) {
        actionBtns = `<button class="q-btn q-btn-claim" type="button" data-q-claim="${escapeHtml(q.id)}">Claim Reward</button>`;
      } else if (isRunning) {
        actionBtns = `<button class="q-btn q-btn-stop" type="button" data-q-stop="1">Stop Finisher</button>`;
      } else if (!q.enrolled) {
        actionBtns = `
          <button class="q-btn q-btn-secondary" type="button" data-q-info="${escapeHtml(q.id)}">${qFmtDuration(tgt)}</button>
          <button class="q-btn q-btn-primary" type="button" data-q-enroll="${escapeHtml(q.id)}">Accept Quest</button>
        `;
      } else if (q.task_type === "WATCH_VIDEO" || q.task_type === "WATCH_VIDEO_ON_MOBILE") {
        actionBtns = `
          <button class="q-btn q-btn-secondary" type="button" disabled>${qFmtDuration(done)} / ${qFmtDuration(tgt)}</button>
          <button class="q-btn q-btn-primary" type="button" data-q-start="${escapeHtml(q.id)}">Finish Video</button>
        `;
      } else if (q.task_type === "PLAY_ON_DESKTOP") {
        actionBtns = `
          <button class="q-btn q-btn-secondary" type="button" disabled>${qFmtDuration(done)} / ${qFmtDuration(tgt)}</button>
          <button class="q-btn q-btn-primary" type="button" data-q-start="${escapeHtml(q.id)}">Launch Stand-In</button>
        `;
      } else if (q.task_type === "PLAY_ACTIVITY") {
        actionBtns = `
          <button class="q-btn q-btn-secondary" type="button" disabled>${qFmtDuration(done)} / ${qFmtDuration(tgt)}</button>
          <button class="q-btn q-btn-primary" type="button" data-q-start="${escapeHtml(q.id)}">Start Activity</button>
        `;
      } else {
        actionBtns = `
          <button class="q-btn q-btn-secondary" type="button" disabled>${qTaskLabel(q.task_type)}</button>
          <button class="q-btn q-btn-secondary" type="button" data-q-start="${escapeHtml(q.id)}">Guide</button>
        `;
      }

      const showBar = q.enrolled || q.completed || isRunning;
      const rwImg = q.reward_asset ? escapeHtml(q.reward_asset) : "/assets/orb.svg";
      return `
        <article class="q-card ${isRunning ? "is-running" : ""}">
          <div class="q-hero" style="${heroBg}">
            <div class="q-hero-top">
              <span class="q-type-pill">${escapeHtml(qTaskLabel(q.task_type))}</span>
              ${q.orb_amount > 0 ? `<span class="q-orb-tag mono"><img src="/assets/orb.svg" alt="" />${ovFmt(q.orb_amount)}</span>` : ""}
            </div>
            <div class="q-hero-brand">
              ${q.logo_url ? `<img src="${escapeHtml(q.logo_url)}" alt="${escapeHtml(q.game_title)}" class="q-logo-img" onerror="this.style.display='none'" />` : `<div class="q-logo-text">${escapeHtml(q.game_title)}</div>`}
            </div>
          </div>

          <div class="q-body">
            <div class="q-meta-row">
              <span class="q-publisher">Promoted by <span class="q-verified" aria-hidden="true"></span> ${escapeHtml(q.publisher)}</span>
              ${q.ends_label ? `<span class="q-ends mono">Ends ${escapeHtml(q.ends_label)}</span>` : ""}
            </div>

            <div class="q-reward-row">
              <div class="q-reward-icon-box">
                <img src="${rwImg}" alt="" onerror="this.src='/assets/orb.svg'" />
              </div>
              <div class="q-reward-copy">
                <div class="q-kicker">${escapeHtml(q.name)}</div>
                <div class="q-reward-title-row">
                  <span class="q-reward-title">${escapeHtml(q.reward_name)}</span>
                  ${q.nitro_bonus ? `<span class="q-nitro-pill mono" title="Nitro 1.2x Orb bonus (+20%)">1.2x</span>` : ""}
                </div>
                <div class="q-reward-desc">${escapeHtml(q.claimed && q.claimed_label ? `You claimed this reward on ${q.claimed_label}` : (q.subtitle || ""))}</div>
              </div>
            </div>

            ${showBar ? `
              <div class="q-prog-wrap">
                <div class="q-prog-track">
                  <div class="q-prog-fill" style="width:${pct}%"></div>
                </div>
                <span class="q-prog-txt mono">${Math.round(pct)}%</span>
              </div>
            ` : ""}

            <div class="q-actions">${actionBtns}</div>
          </div>
        </article>
      `;
    }).join("");

    function openQuestCaptcha(sitekey, rqdata, onSolved) {
      const qs = new URLSearchParams({ sitekey: sitekey || "", rqdata: rqdata || "" }).toString();
      const popup = window.open(`/captcha-widget?${qs}`, "dbs_quest_captcha", "width=460,height=580,menubar=no,toolbar=no,status=no");
      if (!popup) {
        toast("Popup blocked by browser. Allow popups to solve the Discord captcha.", "error");
        return;
      }
      const handler = (ev) => {
        if (ev.origin !== window.location.origin) return;
        if (ev.data && ev.data.type === "dbs_hcaptcha_done" && ev.data.token) {
          window.removeEventListener("message", handler);
          onSolved(ev.data.token);
        }
      };
      window.addEventListener("message", handler);
    }

    async function doEnroll(qid, btn, captchaKey = "", captchaRqtoken = "") {
      btn.disabled = true;
      btn.textContent = "Accepting...";
      try {
        const res = await api("/api/quests/enroll", "POST", {
          quest_id: qid,
          captcha_key: captchaKey,
          captcha_rqtoken: captchaRqtoken,
        });
        if (res.ok) {
          state.questsData = res;
          toast(res.message || "Quest accepted!", "success");
          renderQuestsView();
        } else if (res.captcha_required && res.captcha_sitekey) {
          toast("Complete the captcha popup to accept this quest.", "info");
          openQuestCaptcha(res.captcha_sitekey, res.captcha_rqdata, (token) => {
            doEnroll(qid, btn, token, res.captcha_rqtoken || "");
          });
          btn.disabled = false;
          btn.textContent = "Accept Quest";
        } else {
          toast(res.error || "Could not accept quest.", "error");
          btn.disabled = false;
          btn.textContent = "Accept Quest";
        }
      } catch (err) {
        toast(`Enroll failed: ${err.message}`, "error");
        btn.disabled = false;
        btn.textContent = "Accept Quest";
      }
    }

    async function doClaim(qid, btn, captchaKey = "", captchaRqtoken = "") {
      btn.disabled = true;
      btn.textContent = "Claiming...";
      try {
        const res = await api("/api/quests/claim", "POST", {
          quest_id: qid,
          captcha_key: captchaKey,
          captcha_rqtoken: captchaRqtoken,
        });
        if (res.ok) {
          state.questsData = res;
          toast(res.message || "Reward claimed!", "success");
          renderQuestsView();
        } else if (res.captcha_required && res.captcha_sitekey) {
          toast("Complete the captcha popup to claim this reward.", "info");
          openQuestCaptcha(res.captcha_sitekey, res.captcha_rqdata, (token) => {
            doClaim(qid, btn, token, res.captcha_rqtoken || "");
          });
          btn.disabled = false;
          btn.textContent = "Claim Reward";
        } else {
          toast(res.error || "Could not claim reward.", "info");
          btn.disabled = false;
          btn.textContent = "Claim Reward";
        }
      } catch (err) {
        toast(`Claim failed: ${err.message}`, "error");
        btn.disabled = false;
        btn.textContent = "Claim Reward";
      }
    }

    grid.querySelectorAll("[data-q-enroll]").forEach((btn) => {
      btn.addEventListener("click", () => doEnroll(btn.dataset.qEnroll, btn));
    });

    grid.querySelectorAll("[data-q-start]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const qid = btn.dataset.qStart;
        btn.disabled = true;
        try {
          const res = await api("/api/quests/start", "POST", {
            quest_id: qid,
            channel_id: state.selectedChannelId || "",
          });
          if (res.ok) {
            if (state.questsData) state.questsData.active_job = res.active_job;
            toast(res.message || "Quest finisher started!", "success");
            renderQuestsView();
            qSyncPolling();
          } else {
            toast(res.error || "Could not start quest.", res.manual_required ? "info" : "error");
            btn.disabled = false;
          }
        } catch (err) {
          toast(`Start failed: ${err.message}`, "error");
          btn.disabled = false;
        }
      });
    });

    grid.querySelectorAll("[data-q-stop]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        await api("/api/quests/stop", "POST", {});
        toast("Quest finisher stopped.", "info");
        loadQuests(true, true);
      });
    });

    grid.querySelectorAll("[data-q-claim]").forEach((btn) => {
      btn.addEventListener("click", () => doClaim(btn.dataset.qClaim, btn));
    });
  }

  $$(".q-tab").forEach((t) => {
    t.addEventListener("click", () => {
      state.qTab = t.dataset.qTab || "available";
      renderQuestsView();
    });
  });
  $("#qSortSelect")?.addEventListener("change", (e) => {
    state.qSort = e.target.value || "suggested";
    renderQuestsView();
  });
  $("#qFilterSelect")?.addEventListener("change", (e) => {
    state.qFilter = e.target.value || "all";
    renderQuestsView();
  });
  $("#btnQRefresh")?.addEventListener("click", () => loadQuests(true));
  $("#btnQGoOrbVoid")?.addEventListener("click", () => switchView("orb-void"));
  $("#btnQGoSettings")?.addEventListener("click", () => switchView("settings"));
  $("#btnQStopActive")?.addEventListener("click", async () => {
    await api("/api/quests/stop", "POST", {});
    toast("Stopped active quest runner.", "info");
    loadQuests(true, true);
  });

  /* Live Console */
  function renderLogLine(l) {
    return `<div class="log-line">
      <span class="log-ts">${escapeHtml(l.ts)}</span>
      <span class="log-tag ${escapeHtml(l.level)}">[${escapeHtml(l.level.toUpperCase())}]</span>
      <span class="log-msg">${escapeHtml(l.full)}</span>
    </div>`;
  }

  function renderLogs() {
    const mini = $("#dashConsoleBox");
    const full = $("#fullConsoleBox");
    if (mini) {
      mini.innerHTML = state.logs.slice(-60).map(renderLogLine).join("");
      mini.scrollTop = mini.scrollHeight;
    }
    if (full) {
      const q = state.logQuery.toLowerCase();
      const filtered = state.logs.filter((l) => {
        if (state.logCategory !== "all" && l.category !== state.logCategory) return false;
        if (q && !l.full.toLowerCase().includes(q)) return false;
        return true;
      });
      full.innerHTML = filtered.map(renderLogLine).join("");
      full.scrollTop = full.scrollHeight;
    }
  }

  $$("#consoleCatPills .pill-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      $$("#consoleCatPills .pill-btn").forEach((b) => b.classList.toggle("active", b === btn));
      state.logCategory = btn.dataset.cat;
      renderLogs();
    });
  });

  $("#consoleSearchInput").addEventListener("input", (e) => {
    state.logQuery = e.target.value;
    renderLogs();
  });

  async function clearAllLogs() {
    await api("/api/logs/clear", "POST", {});
    state.logs = [];
    renderLogs();
  }

  function copyAllLogs() {
    const txt = state.logs.map((l) => `${l.ts} [${l.level.toUpperCase()}] ${l.full}`).join("\n");
    navigator.clipboard.writeText(txt).then(() => toast("Logs copied to clipboard."));
  }

  function exportLogsFile() {
    const txt = state.logs.map((l) => `${l.ts} [${l.level.toUpperCase()}] ${l.full}`).join("\n");
    const blob = new Blob([txt], { type: "text/plain" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = `discord_badge_studio_${Date.now()}.log`;
    a.click();
    toast("Log file exported.");
  }

  $("#btnDashClearLogs").addEventListener("click", clearAllLogs);
  $("#btnConClear").addEventListener("click", clearAllLogs);
  $("#btnDashCopyLogs").addEventListener("click", copyAllLogs);
  $("#btnConCopy").addEventListener("click", copyAllLogs);
  $("#btnConExport").addEventListener("click", exportLogsFile);

  /* Settings & Credentials */
  async function loadSettingsView() {
    const data = await api("/api/settings");
    if (!data.ok) return;

    $("#prefMaskTokens").checked = Boolean(data.prefs?.mask_tokens ?? true);
    $("#prefAutoCookies").checked = Boolean(data.prefs?.auto_fetch_cookies ?? true);
    loadDiscordPrivacyConsent();

    const sessionFields = [
      {
        key: "token",
        label: "MAIN DISCORD TOKEN",
        hint: "Primary account authorization token",
        secret: true,
        extra: "Validate",
        extraAction: "validate-main",
        what: "Your primary Discord account authorization token used for Gateway, Voice v8, Profile & Science badge requests.",
        steps: [
          "Open <code>discord.com/channels/@me</code> in Chrome or Edge and press <code>Ctrl + Shift + I</code>.",
          "Open the <b>Network</b> tab and filter by <code>science</code> or <code>messages</code>.",
          "Click any request &rarr; <b>Headers</b> &rarr; under <b>Request Headers</b> copy <code>authorization</code>.",
        ],
      },
      {
        key: "cookie",
        label: "CLOUDFLARE CLEARANCE / COOKIE",
        hint: "Full Cookie header or cf_clearance=...",
        secret: true,
        extra: "Auto-Fetch Base",
        extraAction: "fetch-cookie",
        what: "Discord web session cookies including Cloudflare <code>cf_clearance</code> needed so <code>/api/v9/science</code> and previews pass firewall checks.",
        steps: [
          "Click <b>Auto-Fetch Base</b> first, or open DevTools (<code>Ctrl + Shift + I</code>) on <code>discord.com</code>.",
          "Go to <b>Application</b> &rarr; <b>Cookies</b> &rarr; <code>https://discord.com</code>.",
          "Copy the <code>cf_clearance</code> value (or full <code>cookie</code> header in Network) and click <b>SAVE</b>.",
        ],
      },
      {
        key: "viewer_token",
        label: "ALT VIEWER ACCOUNT TOKEN",
        hint: "Secondary account for automated Streaming Watcher (OP 20)",
        secret: true,
        extra: "Validate Alt",
        extraAction: "validate-alt",
        what: "Authorization token for a second Discord account that auto-joins your VC &amp; watches your stream (<code>op 20</code>) so Streaming hours count.",
        steps: [
          "Use a different browser (best option — e.g. Chrome, Edge, Firefox, or a separate profile) and sign into your alt Discord account.",
          "Make sure that alt account has joined the same server and can access your target VC.",
          "Open DevTools (<code>Ctrl + Shift + I</code>) &rarr; <b>Network</b> &rarr; copy <code>authorization</code> &rarr; paste here &amp; click <b>Validate Alt</b> + <b>SAVE</b>.",
        ],
      },
      {
        key: "analytics_token",
        label: "CACHED ANALYTICS TOKEN",
        hint: "Fetched automatically from /users/@me?with_analytics_token=true",
        secret: true,
        extra: "Refresh Live",
        extraAction: "refresh-analytics",
        what: "Discord analytics token attached to every <code>/api/v9/science</code> payload for Game &amp; Streaming hour tracking.",
        steps: [
          "Save your <b>Main Discord Token</b> first.",
          "Click <b>Refresh Live</b> beside this field (or it auto-fetches when starting Games/Stream).",
          "No manual DevTools copy is needed.",
        ],
      },
      {
        key: "fingerprint",
        label: "EXECUTABLE FINGERPRINT HASH",
        hint: "32-char hash for Game Time & Variety telemetry",
        secret: false,
        what: "Deterministic 32-character BLAKE2s executable signature included in Game Time &amp; Game Variety telemetry batches.",
        steps: [
          "Open <b>Games Studio</b> in this app &rarr; <b>Variety &amp; Fingerprint</b> tab.",
          "Leave blank and click <b>AUTO-GENERATE &amp; SAVE</b> to create a signature for your account.",
          "Optional: paste a local game <code>.exe</code> path, running PID, or custom fingerprint hash here.",
        ],
      },
      {
        key: "last_guild_id",
        label: "DEFAULT SERVER (GUILD) ID",
        hint: "Target server ID remembered for streaming",
        secret: false,
        up: true,
        what: "Numeric Discord Server ID automatically loaded and highlighted in <b>Streaming Studio</b> (in this app) Server Explorer.",
        steps: [
          "Open <b>Streaming Studio</b> in this app, click <b>REFRESH SERVERS</b>, and pick your server (auto-saved).",
          "Manual: in Discord enable <b>Settings &rarr; Advanced &rarr; Developer Mode</b>.",
          "Right-click the server icon &rarr; <b>Copy Server ID</b> and click <b>SAVE</b>.",
        ],
      },
      {
        key: "last_channel_id",
        label: "DEFAULT VOICE CHANNEL ID",
        hint: "Target VC ID remembered for streaming",
        secret: false,
        up: true,
        what: "Numeric Voice or Stage Channel ID where Go Live &amp; Alt Watcher connect by default.",
        steps: [
          "Select a server in <b>Streaming Studio</b> (in this app) and click a voice channel to auto-fill.",
          "Manual: with Discord <b>Developer Mode</b> enabled, right-click any voice channel &rarr; <b>Copy Channel ID</b>.",
          "Paste the numeric ID here and click <b>SAVE</b>.",
        ],
      },
    ];

    $("#sessionCredStack").innerHTML = sessionFields.map((f) => {
      const val = String(data.session?.[f.key] ?? "");
      const itype = f.secret ? "password" : "text";
      const stepsHtml = (f.steps || []).map((s) => `<li>${s}</li>`).join("");
      return `<div class="cred-row">
        <div class="cred-head">
          <div class="cred-label-wrap">
            <span class="cred-label">${escapeHtml(f.label)}</span>
            <span class="var-tip-wrap">
              <button type="button" class="var-tip-btn" aria-label="How to get ${escapeHtml(f.label)}">?</button>
              <div class="var-tip-pop${f.up ? " up" : ""}">
                <div class="tip-title">${escapeHtml(f.label)}</div>
                <p class="tip-what">${f.what}</p>
                <div class="tip-step-head">How to get it:</div>
                <ol class="tip-steps">${stepsHtml}</ol>
              </div>
            </span>
          </div>
          <span class="cred-hint">${escapeHtml(f.hint)}</span>
        </div>
        <div class="cred-controls">
          <div class="cred-input-wrap">
            <input type="${itype}" class="neuo-input mono" data-sfield="${escapeHtml(f.key)}" value="${escapeHtml(val)}" placeholder="Not set" autocomplete="off" />
            <button type="button" class="eye-btn" data-toggle-vis="1" title="Show / Hide">${EYE_OPEN_SVG}</button>
          </div>
          ${f.extra ? `<button type="button" class="btn-neuo btn-sm" data-extra="${f.extraAction}" data-source-field="${escapeHtml(f.key)}">${escapeHtml(f.extra)}</button>` : ""}
          <button type="button" class="btn-primary btn-sm" data-save-s="${escapeHtml(f.key)}">SAVE</button>
          <button type="button" class="btn-danger btn-sm" data-reset-s="${escapeHtml(f.key)}">RESET</button>
        </div>
      </div>`;
    }).join("");

    bindCredentialEvents();
    bindVarTooltips();
  }

  function bindVarTooltips() {
    $$(".var-tip-btn").forEach((btn) => {
      if (btn.dataset.tipBound) return;
      btn.dataset.tipBound = "1";
      btn.addEventListener("click", (ev) => {
        ev.preventDefault();
        ev.stopPropagation();
        const wrap = btn.closest(".var-tip-wrap");
        const wasOpen = wrap.classList.contains("open");
        $$(".var-tip-wrap.open").forEach((w) => w.classList.remove("open"));
        if (!wasOpen) wrap.classList.add("open");
      });
    });
  }

  document.addEventListener("click", (ev) => {
    if (!ev.target.closest(".var-tip-wrap")) {
      $$(".var-tip-wrap.open").forEach((w) => w.classList.remove("open"));
    }
  });
  bindVarTooltips();

  function bindCredentialEvents() {
    $$("[data-toggle-vis]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const inp = btn.parentElement.querySelector("input");
        const showing = inp.type === "text";
        inp.type = showing ? "password" : "text";
        btn.innerHTML = showing ? EYE_OPEN_SVG : EYE_OFF_SVG;
      });
    });

    $$("[data-save-s]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const key = btn.dataset.saveS;
        const val = $(`input[data-sfield="${key}"]`).value.trim();
        const res = await api("/api/settings/session/save", "POST", { field: key, value: val });
        if (res.ok) {
          toast(`Saved ${key} to session.json.`);
          scheduleAppSync(key === "token");
        } else toast(res.error || "Save failed", true);
      });
    });

    $$("[data-reset-s]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const key = btn.dataset.resetS;
        const res = await api("/api/settings/session/reset", "POST", { field: key });
        if (res.ok) {
          $(`input[data-sfield="${key}"]`).value = "";
          toast(`Cleared ${key}.`);
          scheduleAppSync(key === "token");
        }
      });
    });

    $$("[data-extra]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const act = btn.dataset.extra;
        if (act === "validate-main" || act === "validate-alt") {
          const field = btn.dataset.sourceField;
          const tok = $(`input[data-sfield="${field}"]`).value.trim();
          const res = await api("/api/settings/validate-token", "POST", { token: tok, field });
          if (res.ok) {
            if (res.switched) {
              toast(`Switched ${field} to ${res.global_name} (@${res.username}) — syncing studios...`);
              scheduleAppSync(field === "token");
            } else {
              toast(`Valid token: ${res.global_name} (@${res.username}) [${res.id}]`);
            }
          } else toast(res.error || "Invalid token", true);
        } else if (act === "fetch-cookie") {
          const res = await api("/api/settings/fetch-cookies", "POST", {});
          if (res.ok) {
            $(`input[data-sfield="cookie"]`).value = res.cookie;
            toast("Fetched base cookies cleanly.");
            scheduleAppSync(false);
          } else toast(res.error || "Cookie fetch failed", true);
        } else if (act === "refresh-analytics") {
          const res = await api("/api/settings/refresh-analytics", "POST", {});
          if (res.ok) {
            $(`input[data-sfield="analytics_token"]`).value = res.analytics_token;
            toast("Analytics token refreshed.");
            scheduleAppSync(false);
          } else toast(res.error || "Analytics refresh failed", true);
        }
      });
    });
  }

  function scheduleAppSync(tokenChanged = false) {
    state.credSyncPendingToken = state.credSyncPendingToken || Boolean(tokenChanged);
    clearTimeout(state.credSyncTimer);
    state.credSyncTimer = setTimeout(() => {
      const tc = state.credSyncPendingToken;
      state.credSyncPendingToken = false;
      syncWholeAppForCredentialChange(tc);
    }, 180);
  }

  async function syncWholeAppForCredentialChange(tokenChanged = false) {
    if (state.credSyncInFlight) {
      if (tokenChanged) state.credSyncPendingToken = true;
      return;
    }
    state.credSyncInFlight = true;
    try {
      if (tokenChanged) {
        state.tokenInvalid = false;
        state.guilds = [];
        state.channels = [];
        state.channelsGuildId = "";
        state.selectedGuildId = "";
        state.selectedGuildName = "";
        state.selectedChannelId = "";
        state.badgeStudio = null;
        state.hypesquad = null;
        state.orbVoid = null;
        state.questsData = null;
        state.vcTimerBaseSec = 0;
        state.vcTimerAnchorMs = 0;
        if ($("#streamGuildInput")) $("#streamGuildInput").value = "";
        if ($("#streamChannelInput")) $("#streamChannelInput").value = "";
        if ($("#guildListBox")) $("#guildListBox").innerHTML = `<div class="empty-note">Refreshing servers for updated account...</div>`;
        if ($("#channelListBox")) $("#channelListBox").innerHTML = `<div class="empty-note">Pick a server on the left...</div>`;
        if ($("#profileUserIdInput")) $("#profileUserIdInput").value = "";
        if ($("#profileResultWrap")) $("#profileResultWrap").classList.add("hidden");
        if ($("#profileEmptyCard")) $("#profileEmptyCard").classList.remove("hidden");
      }

      await loadOverview(false, false);

      if (state.view === "settings") {
        await loadSettingsView();
      } else if (state.view === "games") {
        loadSchedule();
        searchCatalog();
      } else if (state.overview?.auth_summary?.has_token) {
        if (state.view === "stream") {
          await fetchGuilds(false);
        } else if (state.view === "profile") {
          await showMyProfile();
        } else if (state.view === "badges") {
          await loadBadgeStudio(tokenChanged);
        } else if (state.view === "hypesquad") {
          await loadHypeSquadStatus(tokenChanged);
        } else if (state.view === "orb-void") {
          await loadOrbVoidStatus(tokenChanged, "all");
        } else if (state.view === "quests") {
          await loadQuests(tokenChanged);
        }
      } else {
        state.guilds = [];
        state.channels = [];
        renderGuildList();
        renderChannelList();
        if (state.view === "badges") {
          await loadBadgeStudio(false);
        } else if (state.view === "hypesquad") {
          await loadHypeSquadStatus(false);
        } else if (state.view === "orb-void") {
          await loadOrbVoidStatus(false, "all");
        } else if (state.view === "quests") {
          await loadQuests(false);
        }
      }
    } finally {
      state.credSyncInFlight = false;
    }
  }

  async function loadDiscordPrivacyConsent() {
    const usEl = $("#dcConsentUsageStats");
    const psEl = $("#dcConsentPersonalization");
    const badge = $("#dcConsentStatusBadge");
    if (!usEl || !psEl || !badge) return;
    try {
      const res = await api("/api/settings/discord-consent");
      if (!res.has_token) {
        usEl.checked = false;
        psEl.checked = false;
        usEl.disabled = true;
        psEl.disabled = true;
        badge.textContent = "NO TOKEN";
        badge.className = "t-pill";
        return;
      }
      if (!res.ok) {
        if (res.token_invalid) { state.tokenInvalid = true; renderHeaderAndAuth(); }
        usEl.disabled = Boolean(res.token_invalid);
        psEl.disabled = Boolean(res.token_invalid);
        badge.textContent = res.token_invalid ? "TOKEN INVALID (401)" : "SYNC ERROR";
        badge.className = "t-pill warn";
        return;
      }
      state.tokenInvalid = false;
      renderHeaderAndAuth();
      usEl.checked = Boolean(res.usage_statistics);
      psEl.checked = Boolean(res.personalization);
      usEl.disabled = false;
      psEl.disabled = false;
      const bothOn = usEl.checked && psEl.checked;
      badge.textContent = bothOn ? "BOTH ON · READY" : "ACTION NEEDED";
      badge.className = bothOn ? "t-pill ok" : "t-pill warn";
    } catch (_e) {
      badge.textContent = "ERROR";
      badge.className = "t-pill warn";
    }
  }

  async function saveDiscordPrivacyConsent(changedKey) {
    const usEl = $("#dcConsentUsageStats");
    const psEl = $("#dcConsentPersonalization");
    const badge = $("#dcConsentStatusBadge");
    if (!usEl || !psEl) return;
    const prevUs = changedKey === "usage_statistics" ? !usEl.checked : usEl.checked;
    const prevPs = changedKey === "personalization" ? !psEl.checked : psEl.checked;
    usEl.disabled = true;
    psEl.disabled = true;
    try {
      const res = await api("/api/settings/discord-consent", "POST", {
        usage_statistics: usEl.checked,
        personalization: psEl.checked,
      });
      if (!res.ok) {
        usEl.checked = prevUs;
        psEl.checked = prevPs;
        toast(res.error || "Failed to update Discord Data & Privacy settings", true);
      } else {
        usEl.checked = Boolean(res.usage_statistics);
        psEl.checked = Boolean(res.personalization);
        const bothOn = usEl.checked && psEl.checked;
        if (badge) {
          badge.textContent = bothOn ? "BOTH ON · READY" : "ACTION NEEDED";
          badge.className = bothOn ? "t-pill ok" : "t-pill warn";
        }
        toast("Updated Discord Data & Privacy settings.");
      }
    } catch (err) {
      usEl.checked = prevUs;
      psEl.checked = prevPs;
      toast(`Failed to update Discord settings: ${err.message}`, true);
    } finally {
      usEl.disabled = false;
      psEl.disabled = false;
    }
  }

  $("#dcConsentUsageStats").addEventListener("change", () => saveDiscordPrivacyConsent("usage_statistics"));
  $("#dcConsentPersonalization").addEventListener("change", () => saveDiscordPrivacyConsent("personalization"));
  $("#btnRefreshDcConsent").addEventListener("click", loadDiscordPrivacyConsent);

  /* Direct Discord Email / Password / 2FA Login */
  const dcLoginCtx = {
    ticket: "",
    fingerprint: "",
    captchaSitekey: "",
    captchaRqdata: "",
    captchaRqtoken: "",
    email: "",
    password: "",
    field: "token",
  };

  function setDcLoginBadge(text, cls = "") {
    const b = $("#dcLoginStatusBadge");
    if (!b) return;
    b.textContent = text;
    b.className = "t-pill" + (cls ? ` ${cls}` : "");
  }

  function resetDcLoginFlow() {
    dcLoginCtx.ticket = "";
    dcLoginCtx.captchaSitekey = "";
    dcLoginCtx.captchaRqdata = "";
    dcLoginCtx.captchaRqtoken = "";
    $("#dcLoginCaptchaRow")?.classList.add("hidden");
    $("#dcLoginMfaRow")?.classList.add("hidden");
    if ($("#dcLoginMfaCode")) $("#dcLoginMfaCode").value = "";
  }

  async function runDiscordLogin(captchaKey = "") {
    const btn = $("#btnDcLoginSubmit");
    const email = ($("#dcLoginEmail")?.value || "").trim();
    const password = $("#dcLoginPassword")?.value || "";
    const field = $("#dcLoginField")?.value || "token";
    if (!email || !password) {
      toast("Enter both email and password.", true);
      return;
    }
    dcLoginCtx.email = email;
    dcLoginCtx.password = password;
    dcLoginCtx.field = field;
    if (btn) btn.disabled = true;
    setDcLoginBadge("SIGNING IN...", "");
    try {
      const res = await api("/api/settings/discord-login", "POST", {
        email,
        password,
        field,
        captcha_key: captchaKey,
        captcha_rqtoken: captchaKey ? dcLoginCtx.captchaRqtoken : "",
        fingerprint: dcLoginCtx.fingerprint,
      });
      if (res.ok) {
        resetDcLoginFlow();
        dcLoginCtx.fingerprint = "";
        dcLoginCtx.password = "";
        if ($("#dcLoginPassword")) $("#dcLoginPassword").value = "";
        setDcLoginBadge(`SIGNED IN · @${res.username || "ok"}`, "ok");
        toast(`Signed in as @${res.username || "user"} and saved ${res.field}.`);
        scheduleAppSync(res.field === "token");
        return;
      }
      if (res.fingerprint) dcLoginCtx.fingerprint = res.fingerprint;
      if (res.need_captcha) {
        dcLoginCtx.captchaSitekey = res.captcha_sitekey || "";
        dcLoginCtx.captchaRqdata = res.captcha_rqdata || "";
        dcLoginCtx.captchaRqtoken = res.captcha_rqtoken || "";
        $("#dcLoginMfaRow")?.classList.add("hidden");
        $("#dcLoginCaptchaRow")?.classList.remove("hidden");
        setDcLoginBadge("CAPTCHA REQUIRED", "warn");
        toast("Complete the captcha window to finish signing in.", true);
        return;
      }
      if (res.need_mfa) {
        dcLoginCtx.ticket = res.ticket || "";
        $("#dcLoginCaptchaRow")?.classList.add("hidden");
        $("#dcLoginMfaRow")?.classList.remove("hidden");
        setDcLoginBadge("2FA REQUIRED", "warn");
        $("#dcLoginMfaCode")?.focus();
        toast("Enter your 6-digit authenticator code.");
        return;
      }
      setDcLoginBadge("SIGN IN FAILED", "warn");
      toast(res.error || "Discord sign in failed", true, 5000);
    } catch (err) {
      setDcLoginBadge("ERROR", "warn");
      toast(`Sign in error: ${err.message}`, true);
    } finally {
      if (btn) btn.disabled = false;
    }
  }

  $("#btnDcLoginSubmit")?.addEventListener("click", () => {
    resetDcLoginFlow();
    dcLoginCtx.fingerprint = "";
    runDiscordLogin("");
  });

  $("#btnDcOpenCaptcha")?.addEventListener("click", () => {
    if (!dcLoginCtx.captchaSitekey) return;
    const qs = new URLSearchParams({
      sitekey: dcLoginCtx.captchaSitekey,
      rqdata: dcLoginCtx.captchaRqdata || "",
    });
    window.open(`/captcha-widget?${qs.toString()}`, "dbs_hcaptcha", "width=460,height=520,resizable=yes");
  });

  window.addEventListener("message", (ev) => {
    if (ev.origin !== window.location.origin) return;
    if (ev.data && ev.data.type === "dbs_hcaptcha_done" && ev.data.token) {
      $("#dcLoginCaptchaRow")?.classList.add("hidden");
      runDiscordLogin(String(ev.data.token));
    }
  });

  $("#btnDcMfaSubmit")?.addEventListener("click", async () => {
    const btn = $("#btnDcMfaSubmit");
    const code = ($("#dcLoginMfaCode")?.value || "").replace(/\D/g, "");
    if (code.length !== 6) {
      toast("Enter a valid 6-digit authenticator code.", true);
      return;
    }
    if (btn) btn.disabled = true;
    setDcLoginBadge("VERIFYING 2FA...", "");
    try {
      const res = await api("/api/settings/discord-login/mfa", "POST", {
        code,
        ticket: dcLoginCtx.ticket,
        field: dcLoginCtx.field,
        fingerprint: dcLoginCtx.fingerprint,
      });
      if (res.ok) {
        resetDcLoginFlow();
        dcLoginCtx.fingerprint = "";
        dcLoginCtx.password = "";
        if ($("#dcLoginPassword")) $("#dcLoginPassword").value = "";
        setDcLoginBadge(`SIGNED IN · @${res.username || "ok"}`, "ok");
        toast(`2FA verified! Signed in as @${res.username || "user"}.`);
        scheduleAppSync(res.field === "token");
      } else {
        setDcLoginBadge("2FA FAILED", "warn");
        toast(res.error || "2FA verification failed", true);
      }
    } finally {
      if (btn) btn.disabled = false;
    }
  });

  $("#btnDcMfaCancel")?.addEventListener("click", () => {
    resetDcLoginFlow();
    setDcLoginBadge("CANCELLED", "");
  });

  $("#prefMaskTokens").addEventListener("change", async (e) => {
    await api("/api/settings/prefs/save", "POST", { updates: { mask_tokens: e.target.checked } });
    loadOverview();
  });

  $("#prefAutoCookies").addEventListener("change", async (e) => {
    await api("/api/settings/prefs/save", "POST", { updates: { auto_fetch_cookies: e.target.checked } });
  });

  /* Reset All Confirmation Modal */
  function openResetModal() {
    $("#confirmResetInput").value = "";
    $("#btnConfirmWipe").disabled = true;
    $("#confirmModalBackdrop").classList.remove("hidden");
    setTimeout(() => $("#confirmResetInput").focus(), 40);
  }

  $("#btnResetAllTrigger").addEventListener("click", openResetModal);
  $("#btnConfirmCancel").addEventListener("click", () => {
    $("#confirmModalBackdrop").classList.add("hidden");
  });
  $("#confirmResetInput").addEventListener("input", (e) => {
    $("#btnConfirmWipe").disabled = e.target.value.trim().toUpperCase() !== "RESET";
  });
  $("#btnConfirmWipe").addEventListener("click", async () => {
    const res = await api("/api/settings/session/reset-all", "POST", { confirm: true });
    $("#confirmModalBackdrop").classList.add("hidden");
    if (res.ok) {
      toast("All session.json values cleared.");
      scheduleAppSync(true);
    } else {
      toast(res.error || "Reset failed", true);
    }
  });

  /* SSE Realtime Feed */
  function connectSse() {
    const es = new EventSource("/api/events");
    es.addEventListener("init", (ev) => {
      try {
        const d = JSON.parse(ev.data);
        if (d.games) {
          state.games = d.games;
          state.prevGamesRunning = Boolean(d.games.running);
        }
        if (d.stream) {
          state.stream = d.stream;
          state.prevStreamRunning = Boolean(d.stream.running);
        }
        renderAll();
      } catch { }
    });
    es.addEventListener("log", (ev) => {
      try {
        const entry = JSON.parse(ev.data);
        state.logs.push(entry);
        if (state.logs.length > 400) state.logs.shift();
        state.sparkPoints.push((state.sparkPoints[state.sparkPoints.length - 1] || 2) * 0.4 + 12);
        if (state.sparkPoints.length > 28) state.sparkPoints.shift();
        renderLogs();
        drawSparkline();
      } catch { }
    });
    es.addEventListener("games_status", (ev) => {
      try {
        const prevGames = state.games || {};
        state.games = JSON.parse(ev.data);
        const nowRun = Boolean(state.games?.running);
        if (state.prevGamesRunning && !nowRun) {
          const proc = Number(state.games?.processed || prevGames.processed || 0);
          const tot = Number(state.games?.total || prevGames.total || proc || 0);
          const modeRaw = String(prevGames.mode || state.games?.mode || "games").toLowerCase();
          const modeLabel = modeRaw === "daily" ? "Daily 24h Batch" : (modeRaw === "variety" ? "Game Variety" : "Games Pipeline");
          if (state.games?.last_error) {
            toast(state.games.last_error, true, 5000);
          } else if (proc > 0) {
            state.gamesCompletionSummary = {
              title: `${modeLabel} Completed Successfully`,
              sub: `Claimed ${proc} / ${tot} title(s)`,
            };
            state.gamesCompletionUntil = Date.now() + 4500;
            toast(`${modeLabel} completed: claimed ${proc}/${tot} title(s)!`, false, 4500);
            setTimeout(() => renderGamesStudio(), 4600);
          }
          setTimeout(() => loadOverview(false, true), 1500);
        }
        state.prevGamesRunning = nowRun;
        renderHeaderAndAuth();
        renderDashboard();
        renderGamesStudio();
      } catch (err) {
        console.error("games_status render error:", err);
      }
    });
    es.addEventListener("stream_status", (ev) => {
      try {
        state.stream = JSON.parse(ev.data);
        const nowRun = Boolean(state.stream?.running);
        if (state.prevStreamRunning && !nowRun) {
          setTimeout(() => loadOverview(false, true), 1500);
        }
        state.prevStreamRunning = nowRun;
        renderHeaderAndAuth();
        renderDashboard();
        renderStreamStudio();
      } catch (err) {
        console.error("stream_status render error:", err);
      }
    });
    es.addEventListener("state_changed", (ev) => {
      try {
        const d = JSON.parse(ev.data || "{}");
        if (d.token_changed || d.cred_changed || d.source === "session_reset_all") {
          scheduleAppSync(Boolean(d.token_changed || d.source === "session_reset_all"));
          return;
        }
      } catch { }
      loadOverview();
    });
    es.addEventListener("logs_cleared", () => {
      state.logs = [];
      renderLogs();
    });
    es.onerror = () => {
      setTimeout(() => {
        if (es.readyState === EventSource.CLOSED) connectSse();
      }, 2500);
    };
  }

  setInterval(() => {
    state.sparkPoints.push(Math.max(1, (state.sparkPoints[state.sparkPoints.length - 1] || 2) * 0.85));
    if (state.sparkPoints.length > 28) state.sparkPoints.shift();
    drawSparkline();
  }, 2000);

  setInterval(() => {
    const tEl = $("#vcConnectedTimer");
    if (tEl && state.stream?.running && (state.stream?.voice_connected || state.stream?.stream_connected)) {
      tEl.textContent = formatDiscordTimer(liveVcSeconds());
    }
    const shouldSync = state.view === "stream" || Boolean(state.stream?.running);
    if (shouldSync && state.overview?.auth_summary?.has_token) {
      state.explorerCountdown -= 1;
      if (state.explorerCountdown <= 0) {
        state.explorerCountdown = EXPLORER_REFRESH_SEC;
        refreshExplorerSafe(false);
      }
    } else {
      state.explorerCountdown = EXPLORER_REFRESH_SEC;
    }
    updateExplorerSyncBadge();
  }, 1000);

  setInterval(() => {
    if (!state.overview?.auth_summary?.has_token || state.credSyncInFlight) return;
    const rl = state.stream?.rate_limiter || state.games?.rate_limiter || {};
    if (rl.global_paused) return;
    loadOverview(false, false);
  }, 65000);

  loadOverview().then(() => {
    loadAuthAccounts(false);
    loadDashboardOrbsAndQuests(false, "all");
    connectSse();
  });
})();
