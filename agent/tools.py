import os
import re
from typing import List, Dict, Any
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_core.prompts import ChatPromptTemplate

import config
from retrieval.search import retrieve_context

def exam_schedule_lookup(branch: str, semester: str) -> str:
    """
    Looks up exam schedule dates and sessions for a given branch and semester.
    """
    query = f"exam schedule exam date {branch} semester {semester}"
    search_res = retrieve_context(query, bypass_hyde=True)
    
    # Filter documents relevant to exam calendar or schedule
    exam_docs = [doc["content"] for doc in search_res["documents"] if "exam" in doc["content"].lower() or "schedule" in doc["content"].lower() or "calendar" in doc["content"].lower()]
    
    if not exam_docs:
        return f"No official exam schedule found in database for Branch: {branch}, Semester: {semester}."
        
    context = "\n---\n".join(exam_docs)
    
    # Use Gemini to extract specific schedule details for cleaner display
    if config.GOOGLE_API_KEY:
        try:
            llm = ChatGoogleGenerativeAI(model=config.GEMINI_MODEL_NAME, google_api_key=config.GOOGLE_API_KEY, temperature=0.2)
            prompt = ChatPromptTemplate.from_template(
                "You are a helpful university exam scheduler. Using ONLY the provided context, extract the exam dates, timings, and sessions specifically for Branch: {branch}, Semester: {semester}. If there is no specific information for this semester or branch, say so.\n\nContext:\n{context}\n\nSchedule Details:"
            )
            chain = prompt | llm
            res = chain.invoke({"branch": branch, "semester": semester, "context": context})
            return res.content
        except Exception as e:
            return f"Error executing LLM schedule extraction: {e}. Raw context:\n{context}"
            
    return f"Raw schedule documents retrieved for {branch} Semester {semester}:\n{context}"

def placement_eligibility_check(cgpa: float, backlogs: int, skills: List[str] = None) -> str:
    """
    Checks student eligibility against placement tier thresholds.
    """
    # Load requirements from database or default to spec rules
    query = "placement eligibility criteria rubric cgpa backlogs"
    search_res = retrieve_context(query, bypass_hyde=True)
    
    # Custom evaluation rules based on placement rules (Phase 2 placement_eligibility.txt)
    tier1_cgpa = 8.0
    tier1_backlogs = 0
    tier2_cgpa = 7.0
    tier2_backlogs = 1
    tier3_cgpa = 6.0
    tier3_backlogs = 2
    
    # Attempt to extract rules dynamically if text changes in DB
    context_text = ""
    if search_res["documents"]:
        context_text = "\n\n".join([doc["content"] for doc in search_res["documents"]])
        
    # Check eligibility
    eligible_tiers = []
    ineligible_reasons = []
    
    if cgpa >= tier1_cgpa and backlogs <= tier1_backlogs:
        eligible_tiers.append("Tier 1 Companies (Package > 15 LPA)")
    else:
        ineligible_reasons.append(f"Ineligible for Tier 1: CGPA must be >= {tier1_cgpa} (Yours: {cgpa}) and Backlogs must be {tier1_backlogs} (Yours: {backlogs})")
        
    if cgpa >= tier2_cgpa and backlogs <= tier2_backlogs:
        eligible_tiers.append("Tier 2 Companies (Package 6 to 15 LPA)")
    else:
        ineligible_reasons.append(f"Ineligible for Tier 2: CGPA must be >= {tier2_cgpa} (Yours: {cgpa}) and Backlogs must be <= {tier2_backlogs} (Yours: {backlogs})")
        
    if cgpa >= tier3_cgpa and backlogs <= tier3_backlogs:
        eligible_tiers.append("Mass Recruiters / Tier 3 (Package < 6 LPA)")
    else:
        ineligible_reasons.append(f"Ineligible for Mass Recruiters: CGPA must be >= {tier3_cgpa} (Yours: {cgpa}) and Backlogs must be <= {tier3_backlogs} (Yours: {backlogs})")
        
    status_msg = ""
    if eligible_tiers:
        status_msg += "### ELIGIBLE FOR:\n" + "\n".join([f"- {tier}" for tier in eligible_tiers])
    else:
        status_msg += "### NOT ELIGIBLE FOR PLACEMENTS\n(Does not meet minimum criteria of CGPA >= 6.0 or has too many backlogs)"
        
    if ineligible_reasons:
        status_msg += "\n\n### RESTRICTIONS:\n" + "\n".join([f"- {reason}" for reason in ineligible_reasons])
        
    if skills:
        status_msg += f"\n\n### SKILL EVALUATION:\nBased on your skills ({', '.join(skills)}), you should focus on technical programming interviews and review core DSA concepts."
        
    return status_msg

def notice_summarizer(notice_text: str) -> str:
    """
    Converts a long notice text into a structured summary with:
    - Important Dates
    - Eligibility
    - Documents Required
    - Action Needed
    """
    if not config.GOOGLE_API_KEY:
        return "Gemini API key not configured. Cannot summarize notice."
        
    try:
        llm = ChatGoogleGenerativeAI(model=config.GEMINI_MODEL_NAME, google_api_key=config.GOOGLE_API_KEY, temperature=0.1)
        prompt = ChatPromptTemplate.from_template(
            "You are an expert executive secretary. Please summarize the following university notice into four bulleted sections: "
            "'Important Dates', 'Eligibility', 'Documents Required', and 'Action Needed'. Be concise and use bullet points for each section.\n\n"
            "Notice:\n{notice}\n\nStructured Summary:"
        )
        chain = prompt | llm
        res = chain.invoke({"notice": notice_text})
        return res.content
    except Exception as e:
        return f"Error during notice summarization: {e}"

def event_discovery(interests: List[str]) -> str:
    """
    Queries club events, filtering by the student's list of interests.
    """
    if not interests:
        return "Please specify some interests (e.g. coding, music, hackathon) to discover events."
        
    query = f"club events hackathon workshop competition {' '.join(interests)}"
    search_res = retrieve_context(query, bypass_hyde=True)
    
    docs = [doc["content"] for doc in search_res["documents"] if "event" in doc["content"].lower() or "club" in doc["content"].lower() or "hack" in doc["content"].lower()]
    
    if not docs:
        return f"No upcoming events found matching interests: {', '.join(interests)}."
        
    context = "\n---\n".join(docs)
    
    if config.GOOGLE_API_KEY:
        try:
            llm = ChatGoogleGenerativeAI(model=config.GEMINI_MODEL_NAME, google_api_key=config.GOOGLE_API_KEY, temperature=0.3)
            prompt = ChatPromptTemplate.from_template(
                "You are a student activities coordinator. Based on the student's interests ({interests}) and the provided campus events data, "
                "extract and format the events they would be interested in. Include details such as event name, date, track, and registration details.\n\n"
                "Events Data:\n{context}\n\nMatching Events:"
            )
            chain = prompt | llm
            res = chain.invoke({"interests": ", ".join(interests), "context": context})
            return res.content
        except Exception as e:
            return f"Error formatting event discovery: {e}. Raw events:\n{context}"
            
    return f"Raw matching event files:\n{context}"
