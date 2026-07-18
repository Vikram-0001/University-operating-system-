from typing import List, Dict, Any, TypedDict, Literal
from pydantic import BaseModel, Field
import os
import sys
import re
from langgraph.graph import StateGraph, END
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_core.prompts import ChatPromptTemplate
from tavily import TavilyClient

# Resolve root directory imports
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import config
from retrieval.search import retrieve_context
from agent.tools import (
    exam_schedule_lookup,
    placement_eligibility_check,
    notice_summarizer,
    event_discovery
)

# Define State Schema
class AgentState(TypedDict):
    query: str
    role: str
    branch: str
    semester: str
    interests: List[str]
    student_cgpa: float
    student_backlogs: int
    retrieved_docs: List[Dict[str, Any]]
    web_docs: List[Dict[str, Any]]
    generation: str
    confidence: float
    loop_count: int
    router_decision: str

# 1. Routing Node
def route_query_node(state: AgentState) -> Dict[str, Any]:
    """Classifies the query to decide whether to route to a tool or the standard RAG pipeline."""
    query = state["query"].lower()
    decision = "rag"
    
    if "exam" in query and "schedule" in query:
        decision = "exam_tool"
    elif any(kw in query for kw in ["placement", "eligibility", "cgpa", "backlog"]):
        decision = "placement_tool"
    elif "summarize" in query or "summary" in query:
        decision = "summarize_tool"
    elif any(kw in query for kw in ["event", "club", "hackathon", "bytecraft"]):
        decision = "event_tool"
        
    return {"router_decision": decision, "loop_count": 0, "web_docs": [], "retrieved_docs": []}

# 2. Tool Nodes
def exam_tool_node(state: AgentState) -> Dict[str, Any]:
    branch = state.get("branch", "all")
    semester = state.get("semester", "all")
    ans = exam_schedule_lookup(branch, semester)
    return {"generation": ans}

def placement_tool_node(state: AgentState) -> Dict[str, Any]:
    cgpa = state.get("student_cgpa", 7.0)
    backlogs = state.get("student_backlogs", 0)
    # Extract clean list of interests or skills if any
    skills = state.get("interests", [])
    ans = placement_eligibility_check(cgpa, backlogs, skills)
    return {"generation": ans}

def summarize_tool_node(state: AgentState) -> Dict[str, Any]:
    # Extract any documents in state or do search for notice
    query = state["query"]
    # Check if there is already a retrieved document
    notice_content = ""
    if state.get("retrieved_docs"):
        notice_content = state["retrieved_docs"][0]["content"]
    else:
        # Fetch notice first
        res = retrieve_context(query, bypass_hyde=True)
        if res["documents"]:
            notice_content = res["documents"][0]["content"]
            
    if not notice_content:
        # Search generally for notices
        res = retrieve_context("notice", bypass_hyde=True)
        if res["documents"]:
            notice_content = res["documents"][0]["content"]
            
    if not notice_content:
        ans = "No notices found to summarize. Please make sure the database is ingested."
    else:
        ans = notice_summarizer(notice_content)
        
    return {"generation": ans}

def event_tool_node(state: AgentState) -> Dict[str, Any]:
    interests = state.get("interests", ["coding"])
    ans = event_discovery(interests)
    return {"generation": ans}

# 3. RAG Nodes
def retrieve_node(state: AgentState) -> Dict[str, Any]:
    """Retrieves context from local database."""
    query = state["query"]
    res = retrieve_context(query)
    return {
        "retrieved_docs": res["documents"],
        "confidence": res["confidence_score"]
    }

def web_search_node(state: AgentState) -> Dict[str, Any]:
    """Performs Tavily web search as a fallback (CRAG)."""
    query = state["query"]
    web_docs = []
    
    if config.TAVILY_API_KEY:
        try:
            print(f"CRAG: Performing Tavily search fallback for query: '{query}'...")
            tavily = TavilyClient(api_key=config.TAVILY_API_KEY)
            search_res = tavily.search(query=query, search_depth="basic", max_results=3)
            
            for idx, res in enumerate(search_res.get("results", [])):
                web_docs.append({
                    "id": f"web_result_{idx}",
                    "content": f"[Source: {res.get('title')} - {res.get('url')}]\n{res.get('content')}",
                    "metadata": {"source": res.get("url"), "doc_type": "web"}
                })
        except Exception as e:
            print(f"Error during Tavily Search: {e}")
    else:
        print("Tavily API key not found. Using a mock internet search result.")
        web_docs.append({
            "id": "web_mock",
            "content": f"Mock Web Result: Searched the web for '{query}'. Please check the official university portal for real-time validation.",
            "metadata": {"source": "internet", "doc_type": "web"}
        })
        
    return {"web_docs": web_docs}

def generate_node(state: AgentState) -> Dict[str, Any]:
    """Generates an answer using the retrieved context (Local + Web)."""
    query = state["query"]
    local_ctx = [d["content"] for d in state.get("retrieved_docs", [])]
    web_ctx = [d["content"] for d in state.get("web_docs", [])]
    
    context = "\n\n".join(local_ctx + web_ctx)
    if not context.strip():
        context = "No relevant context found."
        
    generation = ""
    if config.GOOGLE_API_KEY:
        try:
            llm = ChatGoogleGenerativeAI(model=config.GEMINI_MODEL_NAME, google_api_key=config.GOOGLE_API_KEY, temperature=0.2)
            prompt = ChatPromptTemplate.from_template(
                "You are an intelligent campus operating system AI agent. "
                "Answer the user's query comprehensively and accurately based ONLY on the provided context. "
                "If the context doesn't contain the answer, say that you don't know and do not hallucinate.\n\n"
                "Context:\n{context}\n\n"
                "Query: {query}\n\n"
                "Answer:"
            )
            chain = prompt | llm
            res = chain.invoke({"query": query, "context": context})
            generation = res.content
        except Exception as e:
            generation = f"Error generating answer: {e}"
    else:
        generation = f"RAG Pipeline Answer (API Key missing): Found context:\n{context[:300]}..."
        
    return {"generation": generation, "loop_count": state.get("loop_count", 0) + 1}

# 4. Self-RAG Verification & Routing Logic
def check_hallucination_and_relevance(state: AgentState) -> Literal["grounded_and_relevant", "hallucinated", "irrelevant"]:
    """Self-RAG: Checks if answer is grounded in context and relevant to query."""
    generation = state["generation"]
    local_ctx = [d["content"] for d in state.get("retrieved_docs", [])]
    web_ctx = [d["content"] for d in state.get("web_docs", [])]
    context = "\n\n".join(local_ctx + web_ctx)
    query = state["query"]
    
    if not config.GOOGLE_API_KEY or not context.strip():
        # Fallback to grounded if API key is missing to allow execution
        return "grounded_and_relevant"
        
    try:
        llm = ChatGoogleGenerativeAI(model=config.GEMINI_MODEL_NAME, google_api_key=config.GOOGLE_API_KEY, temperature=0.1)
        
        # 1. Hallucination check prompt
        hal_prompt = ChatPromptTemplate.from_template(
            "You are an evaluator checking if a generated answer is grounded in (supported by) the provided context. "
            "Respond with exactly one word: 'YES' if the generated answer is fully grounded in the context, "
            "or 'NO' if it contains facts, numbers, or claims not present in the context.\n\n"
            "Context:\n{context}\n\n"
            "Generated Answer:\n{generation}\n\nGrounded (YES/NO):"
        )
        hal_chain = hal_prompt | llm
        hal_res = hal_chain.invoke({"context": context, "generation": generation}).content.strip().upper()
        
        if "NO" in hal_res:
            print("Self-RAG: Hallucination detected! Rerouting to rebuild/fix...")
            return "hallucinated"
            
        # 2. Relevance check prompt
        rel_prompt = ChatPromptTemplate.from_template(
            "You are an evaluator checking if a generated answer actually answers the user's query. "
            "Respond with exactly one word: 'YES' if the generated answer directly and accurately answers the query, "
            "or 'NO' if it is evasive, incomplete, or answers something else.\n\n"
            "Query: {query}\n\n"
            "Generated Answer:\n{generation}\n\nAnswers Query (YES/NO):"
        )
        rel_chain = rel_prompt | llm
        rel_res = rel_chain.invoke({"query": query, "generation": generation}).content.strip().upper()
        
        if "NO" in rel_res:
            print("Self-RAG: Generated answer is not fully relevant to query. Retrying...")
            return "irrelevant"
            
        return "grounded_and_relevant"
    except Exception as e:
        print(f"Error during Self-RAG evaluation: {e}")
        return "grounded_and_relevant"

# Router decisions
def route_router_decision(state: AgentState) -> str:
    return state["router_decision"]

def route_crag_decision(state: AgentState) -> str:
    """CRAG logic: decide if we need web search."""
    if state["confidence"] >= config.CRAG_CONFIDENCE_THRESHOLD:
        print(f"CRAG: High confidence ({state['confidence']:.3f} >= {config.CRAG_CONFIDENCE_THRESHOLD}). Skipping web search.")
        return "generate"
    else:
        print(f"CRAG: Low confidence ({state['confidence']:.3f} < {config.CRAG_CONFIDENCE_THRESHOLD}). Routing to Tavily Search.")
        return "web_search"

def route_self_rag_decision(state: AgentState) -> str:
    """Self-RAG: determines if answer passes checks, needs retry, or falls back."""
    decision = check_hallucination_and_relevance(state)
    
    if decision == "grounded_and_relevant":
        print("Self-RAG: Answer verified successfully.")
        return "end"
        
    # If hallucinated or irrelevant, check loop limit to prevent infinite run
    if state["loop_count"] >= 3:
        print("Self-RAG: Maximum retries reached. Returning current response with warning.")
        return "end"
        
    if decision == "hallucinated":
        # Loop back to retrieve (re-run search)
        return "retry_retrieve"
    else:
        # Irrelevant, search web for extra context
        return "web_search"

# Compile LangGraph StateGraph
def build_agent_graph() -> StateGraph:
    workflow = StateGraph(AgentState)
    
    # Add Nodes
    workflow.add_node("route_query", route_query_node)
    workflow.add_node("exam_tool", exam_tool_node)
    workflow.add_node("placement_tool", placement_tool_node)
    workflow.add_node("summarize_tool", summarize_tool_node)
    workflow.add_node("event_tool", event_tool_node)
    
    workflow.add_node("retrieve", retrieve_node)
    workflow.add_node("web_search", web_search_node)
    workflow.add_node("generate", generate_node)
    
    # Set Entry Point
    workflow.set_entry_point("route_query")
    
    # Router conditional transitions
    workflow.add_conditional_edges(
        "route_query",
        route_router_decision,
        {
            "exam_tool": "exam_tool",
            "placement_tool": "placement_tool",
            "summarize_tool": "summarize_tool",
            "event_tool": "event_tool",
            "rag": "retrieve"
        }
    )
    
    # Tool exit transitions
    workflow.add_edge("exam_tool", END)
    workflow.add_edge("placement_tool", END)
    workflow.add_edge("summarize_tool", END)
    workflow.add_edge("event_tool", END)
    
    # RAG pipeline transitions
    workflow.add_conditional_edges(
        "retrieve",
        route_crag_decision,
        {
            "generate": "generate",
            "web_search": "web_search"
        }
    )
    
    workflow.add_edge("web_search", "generate")
    
    # Self-RAG verification transitions
    workflow.add_conditional_edges(
        "generate",
        route_self_rag_decision,
        {
            "end": END,
            "retry_retrieve": "retrieve",
            "web_search": "web_search"
        }
    )
    
    return workflow.compile()

# Compile the runnable graph instance
agent_app = build_agent_graph()

def run_agent(
    query: str,
    role: str = "student",
    branch: str = "all",
    semester: str = "all",
    interests: List[str] = None,
    cgpa: float = 7.0,
    backlogs: int = 0
) -> Dict[str, Any]:
    """Helper to run the compiled agent graph with inputs."""
    inputs = {
        "query": query,
        "role": role,
        "branch": branch,
        "semester": semester,
        "interests": interests or [],
        "student_cgpa": cgpa,
        "student_backlogs": backlogs,
        "retrieved_docs": [],
        "web_docs": [],
        "generation": "",
        "confidence": 0.0,
        "loop_count": 0,
        "router_decision": ""
    }
    
    res = agent_app.invoke(inputs)
    return {
        "answer": res["generation"],
        "retrieved_docs": res["retrieved_docs"],
        "web_docs": res["web_docs"],
        "confidence": res["confidence"]
    }
