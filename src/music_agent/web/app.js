const state = {
  plan: null,
  project: null,
  currentPlanStep: 0,
  planAnswers: {},
  authToken: localStorage.getItem("musicAgentToken") || "",
  currentUser: null,
  projectLibrary: [],
  renderPollTimer: null,
};

const elements = {
  loginForm: document.getElementById("login-form"),
  logoutBtn: document.getElementById("logout-btn"),
  loginUsername: document.getElementById("login-username"),
  loginPassword: document.getElementById("login-password"),
  sessionStateChip: document.getElementById("session-state-chip"),
  currentDisplayName: document.getElementById("current-display-name"),
  currentUsername: document.getElementById("current-username"),
  refreshProjectsBtn: document.getElementById("refresh-projects-btn"),
  projectLibrary: document.getElementById("project-library"),
  planForm: document.getElementById("plan-form"),
  renderProjectForm: document.getElementById("render-project-form"),
  reviseForm: document.getElementById("revise-form"),
  extendForm: document.getElementById("extend-form"),
  replaceForm: document.getElementById("replace-form"),
  messageBox: document.getElementById("message-box"),
  projectId: document.getElementById("project-id"),
  renderStatus: document.getElementById("render-status"),
  renderProvider: document.getElementById("render-provider"),
  previewTitle: document.getElementById("preview-title"),
  previewSubtitle: document.getElementById("preview-subtitle"),
  specGenre: document.getElementById("spec-genre"),
  specTempo: document.getElementById("spec-tempo"),
  specKey: document.getElementById("spec-key"),
  specVocal: document.getElementById("spec-vocal"),
  lyricsHook: document.getElementById("lyrics-hook"),
  lyricsDownloadBtn: document.getElementById("lyrics-download-btn"),
  scoreDownloadBtn: document.getElementById("score-download-btn"),
  lyricsContent: document.getElementById("lyrics-content"),
  arrangementStyle: document.getElementById("arrangement-style"),
  arrangementContent: document.getElementById("arrangement-content"),
  renderContent: document.getElementById("render-content"),
  pollRenderBtn: document.getElementById("poll-render-btn"),
  loadProjectBtn: document.getElementById("load-project-btn"),
  planWorkspace: document.getElementById("plan-workspace"),
  planSummary: document.getElementById("plan-summary"),
  planQuestions: document.getElementById("plan-questions"),
  planWorkingTitle: document.getElementById("plan-working-title"),
  planProgressChip: document.getElementById("plan-progress-chip"),
  planStepActions: document.getElementById("plan-step-actions"),
  planBackBtn: document.getElementById("plan-back-btn"),
  planNextBtn: document.getElementById("plan-next-btn"),
  reviewPlanBtn: document.getElementById("review-plan-btn"),
  resetPlanBtn: document.getElementById("reset-plan-btn"),
  planConfirmation: document.getElementById("plan-confirmation"),
  planFollowUp: document.getElementById("plan-follow-up"),
  planSelectionSummary: document.getElementById("plan-selection-summary"),
  extraRequirements: document.getElementById("extra-requirements"),
  generateFromPlanBtn: document.getElementById("generate-from-plan-btn"),
  renderStrategy: document.getElementById("render_strategy"),
  waitForRender: document.getElementById("wait_for_render"),
  customTitle: document.getElementById("custom_title"),
  idea: document.getElementById("idea"),
  languageHint: document.getElementById("language_hint"),
  references: document.getElementById("references"),
  projectRenderMode: document.getElementById("project-render-mode"),
  projectRenderWaitMode: document.getElementById("project-render-wait-mode"),
};

function setMessage(text, tone = "default") {
  elements.messageBox.classList.remove("is-error", "is-success", "is-loading");
  if (tone === "error") {
    elements.messageBox.classList.add("is-error");
  } else if (tone === "success") {
    elements.messageBox.classList.add("is-success");
  } else if (tone === "loading") {
    elements.messageBox.classList.add("is-loading");
  }

  elements.messageBox.innerHTML = `<span class="console-dot"></span><p>${escapeHtml(text)}</p>`;
}

function escapeHtml(value) {
  return String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#039;");
}

function splitReferences(value) {
  return value
    .split(/[,，\n]/)
    .map((item) => item.trim())
    .filter(Boolean);
}

function unique(items) {
  return [...new Set(items.filter(Boolean))];
}

function requireAuth() {
  if (!state.authToken) {
    throw new Error("请先登录后再操作项目。");
  }
}

function authHeaders(headers = {}) {
  const nextHeaders = { ...headers };
  if (state.authToken) {
    nextHeaders.Authorization = `Bearer ${state.authToken}`;
  }
  return nextHeaders;
}

async function apiRequest(url, options = {}) {
  const isFormData = options.body instanceof FormData;
  const response = await fetch(url, {
    headers: {
      ...(isFormData ? {} : { "Content-Type": "application/json" }),
      ...authHeaders(options.headers || {}),
    },
    ...options,
  });

  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    const detail = data?.detail || data?.message || "请求失败";
    if (response.status === 401) {
      clearAuthState();
      renderSessionState();
      renderProjectLibrary([]);
    }
    throw new Error(detail);
  }
  return data;
}

function clearAuthState() {
  state.authToken = "";
  state.currentUser = null;
  stopRenderPolling();
  localStorage.removeItem("musicAgentToken");
}

function stopRenderPolling() {
  if (state.renderPollTimer) {
    window.clearTimeout(state.renderPollTimer);
    state.renderPollTimer = null;
  }
}

function scheduleRenderPolling(delayMs = 6000) {
  stopRenderPolling();
  state.renderPollTimer = window.setTimeout(() => {
    pollRender({ silent: true }).catch((error) => setMessage(error.message, "error"));
  }, delayMs);
}

function saveAuthToken(token) {
  state.authToken = token;
  localStorage.setItem("musicAgentToken", token);
}

function renderSessionState() {
  if (!state.currentUser) {
    elements.sessionStateChip.textContent = "未登录";
    elements.currentDisplayName.textContent = "-";
    elements.currentUsername.textContent = "-";
    return;
  }

  elements.sessionStateChip.textContent = "已登录";
  elements.currentDisplayName.textContent = state.currentUser.display_name || "-";
  elements.currentUsername.textContent = state.currentUser.username || "-";
}

function renderProjectLibrary(projects) {
  state.projectLibrary = projects || [];
  if (!state.currentUser) {
    elements.projectLibrary.classList.add("empty-state");
    elements.projectLibrary.textContent = "登录后，这里会显示你的项目列表。";
    return;
  }
  if (!projects?.length) {
    elements.projectLibrary.classList.add("empty-state");
    elements.projectLibrary.textContent = "你还没有保存的项目。先生成一首歌，项目就会落到你的个人空间里。";
    return;
  }

  elements.projectLibrary.classList.remove("empty-state");
  elements.projectLibrary.innerHTML = projects
    .map(
      (project) => `
        <article class="project-card">
          <div>
            <h4>${escapeHtml(project.title || "未命名作品")}</h4>
            <p>${escapeHtml(project.genre || "-")} · ${escapeHtml(project.mode || "-")}</p>
            <div class="project-meta">
              <span>ID ${escapeHtml(project.project_id)}</span>
              <span>${escapeHtml(project.render_status || "未渲染")}</span>
              <span>${project.has_lyrics ? "有歌词" : "无歌词"}</span>
            </div>
          </div>
          <div class="project-card-actions">
            <button type="button" class="button button-secondary compact" data-project-id="${escapeHtml(project.project_id)}">打开项目</button>
          </div>
        </article>
      `,
    )
    .join("");
}

async function loadCurrentUser() {
  if (!state.authToken) {
    clearAuthState();
    renderSessionState();
    return;
  }

  try {
    const data = await apiRequest("/v1/auth/me");
    state.currentUser = data.user;
    renderSessionState();
    await refreshProjectLibrary();
  } catch (error) {
    setMessage(error.message, "error");
  }
}

async function refreshProjectLibrary() {
  if (!state.authToken) {
    renderProjectLibrary([]);
    return;
  }
  const data = await apiRequest("/v1/projects");
  renderProjectLibrary(data.projects || []);
}

function projectEndpoint() {
  if (!state.project?.project_id) {
    throw new Error("当前还没有可操作的项目，请先完成一次生成。");
  }
  return `/v1/projects/${state.project.project_id}`;
}

function updatePlanProgress() {
  const total = state.plan?.questions?.length || 0;
  const step = total ? Math.min(state.currentPlanStep + 1, total) : 0;
  elements.planProgressChip.textContent = `Step ${step} / ${total}`;
}

function getStoredAnswer(questionKey) {
  return state.planAnswers[questionKey] || { optionId: null, customText: "" };
}

function storePlanAnswer(questionKey) {
  const checked = document.querySelector(`input[name="plan-${questionKey}"]:checked`);
  const customField = document.querySelector(`[data-custom-for="${questionKey}"]`);
  state.planAnswers[questionKey] = {
    optionId: checked ? checked.value : null,
    customText: customField ? customField.value.trim() : "",
  };
}

function ensureCurrentQuestionAnswered() {
  const question = state.plan?.questions?.[state.currentPlanStep];
  if (!question) {
    return true;
  }

  storePlanAnswer(question.key);
  const answer = getStoredAnswer(question.key);
  if (!answer.optionId) {
    throw new Error(`请先完成“${question.label}”这一题。`);
  }
  return true;
}

function renderCompletedPlanSteps() {
  return (state.plan?.questions || [])
    .slice(0, state.currentPlanStep)
    .map((question) => {
      const answer = getStoredAnswer(question.key);
      const option = question.options.find((item) => item.option_id === answer.optionId);
      const detail = answer.customText ? `${option?.label || "-"}；补充：${answer.customText}` : option?.label || "-";
      return `
        <article class="plan-step plan-step-complete">
          <div class="plan-step-index">${escapeHtml(String(question.key).slice(0, 1).toUpperCase())}</div>
          <div class="plan-step-body">
            <p class="plan-step-label">${escapeHtml(question.label)}</p>
            <p class="plan-step-answer">${escapeHtml(detail)}</p>
          </div>
        </article>
      `;
    })
    .join("");
}

function renderCurrentPlanStep() {
  const question = state.plan?.questions?.[state.currentPlanStep];
  if (!question) {
    elements.planQuestions.classList.add("empty-state");
    elements.planQuestions.textContent = "这次规划没有给出可选项，可以直接补充需求后再生成。";
    elements.planStepActions.classList.add("hidden");
    return;
  }

  const stored = getStoredAnswer(question.key);
  const options = question.options
    .map((option) => {
      const checked = option.option_id === stored.optionId ? "checked" : "";
      return `
        <label class="choice-card">
          <input type="radio" name="plan-${question.key}" value="${escapeHtml(option.option_id)}" ${checked} />
          <div>
            <strong>${escapeHtml(option.label)}</strong>
            <p>${escapeHtml(option.description)}</p>
          </div>
        </label>
      `;
    })
    .join("");

  const otherField = question.allow_other
    ? `
      <label class="field inline-other">
        <span>其他补充（可选）</span>
        <input
          type="text"
          data-custom-for="${escapeHtml(question.key)}"
          value="${escapeHtml(stored.customText)}"
          placeholder="${escapeHtml(question.other_placeholder || "如果你有更细的要求，可以写在这里。")}"
        />
      </label>
    `
    : "";

  elements.planQuestions.classList.remove("empty-state");
  elements.planQuestions.innerHTML = `
    <div class="plan-step-stack">
      ${renderCompletedPlanSteps()}
      <fieldset class="plan-card plan-card-active" data-question-key="${escapeHtml(question.key)}">
        <legend>${escapeHtml(question.label)}</legend>
        <p class="plan-helper">${escapeHtml(question.helper_text || "")}</p>
        <div class="choice-list">${options}</div>
        ${otherField}
      </fieldset>
    </div>
  `;

  elements.planStepActions.classList.remove("hidden");
  elements.planBackBtn.disabled = state.currentPlanStep === 0;
  elements.planNextBtn.textContent =
    state.currentPlanStep === state.plan.questions.length - 1 ? "完成并确认" : "跳到下一题";
  updatePlanProgress();
}

function renderPlan(plan) {
  state.plan = plan;
  state.currentPlanStep = 0;
  state.planAnswers = {};

  elements.planWorkspace.classList.remove("hidden");
  elements.planConfirmation.classList.add("hidden");
  elements.extraRequirements.value = "";
  elements.customTitle.value = plan.working_title || "";
  elements.planWorkingTitle.textContent = plan.working_title || "待命名";
  elements.planFollowUp.textContent =
    plan.follow_up_prompt || "还有其他要求吗？如果没有，我们就按当前需求开始生成。";

  const summaryBits = [
    `<div class="arrangement-block"><h4>Summary</h4><p>${escapeHtml(plan.summary || "-")}</p></div>`,
    `<div class="arrangement-block"><h4>Creative Brief</h4><p>${escapeHtml(plan.creative_brief || "-")}</p></div>`,
    `<div class="arrangement-block"><h4>Budget Note</h4><p>${escapeHtml(plan.budget_note || "-")}</p></div>`,
  ];

  if (plan.suggested_references?.length) {
    const tags = plan.suggested_references.map((item) => `<span>${escapeHtml(item)}</span>`).join("");
    summaryBits.push(`
      <div class="arrangement-block">
        <h4>Suggested References</h4>
        <div class="tag-row">${tags}</div>
      </div>
    `);
  }

  elements.planSummary.classList.remove("empty-state");
  elements.planSummary.innerHTML = summaryBits.join("");
  renderCurrentPlanStep();
}

function getSelectedPlanDecisions() {
  if (!state.plan?.questions?.length) {
    throw new Error("还没有可确认的规划结果，请先生成计划选项。");
  }

  return state.plan.questions.map((question) => {
    const answer = getStoredAnswer(question.key);
    if (!answer.optionId) {
      throw new Error(`请先完成“${question.label}”这一题。`);
    }

    const selectedOption = question.options.find((option) => option.option_id === answer.optionId);
    return {
      question,
      selectedOption,
      customText: answer.customText,
    };
  });
}

function renderPlanSelectionSummary(decisions) {
  const summaryItems = decisions
    .map(({ question, selectedOption, customText }) => {
      const base = `${question.label}: ${selectedOption?.label || "-"}`;
      return `<li>${escapeHtml(customText ? `${base}；补充：${customText}` : base)}</li>`;
    })
    .join("");

  elements.planSelectionSummary.classList.remove("empty-state");
  elements.planSelectionSummary.innerHTML = `
    <div class="arrangement-block">
      <h4>Final Brief</h4>
      <p>${escapeHtml(state.plan.summary || "-")}</p>
    </div>
    <div class="arrangement-block">
      <h4>Locked Decisions</h4>
      <ul class="summary-list">${summaryItems}</ul>
    </div>
  `;
}

function resolveMode(decisions) {
  const modeDecision = decisions.find(({ question }) => question.key === "mode");
  const value = modeDecision?.selectedOption?.value;
  if (["full_song", "instrumental", "lyrics_only"].includes(value)) {
    return value;
  }
  return state.plan?.suggested_mode || "full_song";
}

function resolveLanguage(decisions) {
  const languageDecision = decisions.find(({ question }) => question.key === "language");
  const value = languageDecision?.selectedOption?.value;
  if (["zh-CN", "en", "ja", "ko"].includes(value)) {
    return value;
  }
  return state.plan?.suggested_language || elements.languageHint.value || "zh-CN";
}

function buildComposedIdea(decisions, extraRequirements) {
  const decisionLines = decisions.map(({ question, selectedOption, customText }) => {
    const detail = customText
      ? `${selectedOption?.value || selectedOption?.label}; extra: ${customText}`
      : selectedOption?.value || selectedOption?.label || "";
    return `- ${question.label}: ${detail}`;
  });

  return [
    `Original idea: ${elements.idea.value.trim()}`,
    `Planning summary: ${state.plan?.summary || ""}`,
    `Creative brief: ${state.plan?.creative_brief || ""}`,
    "Locked decisions:",
    ...decisionLines,
    `Additional requirements: ${extraRequirements || "None"}`,
  ].join("\n");
}

function buildComposePayload() {
  const decisions = getSelectedPlanDecisions();
  const mode = resolveMode(decisions);
  const language = resolveLanguage(decisions);
  const extraRequirements = elements.extraRequirements.value.trim();
  const renderNow = elements.renderStrategy.value === "render_now";
  const vocalDecision = decisions.find(({ question }) => question.key === "vocal");
  const forceInstrumental =
    mode === "instrumental" ||
    Boolean(vocalDecision?.selectedOption?.value && vocalDecision.selectedOption.value.toLowerCase().includes("instrumental"));

  return {
    idea: buildComposedIdea(decisions, extraRequirements),
    mode,
    language,
    references: unique([
      ...splitReferences(elements.references.value),
      ...(state.plan?.suggested_references || []),
    ]),
    force_instrumental: forceInstrumental,
    render: renderNow && mode !== "lyrics_only",
    wait_for_render: renderNow && elements.waitForRender.checked,
    custom_title: elements.customTitle.value.trim() || state.plan?.working_title || null,
  };
}

function renderLyrics(lyrics) {
  if (!lyrics?.candidates?.length) {
    elements.lyricsHook.textContent = "无歌词";
    elements.lyricsContent.classList.add("empty-state");
    elements.lyricsContent.textContent = "当前模式没有生成歌词，或者上游只生成了伴奏。";
    return;
  }

  const selected = lyrics.candidates[lyrics.selected_index || 0];
  elements.lyricsHook.textContent = selected.hook || "已生成";
  elements.lyricsContent.classList.remove("empty-state");

  const sections = selected.sections
    .map(
      (section) => `
        <section class="lyric-section">
          <h4>${escapeHtml(section.label.replace(/_/g, " "))}</h4>
          <p>${escapeHtml(section.text)}</p>
        </section>
      `,
    )
    .join("");

  elements.lyricsContent.innerHTML = `
    <div class="arrangement-block">
      <h4>${escapeHtml(selected.title)}</h4>
      <p>${escapeHtml(selected.rationale || "")}</p>
    </div>
    ${sections}
  `;
}

function renderArrangement(arrangement, spec) {
  if (!arrangement) {
    elements.arrangementStyle.textContent = "-";
    elements.arrangementContent.classList.add("empty-state");
    elements.arrangementContent.textContent = "等待编曲计划。";
    return;
  }

  elements.arrangementStyle.textContent = arrangement.style || "-";
  elements.arrangementContent.classList.remove("empty-state");

  const tags = [...(arrangement.tags || []), ...(spec?.mood || [])]
    .filter(Boolean)
    .slice(0, 8)
    .map((tag) => `<span>${escapeHtml(tag)}</span>`)
    .join("");

  const sections = (arrangement.sections || []).map((item) => `<span>${escapeHtml(item)}</span>`).join("");

  elements.arrangementContent.innerHTML = `
    <div class="arrangement-block">
      <h4>Prompt</h4>
      <p>${escapeHtml(arrangement.prompt || "-")}</p>
    </div>
    <div class="arrangement-block">
      <h4>Tags</h4>
      <div class="tag-row">${tags || "<span>暂无标签</span>"}</div>
    </div>
    <div class="arrangement-block">
      <h4>Sections</h4>
      <div class="tag-row">${sections || "<span>暂无分段</span>"}</div>
    </div>
  `;
}

function renderArtifacts(render) {
  if (!render?.artifacts?.length) {
    elements.renderContent.classList.add("empty-state");
    elements.renderContent.textContent =
      render?.raw_response?.message ||
      "还没有渲染结果。确认需求并生成后，这里会出现音频、标题和下载链接。";
    return;
  }

  elements.renderContent.classList.remove("empty-state");
  elements.renderContent.innerHTML = render.artifacts
    .map((artifact) => {
      const audio = artifact.audio_url ? `<audio controls preload="none" src="${artifact.audio_url}"></audio>` : "";
      const links = [
        render?.task_id
          ? `<a class="button button-secondary compact" href="/v1/renders/${encodeURIComponent(render.task_id)}/artifacts/${encodeURIComponent(artifact.audio_id)}/download">下载真实音频</a>`
          : "",
        artifact.audio_url ? `<a href="${artifact.audio_url}" target="_blank" rel="noreferrer">打开音频</a>` : "",
        artifact.stream_url ? `<a href="${artifact.stream_url}" target="_blank" rel="noreferrer">打开流地址</a>` : "",
        artifact.image_url ? `<a href="${artifact.image_url}" target="_blank" rel="noreferrer">打开封面</a>` : "",
      ]
        .filter(Boolean)
        .join("");

      return `
        <article class="artifact-card">
          <h4>${escapeHtml(artifact.title || "Untitled")}</h4>
          <p>Audio ID: ${escapeHtml(artifact.audio_id || "-")}</p>
          <p>时长: ${artifact.duration_seconds ? `${artifact.duration_seconds}s` : "生成中"}</p>
          <p>标签: ${escapeHtml(artifact.tags || "-")}</p>
          ${audio}
          <div class="artifact-links">${links}</div>
        </article>
      `;
    })
    .join("");
}

function renderProject(project) {
  state.project = project;

  const render = project.latest_render;
  const artifact = render?.artifacts?.[0];

  elements.projectId.textContent = project.project_id || "尚未创建";
  elements.renderStatus.textContent = render?.status || "未渲染";
  elements.renderProvider.textContent = render?.provider || "-";
  elements.previewTitle.textContent = project.arrangement?.title || "未命名作品";
  elements.previewSubtitle.textContent = project.original_idea || "输入一个想法，右侧会开始出现歌曲骨架。";

  elements.specGenre.textContent = project.spec?.genre || "-";
  elements.specTempo.textContent = project.spec?.tempo_bpm ? `${project.spec.tempo_bpm} BPM` : "-";
  elements.specKey.textContent = project.spec?.key || "-";
  elements.specVocal.textContent = project.spec?.vocal_style || (project.mode === "instrumental" ? "Instrumental" : "-");

  elements.projectRenderMode.value = project.mode === "instrumental" ? "instrumental" : "full_song";

  if (project.project_id && project.lyrics?.candidates?.length) {
    elements.lyricsDownloadBtn.href = `/v1/projects/${project.project_id}/lyrics.txt`;
    elements.lyricsDownloadBtn.classList.remove("is-disabled-link");
    elements.lyricsDownloadBtn.removeAttribute("aria-disabled");
  } else {
    elements.lyricsDownloadBtn.href = "#";
    elements.lyricsDownloadBtn.classList.add("is-disabled-link");
    elements.lyricsDownloadBtn.setAttribute("aria-disabled", "true");
  }

  if (project.project_id) {
    elements.scoreDownloadBtn.href = `/v1/projects/${project.project_id}/score.musicxml`;
    elements.scoreDownloadBtn.classList.remove("is-disabled-link");
    elements.scoreDownloadBtn.removeAttribute("aria-disabled");
  } else {
    elements.scoreDownloadBtn.href = "#";
    elements.scoreDownloadBtn.classList.add("is-disabled-link");
    elements.scoreDownloadBtn.setAttribute("aria-disabled", "true");
  }

  renderLyrics(project.lyrics);
  renderArrangement(project.arrangement, project.spec);
  renderArtifacts(render);
  if (render?.status === "PENDING") {
    scheduleRenderPolling();
  } else {
    stopRenderPolling();
  }

  if (artifact?.audio_id) {
    document.getElementById("extend-audio-id").placeholder = artifact.audio_id;
    document.getElementById("replace-audio-id").placeholder = artifact.audio_id;
  }
}

async function handleLogin(event) {
  event.preventDefault();
  const submit = event.submitter || elements.loginForm.querySelector('button[type="submit"]');
  try {
    submit.disabled = true;
    setMessage("正在验证账号并载入你的个人工作台。", "loading");
    const data = await apiRequest("/v1/auth/login", {
      method: "POST",
      body: JSON.stringify({
        username: elements.loginUsername.value.trim(),
        password: elements.loginPassword.value,
      }),
      headers: {},
    });
    saveAuthToken(data.token);
    state.currentUser = data.user;
    renderSessionState();
    elements.loginPassword.value = "";
    await refreshProjectLibrary();
    setMessage(data.message || "登录成功。你的项目空间已经就绪。", "success");
  } catch (error) {
    setMessage(error.message, "error");
  } finally {
    submit.disabled = false;
  }
}

async function handleLogout() {
  try {
    await apiRequest("/v1/auth/logout", { method: "POST" });
  } catch (_error) {
    // Ignore logout transport failures and clear local state anyway.
  }
  clearAuthState();
  renderSessionState();
  renderProjectLibrary([]);
  setMessage("已退出登录。重新登录后才能读取和保存你的项目。", "success");
}

async function handlePlan(event) {
  event.preventDefault();
  const submit = event.submitter || elements.planForm.querySelector('button[type="submit"]');
  try {
    submit.disabled = true;
    setMessage("正在分析你的想法，并把关键需求拆成几个可确认的选项。", "loading");

    const payload = {
      idea: elements.idea.value.trim(),
      language_hint: elements.languageHint.value,
      references: splitReferences(elements.references.value),
    };

    const data = await apiRequest("/v1/plan", {
      method: "POST",
      body: JSON.stringify(payload),
    });
    renderPlan(data.plan);
    setMessage(data.message || "计划选项已准备好。现在会按步骤逐题确认。", "success");
  } catch (error) {
    setMessage(error.message, "error");
  } finally {
    submit.disabled = false;
  }
}

function handleNextPlanStep() {
  try {
    ensureCurrentQuestionAnswered();
    if (!state.plan?.questions?.length) {
      return;
    }

    if (state.currentPlanStep < state.plan.questions.length - 1) {
      state.currentPlanStep += 1;
      renderCurrentPlanStep();
      return;
    }

    openPlanConfirmation();
  } catch (error) {
    setMessage(error.message, "error");
  }
}

function handlePreviousPlanStep() {
  if (state.currentPlanStep === 0) {
    return;
  }

  const currentQuestion = state.plan?.questions?.[state.currentPlanStep];
  if (currentQuestion) {
    storePlanAnswer(currentQuestion.key);
  }
  state.currentPlanStep -= 1;
  renderCurrentPlanStep();
}

function handleReviewPlan() {
  try {
    ensureCurrentQuestionAnswered();
    openPlanConfirmation();
  } catch (error) {
    setMessage(error.message, "error");
  }
}

function openPlanConfirmation() {
  const decisions = getSelectedPlanDecisions();
  renderPlanSelectionSummary(decisions);
  elements.planConfirmation.classList.remove("hidden");
  elements.planConfirmation.scrollIntoView({ behavior: "smooth", block: "start" });
  setMessage("需求已汇总。最后看看还有没有其他要求，确认后再开始生成。", "success");
}

function resetPlanWorkspace() {
  state.plan = null;
  state.currentPlanStep = 0;
  state.planAnswers = {};
  elements.planWorkspace.classList.add("hidden");
  elements.planConfirmation.classList.add("hidden");
  elements.planStepActions.classList.add("hidden");
  elements.planProgressChip.textContent = "Step 0 / 0";
  elements.planSummary.classList.add("empty-state");
  elements.planSummary.textContent = "规划结果会出现在这里。";
  elements.planQuestions.classList.add("empty-state");
  elements.planQuestions.textContent = "生成计划后，这里会以逐题方式展开问题。";
  elements.planSelectionSummary.classList.add("empty-state");
  elements.planSelectionSummary.textContent = "选项确认后，这里会汇总最终制作简报。";
  setMessage("计划已重置。你可以重写想法，或者继续沿用当前创意重新规划。");
}

function handlePlanQuestionInteraction(event) {
  const target = event.target;
  if (!(target instanceof HTMLElement)) {
    return;
  }

  const question = state.plan?.questions?.[state.currentPlanStep];
  if (!question) {
    return;
  }

  if (target.matches(`input[name="plan-${question.key}"]`)) {
    storePlanAnswer(question.key);
    window.clearTimeout(handlePlanQuestionInteraction.autoAdvanceTimer);
    handlePlanQuestionInteraction.autoAdvanceTimer = window.setTimeout(() => {
      handleNextPlanStep();
    }, 180);
    return;
  }

  if (target.matches(`[data-custom-for="${question.key}"]`)) {
    storePlanAnswer(question.key);
  }
}

handlePlanQuestionInteraction.autoAdvanceTimer = null;

async function handleGenerateFromPlan() {
  const button = elements.generateFromPlanBtn;
  try {
    requireAuth();
    button.disabled = true;
    const payload = buildComposePayload();
    const renderLabel = payload.render ? "并准备调用音乐生成" : "但这次只先保存规划";
    setMessage(`正在整理最终 brief，${renderLabel}。`, "loading");

    const data = await apiRequest("/v1/compose", {
      method: "POST",
      body: JSON.stringify(payload),
    });
    renderProject(data.project);
    await refreshProjectLibrary();
    setMessage(data.message || "项目已创建。", "success");
  } catch (error) {
    setMessage(error.message, "error");
  } finally {
    button.disabled = false;
  }
}

async function handleRenderProject(event) {
  event.preventDefault();
  const submit = event.submitter || elements.renderProjectForm.querySelector('button[type="submit"]');
  try {
    requireAuth();
    submit.disabled = true;
    setMessage("正在基于当前确认好的歌词和编曲方案发起正式生成。", "loading");
    const data = await apiRequest(`${projectEndpoint()}/render`, {
      method: "POST",
      body: JSON.stringify({
        mode: elements.projectRenderMode.value,
        wait_for_render: elements.projectRenderWaitMode.value === "sync",
      }),
    });
    renderProject(data.project);
    await refreshProjectLibrary();
    setMessage(data.message || "曲目生成任务已发起。", "success");
  } catch (error) {
    setMessage(error.message, "error");
  } finally {
    submit.disabled = false;
  }
}

async function handleRevise(event) {
  event.preventDefault();
  try {
    requireAuth();
    setMessage("正在根据你的反馈重新打磨这首歌。", "loading");
    const feedback = document.getElementById("revise-feedback").value.trim();
    const data = await apiRequest(`${projectEndpoint()}/revise`, {
      method: "POST",
      body: JSON.stringify({
        feedback,
        render: document.getElementById("revise-render").checked,
        wait_for_render: false,
      }),
    });
    renderProject(data.project);
    await refreshProjectLibrary();
    setMessage(data.message || "修订完成。", "success");
  } catch (error) {
    setMessage(error.message, "error");
  }
}

async function handleExtend(event) {
  event.preventDefault();
  try {
    requireAuth();
    setMessage("正在请求延长版本，让歌曲继续往前走。", "loading");
    const data = await apiRequest(`${projectEndpoint()}/extend`, {
      method: "POST",
      body: JSON.stringify({
        feedback: document.getElementById("extend-feedback").value.trim(),
        continue_at_seconds: Number(document.getElementById("continue-at").value || 0),
        audio_id: document.getElementById("extend-audio-id").value.trim() || null,
        wait_for_render: false,
      }),
    });
    renderProject(data.project);
    await refreshProjectLibrary();
    setMessage(data.message || "已发起续写。", "success");
  } catch (error) {
    setMessage(error.message, "error");
  }
}

async function handleReplace(event) {
  event.preventDefault();
  try {
    requireAuth();
    setMessage("正在尝试发起片段替换。", "loading");
    const data = await apiRequest(`${projectEndpoint()}/replace-section`, {
      method: "POST",
      body: JSON.stringify({
        feedback: document.getElementById("replace-feedback").value.trim(),
        infill_start_seconds: Number(document.getElementById("replace-start").value || 0),
        infill_end_seconds: Number(document.getElementById("replace-end").value || 0),
        audio_id: document.getElementById("replace-audio-id").value.trim() || null,
        wait_for_render: false,
      }),
    });
    renderProject(data.project);
    await refreshProjectLibrary();
    setMessage(data.message || "片段替换任务已创建。", "success");
  } catch (error) {
    setMessage(error.message, "error");
  }
}

async function pollRender(options = {}) {
  const { silent = false } = options;
  try {
    requireAuth();
    const taskId = state.project?.latest_render?.task_id;
    if (!taskId) {
      throw new Error("当前项目还没有可轮询的渲染任务。");
    }

    if (!silent) {
      setMessage("正在刷新渲染状态。", "loading");
    }
    const render = await apiRequest(`/v1/renders/${taskId}`);
    state.project.latest_render = render;
    renderProject(state.project);

    if (render.raw_response?.message) {
      if (!silent) {
        setMessage(render.raw_response.message, "error");
      }
      return;
    }

    if (!silent) {
      setMessage(`状态已刷新：${render.status}`, "success");
    }
  } catch (error) {
    stopRenderPolling();
    setMessage(error.message, "error");
  }
}

async function loadProject(projectId) {
  const nextProjectId = projectId || window.prompt("输入要读取的 Project ID");
  if (!nextProjectId) {
    return;
  }
  try {
    requireAuth();
    setMessage("正在读取项目。", "loading");
    const data = await apiRequest(`/v1/projects/${nextProjectId}`);
    renderProject(data.project);
    setMessage(data.message || "项目已加载。", "success");
  } catch (error) {
    setMessage(error.message, "error");
  }
}

function handleLibraryClick(event) {
  const button = event.target.closest("[data-project-id]");
  if (!button) {
    return;
  }
  loadProject(button.getAttribute("data-project-id"));
}

elements.loginForm.addEventListener("submit", handleLogin);
elements.logoutBtn.addEventListener("click", handleLogout);
elements.refreshProjectsBtn.addEventListener("click", () => refreshProjectLibrary().catch((error) => setMessage(error.message, "error")));
elements.projectLibrary.addEventListener("click", handleLibraryClick);
elements.planForm.addEventListener("submit", handlePlan);
elements.renderProjectForm.addEventListener("submit", handleRenderProject);
elements.reviewPlanBtn.addEventListener("click", handleReviewPlan);
elements.resetPlanBtn.addEventListener("click", resetPlanWorkspace);
elements.planBackBtn.addEventListener("click", handlePreviousPlanStep);
elements.planNextBtn.addEventListener("click", handleNextPlanStep);
elements.planQuestions.addEventListener("change", handlePlanQuestionInteraction);
elements.planQuestions.addEventListener("input", handlePlanQuestionInteraction);
elements.generateFromPlanBtn.addEventListener("click", handleGenerateFromPlan);
elements.reviseForm.addEventListener("submit", handleRevise);
elements.extendForm.addEventListener("submit", handleExtend);
elements.replaceForm.addEventListener("submit", handleReplace);
elements.pollRenderBtn.addEventListener("click", pollRender);
elements.loadProjectBtn.addEventListener("click", () => loadProject());

renderSessionState();
renderProjectLibrary([]);
loadCurrentUser().catch((error) => setMessage(error.message, "error"));
setMessage("计划模式已就绪。先登录你的账号，然后开始确认需求并保存到你自己的项目空间。");
