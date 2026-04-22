from typing import Optional
import matplotlib.pyplot as plt
import networkx as nx
from langgraph.graph import StateGraph, END, START
from langgraph.checkpoint.memory import InMemorySaver
from backend.langgraph.utils.state import AgentState
from backend.langgraph.utils.tools import default_tools_mapping
from backend.langgraph.core.agents.jd_extract_agent import JDExtractAgent
from backend.langgraph.core.agents.analysis_agent import AnaLysisAgent
from backend.langgraph.core.agents.learning_progress_agent import LearningProgressAgent
from backend.langgraph.core.agents.generate_quiz_agent import QuizAgent
from backend.langgraph.core.agents.rag import Rag
from backend.helper.config import ConfigSingleton
from backend.helper.logger import LoggerSingleton


class Orchestrator:
    def __init__(self, checkpointer=None):
        config = ConfigSingleton().get_instance()
        self.llm = config.create_llm(prioritize_aws=True)
        self.tools = default_tools_mapping()
        self.logger = LoggerSingleton().get_instance()
        self.checkpointer = checkpointer or InMemorySaver()
        self.graph = None

        if not self.llm:
            self.logger.error("LLM initialization failed.")
            raise ValueError("LLM initialization failed.")
        if not self.tools:
            self.logger.error("Tools initialization failed.")
            raise ValueError("Tools initialization failed.")

    def build_graph(self):
        graph = StateGraph(AgentState)

        jd_extract_agent = JDExtractAgent("JD_Extract", llm=self.llm, tools=self.tools)
        learning_progress_agent = LearningProgressAgent(
            "Learning_Progress_Agent", llm=self.llm, tools=self.tools
        )
        module_agent = AnaLysisAgent(
            "Analyze_Modules_Agent", llm=self.llm, tools=self.tools
        )
        quiz_agent = QuizAgent("Quiz_Agent", llm=self.llm, tools=self.tools)
        rag = Rag(
            "rag", llm=self.llm, tools=self.tools
        )

        graph.add_node("JD_Extract", jd_extract_agent.run)
        graph.add_node("Learning_Progress_Agent", learning_progress_agent.run)
        graph.add_node("Analyze_Modules_Agent", module_agent.run)
        graph.add_node("Quiz_Agent", quiz_agent.run)
        
        # graph.add_node("RagLP", rag.Learning_Progress_rag)
        graph.add_node("RagModule", rag.Module_rag)

        def entry_router(state: AgentState) -> str:
            if state.get("next_agent"):
                return state.get("next_agent")
            return "JD_Extract"

        def post_analysis_router(state: AgentState) -> str:
            next_agent = state.get("next_agent")
            if next_agent in {"RagModule", "Quiz_Agent"}:
                return next_agent
            return "END"

        graph.add_conditional_edges(
            START,
            entry_router,
            {
                "JD_Extract": "JD_Extract",
                "Analyze_Modules_Agent": "Analyze_Modules_Agent",
                "Quiz_Agent": "Quiz_Agent",
            },
        )
        graph.add_edge("JD_Extract", "Learning_Progress_Agent")
        graph.add_edge("Learning_Progress_Agent", "Analyze_Modules_Agent")
        graph.add_edge("Quiz_Agent", END)
        
        
        graph.add_conditional_edges(
            "Analyze_Modules_Agent",
            post_analysis_router,
            {
                "RagModule": "RagModule",
                "Quiz_Agent": "Quiz_Agent",
                "END": END,
            },
        )
        graph.add_edge("RagModule", "Analyze_Modules_Agent")
        

        self.graph = graph
        app = graph.compile(checkpointer=self.checkpointer)
        return app

    def visualize_graph(self, save_path: Optional[str] = None):
        if self.graph is None:
            self.logger.error("Graph not built. Please call build_graph() first.")
            raise ValueError("Graph not built. Please call build_graph() first.")

        G = nx.DiGraph()

        for node in self.graph.nodes:
            G.add_node(node)

        for src, dst in self.graph.edges:
            G.add_edge(src, dst)

        pos = nx.spring_layout(G)
        plt.figure(figsize=(10, 6))
        nx.draw(
            G,
            pos,
            with_labels=True,
            arrows=True,
            node_size=2000,
            node_color="lightblue",
            font_size=10,
        )
        if save_path:
            plt.savefig(save_path)
            self.logger.info(f"Graph saved to {save_path}")
        else:
            plt.show()
        plt.close()
