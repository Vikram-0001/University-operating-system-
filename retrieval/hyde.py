from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_core.prompts import ChatPromptTemplate
import config

def generate_hypothetical_document(query: str) -> str:
    """Generates a hypothetical document answering the query to use for embedding-based retrieval (HyDE)."""
    if not config.GOOGLE_API_KEY:
        print("GOOGLE_API_KEY not set. Skipping HyDE query rewriting.")
        return query
        
    try:
        # Initialize Gemini via langchain
        llm = ChatGoogleGenerativeAI(
            model=config.GEMINI_MODEL_NAME,
            google_api_key=config.GOOGLE_API_KEY,
            temperature=0.7
        )
        prompt = ChatPromptTemplate.from_template(
            "You are a helpful university administrative assistant. Write a short, hypothetical document, notice, calendar detail, or official response that directly answers the following student or faculty query. Do not add conversational filler. Simply write the technical details.\n\nQuery: {query}\n\nHypothetical Document:"
        )
        chain = prompt | llm
        res = chain.invoke({"query": query})
        hypothetical_doc = res.content
        print(f"HyDE generated hypothetical document for query: '{query}'")
        return hypothetical_doc
    except Exception as e:
        print(f"Error in HyDE generation: {e}. Falling back to original query.")
        return query
