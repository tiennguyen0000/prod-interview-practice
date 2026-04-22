import uuid
from typing import Any

from fastapi import APIRouter, File, HTTPException, UploadFile
from fastapi.encoders import jsonable_encoder
from langgraph.checkpoint.memory import InMemorySaver
from pydantic import BaseModel

from backend.helper.logger import LoggerSingleton
from backend.langgraph.core.agents.orchestrator import Orchestrator
from backend.langgraph.schema.interview_quiz import QuizOut
from backend.langgraph.utils.tools import Tools

logger = LoggerSingleton().get_instance()

DEFAULT_QUIZ_USER_ID = "candidate_001"

NODE_LABELS = {
    "JD_Extract": "JD Extraction",
    "Learning_Progress_Agent": "Learning Progress",
    "Analyze_Modules_Agent": "Module Analysis",
    "RagModule": "Knowledge Retrieval",
    "Quiz_Agent": "Quiz",
}

router = APIRouter()
orchestrator = Orchestrator(checkpointer=InMemorySaver())
lang_app = orchestrator.build_graph()


class PathIn(BaseModel):
    jd_path: str


class Input_Module(BaseModel):
    thread_id: str
    idx_module: int


def _config(thread_id: str) -> dict[str, Any]:
    return {"configurable": {"thread_id": thread_id}}


def _serialize(value: Any) -> Any:
    return jsonable_encoder(value, exclude_none=False)


def _normalize_messages(messages: list | None) -> list[dict[str, str]]:
    normalized: list[dict[str, str]] = []
    for item in messages or []:
        if isinstance(item, (list, tuple)) and len(item) >= 2:
            normalized.append({"role": str(item[0]), "content": str(item[1])})
        elif isinstance(item, dict):
            normalized.append(
                {
                    "role": str(item.get("role", "unknown")),
                    "content": str(item.get("content", "")),
                }
            )
    return normalized


def _get_state_values(thread_id: str) -> dict[str, Any]:
    snapshot = lang_app.get_state(_config(thread_id))
    values = getattr(snapshot, "values", {}) or {}
    return dict(values)


def _get_selected_module(state: dict[str, Any]) -> Any:
    learning_progress = state.get("learningProgress")
    idx_module = state.get("idx_module")
    if learning_progress is None or idx_module is None:
        return None
    try:
        return learning_progress.modules[idx_module]
    except Exception:
        return None


def _get_selected_topic(state: dict[str, Any]) -> Any:
    module = _get_selected_module(state)
    idx_topic = state.get("idx_topic")
    if module is None or idx_topic is None:
        return None
    try:
        return module.topics[idx_topic]
    except Exception:
        return None


def _count_non_empty_lines(text: str | None) -> int:
    if not text:
        return 0
    return len([line for line in text.splitlines() if line.strip()])


def _stage_summary(node_name: str, payload: dict[str, Any], state: dict[str, Any]) -> str:
    if node_name == "JD_Extract":
        jd = state.get("jd") or payload.get("jd")
        if jd:
            hard = len(getattr(jd, "required_hard_skill", [])) + len(
                getattr(jd, "optional_hard_skill", [])
            )
            soft = len(getattr(jd, "required_soft_skill", [])) + len(
                getattr(jd, "optional_soft_skill", [])
            )
            return f"Extracted {hard} hard skills and {soft} soft skills."
        return "Parsed the uploaded JD."

    if node_name == "Learning_Progress_Agent":
        learning_progress = state.get("learningProgress") or payload.get("learningProgress")
        if learning_progress:
            return (
                f"Built roadmap '{learning_progress.roadmap}' with "
                f"{len(learning_progress.modules)} modules."
            )
        return "Generated the learning roadmap."

    if node_name == "Analyze_Modules_Agent":
        idx_module = state.get("idx_module")
        module = _get_selected_module(state)
        if idx_module is None:
            return "Waiting for a module selection."
        if module and module.topics:
            return (
                f"Prepared module {idx_module} with {len(module.topics)} topics and references."
            )
        return f"Loaded module {idx_module}."

    if node_name == "RagModule":
        matches = state.get("rag_matches") or payload.get("rag_matches") or []
        if matches:
            return f"Retrieved {len(matches)} OpenSearch knowledge matches for the module."
        knowledge = state.get("knowledge_rag") or payload.get("knowledge_rag") or ""
        return f"Retrieved {_count_non_empty_lines(knowledge)} knowledge snippets for the module."

    if node_name == "Quiz_Agent":
        quiz = state.get("quiz") or payload.get("quiz")
        if quiz and getattr(quiz, "status", "") == "answered":
            return (
                f"Evaluated quiz answer with matching score "
                f"{getattr(quiz, 'answer_matching', 0) or 0:.2f}."
            )
        if quiz:
            return f"Generated quiz for topic '{getattr(quiz, 'topic', 'unknown')}'."
        return "Processed the quiz request."

    return "Completed node execution."


def _stage_details(node_name: str, payload: dict[str, Any], state: dict[str, Any]) -> dict[str, Any]:
    if node_name == "JD_Extract":
        jd = state.get("jd") or payload.get("jd")
        return {
            "required_hard_skill_count": len(getattr(jd, "required_hard_skill", []))
            if jd
            else 0,
            "required_soft_skill_count": len(getattr(jd, "required_soft_skill", []))
            if jd
            else 0,
        }

    if node_name == "Learning_Progress_Agent":
        learning_progress = state.get("learningProgress") or payload.get("learningProgress")
        return {
            "roadmap": getattr(learning_progress, "roadmap", None),
            "module_count": len(getattr(learning_progress, "modules", []))
            if learning_progress
            else 0,
        }

    if node_name == "Analyze_Modules_Agent":
        module = _get_selected_module(state)
        return {
            "selected_module_index": state.get("idx_module"),
            "topic_count": len(getattr(module, "topics", [])) if module else 0,
        }

    if node_name == "RagModule":
        matches = state.get("rag_matches") or payload.get("rag_matches") or []
        if matches:
            return {
                "knowledge_match_count": len(matches),
                "top_match_title": matches[0].get("title") if matches else None,
                "top_match_score": matches[0].get("score") if matches else None,
            }
        knowledge = state.get("knowledge_rag") or payload.get("knowledge_rag") or ""
        return {"knowledge_match_count": _count_non_empty_lines(knowledge)}

    if node_name == "Quiz_Agent":
        quiz = state.get("quiz") or payload.get("quiz")
        return {
            "quiz_id": str(getattr(quiz, "id", "")) if quiz else None,
            "topic": getattr(quiz, "topic", None) if quiz else None,
            "status": getattr(quiz, "status", None) if quiz else None,
            "matching": getattr(quiz, "answer_matching", None) if quiz else None,
        }

    return {}


def _build_timeline(events: list[dict[str, Any]], state: dict[str, Any]) -> list[dict[str, Any]]:
    timeline: list[dict[str, Any]] = []
    for index, event in enumerate(events):
        for node_name, payload in event.items():
            timeline.append(
                {
                    "index": index + 1,
                    "node": node_name,
                    "label": NODE_LABELS.get(node_name, node_name),
                    "status": "completed",
                    "summary": _stage_summary(node_name, payload or {}, state),
                    "details": _serialize(_stage_details(node_name, payload or {}, state)),
                }
            )
    return timeline


def _infer_learning_status(state: dict[str, Any]) -> str:
    if not state:
        return "idle"
    if state.get("learningProgress") and state.get("idx_module") is None:
        return "awaiting_module_selection"
    module = _get_selected_module(state)
    if module and module.topics:
        return "module_ready"
    if module:
        return "module_selected"
    if state.get("jd"):
        return "roadmap_ready"
    return "idle"


def _build_next_step(flow: str, state: dict[str, Any]) -> dict[str, Any]:
    if flow == "learning":
        if not state.get("jd"):
            return {
                "action": "upload_jd",
                "label": "Upload a JD to start the workflow.",
            }
        if state.get("learningProgress") and state.get("idx_module") is None:
            return {
                "action": "select_module",
                "label": "Choose a module index to expand into topics.",
            }
        module = _get_selected_module(state)
        if module and module.topics:
            return {
                "action": "generate_quiz",
                "label": "Pick a topic index and generate a quiz from the analyzed module.",
            }
        return {
            "action": "wait",
            "label": "The graph is processing the selected module.",
        }

    quiz = state.get("quiz")
    if quiz and getattr(quiz, "status", "") == "active":
        return {
            "action": "submit_answer",
            "label": "Submit an answer for the generated quiz.",
        }
    if quiz and getattr(quiz, "status", "") == "answered":
        return {
            "action": "generate_quiz",
            "label": "Generate another quiz or switch back to the learning flow.",
        }
    return {
        "action": "generate_quiz",
        "label": "Generate a quiz to begin the quiz flow.",
    }


def _build_response(flow: str, thread_id: str, events: list[dict[str, Any]]) -> dict[str, Any]:
    state = _get_state_values(thread_id)
    selected_module = _get_selected_module(state)
    selected_topic = _get_selected_topic(state)
    timeline = _build_timeline(events, state)

    if not timeline and flow == "learning" and state.get("learningProgress"):
        timeline = [
            {
                "index": 1,
                "node": "state_restore",
                "label": "State Restore",
                "status": "completed",
                "summary": "Loaded the saved learning workflow state from LangGraph memory.",
                "details": {},
            }
        ]

    quiz = state.get("quiz")
    learning_progress = state.get("learningProgress")
    messages = _normalize_messages(state.get("messages"))
    response_status = _infer_learning_status(state)
    if flow == "quiz":
        if quiz and getattr(quiz, "status", None):
            response_status = getattr(quiz, "status")
        else:
            response_status = "quiz_ready"

    return {
        "flow": flow,
        "thread_id": thread_id,
        "status": response_status,
        "current_node": timeline[-1]["node"] if timeline else None,
        "timeline": timeline,
        "messages": messages,
        "artifacts": {
            "jd": _serialize(state.get("jd")),
            "learning_progress": _serialize(learning_progress),
            "selected_module_index": state.get("idx_module"),
            "selected_topic_index": state.get("idx_topic"),
            "selected_module": _serialize(selected_module),
            "selected_topic": _serialize(selected_topic),
            "knowledge_rag": state.get("knowledge_rag"),
            "rag_matches": _serialize(state.get("rag_matches")),
            "quiz": _serialize(quiz),
        },
        "next_step": _build_next_step(flow, state),
    }


async def _run_graph(input_state: dict[str, Any], thread_id: str) -> dict[str, Any]:
    events: list[dict[str, Any]] = []
    async for event in lang_app.astream(input_state, config=_config(thread_id)):
        events.append(event)
    return _build_response("learning", thread_id, events)


@router.post("/gen_learning_progress")
async def gen_learning_progress(file: UploadFile = File(...)):
    thread_id = str(uuid.uuid4())
    try:
        logger.info(f"Loading JD from: {file.filename}")
        jd_content = await Tools.file_loader(file)
    except Exception as exc:
        logger.error(f"Error: {exc}")
        raise HTTPException(status_code=400, detail=f"Failed to load JD file: {exc}")

    try:
        return await _run_graph(
            {"jd_text": jd_content, "next_agent": "JD_Extract"},
            thread_id,
        )
    except Exception as exc:
        logger.exception("Error while running graph:", exc)
        raise HTTPException(status_code=500, detail=str(exc))


@router.post("/input_module")
async def input_module(idx: Input_Module):
    try:
        return await _run_graph(
            {"idx_module": idx.idx_module, "next_agent": "Analyze_Modules_Agent"},
            idx.thread_id,
        )
    except Exception as exc:
        logger.error(f"Error selecting module: {exc}")
        raise HTTPException(status_code=500, detail=f"Failed to analyze module: {exc}")


@router.post("/exit_graph")
async def exit_graph(thread_id: str):
    try:
        return await _run_graph(
            {
                "exit_graph": True,
                "thread_id": thread_id,
                "next_agent": "Analyze_Modules_Agent",
            },
            thread_id,
        )
    except Exception as exc:
        logger.error(f"Error exiting graph: {exc}")
        raise HTTPException(status_code=500, detail=f"Failed to exit graph: {exc}")


@router.post("/load_history")
async def load_history(thread_id: str):
    state = _get_state_values(thread_id)
    if not state:
        raise HTTPException(status_code=404, detail="Thread state not found.")
    return _build_response("learning", thread_id, [])


@router.post("/generate_quiz")
async def generate_quiz(
    topic: str,
    difficulty: str,
    thread_id: str | None = None,
    idx_module: int | None = None,
    idx_topic: int | None = None,
):
    thread_id = thread_id or str(uuid.uuid4())
    events: list[dict[str, Any]] = []
    try:
        logger.info("/generate_quiz")
        async for event in lang_app.astream(
            {
                "quiz_user_id": DEFAULT_QUIZ_USER_ID,
                "quiz_topic": topic,
                "quiz_difficulty": difficulty,
                "idx_module": idx_module,
                "idx_topic": idx_topic,
                "next_agent": "Quiz_Agent",
            },
            config=_config(thread_id),
        ):
            events.append(event)
        return _build_response("quiz", thread_id, events)
    except Exception as exc:
        logger.error(f"Error generating quiz: {exc}")
        raise HTTPException(status_code=500, detail=f"Failed to generate quiz: {exc}")


@router.post("/answer_quiz")
async def answer_quiz(
    quiz_id: str,
    answer: str,
    thread_id: str | None = None,
    idx_module: int | None = None,
    idx_topic: int | None = None,
):
    thread_id = thread_id or quiz_id
    events: list[dict[str, Any]] = []
    try:
        logger.info("/answer_quiz")
        async for event in lang_app.astream(
            {
                "quiz_user_id": DEFAULT_QUIZ_USER_ID,
                "quiz_id": quiz_id,
                "quiz_answer": answer,
                "idx_module": idx_module,
                "idx_topic": idx_topic,
                "next_agent": "Quiz_Agent",
            },
            config=_config(thread_id),
        ):
            events.append(event)
        return _build_response("quiz", thread_id, events)
    except Exception as exc:
        logger.error(f"Error answering quiz: {exc}")
        raise HTTPException(status_code=500, detail=f"Failed to answer quiz: {exc}")
