import { useMemo, useState } from "react";
import { restRequest } from "./lib/rest";

const API_BASE = import.meta.env.VITE_API_BASE || "/api/v1";
const CHROMA_BASE = import.meta.env.VITE_CHROMA_BASE || "/chroma";

const tabs = [
  { key: "learning", label: "Learning Flow" },
  { key: "quiz", label: "Quiz Flow" },
  { key: "chroma", label: "Chroma Tools" },
];

function pretty(value) {
  try {
    return JSON.stringify(value, null, 2);
  } catch {
    return String(value);
  }
}

function parseLines(text) {
  return text
    .split("\n")
    .map((line) => line.trim())
    .filter(Boolean);
}

function cx(...parts) {
  return parts.filter(Boolean).join(" ");
}

function truncate(text = "", max = 180) {
  if (!text) return "";
  if (text.length <= max) return text;
  return `${text.slice(0, max)}...`;
}

function SectionCard({ title, subtitle, actions, children, className = "" }) {
  return (
    <section className={cx("section-card", className)}>
      <div className="section-head">
        <div>
          <h3>{title}</h3>
          {subtitle ? <p>{subtitle}</p> : null}
        </div>
        {actions ? <div className="section-actions">{actions}</div> : null}
      </div>
      {children}
    </section>
  );
}

function StatusBadge({ tone = "neutral", children }) {
  return <span className={cx("status-badge", `status-${tone}`)}>{children}</span>;
}

function Timeline({ timeline = [] }) {
  if (!timeline.length) {
    return <div className="empty-state">Chua co node nao duoc thuc thi.</div>;
  }

  return (
    <div className="timeline">
      {timeline.map((item) => (
        <article key={`${item.node}-${item.index}`} className="timeline-item">
          <div className="timeline-marker">{item.index}</div>
          <div className="timeline-body">
            <div className="timeline-top">
              <strong>{item.label}</strong>
              <StatusBadge tone="success">{item.status}</StatusBadge>
            </div>
            <p>{item.summary}</p>
            {item.details && Object.keys(item.details).length ? (
              <dl className="inline-metadata">
                {Object.entries(item.details).map(([key, value]) => (
                  <div key={key}>
                    <dt>{key.replaceAll("_", " ")}</dt>
                    <dd>{String(value ?? "-")}</dd>
                  </div>
                ))}
              </dl>
            ) : null}
          </div>
        </article>
      ))}
    </div>
  );
}

function MessageFeed({ messages = [] }) {
  if (!messages.length) {
    return <div className="empty-state">Chua co message trong flow nay.</div>;
  }

  return (
    <div className="message-feed">
      {messages.map((message, index) => (
        <article key={`${message.role}-${index}`} className={cx("message-card", message.role)}>
          <header>{message.role}</header>
          <p>{message.content}</p>
        </article>
      ))}
    </div>
  );
}

function ModuleList({
  learningProgress,
  selectedModuleIndex,
  onPickModule,
}) {
  const modules = learningProgress?.modules || [];

  if (!modules.length) {
    return <div className="empty-state">Learning roadmap chua san sang.</div>;
  }

  return (
    <div className="stack-list">
      {modules.map((module, index) => (
        <button
          key={`${module.name}-${index}`}
          type="button"
          className={cx("list-card", selectedModuleIndex === index && "selected")}
          onClick={() => onPickModule(index)}
        >
          <div className="list-card-top">
            <strong>
              {index}. {module.name}
            </strong>
            <span>{module.topics?.length || 0} topics</span>
          </div>
          <p>{module.description}</p>
          <small>{module.aims?.length || 0} aims</small>
        </button>
      ))}
    </div>
  );
}

function TopicList({ module, selectedTopicIndex, onPickTopic, onUseForQuiz }) {
  const topics = module?.topics || [];

  if (!module) {
    return <div className="empty-state">Chon module de xem topics.</div>;
  }

  if (!topics.length) {
    return <div className="empty-state">Module nay chua duoc phan tich topic.</div>;
  }

  return (
    <div className="stack-list">
      {topics.map((topic, index) => (
        <article
          key={`${module.name}-topic-${index}`}
          className={cx("list-card static", selectedTopicIndex === index && "selected")}
        >
          <div className="list-card-top">
            <strong>Topic {index}</strong>
            <span>{topic.references?.length || 0} refs</span>
          </div>
          <p>{topic.description}</p>
          <div className="topic-actions">
            <button type="button" onClick={() => onPickTopic(index)}>
              Select
            </button>
            <button type="button" className="secondary" onClick={() => onUseForQuiz(index, topic)}>
              Use For Quiz
            </button>
          </div>
        </article>
      ))}
    </div>
  );
}

function QuizArtifact({ quiz }) {
  if (!quiz) {
    return <div className="empty-state">Chua co quiz nao trong flow hien tai.</div>;
  }

  return (
    <div className="quiz-artifact">
      <div className="quiz-meta-row">
        <StatusBadge tone={quiz.status === "answered" ? "accent" : "success"}>
          {quiz.status}
        </StatusBadge>
        <span>ID: {quiz.id}</span>
        <span>Topic: {quiz.topic}</span>
      </div>
      <h4>{quiz.question}</h4>
      <p className="muted-copy">Hint: {quiz.hint}</p>

      {quiz.user_answer ? (
        <div className="quiz-answer-grid">
          <div>
            <h5>Your answer</h5>
            <p>{quiz.user_answer}</p>
          </div>
          <div>
            <h5>Correct answer</h5>
            <p>{quiz.correct_answer || "Chua co"}</p>
          </div>
        </div>
      ) : null}

      {quiz.answer_feedback ? (
        <div className="feedback-box">
          <h5>Feedback</h5>
          <p>{quiz.answer_feedback}</p>
        </div>
      ) : null}

      {quiz.references?.length ? (
        <div className="reference-list">
          <h5>References</h5>
          {quiz.references.map((ref) => (
            <a key={ref} href={ref} target="_blank" rel="noreferrer">
              {ref}
            </a>
          ))}
        </div>
      ) : null}
    </div>
  );
}

function RagArtifact({ matches = [] }) {
  if (!matches.length) {
    return <div className="empty-state">Chua co knowledge match nao tu OpenSearch.</div>;
  }

  return (
    <div className="stack-list">
      {matches.map((match) => (
        <article key={`${match.chunk_id}-${match.rank}`} className="list-card static">
          <div className="list-card-top">
            <strong>
              {match.rank}. {match.title || match.source_id}
            </strong>
            <span>{typeof match.score === "number" ? match.score.toFixed(4) : "-"}</span>
          </div>
          <p>{truncate(match.text, 220)}</p>
          <div className="pill-row">
            {(match.labels || []).slice(0, 8).map((label) => (
              <span key={`${match.chunk_id}-${label}`} className="chip">
                {label}
              </span>
            ))}
          </div>
        </article>
      ))}
    </div>
  );
}

function ResponseInspector({ data }) {
  return (
    <details className="inspector">
      <summary>Raw Response</summary>
      <pre>{pretty(data || {})}</pre>
    </details>
  );
}

function OverviewGrid({ response }) {
  const nextStep = response?.next_step || {};
  return (
    <div className="overview-grid">
      <div className="overview-card">
        <span>Status</span>
        <strong>{response?.status || "idle"}</strong>
      </div>
      <div className="overview-card">
        <span>Thread</span>
        <strong>{response?.thread_id || "-"}</strong>
      </div>
      <div className="overview-card wide">
        <span>Next Step</span>
        <strong>{nextStep.label || "Chua co goi y tiep theo."}</strong>
      </div>
    </div>
  );
}

function LearningWorkspace({
  canRun,
  learningFile,
  setLearningFile,
  threadId,
  setThreadId,
  moduleIndex,
  setModuleIndex,
  topicIndex,
  setTopicIndex,
  onGenerateLearning,
  onInputModule,
  onLoadHistory,
  onExitGraph,
  response,
  onUseTopicForQuiz,
}) {
  const artifacts = response?.artifacts || {};
  const learningProgress = artifacts.learning_progress;
  const selectedModule = artifacts.selected_module;
  const ragMatches = artifacts.rag_matches || [];

  return (
    <div className="workspace-grid">
      <aside className="control-column">
        <SectionCard title="Start Flow" subtitle="Upload JD va tao thread moi.">
          <div className="control-group">
            <label>JD File</label>
            <input type="file" onChange={(e) => setLearningFile(e.target.files?.[0] || null)} />
          </div>
          <button type="button" onClick={onGenerateLearning} disabled={!canRun || !learningFile}>
            Generate Learning Progress
          </button>
        </SectionCard>

        <SectionCard title="Continue Thread" subtitle="Lam viec tiep tren checkpoint hien co.">
          <div className="control-group">
            <label>Thread ID</label>
            <input value={threadId} onChange={(e) => setThreadId(e.target.value)} />
          </div>
          <div className="control-row">
            <div className="control-group">
              <label>Module Index</label>
              <input
                type="number"
                value={moduleIndex}
                min="0"
                onChange={(e) => setModuleIndex(e.target.value)}
              />
            </div>
            <div className="control-group">
              <label>Topic Index</label>
              <input
                type="number"
                value={topicIndex}
                min="0"
                onChange={(e) => setTopicIndex(e.target.value)}
              />
            </div>
          </div>
          <div className="button-group">
            <button type="button" onClick={onInputModule} disabled={!canRun || !threadId}>
              Analyze Module
            </button>
            <button type="button" className="secondary" onClick={onLoadHistory} disabled={!canRun || !threadId}>
              Load State
            </button>
            <button type="button" className="ghost" onClick={onExitGraph} disabled={!canRun || !threadId}>
              Exit Graph
            </button>
          </div>
        </SectionCard>

        <SectionCard title="Roadmap Modules" subtitle="Chon module nhanh tu roadmap hien tai.">
          <ModuleList
            learningProgress={learningProgress}
            selectedModuleIndex={Number(moduleIndex)}
            onPickModule={(index) => setModuleIndex(index)}
          />
        </SectionCard>
      </aside>

      <div className="content-column">
        <SectionCard title="Flow Overview" subtitle="Trang thai tong quan cua LangGraph workflow.">
          <OverviewGrid response={response} />
        </SectionCard>

        <SectionCard title="Node Timeline" subtitle="Moi node agent da di qua trong request vua chay.">
          <Timeline timeline={response?.timeline} />
        </SectionCard>

        <SectionCard
          title="Selected Module"
          subtitle={
            selectedModule
              ? `${selectedModule.name} | ${selectedModule.topics?.length || 0} topics`
              : "Module chua duoc chon hoac chua duoc phan tich."
          }
        >
          {selectedModule ? (
            <>
              <p className="muted-copy">{selectedModule.description}</p>
              <div className="pill-row">
                {selectedModule.aims?.map((aim) => (
                  <span key={aim} className="chip">
                    {aim}
                  </span>
                ))}
              </div>
            </>
          ) : (
            <div className="empty-state">Sau khi phan tich module, danh sach topics se hien o day.</div>
          )}
        </SectionCard>

        <SectionCard title="Topic Breakdown" subtitle="Dung topic de sinh quiz dung ngu canh.">
          <TopicList
            module={selectedModule}
            selectedTopicIndex={Number(topicIndex)}
            onPickTopic={(index) => setTopicIndex(index)}
            onUseForQuiz={onUseTopicForQuiz}
          />
        </SectionCard>

        <SectionCard
          title="Knowledge Matches"
          subtitle="Top chunk duoc truy hoi tu OpenSearch cho module dang chon."
        >
          <RagArtifact matches={ragMatches} />
        </SectionCard>

        <SectionCard title="Agent Messages" subtitle="Nhat ky message co ich de debug flow.">
          <MessageFeed messages={response?.messages} />
        </SectionCard>

        <ResponseInspector data={response} />
      </div>
    </div>
  );
}

function QuizWorkspace({
  canRun,
  threadId,
  moduleIndex,
  topicIndex,
  quizForm,
  setQuizForm,
  learningResponse,
  quizResponse,
  onGenerateQuiz,
  onAnswerQuiz,
}) {
  const selectedTopic = learningResponse?.artifacts?.selected_topic;

  return (
    <div className="workspace-grid">
      <aside className="control-column">
        <SectionCard title="Quiz Setup" subtitle="Co the chay doc lap hoac dung ngu canh tu learning flow.">
          <div className="control-row">
            <div className="control-group">
              <label>Topic</label>
              <input
                value={quizForm.topic}
                onChange={(e) => setQuizForm((prev) => ({ ...prev, topic: e.target.value }))}
              />
            </div>
            <div className="control-group">
              <label>Difficulty</label>
              <input
                value={quizForm.difficulty}
                onChange={(e) =>
                  setQuizForm((prev) => ({ ...prev, difficulty: e.target.value }))
                }
              />
            </div>
          </div>
          <div className="control-row">
            <div className="control-group">
              <label>Thread Context</label>
              <input value={threadId} readOnly placeholder="auto from learning flow" />
            </div>
            <div className="control-group">
              <label>Module / Topic</label>
              <input value={`${moduleIndex}:${topicIndex}`} readOnly />
            </div>
          </div>
          <button type="button" onClick={onGenerateQuiz} disabled={!canRun || !quizForm.topic.trim()}>
            Generate Quiz
          </button>
        </SectionCard>

        <SectionCard title="Answer Quiz" subtitle="Gui dap an sau khi quiz duoc tao.">
          <div className="control-group">
            <label>Quiz ID</label>
            <input
              value={quizForm.quiz_id}
              onChange={(e) => setQuizForm((prev) => ({ ...prev, quiz_id: e.target.value }))}
            />
          </div>
          <div className="control-group">
            <label>Your Answer</label>
            <textarea
              rows={5}
              value={quizForm.answer}
              onChange={(e) => setQuizForm((prev) => ({ ...prev, answer: e.target.value }))}
              placeholder="Nhap CLI command hoac mo ta dap an cua ban"
            />
          </div>
          <button type="button" onClick={onAnswerQuiz} disabled={!canRun || !quizForm.quiz_id}>
            Submit Answer
          </button>
        </SectionCard>

        <SectionCard title="Learning Context" subtitle="Neu co topic tu learning flow, ban co the dung no lam nguyen lieu sinh quiz.">
          {selectedTopic ? (
            <article className="context-card">
              <strong>Selected Topic</strong>
              <p>{selectedTopic.description}</p>
              <button
                type="button"
                className="secondary"
                onClick={() =>
                  setQuizForm((prev) => ({
                    ...prev,
                    topic: truncate(selectedTopic.description, 160),
                  }))
                }
              >
                Copy Topic Into Quiz Form
              </button>
            </article>
          ) : (
            <div className="empty-state">Chua co selected topic tu learning flow.</div>
          )}
        </SectionCard>
      </aside>

      <div className="content-column">
        <SectionCard title="Quiz Overview" subtitle="Trang thai request quiz moi nhat.">
          <OverviewGrid response={quizResponse} />
        </SectionCard>

        <SectionCard title="Quiz Timeline" subtitle="Node da chay trong request quiz.">
          <Timeline timeline={quizResponse?.timeline} />
        </SectionCard>

        <SectionCard title="Quiz Result" subtitle="Question, hint, answer va feedback.">
          <QuizArtifact quiz={quizResponse?.artifacts?.quiz} />
        </SectionCard>

        <SectionCard title="Quiz Messages" subtitle="Message log tu agent quiz.">
          <MessageFeed messages={quizResponse?.messages} />
        </SectionCard>

        <ResponseInspector data={quizResponse} />
      </div>
    </div>
  );
}

function ChromaWorkspace({
  canRun,
  chromaForm,
  setChromaForm,
  chromaFile,
  setChromaFile,
  onAddTexts,
  onSearchChroma,
  onAddFileToChroma,
  onResetChroma,
  response,
}) {
  return (
    <div className="workspace-grid">
      <aside className="control-column">
        <SectionCard title="Text Ingestion" subtitle="Them text vao collection.">
          <div className="control-group">
            <label>Texts</label>
            <textarea
              rows={6}
              value={chromaForm.docs}
              onChange={(e) => setChromaForm((prev) => ({ ...prev, docs: e.target.value }))}
            />
          </div>
          <div className="control-group">
            <label>Metadata Tags</label>
            <input
              value={chromaForm.metadata}
              onChange={(e) =>
                setChromaForm((prev) => ({ ...prev, metadata: e.target.value }))
              }
            />
          </div>
          <div className="button-group">
            <button type="button" onClick={onAddTexts} disabled={!canRun}>
              Add Texts
            </button>
            <button type="button" className="ghost" onClick={onResetChroma} disabled={!canRun}>
              Reset Collection
            </button>
          </div>
        </SectionCard>

        <SectionCard title="Semantic Search" subtitle="Search collection theo query text.">
          <div className="control-row">
            <div className="control-group">
              <label>Query</label>
              <input
                value={chromaForm.query}
                onChange={(e) => setChromaForm((prev) => ({ ...prev, query: e.target.value }))}
              />
            </div>
            <div className="control-group narrow">
              <label>Top K</label>
              <input
                type="number"
                min="1"
                value={chromaForm.top_k}
                onChange={(e) => setChromaForm((prev) => ({ ...prev, top_k: e.target.value }))}
              />
            </div>
          </div>
          <button type="button" onClick={onSearchChroma} disabled={!canRun || !chromaForm.query.trim()}>
            Search
          </button>
        </SectionCard>

        <SectionCard title="File Ingestion" subtitle="Them mot file vao collection.">
          <div className="control-group">
            <label>File</label>
            <input type="file" onChange={(e) => setChromaFile(e.target.files?.[0] || null)} />
          </div>
          <div className="control-group">
            <label>File Metadata</label>
            <input
              value={chromaForm.fileMetadata}
              onChange={(e) =>
                setChromaForm((prev) => ({ ...prev, fileMetadata: e.target.value }))
              }
            />
          </div>
          <button type="button" onClick={onAddFileToChroma} disabled={!canRun || !chromaFile}>
            Add File
          </button>
        </SectionCard>
      </aside>

      <div className="content-column">
        <SectionCard title="Chroma Output" subtitle="Response tu cac endpoint Chroma.">
          <ResponseInspector data={response} />
        </SectionCard>
      </div>
    </div>
  );
}

export default function App() {
  const [activeTab, setActiveTab] = useState("learning");
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState("");
  const [output, setOutput] = useState({
    learning: null,
    quiz: null,
    chroma: null,
  });

  const [learningFile, setLearningFile] = useState(null);
  const [threadId, setThreadId] = useState("");
  const [moduleIndex, setModuleIndex] = useState(0);
  const [topicIndex, setTopicIndex] = useState(0);

  const [quizForm, setQuizForm] = useState({
    topic: "data structures",
    difficulty: "medium",
    quiz_id: "",
    answer: "",
  });

  const [chromaForm, setChromaForm] = useState({
    docs: "",
    metadata: "python,backend",
    query: "",
    top_k: 5,
    fileMetadata: "jd,cv",
  });
  const [chromaFile, setChromaFile] = useState(null);

  const canRun = useMemo(() => !isLoading, [isLoading]);
  const learningResponse = output.learning;
  const quizResponse = output.quiz;

  async function execute(action, tab) {
    setError("");
    setIsLoading(true);
    try {
      const data = await action();
      setOutput((prev) => ({ ...prev, [tab]: data }));
      return data;
    } catch (err) {
      setError(err.message || "Unexpected error");
      throw err;
    } finally {
      setIsLoading(false);
    }
  }

  async function onGenerateLearning() {
    if (!learningFile) {
      setError("Vui long chon file JD truoc khi chay.");
      return;
    }

    const data = await execute(async () => {
      const formData = new FormData();
      formData.append("file", learningFile);
      return restRequest({
        baseUrl: API_BASE,
        path: "/gen_learning_progress",
        method: "POST",
        formData,
      });
    }, "learning");

    if (data?.thread_id) {
      setThreadId(data.thread_id);
    }
  }

  async function onInputModule() {
    const data = await execute(
      () =>
        restRequest({
          baseUrl: API_BASE,
          path: "/input_module",
          method: "POST",
          body: {
            thread_id: threadId,
            idx_module: Number(moduleIndex),
          },
        }),
      "learning"
    );

    const selectedModuleIndex = data?.artifacts?.selected_module_index;
    if (selectedModuleIndex !== undefined && selectedModuleIndex !== null) {
      setModuleIndex(selectedModuleIndex);
      setTopicIndex(0);
    }
  }

  async function onLoadHistory() {
    const data = await execute(
      () =>
        restRequest({
          baseUrl: API_BASE,
          path: "/load_history",
          method: "POST",
          query: { thread_id: threadId },
        }),
      "learning"
    );

    if (data?.thread_id) {
      setThreadId(data.thread_id);
    }
    if (data?.artifacts?.selected_module_index !== undefined && data?.artifacts?.selected_module_index !== null) {
      setModuleIndex(data.artifacts.selected_module_index);
    }
    if (data?.artifacts?.selected_topic_index !== undefined && data?.artifacts?.selected_topic_index !== null) {
      setTopicIndex(data.artifacts.selected_topic_index);
    }
  }

  async function onExitGraph() {
    await execute(
      () =>
        restRequest({
          baseUrl: API_BASE,
          path: "/exit_graph",
          method: "POST",
          query: { thread_id: threadId },
        }),
      "learning"
    );
  }

  async function onGenerateQuiz() {
    const data = await execute(
      () =>
        restRequest({
          baseUrl: API_BASE,
          path: "/generate_quiz",
          method: "POST",
          query: {
            topic: quizForm.topic,
            difficulty: quizForm.difficulty,
            thread_id: threadId || undefined,
            idx_module: threadId ? Number(moduleIndex) : undefined,
            idx_topic: threadId ? Number(topicIndex) : undefined,
          },
        }),
      "quiz"
    );

    const quizId = data?.artifacts?.quiz?.id;
    const returnedThread = data?.thread_id;
    if (quizId) {
      setQuizForm((prev) => ({ ...prev, quiz_id: quizId }));
    }
    if (returnedThread && !threadId) {
      setThreadId(returnedThread);
    }
  }

  async function onAnswerQuiz() {
    await execute(
      () =>
        restRequest({
          baseUrl: API_BASE,
          path: "/answer_quiz",
          method: "POST",
          query: {
            quiz_id: quizForm.quiz_id,
            answer: quizForm.answer,
            thread_id: threadId || undefined,
            idx_module: threadId ? Number(moduleIndex) : undefined,
            idx_topic: threadId ? Number(topicIndex) : undefined,
          },
        }),
      "quiz"
    );
  }

  async function onAddTexts() {
    const docs = parseLines(chromaForm.docs);
    const metadataTokens = parseLines(chromaForm.metadata.replaceAll(",", "\n"));

    if (!docs.length) {
      setError("Vui long nhap it nhat 1 doan van ban.");
      return;
    }

    await execute(
      () =>
        restRequest({
          baseUrl: CHROMA_BASE,
          path: "/add_text_to_collection",
          method: "POST",
          body: {
            docs: docs.map((item) => ({ query_text: item })),
            metadatas: docs.map(() => ({ list_string: metadataTokens })),
          },
        }),
      "chroma"
    );
  }

  async function onSearchChroma() {
    await execute(
      () =>
        restRequest({
          baseUrl: CHROMA_BASE,
          path: "/search",
          method: "POST",
          body: {
            query: chromaForm.query,
            top_k: Number(chromaForm.top_k),
          },
        }),
      "chroma"
    );
  }

  async function onAddFileToChroma() {
    if (!chromaFile) {
      setError("Vui long chon file de add vao Chroma.");
      return;
    }

    const metadataTokens = parseLines(chromaForm.fileMetadata.replaceAll(",", "\n"));
    const formData = new FormData();
    formData.append("file", chromaFile);
    formData.append("metadatas", JSON.stringify([{ list_string: metadataTokens }]));

    await execute(
      () =>
        restRequest({
          baseUrl: CHROMA_BASE,
          path: "/add_file_to_collection",
          method: "POST",
          formData,
        }),
      "chroma"
    );
  }

  async function onResetChroma() {
    await execute(
      () =>
        restRequest({
          baseUrl: CHROMA_BASE,
          path: "/reset_collection",
          method: "POST",
        }),
      "chroma"
    );
  }

  function onUseTopicForQuiz(index, topic) {
    setTopicIndex(index);
    setQuizForm((prev) => ({
      ...prev,
      topic: truncate(topic.description, 160),
    }));
    setActiveTab("quiz");
  }

  return (
    <div className="app-shell">
      <div className="bg-spot bg-spot-a" />
      <div className="bg-spot bg-spot-b" />

      <header className="hero">
        <div>
          <p className="eyebrow">LangGraph Interview Console</p>
          <h1>Observe each agent, not just the final JSON.</h1>
          <p className="hero-copy">
            Frontend nay duoc to chuc lai theo dung flow cua router: timeline node,
            state artifacts, next-step guidance va quiz context gan voi learning thread.
          </p>
        </div>
        <div className="hero-status">
          <StatusBadge tone={isLoading ? "accent" : "success"}>
            {isLoading ? "Dang xu ly" : "San sang"}
          </StatusBadge>
          {error ? <StatusBadge tone="danger">{error}</StatusBadge> : null}
        </div>
      </header>

      <nav className="tab-bar" aria-label="Main tabs">
        {tabs.map((tab) => (
          <button
            key={tab.key}
            type="button"
            className={cx("tab-button", activeTab === tab.key && "active")}
            onClick={() => setActiveTab(tab.key)}
          >
            {tab.label}
          </button>
        ))}
      </nav>

      {activeTab === "learning" ? (
        <LearningWorkspace
          canRun={canRun}
          learningFile={learningFile}
          setLearningFile={setLearningFile}
          threadId={threadId}
          setThreadId={setThreadId}
          moduleIndex={moduleIndex}
          setModuleIndex={setModuleIndex}
          topicIndex={topicIndex}
          setTopicIndex={setTopicIndex}
          onGenerateLearning={onGenerateLearning}
          onInputModule={onInputModule}
          onLoadHistory={onLoadHistory}
          onExitGraph={onExitGraph}
          response={learningResponse}
          onUseTopicForQuiz={onUseTopicForQuiz}
        />
      ) : null}

      {activeTab === "quiz" ? (
        <QuizWorkspace
          canRun={canRun}
          threadId={threadId}
          moduleIndex={moduleIndex}
          topicIndex={topicIndex}
          quizForm={quizForm}
          setQuizForm={setQuizForm}
          learningResponse={learningResponse}
          quizResponse={quizResponse}
          onGenerateQuiz={onGenerateQuiz}
          onAnswerQuiz={onAnswerQuiz}
        />
      ) : null}

      {activeTab === "chroma" ? (
        <ChromaWorkspace
          canRun={canRun}
          chromaForm={chromaForm}
          setChromaForm={setChromaForm}
          chromaFile={chromaFile}
          setChromaFile={setChromaFile}
          onAddTexts={onAddTexts}
          onSearchChroma={onSearchChroma}
          onAddFileToChroma={onAddFileToChroma}
          onResetChroma={onResetChroma}
          response={output.chroma}
        />
      ) : null}
    </div>
  );
}
