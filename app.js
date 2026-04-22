const state = {
  library: [],
  user: null,
  selectedCourseId: null,
  selectedDeckId: null,
  session: null,
};

const elements = {
  courseCount: document.getElementById("course-count"),
  courseList: document.getElementById("course-list"),
  deckList: document.getElementById("deck-list"),
  emptyState: document.getElementById("empty-state"),
  selectedCourseTitle: document.getElementById("selected-course-title"),
  selectedCourseDescription: document.getElementById("selected-course-description"),
  selectedCourseMeta: document.getElementById("selected-course-meta"),
  studyPanel: document.getElementById("study-panel"),
  scorePanel: document.getElementById("score-panel"),
  studyCourseLabel: document.getElementById("study-course-label"),
  studyDeckTitle: document.getElementById("study-deck-title"),
  studyDeckDescription: document.getElementById("study-deck-description"),
  questionCounter: document.getElementById("question-counter"),
  filterRow: document.getElementById("filter-row"),
  progressFill: document.getElementById("progress-fill"),
  questionCard: document.getElementById("question-card"),
  prevButton: document.getElementById("prev-btn"),
  nextButton: document.getElementById("next-btn"),
  shuffleButton: document.getElementById("shuffle-btn"),
  scoreTitle: document.getElementById("score-title"),
  scoreNumber: document.getElementById("score-number"),
  scoreCopy: document.getElementById("score-copy"),
  scoreBreakdown: document.getElementById("score-breakdown"),
  restartButton: document.getElementById("restart-btn"),
  retryMissedButton: document.getElementById("retry-missed-btn"),
  uploadInput: document.getElementById("library-upload"),
  clearImportsButton: document.getElementById("clear-imports-btn"),
  importStatus: document.getElementById("import-status"),
  authGuestView: document.getElementById("auth-guest-view"),
  authUserView: document.getElementById("auth-user-view"),
  authDisplayName: document.getElementById("auth-display-name"),
  authUsername: document.getElementById("auth-username"),
  authPassword: document.getElementById("auth-password"),
  signUpButton: document.getElementById("sign-up-btn"),
  signInButton: document.getElementById("sign-in-btn"),
  signOutButton: document.getElementById("sign-out-btn"),
  authUserName: document.getElementById("auth-user-name"),
  authUserCopy: document.getElementById("auth-user-copy"),
  authStatus: document.getElementById("auth-status"),
};

function slugify(value, fallback) {
  const normalized = String(value || "")
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-+|-+$/g, "");
  return normalized || fallback;
}

function clone(value) {
  return JSON.parse(JSON.stringify(value));
}

function normalizeQuestion(question, index) {
  const type = question.type === "mc" ? "mc" : "open";
  const normalized = {
    id: question.id || `question-${index + 1}`,
    category: question.category || question.cat || "general",
    type,
    prompt: question.prompt || question.q || `Question ${index + 1}`,
    hint: question.hint || "",
    thinkPrompt: question.thinkPrompt || question.think || "",
  };

  if (type === "mc") {
    normalized.options = Array.isArray(question.options) ? question.options : question.opts;
    normalized.answerIndex = Number.isInteger(question.answerIndex) ? question.answerIndex : question.ans;
    normalized.explanation = question.explanation || question.exp || "";

    if (!Array.isArray(normalized.options) || normalized.options.length < 2) {
      throw new Error(`Multiple-choice question "${normalized.prompt}" needs at least two options.`);
    }
    if (!Number.isInteger(normalized.answerIndex) || normalized.answerIndex < 0 || normalized.answerIndex >= normalized.options.length) {
      throw new Error(`Multiple-choice question "${normalized.prompt}" has an invalid answer index.`);
    }
  } else {
    normalized.answerText = question.answerText || question.ans || "";
    if (!normalized.answerText) {
      throw new Error(`Open question "${normalized.prompt}" needs answerText.`);
    }
  }

  return normalized;
}

function normalizeDeck(deck, index) {
  const questions = Array.isArray(deck.questions) ? deck.questions.map(normalizeQuestion) : [];
  if (!questions.length) {
    throw new Error(`Deck "${deck.title || `Deck ${index + 1}`}" has no questions.`);
  }

  return {
    id: deck.id || slugify(deck.title, `deck-${index + 1}`),
    title: deck.title || `Deck ${index + 1}`,
    description: deck.description || "",
    mode: deck.mode || "mixed",
    questions,
  };
}

function normalizeCourse(course, index) {
  const decks = Array.isArray(course.decks) ? course.decks.map(normalizeDeck) : [];
  if (!decks.length) {
    throw new Error(`Course "${course.title || `Course ${index + 1}`}" has no decks.`);
  }

  return {
    id: course.id || slugify(course.title, `course-${index + 1}`),
    title: course.title || `Course ${index + 1}`,
    subject: course.subject || "General",
    description: course.description || "",
    accent: course.accent || "ember",
    isBuiltin: Boolean(course.isBuiltin),
    isOwned: Boolean(course.isOwned),
    decks,
  };
}

function normalizeLibraryPayload(payload) {
  const rawCourses = Array.isArray(payload) ? payload : payload.courses;
  if (!Array.isArray(rawCourses)) {
    throw new Error("Library response is invalid.");
  }
  return rawCourses.map(normalizeCourse);
}

async function apiFetch(url, options = {}) {
  const response = await fetch(url, {
    credentials: "same-origin",
    ...options,
    headers: {
      "Content-Type": "application/json",
      ...(options.headers || {}),
    },
  });

  let payload = {};
  try {
    payload = await response.json();
  } catch {
    payload = {};
  }

  if (!response.ok) {
    throw new Error(payload.error || "Request failed.");
  }

  return payload;
}

async function fetchSession() {
  const payload = await apiFetch("/api/session", { headers: {} });
  state.user = payload.user || null;
}

async function fetchLibrary() {
  const payload = await apiFetch("/api/library", { headers: {} });
  state.library = normalizeLibraryPayload(payload);
}

async function refreshLibrary({ preserveSelection = true } = {}) {
  const previousCourseId = preserveSelection ? state.selectedCourseId : null;
  await fetchLibrary();
  if (previousCourseId && state.library.some((course) => course.id === previousCourseId)) {
    state.selectedCourseId = previousCourseId;
  } else {
    state.selectedCourseId = state.library[0]?.id || null;
  }

  if (state.selectedDeckId) {
    const course = courseById(state.selectedCourseId);
    if (!deckById(course, state.selectedDeckId)) {
      state.selectedDeckId = null;
      state.session = null;
    }
  }
}

function courseById(courseId) {
  return state.library.find((course) => course.id === courseId) || null;
}

function deckById(course, deckId) {
  return course?.decks.find((deck) => deck.id === deckId) || null;
}

function setImportStatus(message, isError = false) {
  elements.importStatus.textContent = message;
  elements.importStatus.style.color = isError ? "var(--red-text)" : "var(--accent-deep)";
}

function setAuthStatus(message, isError = false) {
  elements.authStatus.textContent = message;
  elements.authStatus.style.color = isError ? "var(--red-text)" : "var(--accent-deep)";
}

function clearAuthFields() {
  elements.authDisplayName.value = "";
  elements.authUsername.value = "";
  elements.authPassword.value = "";
}

function renderAuth() {
  const signedIn = Boolean(state.user);
  elements.authGuestView.hidden = signedIn;
  elements.authUserView.hidden = !signedIn;

  if (signedIn) {
    elements.authUserName.textContent = state.user.displayName || state.user.username;
    elements.authUserCopy.textContent = `Signed in as ${state.user.username}. Your imported courses are tied to this account.`;
    setAuthStatus(`Signed in as ${state.user.username}.`);
  } else {
    setAuthStatus("Guest mode: built-in and legacy shared courses only.");
  }

  elements.uploadInput.disabled = !signedIn;
  elements.clearImportsButton.disabled = !signedIn;
}

function renderCourses() {
  elements.courseCount.textContent = `${state.library.length} ${state.library.length === 1 ? "course" : "courses"}`;
  elements.courseList.innerHTML = "";

  state.library.forEach((course) => {
    const button = document.createElement("button");
    button.type = "button";
    button.className = `course-card${course.id === state.selectedCourseId ? " active" : ""}`;
    button.innerHTML = `
      <p class="course-title">${course.title}</p>
      <p class="course-copy">${course.description || "No description provided."}</p>
      <div class="meta-row">
        <span class="meta-chip">${course.subject}</span>
        <span class="meta-chip">${course.decks.length} decks</span>
        <span class="meta-chip">${course.isBuiltin ? "Built-in" : course.isOwned ? "Your course" : "Shared"}</span>
      </div>
    `;
    button.addEventListener("click", () => selectCourse(course.id));
    elements.courseList.appendChild(button);
  });
}

function renderCourseHeader(course) {
  if (!course) {
    elements.selectedCourseTitle.textContent = "Choose a class";
    elements.selectedCourseDescription.textContent = "Pick a course on the left to see its decks and start a study session.";
    elements.selectedCourseMeta.innerHTML = "";
    return;
  }

  const ownershipLabel = course.isBuiltin ? "Shared built-in course" : course.isOwned ? "Owned by you" : "Shared course";
  elements.selectedCourseTitle.textContent = course.title;
  elements.selectedCourseDescription.textContent = course.description || "No description provided.";
  elements.selectedCourseMeta.innerHTML = `
    <span class="meta-chip">${course.subject}</span>
    <span class="meta-chip">${course.decks.length} decks</span>
    <span class="meta-chip">${course.decks.reduce((sum, deck) => sum + deck.questions.length, 0)} total questions</span>
    <span class="meta-chip">${ownershipLabel}</span>
  `;
}

function renderDecks(course) {
  elements.deckList.innerHTML = "";

  if (!course) {
    elements.deckList.innerHTML = `<p class="subtle">No course selected yet.</p>`;
    return;
  }

  course.decks.forEach((deck) => {
    const button = document.createElement("button");
    button.type = "button";
    button.className = `deck-card${deck.id === state.selectedDeckId ? " active" : ""}`;
    button.innerHTML = `
      <p class="deck-title">${deck.title}</p>
      <p class="deck-copy">${deck.description || "No description provided."}</p>
      <div class="meta-row">
        <span class="meta-chip">${deck.mode}</span>
        <span class="meta-chip">${deck.questions.length} questions</span>
      </div>
    `;
    button.addEventListener("click", () => startDeck(course.id, deck.id));
    elements.deckList.appendChild(button);
  });
}

function createSession(course, deck, questionsOverride) {
  const questions = clone(questionsOverride || deck.questions);
  return {
    courseId: course.id,
    deckId: deck.id,
    title: deck.title,
    description: deck.description,
    sourceQuestions: clone(deck.questions),
    activeQuestions: questions,
    currentIndex: 0,
    filter: "all",
    answered: new Array(questions.length).fill(null),
    revealed: new Array(questions.length).fill(false),
  };
}

function startDeck(courseId, deckId, questionsOverride = null) {
  state.selectedCourseId = courseId;
  state.selectedDeckId = deckId;

  const course = courseById(courseId);
  const deck = deckById(course, deckId);
  if (!course || !deck) {
    return;
  }

  state.session = createSession(course, deck, questionsOverride);
  renderApp();
}

function selectCourse(courseId) {
  state.selectedCourseId = courseId;
  state.selectedDeckId = null;
  state.session = null;
  renderApp();
}

function currentQuestion() {
  return state.session?.activeQuestions[state.session.currentIndex] || null;
}

function categoriesForQuestions(questions) {
  const map = new Map();
  questions.forEach((question) => {
    map.set(question.category, (map.get(question.category) || 0) + 1);
  });
  return Array.from(map.entries());
}

function categoryLabel(category) {
  return String(category)
    .replace(/[-_]+/g, " ")
    .replace(/\b\w/g, (match) => match.toUpperCase());
}

function renderFilters(session) {
  const categories = categoriesForQuestions(session.sourceQuestions);
  elements.filterRow.innerHTML = "";

  const allButton = document.createElement("button");
  allButton.type = "button";
  allButton.className = `filter-chip${session.filter === "all" ? " active" : ""}`;
  allButton.textContent = `All (${session.sourceQuestions.length})`;
  allButton.addEventListener("click", () => applyFilter("all"));
  elements.filterRow.appendChild(allButton);

  categories.forEach(([category, count]) => {
    const button = document.createElement("button");
    button.type = "button";
    button.className = `filter-chip${session.filter === category ? " active" : ""}`;
    button.textContent = `${categoryLabel(category)} (${count})`;
    button.addEventListener("click", () => applyFilter(category));
    elements.filterRow.appendChild(button);
  });
}

function renderQuestionCard(session) {
  const question = currentQuestion();
  if (!question) {
    elements.questionCard.innerHTML = `<p class="subtle">This deck has no questions in the current filter.</p>`;
    return;
  }

  const answerState = session.answered[session.currentIndex];
  const isRevealed = session.revealed[session.currentIndex];

  let html = `
    <div class="question-badge">${categoryLabel(question.category)} · ${question.type === "mc" ? "Multiple choice" : "Open response"}</div>
    <h3 class="question-prompt">${question.prompt}</h3>
  `;

  if (question.hint) {
    html += `<p class="hint"><strong>Hint:</strong> ${question.hint}</p>`;
  }

  if (question.thinkPrompt) {
    html += `<p class="think-prompt">${question.thinkPrompt}</p>`;
  }

  if (question.type === "mc") {
    html += `<div class="options">`;
    question.options.forEach((option, index) => {
      let className = "option-btn";
      if (answerState !== null) {
        if (index === question.answerIndex) {
          className += " correct";
        } else if (index === answerState) {
          className += " wrong";
        }
      }
      html += `<button class="${className}" type="button" data-answer-index="${index}" ${answerState !== null ? "disabled" : ""}>${option}</button>`;
    });
    html += `</div>`;

    if (answerState !== null) {
      const correct = answerState === question.answerIndex;
      html += `<div class="feedback ${correct ? "correct" : "wrong"}"><strong>${correct ? "Correct." : "Not quite."}</strong> ${question.explanation || ""}</div>`;
    }
  } else {
    html += `<p class="question-subtle">Think through your answer, then reveal the model answer and mark your result.</p>`;
    html += `<button class="ghost-btn" id="reveal-answer-btn" type="button">${isRevealed ? "Hide model answer" : "Show model answer"}</button>`;

    if (isRevealed) {
      html += `<div class="answer-block">${question.answerText}</div>`;
    }

    if (answerState === null) {
      html += `
        <div class="mark-row">
          <button class="mark-btn got" type="button" data-mark="got">I got it</button>
          <button class="mark-btn missed" type="button" data-mark="missed">I missed it</button>
        </div>
      `;
    } else {
      const correct = answerState === true;
      html += `<div class="result-chip ${correct ? "correct" : "wrong"}">${correct ? "Marked correct" : "Marked for review"}</div>`;
    }
  }

  elements.questionCard.innerHTML = html;

  elements.questionCard.querySelectorAll("[data-answer-index]").forEach((button) => {
    button.addEventListener("click", () => answerMultipleChoice(Number(button.dataset.answerIndex)));
  });

  const revealButton = document.getElementById("reveal-answer-btn");
  if (revealButton) {
    revealButton.addEventListener("click", toggleReveal);
  }

  elements.questionCard.querySelectorAll("[data-mark]").forEach((button) => {
    button.addEventListener("click", () => markOpen(button.dataset.mark === "got"));
  });
}

function renderStudyPanel(session) {
  const course = courseById(session.courseId);
  const total = session.activeQuestions.length;

  elements.studyCourseLabel.textContent = course?.title || "";
  elements.studyDeckTitle.textContent = session.title;
  elements.studyDeckDescription.textContent = session.description || "No description provided.";
  elements.questionCounter.textContent = `Question ${session.currentIndex + 1} of ${total}`;
  elements.progressFill.style.width = total ? `${((session.currentIndex + 1) / total) * 100}%` : "0%";
  elements.prevButton.disabled = session.currentIndex === 0;
  elements.nextButton.textContent = session.currentIndex === total - 1 ? "Finish" : "Next";

  renderFilters(session);
  renderQuestionCard(session);
}

function scoreForQuestion(question, answer) {
  if (answer === null) {
    return false;
  }
  if (question.type === "mc") {
    return answer === question.answerIndex;
  }
  return answer === true;
}

function buildScoreRows(session) {
  return categoriesForQuestions(session.activeQuestions)
    .map(([category]) => {
      const questions = session.activeQuestions.filter((question) => question.category === category);
      const correct = questions.reduce((sum, question) => {
        const index = session.activeQuestions.findIndex((item) => item.id === question.id);
        return sum + (scoreForQuestion(question, session.answered[index]) ? 1 : 0);
      }, 0);
      return `<div class="score-row"><span>${categoryLabel(category)}</span><strong>${correct}/${questions.length}</strong></div>`;
    })
    .join("");
}

function showScore() {
  const session = state.session;
  const correct = session.activeQuestions.reduce((sum, question, index) => {
    return sum + (scoreForQuestion(question, session.answered[index]) ? 1 : 0);
  }, 0);
  const total = session.activeQuestions.length;
  const percent = total ? Math.round((correct / total) * 100) : 0;

  elements.scoreTitle.textContent = `${session.title} complete`;
  elements.scoreNumber.textContent = `${correct}/${total}`;
  elements.scoreCopy.textContent = `${percent}% complete. Use the category breakdown to see where to review next.`;
  elements.scoreBreakdown.innerHTML = buildScoreRows(session);

  const missedCount = session.activeQuestions.filter((question, index) => !scoreForQuestion(question, session.answered[index])).length;
  elements.retryMissedButton.disabled = missedCount === 0;
  elements.retryMissedButton.textContent = missedCount ? `Retake missed (${missedCount})` : "No missed questions";

  elements.studyPanel.hidden = true;
  elements.scorePanel.hidden = false;
}

function renderApp() {
  const course = courseById(state.selectedCourseId);
  renderAuth();
  renderCourses();
  renderCourseHeader(course);
  renderDecks(course);

  elements.emptyState.hidden = Boolean(state.session);

  if (state.session) {
    elements.studyPanel.hidden = false;
    elements.scorePanel.hidden = true;
    renderStudyPanel(state.session);
  } else {
    elements.studyPanel.hidden = true;
    elements.scorePanel.hidden = true;
  }
}

function applyFilter(category) {
  const course = courseById(state.selectedCourseId);
  const deck = deckById(course, state.selectedDeckId);
  if (!deck) {
    return;
  }

  const filteredQuestions = category === "all"
    ? clone(deck.questions)
    : clone(deck.questions.filter((question) => question.category === category));

  if (!filteredQuestions.length) {
    return;
  }

  state.session = createSession(course, deck, filteredQuestions);
  state.session.filter = category;
  renderApp();
}

function shuffleSession() {
  const session = state.session;
  if (!session) {
    return;
  }

  const questions = clone(session.activeQuestions);
  for (let index = questions.length - 1; index > 0; index -= 1) {
    const swapIndex = Math.floor(Math.random() * (index + 1));
    [questions[index], questions[swapIndex]] = [questions[swapIndex], questions[index]];
  }

  session.activeQuestions = questions;
  session.currentIndex = 0;
  session.answered = new Array(questions.length).fill(null);
  session.revealed = new Array(questions.length).fill(false);
  renderApp();
}

function answerMultipleChoice(index) {
  const session = state.session;
  if (!session || session.answered[session.currentIndex] !== null) {
    return;
  }
  session.answered[session.currentIndex] = index;
  renderStudyPanel(session);
}

function toggleReveal() {
  const session = state.session;
  if (!session) {
    return;
  }
  session.revealed[session.currentIndex] = !session.revealed[session.currentIndex];
  renderStudyPanel(session);
}

function markOpen(correct) {
  const session = state.session;
  if (!session || session.answered[session.currentIndex] !== null) {
    return;
  }
  session.answered[session.currentIndex] = correct;
  renderStudyPanel(session);
}

function nextQuestion() {
  const session = state.session;
  if (!session) {
    return;
  }
  if (session.currentIndex < session.activeQuestions.length - 1) {
    session.currentIndex += 1;
    renderStudyPanel(session);
    return;
  }
  showScore();
}

function previousQuestion() {
  const session = state.session;
  if (!session || session.currentIndex === 0) {
    return;
  }
  session.currentIndex -= 1;
  renderStudyPanel(session);
}

function restartSession() {
  const course = courseById(state.selectedCourseId);
  const deck = deckById(course, state.selectedDeckId);
  if (!course || !deck || !state.session) {
    return;
  }

  const questions = state.session.filter === "all"
    ? clone(deck.questions)
    : clone(deck.questions.filter((question) => question.category === state.session.filter));

  state.session = createSession(course, deck, questions);
  state.session.filter = questions.length === deck.questions.length ? "all" : state.session.filter;
  renderApp();
}

function retakeMissed() {
  const course = courseById(state.selectedCourseId);
  const deck = deckById(course, state.selectedDeckId);
  const session = state.session;
  if (!course || !deck || !session) {
    return;
  }

  const missedQuestions = session.activeQuestions.filter((question, index) => !scoreForQuestion(question, session.answered[index]));
  if (!missedQuestions.length) {
    return;
  }

  state.session = createSession(course, deck, missedQuestions);
  state.session.filter = "retake";
  elements.scorePanel.hidden = true;
  elements.studyPanel.hidden = false;
  renderApp();
}

async function handleSignUp() {
  try {
    const payload = await apiFetch("/api/signup", {
      method: "POST",
      body: JSON.stringify({
        displayName: elements.authDisplayName.value.trim(),
        username: elements.authUsername.value.trim(),
        password: elements.authPassword.value,
      }),
    });
    state.user = payload.user;
    clearAuthFields();
    await refreshLibrary({ preserveSelection: false });
    state.session = null;
    renderApp();
    setImportStatus("Account created. You can now import courses into your personal library.");
  } catch (error) {
    setAuthStatus(error.message, true);
  }
}

async function handleSignIn() {
  try {
    const payload = await apiFetch("/api/login", {
      method: "POST",
      body: JSON.stringify({
        username: elements.authUsername.value.trim(),
        password: elements.authPassword.value,
      }),
    });
    state.user = payload.user;
    clearAuthFields();
    await refreshLibrary({ preserveSelection: false });
    state.session = null;
    renderApp();
    setImportStatus("Signed in. Your personal courses are now available.");
  } catch (error) {
    setAuthStatus(error.message, true);
  }
}

async function handleSignOut() {
  try {
    await apiFetch("/api/logout", { method: "POST", body: "{}" });
    state.user = null;
    state.selectedDeckId = null;
    state.session = null;
    await refreshLibrary({ preserveSelection: false });
    renderApp();
    setImportStatus("Signed out. Showing shared courses only.");
  } catch (error) {
    setAuthStatus(error.message, true);
  }
}

async function handleImport(event) {
  const file = event.target.files?.[0];
  if (!file) {
    return;
  }

  try {
    const text = await file.text();
    const payload = JSON.parse(text);
    const importedCourses = normalizeLibraryPayload(payload);
    const result = await apiFetch("/api/import", {
      method: "POST",
      body: JSON.stringify({ courses: importedCourses }),
    });
    await refreshLibrary({ preserveSelection: false });
    state.selectedCourseId = state.library.find((course) => course.isOwned && course.title === importedCourses[0]?.title)?.id || state.library[0]?.id || null;
    state.selectedDeckId = null;
    state.session = null;
    renderApp();
    setImportStatus(`Imported ${result.importedCourses} ${result.importedCourses === 1 ? "course" : "courses"} into your account from ${file.name}.`);
  } catch (error) {
    setImportStatus(error.message || "Import failed.", true);
  } finally {
    elements.uploadInput.value = "";
  }
}

async function clearImportedCourses() {
  try {
    await apiFetch("/api/imported-courses", { method: "DELETE", headers: {} });
    state.selectedDeckId = null;
    state.session = null;
    await refreshLibrary({ preserveSelection: false });
    renderApp();
    setImportStatus("Your imported courses were removed. Built-in shared courses remain.");
  } catch (error) {
    setImportStatus(error.message || "Unable to clear imported courses.", true);
  }
}

function bindEvents() {
  elements.prevButton.addEventListener("click", previousQuestion);
  elements.nextButton.addEventListener("click", nextQuestion);
  elements.shuffleButton.addEventListener("click", shuffleSession);
  elements.restartButton.addEventListener("click", restartSession);
  elements.retryMissedButton.addEventListener("click", retakeMissed);
  elements.uploadInput.addEventListener("change", handleImport);
  elements.clearImportsButton.addEventListener("click", clearImportedCourses);
  elements.signUpButton.addEventListener("click", handleSignUp);
  elements.signInButton.addEventListener("click", handleSignIn);
  elements.signOutButton.addEventListener("click", handleSignOut);
}

async function init() {
  bindEvents();
  try {
    await fetchSession();
    await refreshLibrary({ preserveSelection: false });
    if (state.user) {
      setImportStatus("SQLite library connected. Your account-specific courses are available.");
    } else {
      setImportStatus("SQLite library connected. Sign in to import private courses.");
    }
  } catch (error) {
    setAuthStatus(`${error.message} Start the local server with "python3 server.py".`, true);
    setImportStatus("Library unavailable until the server is running.", true);
  }
  renderApp();
}

init();
