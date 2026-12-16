(function () {
  "use strict";

  // ------------------------------------------------------------ state & utils
  var TOKEN_KEY = "trainingAppToken";
  var state = {
    me: null,
    config: null,
    viewingId: null, // coach looking at another trainee
    tab: "workout",
    planData: null,
    selectedDayId: null,
    authMode: "login",
  };
  var timer = { end: 0, handle: null };

  function $(sel, root) { return (root || document).querySelector(sel); }
  function esc(s) {
    return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }
  function fmt(n) {
    if (n == null || n === "") return "";
    var v = Number(n);
    return Number.isInteger(v) ? String(v) : v.toFixed(1).replace(/\.0$/, "");
  }
  function today() {
    var d = new Date();
    return d.getFullYear() + "-" + String(d.getMonth() + 1).padStart(2, "0") + "-" + String(d.getDate()).padStart(2, "0");
  }
  function heDate(iso) {
    if (!iso) return "";
    var p = iso.split("-");
    return Number(p[2]) + "." + Number(p[1]);
  }
  function getToken() { try { return localStorage.getItem(TOKEN_KEY) || ""; } catch (e) { return ""; } }
  function setToken(t) { try { t ? localStorage.setItem(TOKEN_KEY, t) : localStorage.removeItem(TOKEN_KEY); } catch (e) {} }
  function storeGet(k) { try { return JSON.parse(localStorage.getItem(k) || "null"); } catch (e) { return null; } }
  function storeSet(k, v) { try { v == null ? localStorage.removeItem(k) : localStorage.setItem(k, JSON.stringify(v)); } catch (e) {} }

  function toast(msg) {
    var el = $("#toast");
    el.textContent = msg;
    el.classList.add("show");
    clearTimeout(el._t);
    el._t = setTimeout(function () { el.classList.remove("show"); }, 2600);
  }

  async function api(method, path, body) {
    var url = path;
    if (state.viewingId && path.indexOf("/api/coach") !== 0 && path.indexOf("/api/auth") !== 0 && path !== "/api/me") {
      url += (url.indexOf("?") >= 0 ? "&" : "?") + "userId=" + encodeURIComponent(state.viewingId);
    }
    var headers = { "Content-Type": "application/json" };
    var t = getToken();
    if (t) headers.Authorization = "Bearer " + t;
    var res = await fetch(url, { method: method, headers: headers, body: body ? JSON.stringify(body) : undefined });
    var data = await res.json().catch(function () { return {}; });
    if (res.status === 401 && path.indexOf("/api/auth") !== 0) {
      setToken("");
      state.me = null;
      render();
      throw new Error("יש להתחבר מחדש");
    }
    if (!res.ok) {
      var d = data.detail;
      throw new Error(typeof d === "string" ? d : "משהו השתבש");
    }
    return data;
  }

  function videoUrl(ex) {
    if (ex.videoUrl) return ex.videoUrl;
    var q = (ex.nameEn || ex.name) + " proper form";
    return "https://www.youtube.com/results?search_query=" + encodeURIComponent(q);
  }
  function targetText(ex) {
    var unit = ex.unit === "sec" ? "שנ'" : "";
    var range = ex.repsMin === ex.repsMax ? fmt(ex.repsMin) : fmt(ex.repsMin) + "–" + fmt(ex.repsMax);
    return ex.sets + " × " + range + (unit ? " " + unit : "") + (ex.perSide ? " לכל צד" : "") + " · מנוחה " + restText(ex.restSec);
  }
  function restText(sec) {
    sec = Number(sec) || 90;
    return sec >= 120 && sec % 60 === 0 ? sec / 60 + " דק'" : sec + " שנ'";
  }
  function setsText(sets, weighted) {
    return (sets || []).map(function (s) {
      return weighted !== false && Number(s.weight) ? fmt(s.weight) + "×" + fmt(s.reps) : fmt(s.reps);
    }).join(" · ");
  }

  var ICONS = {
    workout: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M6 7v10M18 7v10M3 10v4M21 10v4M6 12h12"/></svg>',
    progress: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M3 17l6-6 4 4 8-8M15 7h6v6"/></svg>',
    plan: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><rect x="4" y="3" width="16" height="18" rx="2"/><path d="M8 8h8M8 12h8M8 16h5"/></svg>',
    profile: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><circle cx="12" cy="8" r="4"/><path d="M4 21c1.5-4 4.5-6 8-6s6.5 2 8 6"/></svg>',
    coach: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><circle cx="9" cy="8" r="3.5"/><circle cx="17" cy="9" r="2.5"/><path d="M2.5 20c1-3.5 3.5-5 6.5-5s5.5 1.5 6.5 5M15.5 15c2.5 0 4.5 1.2 5.5 4"/></svg>',
    play: '<svg viewBox="0 0 24 24" fill="currentColor"><path d="M8 5v14l11-7z"/></svg>',
    swap: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M7 4L3 8l4 4M3 8h13M17 20l4-4-4-4M21 16H8"/></svg>',
    check: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round" stroke-linejoin="round" width="20" height="20"><path d="M5 12l5 5 9-10"/></svg>',
    info: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><circle cx="12" cy="12" r="9"/><path d="M12 11v5M12 8h.01"/></svg>',
  };

  // ------------------------------------------------------------ modal
  function openModal(html, onMount) {
    var root = $("#modal-root");
    root.innerHTML = '<div class="overlay" data-close="1"><div class="sheet" role="dialog" aria-modal="true">' + html + "</div></div>";
    root.querySelector(".overlay").addEventListener("click", function (e) {
      if (e.target.dataset.close) closeModal();
    });
    if (onMount) onMount(root.querySelector(".sheet"));
  }
  function closeModal() { $("#modal-root").innerHTML = ""; }

  // ------------------------------------------------------------ rest timer
  function startTimer(sec) {
    timer.end = Date.now() + sec * 1000;
    clearInterval(timer.handle);
    tickTimer();
    timer.handle = setInterval(tickTimer, 500);
  }
  function stopTimer() {
    clearInterval(timer.handle);
    timer.handle = null;
    var el = $("#rest-timer");
    if (el) el.remove();
  }
  function tickTimer() {
    var left = Math.max(0, Math.round((timer.end - Date.now()) / 1000));
    var el = $("#rest-timer");
    if (!el) {
      el = document.createElement("button");
      el.id = "rest-timer";
      el.className = "timer";
      el.setAttribute("aria-label", "טיימר מנוחה, לחץ לסגירה");
      el.addEventListener("click", stopTimer);
      document.body.appendChild(el);
    }
    el.innerHTML = "מנוחה <span class='num'>" + Math.floor(left / 60) + ":" + String(left % 60).padStart(2, "0") + "</span> ✕";
    if (left <= 0) {
      if (navigator.vibrate) navigator.vibrate([200, 100, 200]);
      el.innerHTML = "אפשר להמשיך! ✕";
      clearInterval(timer.handle);
      setTimeout(stopTimer, 5000);
    }
  }

  // ------------------------------------------------------------ auth screen
  function renderAuth() {
    var cfg = state.config || {};
    var register = state.authMode === "register" || cfg.firstUser;
    var html =
      '<div class="auth">' +
      '<img class="logo" src="/static/icon.svg" alt="" />' +
      "<h1>" + (register ? "יצירת חשבון" : "כניסה") + "</h1>" +
      (cfg.firstUser ? '<p class="muted">אתה המשתמש הראשון, אז החשבון שלך יהיה חשבון המאמן. תוכל להוסיף מתאמנים אחר כך.</p>' : "") +
      '<form id="auth-form">' +
      (register ? '<label class="field"><span>שם</span><input type="text" name="name" autocomplete="name" required /></label>' : "") +
      '<label class="field"><span>אימייל</span><input type="email" name="email" autocomplete="username" required /></label>' +
      '<label class="field"><span>סיסמה</span><input type="password" name="password" autocomplete="' + (register ? "new-password" : "current-password") + '" minlength="' + (register ? 8 : 1) + '" required /></label>' +
      (register && cfg.needsInviteCode ? '<label class="field"><span>קוד הצטרפות</span><input type="text" name="inviteCode" required /></label>' : "") +
      '<div id="auth-err" class="error" hidden></div>' +
      '<button class="btn primary block" style="margin-top:18px" type="submit">' + (register ? "יצירת חשבון" : "כניסה") + "</button>" +
      "</form>" +
      (!cfg.firstUser && cfg.registrationOpen
        ? '<p class="muted" style="margin-top:16px">' + (register ? 'יש לך חשבון? <a href="#" id="switch">כניסה</a>' : 'אין לך חשבון? <a href="#" id="switch">הרשמה עם קוד הצטרפות</a>') + "</p>"
        : "") +
      "</div>";
    $("#app").innerHTML = html;
    var sw = $("#switch");
    if (sw) sw.addEventListener("click", function (e) {
      e.preventDefault();
      state.authMode = register ? "login" : "register";
      renderAuth();
    });
    $("#auth-form").addEventListener("submit", async function (e) {
      e.preventDefault();
      var f = new FormData(e.target);
      var body = {};
      f.forEach(function (v, k) { body[k] = v; });
      var err = $("#auth-err");
      err.hidden = true;
      try {
        var data = await api("POST", register ? "/api/auth/register" : "/api/auth/login", body);
        setToken(data.access_token);
        state.me = data.user;
        state.tab = register && !cfg.firstUser ? "profile" : "workout";
        await loadPlan();
        render();
        if (register) toast("ברוך הבא! מלא פרופיל כדי שה-AI יתאים לך תרגילים.");
      } catch (ex) {
        err.textContent = ex.message;
        err.hidden = false;
      }
    });
  }

  // ------------------------------------------------------------ main shell
  function render() {
    if (!state.me) return renderAuth();
    var tabs = [
      ["workout", "אימון"],
      ["progress", "התקדמות"],
      ["plan", "תכנית"],
      ["profile", "פרופיל"],
    ];
    if (state.me.role === "coach") tabs.push(["coach", "מתאמנים"]);
    var viewing = state.planData && state.viewingId
      ? '<button class="viewing" id="stop-view">צופה ב: <b>' + esc(state.planData.trainee.name) + "</b> ✕</button>"
      : "";
    $("#app").innerHTML =
      '<div class="shell"><header class="topbar"><div class="brand">אימונ<span>ים</span></div>' + viewing + "</header>" +
      '<main id="view"></main></div>' +
      '<nav class="tabs" aria-label="ניווט"><div class="tabs-inner">' +
      tabs.map(function (t) {
        return '<button class="tab" data-tab="' + t[0] + '"' + (state.tab === t[0] ? ' aria-current="page"' : "") + ">" + ICONS[t[0]] + "<span>" + t[1] + "</span></button>";
      }).join("") +
      "</div></nav>";
    document.querySelectorAll(".tab").forEach(function (b) {
      b.addEventListener("click", function () {
        state.tab = b.dataset.tab;
        render();
        window.scrollTo(0, 0);
      });
    });
    var sv = $("#stop-view");
    if (sv) sv.addEventListener("click", async function () {
      state.viewingId = null;
      await loadPlan();
      state.tab = "coach";
      render();
    });
    var views = { workout: viewWorkout, progress: viewProgress, plan: viewPlan, profile: viewProfile, coach: viewCoach };
    views[state.tab]($("#view"));
  }

  async function loadPlan() {
    state.planData = await api("GET", "/api/plan");
    var plan = state.planData.plan;
    if (!plan) return;
    var days = plan.days;
    var stillThere = days.some(function (d) { return d.dayId === state.selectedDayId; });
    if (!stillThere) {
      // Default to the day after the last one trained.
      var lastIdx = days.findIndex(function (d) { return d.dayId === state.planData.lastDayId; });
      state.selectedDayId = days[(lastIdx + 1) % days.length].dayId;
    }
  }

  // ------------------------------------------------------------ workout tab
  function draftKey() { return "workoutDraft:" + (state.viewingId || state.me.userId); }

  function viewWorkout(root) {
    var pd = state.planData;
    if (!pd || !pd.plan) { root.innerHTML = '<div class="empty">אין תכנית פעילה.</div>'; return; }
    var plan = pd.plan;
    var day = plan.days.find(function (d) { return d.dayId === state.selectedDayId; }) || plan.days[0];
    var draft = storeGet(draftKey());
    if (!draft || draft.dayId !== day.dayId || draft.planId !== plan.planId) {
      draft = { planId: plan.planId, dayId: day.dayId, date: today(), notes: "", sets: {} };
    }

    var html =
      "<h1>" + esc(day.name) + "</h1>" +
      '<p class="muted small" style="margin:0 0 12px">' + esc(plan.name) + "</p>" +
      '<div class="chips" role="group" aria-label="בחירת אימון">' +
      plan.days.map(function (d) {
        return '<button class="chip" data-day="' + d.dayId + '" aria-pressed="' + (d.dayId === day.dayId) + '">' + esc(d.name) + "</button>";
      }).join("") +
      "</div>" +
      '<label class="field"><span>תאריך</span><input type="date" id="w-date" value="' + esc(draft.date) + '" max="' + today() + '" /></label>' +
      '<div style="margin-top:14px">' + day.exercises.map(function (ex) { return exerciseCard(ex, draft, pd.hints[ex.exId] || {}); }).join("") + "</div>" +
      '<label class="field"><span>הערות לאימון (לא חובה)</span><textarea id="w-notes" placeholder="איך הרגשת, מה היה קשה...">' + esc(draft.notes) + "</textarea></label>" +
      '<div class="save-bar"><button class="btn primary block" id="save-workout">שמירת אימון</button></div>';
    root.innerHTML = html;

    function persist() { storeSet(draftKey(), draft); }

    root.querySelectorAll("[data-day]").forEach(function (b) {
      b.addEventListener("click", function () {
        if (Object.keys(draft.sets).length && !confirm("לעבור לאימון אחר? מה שרשמת כאן יימחק.")) return;
        storeSet(draftKey(), null);
        state.selectedDayId = b.dataset.day;
        viewWorkout(root);
      });
    });
    $("#w-date").addEventListener("change", function (e) { draft.date = e.target.value; persist(); });
    $("#w-notes").addEventListener("input", function (e) { draft.notes = e.target.value; persist(); });

    root.querySelectorAll(".sets input").forEach(function (inp) {
      inp.addEventListener("input", function () {
        var k = inp.dataset.ex, i = inp.dataset.i, f = inp.dataset.f;
        draft.sets[k] = draft.sets[k] || {};
        draft.sets[k][i] = draft.sets[k][i] || {};
        draft.sets[k][i][f] = inp.value;
        persist();
      });
    });
    root.querySelectorAll(".done-btn").forEach(function (b) {
      b.addEventListener("click", function () {
        var k = b.dataset.ex, i = b.dataset.i;
        draft.sets[k] = draft.sets[k] || {};
        var s = (draft.sets[k][i] = draft.sets[k][i] || {});
        var row = b.closest(".sets");
        var w = row.querySelector('input[data-i="' + i + '"][data-f="weight"]');
        var r = row.querySelector('input[data-i="' + i + '"][data-f="reps"]');
        if (!s.done) {
          // Fill from placeholders if the trainee didn't type (did what was suggested).
          if (w && !w.value && w.placeholder) { w.value = w.placeholder; s.weight = w.value; }
          if (!r.value && r.placeholder && !isNaN(Number(r.placeholder))) r.value = r.placeholder;
          if (!r.value) { r.focus(); toast("רשום כמה חזרות עשית"); return; }
          s.reps = r.value;
        }
        s.done = !s.done;
        b.setAttribute("aria-pressed", String(!!s.done));
        persist();
        if (s.done) startTimer(Number(b.dataset.rest) || 90);
      });
    });
    root.querySelectorAll("[data-alt]").forEach(function (b) {
      b.addEventListener("click", function () {
        var ex = day.exercises.find(function (e) { return e.exId === b.dataset.alt; });
        openAlternatives(plan, day, ex);
      });
    });
    root.querySelectorAll("[data-cues]").forEach(function (b) {
      b.addEventListener("click", function () {
        var el = $("#cues-" + b.dataset.cues);
        el.hidden = !el.hidden;
      });
    });

    $("#save-workout").addEventListener("click", async function () {
      var entries = day.exercises.map(function (ex) {
        var s = draft.sets[ex.exId] || {};
        var sets = [];
        for (var i = 0; i < ex.sets + 2; i++) {
          var x = s[i];
          if (!x || !(Number(x.reps) > 0)) continue;
          var w = x.weight;
          if ((w === "" || w == null) && ex.weighted !== false) {
            // Weight left blank = did the suggested weight shown as the placeholder.
            var inp = root.querySelector('input[data-ex="' + ex.exId + '"][data-i="' + i + '"][data-f="weight"]');
            if (inp && inp.placeholder && !isNaN(Number(inp.placeholder))) w = inp.placeholder;
          }
          sets.push({ weight: w === "" || w == null ? null : Number(w), reps: Number(x.reps) });
        }
        return { exId: ex.exId, name: ex.name, nameEn: ex.nameEn, unit: ex.unit, weighted: ex.weighted, sets: sets };
      }).filter(function (e) { return e.sets.length; });
      if (!entries.length) { toast("עוד לא רשמת אף סט"); return; }
      var btn = $("#save-workout");
      btn.disabled = true;
      try {
        await api("POST", "/api/logs", { date: draft.date, planId: plan.planId, dayId: day.dayId, dayName: day.name, notes: draft.notes, entries: entries });
        storeSet(draftKey(), null);
        stopTimer();
        state.selectedDayId = null;
        await loadPlan();
        toast("האימון נשמר 💪");
        state.tab = "progress";
        render();
      } catch (ex) {
        toast(ex.message);
        btn.disabled = false;
      }
    });
  }

  function exerciseCard(ex, draft, hint) {
    var saved = draft.sets[ex.exId] || {};
    var sugg = hint.suggestion;
    var lastSets = hint.last ? hint.last.sets : [];
    var weighted = ex.weighted !== false;
    var unitLabel = ex.unit === "sec" ? "שניות" : "חזרות";
    var rows = "";
    for (var i = 0; i < ex.sets; i++) {
      var s = saved[i] || {};
      var phWeight = sugg && sugg.weight != null ? fmt(sugg.weight) : lastSets[i] ? fmt(lastSets[i].weight) : "";
      // After moving up in weight the target restarts at the bottom of the range.
      var phReps = sugg && sugg.action === "progress" && weighted ? fmt(ex.repsMin)
        : lastSets[i] ? fmt(lastSets[i].reps) : fmt(ex.repsMin);
      rows +=
        '<div class="idx">' + (i + 1) + "</div>" +
        (weighted
          ? '<input inputmode="decimal" type="number" step="0.5" min="0" aria-label="משקל סט ' + (i + 1) + '" data-ex="' + ex.exId + '" data-i="' + i + '" data-f="weight" value="' + esc(s.weight || "") + '" placeholder="' + esc(phWeight) + '" />'
          : '<div class="muted small" style="text-align:center">—</div>') +
        '<input inputmode="numeric" type="number" min="0" aria-label="' + unitLabel + " סט " + (i + 1) + '" data-ex="' + ex.exId + '" data-i="' + i + '" data-f="reps" value="' + esc(s.reps || "") + '" placeholder="' + esc(phReps) + '" />' +
        '<button class="done-btn" aria-label="סיימתי סט ' + (i + 1) + '" aria-pressed="' + !!s.done + '" data-ex="' + ex.exId + '" data-i="' + i + '" data-rest="' + ex.restSec + '">' + ICONS.check + "</button>";
    }
    return (
      '<section class="card">' +
      '<div class="ex-head"><div class="grow"><h3>' + esc(ex.name) + "</h3>" +
      '<div class="ex-target">' + esc(targetText(ex)) + "</div></div>" +
      '<a class="icon-btn" href="' + esc(videoUrl(ex)) + '" target="_blank" rel="noopener" aria-label="סרטון הדגמה">' + ICONS.play + "</a></div>" +
      (hint.last ? '<div class="ex-last">פעם קודמת (' + heDate(hint.last.date) + '): <span class="num">' + esc(setsText(hint.last.sets, weighted)) + "</span></div>" : "") +
      (sugg ? '<div class="hint ' + (sugg.action === "progress" ? "progress" : "") + '">' + esc(sugg.text) + "</div>" : "") +
      '<div class="sets"><div></div><div class="hdr">' + (weighted ? (/assisted/i.test(ex.nameEn) ? "משקל עזר" : "ק\"ג") : "") + '</div><div class="hdr">' + unitLabel + "</div><div></div>" + rows + "</div>" +
      (ex.cues ? '<div class="cues" id="cues-' + ex.exId + '" hidden>' + esc(ex.cues) + "</div>" : "") +
      '<div class="ex-actions">' +
      (ex.cues ? '<button class="btn sm ghost" data-cues="' + ex.exId + '">' + ICONS.info + " דגשים</button>" : "") +
      (state.config && state.config.aiEnabled ? '<button class="btn sm ghost" data-alt="' + ex.exId + '">' + ICONS.swap + " תרגיל חלופי</button>" : "") +
      "</div></section>"
    );
  }

  // ------------------------------------------------------------ alternatives
  function openAlternatives(plan, day, ex) {
    var reasons = ["קשה לי לבצע נכון", "כואב לי", "המכשיר תפוס / אין", "רוצה גיוון"];
    openModal(
      "<h2 style='margin-top:0'>חלופה ל" + esc(ex.name) + "</h2>" +
      '<p class="muted small">למה צריך חלופה?</p>' +
      '<div class="chips wrap" style="flex-wrap:wrap">' + reasons.map(function (r) { return '<button class="chip" data-r="' + esc(r) + '" aria-pressed="false">' + esc(r) + "</button>"; }).join("") + "</div>" +
      '<label class="field"><span>פרטים נוספים (לא חובה)</span><input type="text" id="alt-more" maxlength="200" placeholder="למשל: כואב בברך השמאלית" /></label>' +
      '<button class="btn primary block" id="alt-go" style="margin-top:14px">חפש חלופות</button>' +
      '<div id="alt-out"></div>' +
      '<button class="btn ghost block" data-close="1" style="margin-top:10px">סגירה</button>',
      function (sheet) {
        var picked = "";
        sheet.querySelectorAll("[data-r]").forEach(function (c) {
          c.addEventListener("click", function () {
            sheet.querySelectorAll("[data-r]").forEach(function (o) { o.setAttribute("aria-pressed", "false"); });
            c.setAttribute("aria-pressed", "true");
            picked = c.dataset.r;
          });
        });
        sheet.querySelector("[data-close]").addEventListener("click", closeModal);
        $("#alt-go").addEventListener("click", async function () {
          var reason = [picked, $("#alt-more").value.trim()].filter(Boolean).join(". ");
          var out = $("#alt-out");
          out.innerHTML = '<div class="row" style="margin-top:16px"><div class="spinner"></div><span class="muted">מחפש חלופות מתאימות...</span></div>';
          $("#alt-go").disabled = true;
          try {
            var res = await api("POST", "/api/ai/alternatives", { planId: plan.planId, dayId: day.dayId, exId: ex.exId, reason: reason });
            out.innerHTML =
              (res.note ? '<div class="hint" style="margin-top:14px">' + esc(res.note) + "</div>" : "") +
              res.alternatives.map(function (a, i) {
                var e = a.exercise;
                return '<div class="card" style="margin-top:12px"><div class="ex-head"><div class="grow"><h3>' + esc(e.name) + "</h3>" +
                  '<div class="ex-target">' + esc(targetText(e)) + "</div></div>" +
                  '<a class="icon-btn" href="' + esc(videoUrl(e)) + '" target="_blank" rel="noopener" aria-label="סרטון הדגמה">' + ICONS.play + "</a></div>" +
                  '<p class="small" style="margin:8px 0 0">' + esc(a.why) + "</p>" +
                  (e.cues ? '<p class="muted small" style="margin:6px 0 0">' + esc(e.cues) + "</p>" : "") +
                  '<button class="btn sm primary" style="margin-top:10px" data-use="' + i + '">להחליף בתכנית</button></div>';
              }).join("") +
              '<p class="muted small" style="margin-top:10px">נשארו ' + res.aiCallsLeft + " בקשות AI להיום.</p>";
            out.querySelectorAll("[data-use]").forEach(function (b) {
              b.addEventListener("click", async function () {
                b.disabled = true;
                try {
                  await api("POST", "/api/plan/replace-exercise", { planId: plan.planId, dayId: day.dayId, exId: ex.exId, exercise: res.alternatives[Number(b.dataset.use)].exercise });
                  await loadPlan();
                  closeModal();
                  toast("התרגיל הוחלף בתכנית");
                  render();
                } catch (err) { toast(err.message); b.disabled = false; }
              });
            });
          } catch (err) {
            out.innerHTML = '<div class="error">' + esc(err.message) + "</div>";
          }
          $("#alt-go").disabled = false;
        });
      }
    );
  }

  // ------------------------------------------------------------ progress tab
  async function viewProgress(root) {
    root.innerHTML = '<div class="row" style="margin-top:24px"><div class="spinner"></div></div>';
    var data, logs;
    try {
      var r = await Promise.all([api("GET", "/api/progress"), api("GET", "/api/logs")]);
      data = r[0]; logs = r[1].logs;
    } catch (e) { root.innerHTML = '<div class="error">' + esc(e.message) + "</div>"; return; }

    if (!data.exercises.length) {
      root.innerHTML = "<h1>התקדמות</h1><div class='empty'>עוד אין אימונים רשומים. אחרי האימון הראשון יופיעו כאן גרפים.</div>";
      return;
    }
    var weekAgo = new Date(Date.now() - 7 * 864e5).toISOString().slice(0, 10);
    var thisWeek = data.workoutDates.filter(function (d) { return d >= weekAgo; }).length;
    var improved = data.exercises.filter(function (e) { return trend(e) > 0; }).length;

    root.innerHTML =
      "<h1>התקדמות</h1>" +
      '<div class="stats" style="margin-top:12px">' +
      '<div class="stat"><b class="num">' + data.workoutCount + "</b><span>אימונים בסך הכל</span></div>" +
      '<div class="stat"><b class="num">' + thisWeek + "</b><span>ב-7 ימים אחרונים</span></div>" +
      '<div class="stat"><b class="num">' + improved + "</b><span>תרגילים שהשתפרו</span></div></div>" +
      "<h2>לפי תרגיל</h2>" +
      data.exercises.map(function (e, i) {
        var t = trend(e);
        var unit = e.weighted ? ' ק"ג' : e.unit === "sec" ? " שנ'" : "";
        return '<button class="card prog-item" data-i="' + i + '"><div class="grow"><h3>' + esc(e.name) + "</h3>" +
          '<div class="muted small">' + e.series.length + " אימונים · אחרון " + heDate(e.series[e.series.length - 1].date) + "</div></div>" +
          sparkline(e) +
          '<div class="delta num ' + (t > 0 ? "up" : "") + '">' + (t > 0 ? "+" + fmt(t) + unit : t < 0 ? fmt(t) + unit : "—") + "</div></button>";
      }).join("") +
      "<h2>יומן אימונים</h2>" +
      logs.slice(0, 30).map(function (l) {
        return '<div class="card"><div class="row between"><h3>' + esc(l.dayName || "אימון") + ' · <span class="num">' + heDate(l.date) + "</span></h3>" +
          '<button class="btn sm ghost danger" data-del="' + l.logId + '">מחיקה</button></div>' +
          l.entries.map(function (en) { return '<div class="small" style="margin-top:6px"><b>' + esc(en.name) + '</b> <span class="muted num">' + esc(setsText(en.sets, en.weighted)) + "</span></div>"; }).join("") +
          (l.notes ? '<div class="muted small" style="margin-top:6px">' + esc(l.notes) + "</div>" : "") + "</div>";
      }).join("");

    root.querySelectorAll("[data-i]").forEach(function (b) {
      b.addEventListener("click", function () { openExerciseChart(data.exercises[Number(b.dataset.i)]); });
    });
    root.querySelectorAll("[data-del]").forEach(function (b) {
      b.addEventListener("click", async function () {
        if (!confirm("למחוק את האימון הזה?")) return;
        await api("DELETE", "/api/logs/" + b.dataset.del);
        await loadPlan();
        viewProgress(root);
      });
    });
  }

  function metric(e, p) { return e.weighted && p.topWeight > 0 ? p.topWeight : p.bestReps; }
  function trend(e) {
    if (e.series.length < 2) return 0;
    return Math.round((metric(e, e.series[e.series.length - 1]) - metric(e, e.series[0])) * 10) / 10;
  }
  function sparkline(e) {
    var pts = e.series.slice(-10).map(function (p) { return metric(e, p); });
    if (pts.length < 2) return "";
    var min = Math.min.apply(null, pts), max = Math.max.apply(null, pts), span = max - min || 1;
    var d = pts.map(function (v, i) {
      return (i ? "L" : "M") + (i * 60 / (pts.length - 1)).toFixed(1) + " " + (22 - ((v - min) / span) * 18).toFixed(1);
    }).join(" ");
    return '<svg width="60" height="26" viewBox="0 0 60 26" aria-hidden="true" style="flex:none"><path d="' + d + '" fill="none" stroke="var(--accent)" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/></svg>';
  }

  function openExerciseChart(e) {
    var useWeight = e.weighted && e.series.some(function (p) { return p.topWeight > 0; });
    var label = useWeight ? 'משקל מקסימלי (ק"ג)' : e.unit === "sec" ? "שניות (הסט הטוב)" : "חזרות (הסט הטוב)";
    openModal(
      "<h2 style='margin-top:0'>" + esc(e.name) + "</h2>" +
      '<p class="muted small">' + label + "</p>" +
      lineChart(e.series.map(function (p) { return { x: p.date, y: useWeight ? p.topWeight : p.bestReps }; })) +
      '<table class="table" style="margin-top:12px"><thead><tr><th>תאריך</th><th>סטים</th>' + (useWeight ? "<th>נפח</th>" : "") + "</tr></thead><tbody>" +
      e.series.slice().reverse().map(function (p) {
        return '<tr><td class="num">' + heDate(p.date) + '</td><td class="num">' + esc(setsText(p.sets, e.weighted)) + "</td>" + (useWeight ? '<td class="num">' + fmt(p.volume) + "</td>" : "") + "</tr>";
      }).join("") +
      "</tbody></table>" +
      '<button class="btn ghost block" data-close="1" style="margin-top:14px">סגירה</button>',
      function (sheet) { sheet.querySelector("[data-close]").addEventListener("click", closeModal); }
    );
  }

  function lineChart(points) {
    var W = 340, H = 180, pad = { l: 34, r: 12, t: 12, b: 26 };
    if (points.length === 1) points = [points[0], points[0]];
    var ys = points.map(function (p) { return p.y; });
    var min = Math.min.apply(null, ys), max = Math.max.apply(null, ys);
    if (min === max) { min -= 1; max += 1; }
    var lo = Math.floor(min - (max - min) * 0.1), hi = Math.ceil(max + (max - min) * 0.1);
    var x = function (i) { return pad.l + (i * (W - pad.l - pad.r)) / (points.length - 1); };
    var y = function (v) { return pad.t + (1 - (v - lo) / (hi - lo)) * (H - pad.t - pad.b); };
    var grid = "";
    for (var g = 0; g <= 3; g++) {
      var gv = lo + ((hi - lo) * g) / 3;
      grid += '<line x1="' + pad.l + '" x2="' + (W - pad.r) + '" y1="' + y(gv) + '" y2="' + y(gv) + '" stroke="var(--line)" />' +
        '<text x="' + (pad.l - 6) + '" y="' + (y(gv) + 4) + '" fill="var(--muted)" font-size="11" text-anchor="end">' + fmt(Math.round(gv * 10) / 10) + "</text>";
    }
    var path = points.map(function (p, i) { return (i ? "L" : "M") + x(i).toFixed(1) + " " + y(p.y).toFixed(1); }).join(" ");
    var dots = points.map(function (p, i) { return '<circle cx="' + x(i) + '" cy="' + y(p.y) + '" r="3.5" fill="var(--accent)"><title>' + heDate(p.x) + ": " + fmt(p.y) + "</title></circle>"; }).join("");
    var labels = [0, points.length - 1].map(function (i) {
      return '<text x="' + x(i) + '" y="' + (H - 6) + '" fill="var(--muted)" font-size="11" text-anchor="middle">' + heDate(points[i].x) + "</text>";
    }).join("");
    // Charts read left-to-right (oldest → newest) even in RTL.
    return '<svg class="chart" viewBox="0 0 ' + W + " " + H + '" direction="ltr" role="img" aria-label="גרף התקדמות">' + grid +
      '<path d="' + path + '" fill="none" stroke="var(--accent)" stroke-width="2.5" stroke-linejoin="round" stroke-linecap="round"/>' + dots + labels + "</svg>";
  }

  // ------------------------------------------------------------ plan tab
  function viewPlan(root) {
    var pd = state.planData;
    var plan = pd.plan, draft = pd.draft;
    var ai = state.config && state.config.aiEnabled;
    var html = "<h1>התכנית</h1>";
    if (draft) {
      html += '<div class="banner" style="margin-top:12px"><h3>טיוטת תכנית חדשה: ' + esc(draft.name) + "</h3>" +
        (draft.summary ? '<p class="small" style="margin:8px 0">' + esc(draft.summary) + "</p>" : "") +
        planDays(draft, false) +
        (draft.notes ? '<p class="muted small">' + esc(draft.notes) + "</p>" : "") +
        '<div class="row" style="margin-top:12px"><button class="btn primary" id="activate">להתחיל את התכנית החדשה</button><button class="btn ghost" id="discard">לבטל</button></div>' +
        '<p class="muted small" style="margin-bottom:0">ההיסטוריה נשמרת. תרגילים שחוזרים בתכנית החדשה ימשיכו מאיפה שעצרת.</p></div>';
    }
    if (plan) {
      html += "<h2>" + esc(plan.name) + "</h2>" + (plan.notes ? '<p class="muted small">' + esc(plan.notes) + "</p>" : "") + planDays(plan, true);
    }
    if (ai) {
      html += "<h2>תכנית חדשה לפי ההתקדמות</h2><div class='card'>" +
        '<p class="small" style="margin-top:0">Claude יבנה תכנית חדשה לפי הפרופיל, התכנית הנוכחית והתוצאות שרשמת. תוכל לראות אותה לפני שהיא מחליפה את הנוכחית.</p>' +
        '<label class="field"><span>משהו מיוחד שתרצה? (לא חובה)</span><textarea id="np-req" maxlength="500" placeholder="למשל: יותר עבודה על ידיים, 4 אימונים בשבוע, בלי לחיצת רגליים"></textarea></label>' +
        '<button class="btn primary block" id="np-go" style="margin-top:12px">צור תכנית חדשה</button><div id="np-out"></div></div>';
    }
    if (pd.archived && pd.archived.length) {
      html += "<h2>תכניות קודמות</h2>" + pd.archived.map(function (a) {
        return '<div class="card row between"><span>' + esc(a.name) + '</span><span class="muted small num">' + heDate((a.createdAt || "").slice(0, 10)) + "</span></div>";
      }).join("");
    }
    root.innerHTML = html;

    var act = $("#activate");
    if (act) act.addEventListener("click", async function () {
      await api("POST", "/api/plans/" + draft.planId + "/activate");
      storeSet(draftKey(), null);
      state.selectedDayId = null;
      await loadPlan();
      toast("התכנית החדשה פעילה");
      render();
    });
    var dis = $("#discard");
    if (dis) dis.addEventListener("click", async function () {
      if (!confirm("לבטל את הטיוטה?")) return;
      await api("DELETE", "/api/plans/" + draft.planId);
      await loadPlan();
      render();
    });
    var go = $("#np-go");
    if (go) go.addEventListener("click", async function () {
      go.disabled = true;
      $("#np-out").innerHTML = '<div class="row" style="margin-top:14px"><div class="spinner"></div><span class="muted">בונה תכנית... זה לוקח כחצי דקה</span></div>';
      try {
        await api("POST", "/api/ai/new-plan", { request: $("#np-req").value.trim() });
        await loadPlan();
        toast("הטיוטה מוכנה, תסתכל עליה למעלה");
        render();
        window.scrollTo({ top: 0, behavior: "smooth" });
      } catch (e) {
        $("#np-out").innerHTML = '<div class="error">' + esc(e.message) + "</div>";
        go.disabled = false;
      }
    });
    root.querySelectorAll("[data-video]").forEach(function (b) {
      b.addEventListener("click", function () {
        var p = b.dataset.video.split("|");
        var day = plan.days.find(function (d) { return d.dayId === p[0]; });
        var ex = day.exercises.find(function (e) { return e.exId === p[1]; });
        openVideoEditor(plan, day, ex);
      });
    });
  }

  function planDays(plan, editable) {
    return plan.days.map(function (d) {
      return '<div class="card"><h3>' + esc(d.name) + "</h3>" +
        d.exercises.map(function (e) {
          return '<div class="row" style="margin-top:10px;align-items:flex-start"><div style="flex:1;min-width:0">' +
            '<a href="' + esc(videoUrl(e)) + '" target="_blank" rel="noopener">' + esc(e.name) + "</a>" +
            '<div class="muted small">' + esc(targetText(e)) + "</div></div>" +
            (editable ? '<button class="btn sm ghost" data-video="' + d.dayId + "|" + e.exId + '" aria-label="קישור לסרטון">🎬</button>' : "") +
            "</div>";
        }).join("") + "</div>";
    }).join("");
  }

  function openVideoEditor(plan, day, ex) {
    openModal(
      "<h2 style='margin-top:0'>סרטון ל" + esc(ex.name) + "</h2>" +
      '<p class="muted small">ברירת המחדל היא חיפוש ביוטיוב. אפשר להדביק קישור לסרטון ספציפי שאהבתם.</p>' +
      '<label class="field"><span>קישור לסרטון</span><input type="url" id="vid" placeholder="https://www.youtube.com/watch?v=..." value="' + esc(ex.videoUrl || "") + '" /></label>' +
      '<div class="row" style="margin-top:14px"><button class="btn primary" id="vid-save">שמירה</button><button class="btn ghost" data-close="1">ביטול</button></div>',
      function (sheet) {
        sheet.querySelector("[data-close]").addEventListener("click", closeModal);
        $("#vid-save").addEventListener("click", async function () {
          try {
            await api("POST", "/api/plan/exercise-video", { planId: plan.planId, dayId: day.dayId, exId: ex.exId, videoUrl: $("#vid").value.trim() });
            await loadPlan();
            closeModal();
            render();
          } catch (e) { toast(e.message); }
        });
      }
    );
  }

  // ------------------------------------------------------------ profile tab
  function viewProfile(root) {
    var t = state.planData.trainee;
    var p = t.profile || {};
    var self = !state.viewingId;
    root.innerHTML =
      "<h1>פרופיל" + (self ? "" : " של " + esc(t.name)) + "</h1>" +
      '<p class="muted small">הפרטים האלה עוזרים ל-AI להתאים תרגילים ותכניות.</p>' +
      '<form id="pf" class="card">' +
      field("שם", '<input type="text" name="name" value="' + esc(t.name) + '" />') +
      field("גיל", '<input type="number" name="age" min="8" max="100" inputmode="numeric" value="' + esc(p.age || "") + '" />') +
      field("ניסיון באימוני כוח", '<input type="text" name="experience" placeholder="למשל: חצי שנה, מכיר את התרגילים הבסיסיים" value="' + esc(p.experience || "") + '" />') +
      field("מטרה", '<input type="text" name="goal" placeholder="למשל: כוח ומסת שריר" value="' + esc(p.goal || "") + '" />') +
      '<div class="row">' +
      '<div style="flex:1">' + field("אימונים בשבוע", '<input type="number" name="daysPerWeek" min="1" max="7" inputmode="numeric" value="' + esc(p.daysPerWeek || "") + '" />') + "</div>" +
      '<div style="flex:1">' + field("דקות לאימון", '<input type="number" name="sessionMinutes" min="15" max="180" inputmode="numeric" value="' + esc(p.sessionMinutes || "") + '" />') + "</div></div>" +
      '<label class="check"><input type="checkbox" name="trainsAlone" ' + (p.trainsAlone ? "checked" : "") + " /> מתאמן לבד (בלי מאמן או שומר)</label>" +
      field("הערות (פציעות, מגבלות, ציוד בחדר הכושר)", '<textarea name="notes" maxlength="600">' + esc(p.notes || "") + "</textarea>") +
      '<button class="btn primary block" style="margin-top:16px">שמירה</button></form>' +
      (self ? '<div class="card" style="margin-top:12px"><div class="muted small">מחובר כ-' + esc(state.me.email) + '</div><button class="btn ghost danger" id="logout" style="margin-top:8px">יציאה</button></div>' : "");

    $("#pf").addEventListener("submit", async function (e) {
      e.preventDefault();
      var f = new FormData(e.target);
      var num = function (k) { var v = f.get(k); return v ? Number(v) : null; };
      try {
        await api("PUT", "/api/profile", {
          name: f.get("name") || "", age: num("age"), experience: f.get("experience") || "", goal: f.get("goal") || "",
          daysPerWeek: num("daysPerWeek"), sessionMinutes: num("sessionMinutes"), trainsAlone: f.get("trainsAlone") === "on",
          notes: f.get("notes") || "",
        });
        await loadPlan();
        if (self) state.me = await api("GET", "/api/me");
        toast("נשמר");
      } catch (ex) { toast(ex.message); }
    });
    var lo = $("#logout");
    if (lo) lo.addEventListener("click", function () {
      setToken("");
      state.me = null;
      state.viewingId = null;
      render();
    });
  }
  function field(label, input) { return '<label class="field"><span>' + label + "</span>" + input + "</label>"; }

  // ------------------------------------------------------------ coach tab
  async function viewCoach(root) {
    root.innerHTML = '<div class="row" style="margin-top:24px"><div class="spinner"></div></div>';
    var data = await api("GET", "/api/coach/trainees");
    root.innerHTML =
      "<h1>מתאמנים</h1>" +
      data.trainees.map(function (t) {
        return '<button class="card prog-item" data-view="' + t.userId + '"><div class="grow"><h3>' + esc(t.name) + (t.userId === state.me.userId ? " (אני)" : "") + "</h3>" +
          '<div class="muted small">' + esc(t.email) + "</div></div>" +
          '<div class="small" style="text-align:end"><div class="num">' + t.workouts + ' אימונים</div><div class="muted">' + (t.lastWorkout ? "אחרון " + heDate(t.lastWorkout) : "עוד לא התאמן") + "</div></div></button>";
      }).join("") +
      "<h2>הוספת מתאמן</h2>" +
      '<form id="add-t" class="card">' +
      field("שם", '<input type="text" name="name" required />') +
      field("אימייל", '<input type="email" name="email" required />') +
      field("סיסמה ראשונית (לפחות 8 תווים)", '<input type="text" name="password" minlength="8" required autocomplete="off" />') +
      '<button class="btn primary block" style="margin-top:14px">הוספה</button>' +
      '<p class="muted small" style="margin-bottom:0">כל מתאמן חדש מקבל את תכנית ה-Full Body כנקודת התחלה.</p></form>';

    root.querySelectorAll("[data-view]").forEach(function (b) {
      b.addEventListener("click", async function () {
        state.viewingId = b.dataset.view === state.me.userId ? null : b.dataset.view;
        state.selectedDayId = null;
        await loadPlan();
        state.tab = "progress";
        render();
      });
    });
    $("#add-t").addEventListener("submit", async function (e) {
      e.preventDefault();
      var f = new FormData(e.target);
      try {
        await api("POST", "/api/coach/trainees", { name: f.get("name"), email: f.get("email"), password: f.get("password") });
        toast("המתאמן נוסף. שלח לו את פרטי הכניסה.");
        viewCoach(root);
      } catch (ex) { toast(ex.message); }
    });
  }

  // ------------------------------------------------------------ boot
  async function boot() {
    try { state.config = await api("GET", "/api/config"); } catch (e) { state.config = {}; }
    if (getToken()) {
      try {
        state.me = await api("GET", "/api/me");
        await loadPlan();
      } catch (e) { state.me = null; }
    }
    render();
  }
  boot();
})();
