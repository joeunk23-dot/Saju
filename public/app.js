/* 사주 서재 — 프론트엔드 (외부 라이브러리 없음) */
(() => {
  "use strict";

  const TOPIC_TITLES = {
    marriage: { icon: "💍", title: "결혼 시기 · 배우자 사주", desc: "배우자궁과 인연의 별, 대운·세운으로 읽는 결혼의 때" },
    newyear: { icon: "🐍", title: "2027 신년운세", desc: "2027 丁未년의 총운과 열두 달의 흐름" },
    nature: { icon: "🌿", title: "나의 기질 · 타고난 성향", desc: "일간과 오행의 균형, 강한 십성과 나를 살리는 환경" },
  };

  const ELEM = {
    "木": { label: "목", cls: "e-mok", color: "var(--e-mok)" },
    "火": { label: "화", cls: "e-hwa", color: "var(--e-hwa)" },
    "土": { label: "토", cls: "e-to", color: "var(--e-to)" },
    "金": { label: "금", cls: "e-geum", color: "var(--e-geum)" },
    "水": { label: "수", cls: "e-su", color: "var(--e-su)" },
  };
  const ELEM_ORDER = ["木", "火", "土", "金", "水"];
  const POS_LABEL = { year: "년주", month: "월주", day: "일주", hour: "시주" };

  const state = { topic: "marriage", payload: null, chart: null, report: null };

  const $ = (sel, root = document) => root.querySelector(sel);
  const $$ = (sel, root = document) => Array.from(root.querySelectorAll(sel));

  function el(tag, cls, text) {
    const node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text !== undefined && text !== null) node.textContent = text;
    return node;
  }

  /* ---------------- 초기화 ---------------- */
  function fillSelects() {
    const year = $("#year");
    const thisYear = new Date().getFullYear();
    year.appendChild(new Option("연도", ""));
    for (let y = thisYear; y >= 1900; y--) year.appendChild(new Option(`${y}년`, String(y)));

    const month = $("#month");
    month.appendChild(new Option("월", ""));
    for (let m = 1; m <= 12; m++) month.appendChild(new Option(`${m}월`, String(m)));

    const day = $("#day");
    day.appendChild(new Option("일", ""));

    const hour = $("#hour");
    for (let h = 0; h < 24; h++) hour.appendChild(new Option(`${String(h).padStart(2, "0")}시`, String(h)));
    hour.value = "12";
    const minute = $("#minute");
    for (let m = 0; m < 60; m++) minute.appendChild(new Option(`${String(m).padStart(2, "0")}분`, String(m)));
    minute.value = "0";
  }

  function refreshDays() {
    const year = Number($("#year").value) || 2000;
    const month = Number($("#month").value) || 1;
    const lunar = $('input[name="calendar"]:checked').value === "lunar";
    const prev = $("#day").value;
    let max = 31;
    if (lunar) {
      max = 30;
    } else {
      max = new Date(year, month, 0).getDate();
    }
    const day = $("#day");
    day.innerHTML = "";
    day.appendChild(new Option("일", ""));
    for (let d = 1; d <= max; d++) day.appendChild(new Option(`${d}일`, String(d)));
    if (prev && Number(prev) <= max) day.value = prev;
  }

  function syncTimeState() {
    const unknown = $("#time-unknown").checked;
    $("#hour").disabled = unknown;
    $("#minute").disabled = unknown;
  }

  function syncCalendarState() {
    const lunar = $('input[name="calendar"]:checked').value === "lunar";
    $("#leap-field").hidden = !lunar;
    if (!lunar) $("#leap").checked = false;
    refreshDays();
  }

  function selectTopic(topic, scope = document) {
    state.topic = topic;
    $$(".topic-card", scope).forEach((card) => {
      const on = card.dataset.topic === topic;
      card.classList.toggle("is-selected", on);
      card.setAttribute("aria-checked", on ? "true" : "false");
    });
  }

  /* ---------------- 이벤트 ---------------- */
  function bind() {
    document.addEventListener("click", (ev) => {
      const pick = ev.target.closest(".topic-card[data-topic]");
      if (!pick) return;
      if (pick.closest("#switch-topics")) return; // 결과 화면의 전환 버튼은 따로 처리
      selectTopic(pick.dataset.topic, pick.closest(".topic-grid") || document);
      if (window.matchMedia("(max-width: 760px)").matches) {
        $("#birth-form").scrollIntoView({ behavior: "smooth", block: "start" });
      }
    });

    document.addEventListener("keydown", (ev) => {
      const card = ev.target.closest('.topic-card[role="radio"]');
      if (!card) return;
      if (ev.key !== "ArrowRight" && ev.key !== "ArrowLeft") return;
      ev.preventDefault();
      const cards = $$('.topic-card[role="radio"]', card.parentElement);
      const i = cards.indexOf(card);
      const next = cards[(i + (ev.key === "ArrowRight" ? 1 : cards.length - 1)) % cards.length];
      next.focus();
      next.click();
    });

    $$('input[name="calendar"]').forEach((r) => r.addEventListener("change", syncCalendarState));
    $("#year").addEventListener("change", refreshDays);
    $("#month").addEventListener("change", refreshDays);
    $("#time-unknown").addEventListener("change", syncTimeState);

    $("#birth-form").addEventListener("submit", onSubmit);
    $("#print-btn").addEventListener("click", () => window.print());
    $("#print-btn-2").addEventListener("click", () => window.print());
    $("#copy-btn").addEventListener("click", copySiteLink);
    $("#home-btn").addEventListener("click", () => {
      history.pushState({ view: "home" }, "", location.pathname);
      showHome();
    });
    window.addEventListener("popstate", () => {
      if (!$("#view-result").hidden) showHome();
    });
  }

  /* ---------------- 제출 ---------------- */
  function collect() {
    const name = $("#name").value.trim();
    const gender = $('input[name="gender"]:checked').value;
    const calendar = $('input[name="calendar"]:checked').value;
    const leap = calendar === "lunar" && $("#leap").checked;
    const year = $("#year").value;
    const month = $("#month").value;
    const day = $("#day").value;
    const timeUnknown = $("#time-unknown").checked;
    if (!year || !month || !day) throw new Error("생년월일을 모두 선택해 주세요.");
    const time = timeUnknown ? null : `${$("#hour").value.padStart(2, "0")}:${$("#minute").value.padStart(2, "0")}`;
    return {
      topic: state.topic, name, gender, calendar, leap,
      year: Number(year), month: Number(month), day: Number(day),
      time, time_unknown: timeUnknown,
    };
  }

  async function onSubmit(ev) {
    ev.preventDefault();
    const errorBox = $("#form-error");
    errorBox.hidden = true;
    let payload;
    try {
      payload = collect();
    } catch (err) {
      showFormError(err.message);
      return;
    }
    await requestReport(payload, { scroll: true });
  }

  async function requestReport(payload, opts = {}) {
    const btn = $("#submit-btn");
    const label = $(".btn-label", btn);
    const loading = $(".btn-loading", btn);
    btn.disabled = true;
    label.hidden = true;
    loading.hidden = false;
    setBusy(true);
    try {
      const res = await fetch("/api/report", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      let data;
      try {
        data = await res.json();
      } catch (e) {
        throw new Error("서버 응답을 읽지 못했어요. 잠시 후 다시 시도해 주세요.");
      }
      if (!res.ok || !data.ok) throw new Error(data.error || "리포트를 만들지 못했어요.");
      state.payload = payload;
      state.chart = data.chart;
      state.report = data.report;
      renderResult();
      showResult();
      history.pushState({ view: "result", topic: payload.topic }, "", location.pathname);
      if (opts.scroll) window.scrollTo({ top: 0, behavior: "auto" });
    } catch (err) {
      if (!$("#view-result").hidden) {
        toast(err.message || "문제가 생겼어요. 잠시 후 다시 시도해 주세요.");
      } else {
        showFormError(err.message || "문제가 생겼어요. 잠시 후 다시 시도해 주세요.");
      }
    } finally {
      btn.disabled = false;
      label.hidden = false;
      loading.hidden = true;
      setBusy(false);
    }
  }

  function setBusy(on) {
    document.body.setAttribute("aria-busy", on ? "true" : "false");
  }

  function showFormError(msg) {
    const box = $("#form-error");
    box.textContent = msg;
    box.hidden = false;
    box.scrollIntoView({ behavior: "smooth", block: "center" });
  }

  /* ---------------- 화면 전환 ---------------- */
  function showHome() {
    document.body.classList.remove("result-mode");
    $("#view-result").hidden = true;
    $("#view-home").hidden = false;
    document.title = "사주 서재 · 무료 상세 사주 리포트";
    window.scrollTo({ top: 0, behavior: "auto" });
  }

  function showResult() {
    document.body.classList.add("result-mode");
    $("#view-home").hidden = true;
    $("#view-result").hidden = false;
    const r = state.report;
    document.title = `${r.title} · 사주 서재`;
  }

  /* ---------------- 결과 렌더 ---------------- */
  function renderResult() {
    const { chart, report } = state;
    $("#result-kicker").textContent = report.kicker || "";
    $("#result-title").textContent = report.title || "";

    const b = chart.birth || {};
    const bits = [];
    if (report.name) bits.push(report.name);
    bits.push(b.gender === "M" ? "남성" : "여성");
    bits.push(`양력 ${b.solar}`);
    if (b.lunar) bits.push(`음력 ${b.lunar}`);
    bits.push(b.time_unknown ? "출생시간 모름" : `출생시간 ${b.time}`);
    $("#result-meta").textContent = bits.join(" · ");

    renderChart(chart);
    renderReport(report);
    renderSwitchers(report.topic);
    setupToc();
  }

  function renderChart(chart) {
    const wrap = $("#pillars");
    wrap.innerHTML = "";
    const order = ["hour", "day", "month", "year"];
    order.forEach((pos) => {
      const pillar = (chart.pillars || {})[pos];
      const cell = el("div", "pillar");
      cell.appendChild(el("span", "pos", POS_LABEL[pos]));
      if (!pillar) {
        cell.classList.add("is-empty");
        cell.appendChild(el("span", "god", "시간 모름"));
        cell.appendChild(el("span", "char", "—"));
        cell.appendChild(el("span", "unseong", "시주 없이 계산"));
        wrap.appendChild(cell);
        return;
      }
      const tg = (chart.ten_gods || {})[pos] || {};
      const stem = pillar[0];
      const branch = pillar[1];
      const stemElem = chartElemOfStem(stem);
      const branchElem = chartElemOfBranch(branch);
      cell.appendChild(el("span", "god", tg.stem_god || ""));
      cell.appendChild(el("span", "char " + (ELEM[stemElem] ? ELEM[stemElem].cls : ""), stem));
      cell.appendChild(el("span", "god", tg.branch_god || ""));
      cell.appendChild(el("span", "char branch " + (ELEM[branchElem] ? ELEM[branchElem].cls : ""), branch));
      cell.appendChild(el("span", "unseong", tg.unseong || ""));
      wrap.appendChild(cell);
    });

    const pct = chart.elements || {};
    $("#chart-summary").textContent = `일간 ${chart.day_master} · ${chart.day_master_read || ""} · ${chart.strength} · ${chart.gyeokguk}`;

    const bars = $("#bars");
    bars.innerHTML = "";
    ELEM_ORDER.forEach((e) => {
      const v = Number(pct[e] || 0);
      const row = el("div", "bar-row");
      const label = el("span", "bar-label");
      label.appendChild(el("b", null, e));
      label.appendChild(document.createTextNode(ELEM[e].label));
      const track = el("span", "bar-track");
      const fill = el("span", "bar-fill");
      fill.style.width = `${Math.max(v, 1.2)}%`;
      fill.style.background = ELEM[e].color;
      track.appendChild(fill);
      row.appendChild(label);
      row.appendChild(track);
      row.appendChild(el("span", "bar-value", `${v.toFixed(1)}%`));
      bars.appendChild(row);
    });

    const note = [];
    if (chart.birth && chart.birth.time_unknown) note.push("출생시간을 몰라 시주를 비우고 년·월·일 세 기둥으로 계산했습니다.");
    if (!chart.birth || !chart.birth.lunar) note.push("음력 변환은 1900~2050년만 지원합니다.");
    $("#chart-note").textContent = note.join(" ");

    const chips = $("#chart-chips");
    chips.innerHTML = "";
    const chip = (k, v) => {
      const li = document.createElement("li");
      li.appendChild(el("b", null, k));
      li.appendChild(document.createTextNode(v));
      chips.appendChild(li);
    };
    chip("일간", `${chart.day_master} · ${chart.day_master_read || ""}`);
    chip("세력", chart.strength || "-");
    chip("격국", chart.gyeokguk || "-");
    const ys = chart.yongsin || {};
    chip("용신", [ys.primary, ys.secondary].filter(Boolean).join(" · ") || "-");
  }

  // 원국 글자의 오행 (서버 계산과 같은 표를 프론트에서도 유지)
  const STEM_ELEM = { "甲": "木", "乙": "木", "丙": "火", "丁": "火", "戊": "土", "己": "土", "庚": "金", "辛": "金", "壬": "水", "癸": "水" };
  const BRANCH_ELEM = { "子": "水", "丑": "土", "寅": "木", "卯": "木", "辰": "土", "巳": "火", "午": "火", "未": "土", "申": "金", "酉": "金", "戌": "土", "亥": "水" };
  const chartElemOfStem = (s) => STEM_ELEM[s] || "土";
  const chartElemOfBranch = (b) => BRANCH_ELEM[b] || "土";

  function renderReport(report) {
    $("#report-lede").textContent = report.lede || "";

    const keys = $("#report-keys");
    keys.innerHTML = "";
    (report.key_points || []).forEach((k) => keys.appendChild(el("li", null, k)));

    const host = $("#report-chapters");
    host.innerHTML = "";
    (report.chapters || []).forEach((ch, i) => {
      const sec = el("section", "chapter");
      sec.id = `ch-${i + 1}`;
      const h2 = el("h2");
      h2.appendChild(el("span", "num", String(i + 1).padStart(2, "0")));
      h2.appendChild(document.createTextNode(ch.title));
      sec.appendChild(h2);
      if (ch.subtitle) sec.appendChild(el("p", "sub", ch.subtitle));
      (ch.paragraphs || []).forEach((p) => {
        if (p && p.trim()) sec.appendChild(el("p", null, p));
      });
      if (ch.bullets && ch.bullets.length) {
        const ul = el("ul", "chapter-bullets");
        ch.bullets.forEach((b) => ul.appendChild(el("li", null, b)));
        sec.appendChild(ul);
      }
      if (ch.table) sec.appendChild(renderTable(ch.table));
      host.appendChild(sec);
    });

    const basis = $("#report-basis");
    basis.innerHTML = "";
    (report.basis || []).forEach((b) => basis.appendChild(el("li", null, b)));
    $("#report-note").textContent = report.note || "";

    const chars = report.chars || 0;
    const mins = Math.max(3, Math.round(chars / 480));
    $("#read-time").textContent = `약 ${mins}분 분량 · ${chars.toLocaleString()}자`;
  }

  function renderTable(t) {
    const wrap = el("div", "table-wrap");
    const table = el("table", "data-table");
    if (t.caption) {
      const cap = el("caption", null, t.caption);
      table.appendChild(cap);
    }
    const thead = document.createElement("thead");
    const hr = document.createElement("tr");
    (t.head || []).forEach((h) => hr.appendChild(el("th", null, h)));
    thead.appendChild(hr);
    table.appendChild(thead);
    const tbody = document.createElement("tbody");
    (t.rows || []).forEach((row) => {
      const tr = document.createElement("tr");
      row.forEach((cell, idx) => {
        const td = document.createElement("td");
        const head = (t.head || [])[idx] || "";
        if (head === "지수") {
          td.className = "num-cell";
          const n = Number(cell);
          td.textContent = cell;
          td.classList.add(n >= 70 ? "score-high" : n >= 55 ? "score-mid" : "score-low");
        } else if (head === "흐름") {
          td.className = "flow-cell";
          td.textContent = cell;
        } else {
          td.textContent = cell;
          if (head === "월" || head === "절입" || head === "월건") td.style.whiteSpace = "nowrap";
        }
        tr.appendChild(td);
      });
      tbody.appendChild(tr);
    });
    table.appendChild(tbody);
    wrap.appendChild(table);
    return wrap;
  }

  function renderSwitchers(current) {
    const host = $("#switch-topics");
    host.innerHTML = "";
    Object.keys(TOPIC_TITLES).forEach((key) => {
      const meta = TOPIC_TITLES[key];
      const isCurrent = key === current;
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "topic-card" + (isCurrent ? " is-selected" : "");
      btn.dataset.topic = key;
      btn.disabled = isCurrent;
      btn.appendChild(el("span", "topic-icon", meta.icon));
      btn.appendChild(el("strong", "topic-title", meta.title));
      btn.appendChild(el("span", "topic-desc", isCurrent ? "지금 읽고 있는 리포트" : meta.desc));
      btn.appendChild(el("span", "topic-pick", "읽는 중"));
      btn.addEventListener("click", () => {
        if (isCurrent) return;
        const payload = { ...state.payload, topic: key };
        requestReport(payload, { scroll: true });
      });
      host.appendChild(btn);
    });
  }

  /* ---------------- 목차 ---------------- */
  let observer = null;
  function setupToc() {
    const list = $("#toc-list");
    list.innerHTML = "";
    const chapters = $$(".chapter");
    chapters.forEach((ch, i) => {
      const li = document.createElement("li");
      const a = document.createElement("a");
      a.href = `#${ch.id}`;
      a.textContent = `${String(i + 1).padStart(2, "0")} ${$("h2", ch).textContent.replace(/^\d+/, "").trim()}`;
      li.appendChild(a);
      list.appendChild(li);
    });
    if (observer) observer.disconnect();
    observer = new IntersectionObserver((entries) => {
      entries.forEach((entry) => {
        if (!entry.isIntersecting) return;
        $$("#toc-list a").forEach((a) => a.classList.toggle("is-active", a.getAttribute("href") === `#${entry.target.id}`));
      });
    }, { rootMargin: "-20% 0px -65% 0px" });
    chapters.forEach((ch) => observer.observe(ch));
  }

  /* ---------------- 링크 복사 / 토스트 ---------------- */
  async function copySiteLink() {
    const url = location.origin + "/";
    try {
      await navigator.clipboard.writeText(url);
      toast("사이트 링크를 복사했어요");
    } catch (e) {
      const ta = document.createElement("textarea");
      ta.value = url;
      ta.setAttribute("readonly", "");
      ta.style.position = "fixed";
      ta.style.opacity = "0";
      document.body.appendChild(ta);
      ta.select();
      try {
        document.execCommand("copy");
        toast("사이트 링크를 복사했어요");
      } catch (e2) {
        toast("복사하지 못했어요. 주소창의 링크를 복사해 주세요.");
      }
      document.body.removeChild(ta);
    }
  }

  let toastTimer = null;
  function toast(msg) {
    const t = $("#toast");
    t.textContent = msg;
    t.hidden = false;
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => { t.hidden = true; }, 2600);
  }

  /* ---------------- 시작 ---------------- */
  fillSelects();
  refreshDays();
  syncTimeState();
  syncCalendarState();
  bind();
})();
