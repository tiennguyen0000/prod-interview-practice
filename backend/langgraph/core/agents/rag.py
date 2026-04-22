from typing import Callable, Dict
from langchain_core.language_models.chat_models import BaseChatModel
from backend.langgraph.core.agents.base_agent import BaseAgent
from backend.langgraph.utils.state import AgentState
from backend.helper.logger import LoggerSingleton
from backend.langgraph.service.rag.opensearch_retriever import (
    build_module_query,
    get_retriever,
)


class Rag(BaseAgent):
    def __init__(self, agent_name: str, llm: BaseChatModel, tools: Dict[str, Callable]):
        super().__init__(agent_name, llm, tools)
        self.logger = LoggerSingleton().get_instance()
        self.retriever = get_retriever()
    
    def Module_rag(self, state: AgentState) -> AgentState:
        self.logger.info(f"[{self.agent_name}] is running...")
        learningProgress = state.get("learningProgress")
        idx_module = state.get("idx_module")
        module = learningProgress.modules[idx_module]
        messages = state.get("messages")

        agentstate = {
            "idx_module": idx_module,
            "messages": messages,
            "learningProgress": learningProgress,
            "next_agent": "Analyze_Modules_Agent",
        }
        agentstate.update(self.invoke_rag(module))
        return agentstate
    

    def invoke_rag(self, module) -> dict:
        try:
            query_text = build_module_query(module)
            matches = self.retriever.search(query_text)
            knowledge = self.retriever.format_matches(matches)
            self.logger.info(
                f"[{self.agent_name}] completed successfully with {len(matches)} matches."
            )
            return {
                "knowledge_rag": knowledge,
                "rag_matches": matches,
            }
        except Exception as e:
            self.logger.error(f"[{self.agent_name}] failed: {str(e)}", exc_info=True)
            raise ValueError(f"[{self.agent_name}] failed: {str(e)}")
