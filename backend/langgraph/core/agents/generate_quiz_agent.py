import json
import os
import random
from datetime import datetime, timezone

from langchain_core.output_parsers import JsonOutputParser
from langchain_core.prompts import ChatPromptTemplate
from pydantic import BaseModel, Field, ValidationError

from backend.db.session import SessionLocal
from backend.helper.logger import LoggerSingleton
from backend.langgraph.core.agents.base_agent import BaseAgent
from backend.langgraph.data.quiz import create_quiz, get_quiz
from backend.langgraph.schema.interview_quiz import QuizOut
from backend.langgraph.schema.learning_progress import LearningProgress
from backend.langgraph.utils.state import AgentState

TRUTHY_VALUE = "CORRECT"
FALSY_VALUE = "INCORRECT"
DEFAULT_QUIZ_USER_ID = "candidate_001"


class QuizGeneration(BaseModel):
    question: str = Field(description="One CLI-focused quiz question for the learner.")
    hint: str = Field(description="A short hint to help solve the quiz question.")
    difficulty: str = Field(description="Difficulty level of the quiz.")
    topic: str = Field(description="Topic covered by the quiz.")


class QuizEvaluation(BaseModel):
    correctness: str = Field(
        description=f"Must be exactly {TRUTHY_VALUE} or {FALSY_VALUE}."
    )
    answer: str = Field(description="The ideal CLI answer for the quiz question.")
    feedback: str = Field(
        description="Helpful feedback, including explanation and example outputs."
    )
    matching: float = Field(
        description="A float from 0.0 to 1.0 representing answer similarity."
    )
    references: list[str] = Field(
        default_factory=list,
        description="Official documentation or references related to the answer.",
    )


class QuizAgent(BaseAgent):
    def __init__(self, agent_name, llm, tools):
        super().__init__(agent_name, llm, tools)
        self.llm = llm
        self.logger = LoggerSingleton().get_instance()
        self.MAX_RETRIES = int(os.getenv("MAX_RETRIES", "2"))
        self.randomizer = random.SystemRandom()
        self.generation_parser = JsonOutputParser(pydantic_object=QuizGeneration)
        self.evaluation_parser = JsonOutputParser(pydantic_object=QuizEvaluation)
        self.generation_prompt = self._build_generation_prompt()
        self.evaluation_prompt = self._build_evaluation_prompt()

    def _build_generation_prompt(self) -> ChatPromptTemplate:
        field_descriptions = "\n".join(
            f"- {name}: {field.description}"
            for name, field in QuizGeneration.model_fields.items()
        )
        return ChatPromptTemplate(
            [
                (
                    "system",
                    f"""You are a senior technical interviewer.
Generate one CLI-oriented interview quiz and return ONLY valid JSON matching this schema:
{field_descriptions}

Rules:
- Return only a JSON object with no extra text.
- The question must be answerable by typing one or more CLI commands.
- Keep the quiz specific, practical, and relevant to the requested topic.
- The hint should be concise and useful, without giving away the full answer.
""",
                ),
                (
                    "human",
                    "Create one random CLI quiz for topic `{topic}` at difficulty `{difficulty}`.\n"
                    "Use random seed `{random_seed}` to vary the question.\n\n"
                    "{format_instructions}",
                ),
            ]
        )

    def _build_evaluation_prompt(self) -> ChatPromptTemplate:
        field_descriptions = "\n".join(
            f"- {name}: {field.description}"
            for name, field in QuizEvaluation.model_fields.items()
        )
        return ChatPromptTemplate(
            [
                (
                    "system",
                    f"""You are a strict but helpful CLI interviewer.
Evaluate the learner answer and return ONLY valid JSON matching this schema:
{field_descriptions}

Rules:
- Return only a JSON object with no extra text.
- correctness must be exactly {TRUTHY_VALUE} or {FALSY_VALUE}.
- references must contain official docs when possible.
- feedback should explain why the answer is right or wrong and include example command output when useful.
""",
                ),
                (
                    "human",
                    "Quiz topic: {topic}\n"
                    "Difficulty: {difficulty}\n"
                    "Question: {question}\n"
                    "Hint: {hint}\n"
                    "Learner answer: {user_answer}\n\n"
                    "{format_instructions}",
                ),
            ]
        )

    def run(self, state: AgentState) -> AgentState:
        self.logger.info(f"[{self.agent_name}] is running...")
        if state.get("quiz_answer"):
            return self._answer_quiz(state)
        return self._generate_quiz(state)

    def _generate_quiz(self, state: AgentState) -> AgentState:
        messages = state.get("messages", [])
        topic = (state.get("quiz_topic") or "").strip()
        difficulty = (state.get("quiz_difficulty") or "").strip()

        if not topic:
            raise ValueError("quiz_topic is required")
        if not difficulty:
            raise ValueError("quiz_difficulty is required")

        prompt_inputs = {
            "topic": topic,
            "difficulty": difficulty,
            "random_seed": self.randomizer.randint(0, 1_000_000),
            "format_instructions": self.generation_parser.get_format_instructions(),
        }

        try:
            quiz_payload = self._invoke_chain(
                self.generation_prompt,
                self.generation_parser,
                prompt_inputs,
                QuizGeneration,
                messages,
                "Quiz Generation",
            )
            history = self._build_generation_history(quiz_payload)
            quiz = create_quiz(
                history,
                quiz_payload.question,
                (state.get("quiz_user_id") or DEFAULT_QUIZ_USER_ID).strip(),
                quiz_payload.hint,
                quiz_payload.difficulty or difficulty,
                quiz_payload.topic or topic,
            )
            quiz_out = QuizOut.model_validate(quiz)

            learning_progress = self._attach_quiz_to_topic(state, quiz_out)
            messages.append(("ai", f"Quiz Generated: {quiz_out.question}"))

            self.logger.info(f"[{self.agent_name}] generated quiz successfully.")
            return {
                "quiz": quiz_out,
                "learningProgress": learning_progress,
                "messages": messages,
                "next_agent": "END",
            }
        except Exception as e:
            self.logger.error(f"[{self.agent_name}] failed: {e}", exc_info=True)
            raise ValueError(f"[{self.agent_name}] failed: {e}")

    def _answer_quiz(self, state: AgentState) -> AgentState:
        messages = state.get("messages", [])
        user_id = (state.get("quiz_user_id") or "").strip()
        quiz_id = (state.get("quiz_id") or "").strip()
        user_answer = (state.get("quiz_answer") or "").strip()

        if not user_id:
            raise ValueError("quiz_user_id is required")
        if not quiz_id:
            raise ValueError("quiz_id is required")
        if not user_answer:
            raise ValueError("quiz_answer is required")

        quiz = get_quiz(quiz_id)
        if quiz is None:
            raise ValueError(f"Quiz not found with id: {quiz_id}")

        prompt_inputs = {
            "topic": quiz.topic,
            "difficulty": quiz.difficulty,
            "question": quiz.question,
            "hint": quiz.hint,
            "user_answer": user_answer,
            "format_instructions": self.evaluation_parser.get_format_instructions(),
        }

        try:
            evaluation = self._invoke_chain(
                self.evaluation_prompt,
                self.evaluation_parser,
                prompt_inputs,
                QuizEvaluation,
                messages,
                "Quiz Evaluation",
            )
            quiz.history = self._append_evaluation_history(quiz.history, user_answer, evaluation)
            quiz.answered_by_user_id = user_id
            quiz.user_answer = user_answer
            quiz.answer_date_created = datetime.now(timezone.utc)
            quiz.status = "answered"
            quiz.answer_matching = float(evaluation.matching)
            quiz.answer_feedback = evaluation.feedback
            quiz.references = evaluation.references
            quiz.correct_answer = evaluation.answer

            with SessionLocal() as session:
                session.add(quiz)
                session.commit()
                session.refresh(quiz)

            quiz_out = QuizOut.model_validate(quiz)
            learning_progress = self._attach_quiz_to_topic(state, quiz_out)
            messages.append(
                (
                    "ai",
                    f"Quiz Evaluated: {evaluation.correctness} ({quiz_out.answer_matching})",
                )
            )

            self.logger.info(f"[{self.agent_name}] evaluated quiz successfully.")
            return {
                "quiz": quiz_out,
                "learningProgress": learning_progress,
                "messages": messages,
                "next_agent": "END",
            }
        except Exception as e:
            self.logger.error(f"[{self.agent_name}] failed: {e}", exc_info=True)
            raise ValueError(f"[{self.agent_name}] failed: {e}")

    def _invoke_chain(
        self,
        prompt: ChatPromptTemplate,
        parser: JsonOutputParser,
        prompt_inputs: dict,
        schema_cls,
        messages: list,
        task_name: str,
    ):
        chain = prompt | self.llm
        raw = chain.invoke(prompt_inputs)
        text = getattr(raw, "content", None) or getattr(raw, "text", None) or str(raw)
        text = text.strip()

        for attempt in range(1, self.MAX_RETRIES + 1):
            try:
                parsed_dict = parser.parse(text)
                return schema_cls(**parsed_dict)
            except (ValidationError, ValueError, json.JSONDecodeError) as e:
                if attempt < self.MAX_RETRIES:
                    self.logger.debug(
                        f"{task_name} validation failed, retrying {attempt}/{self.MAX_RETRIES}..."
                    )
                    raw = chain.invoke(prompt_inputs)
                    text = (
                        getattr(raw, "content", None)
                        or getattr(raw, "text", None)
                        or str(raw)
                    ).strip()
                else:
                    messages.append(
                        (
                            "ai",
                            f"Failed to parse {task_name} after {self.MAX_RETRIES} attempts. Error: {e}",
                        )
                    )
                    raise

    def _build_generation_history(self, quiz_payload: QuizGeneration) -> list[dict]:
        return [
            {"role": "system", "content": "You are a helpful assistant."},
            {
                "role": "human",
                "content": (
                    f"Generate one CLI interview quiz about {quiz_payload.topic} "
                    f"at {quiz_payload.difficulty} difficulty."
                ),
            },
            {
                "role": "ai",
                "content": json.dumps(
                    {
                        "question": quiz_payload.question,
                        "hint": quiz_payload.hint,
                        "difficulty": quiz_payload.difficulty,
                        "topic": quiz_payload.topic,
                    }
                ),
            },
        ]

    def _append_evaluation_history(
        self,
        history: list[dict] | None,
        user_answer: str,
        evaluation: QuizEvaluation,
    ) -> list[dict]:
        history = list(history or [])
        history.append({"role": "human", "content": user_answer})
        history.append(
            {
                "role": "ai",
                "content": evaluation.model_dump_json(),
            }
        )
        return history

    def _attach_quiz_to_topic(
        self, state: AgentState, quiz_out: QuizOut
    ) -> LearningProgress | None:
        learning_progress = state.get("learningProgress")
        idx_module = state.get("idx_module")
        idx_topic = state.get("idx_topic")

        if learning_progress is None or idx_module is None or idx_topic is None:
            return learning_progress

        try:
            topic = learning_progress.modules[idx_module].topics[idx_topic]
        except Exception:
            return learning_progress

        topic.quiz = [
            existing for existing in topic.quiz if str(existing.id) != str(quiz_out.id)
        ]
        topic.quiz.append(quiz_out)
        return learning_progress
