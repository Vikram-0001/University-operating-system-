import streamlit as st
import requests
import os
from typing import Dict, Any, List

# --- Page Setup ---
st.set_page_config(
    page_title="Campus Intelligence AI System",
    page_icon="🎓",
    layout="wide",
    initial_sidebar_state="expanded"
)

BACKEND_URL = os.getenv("BACKEND_URL", "http://127.0.0.1:8000")

# --- Custom Premium CSS (Dark Theme, Glassmorphism & Animations) ---
st.markdown("""
<style>
    @import url('https://fonts.googleapis.com/css2?family=Outfit:wght@300;400;600;700&display=swap');
    
    /* Global Styles */
    html, body, [class*="css"] {
        font-family: 'Outfit', sans-serif;
        background-color: #0e1117;
        color: #f0f2f6;
    }
    
    /* Header Gradient */
    .header-container {
        background: linear-gradient(135deg, #6c5ce7, #a29bfe);
        padding: 24px;
        border-radius: 16px;
        margin-bottom: 24px;
        box-shadow: 0 8px 32px 0 rgba(108, 92, 231, 0.2);
        animation: fadeIn 1s ease-in-out;
    }
    .header-title {
        color: white !important;
        font-weight: 700;
        font-size: 2.5rem;
        margin: 0;
        text-shadow: 0 2px 4px rgba(0,0,0,0.1);
    }
    .header-subtitle {
        color: #e2e8f0 !important;
        font-weight: 300;
        margin-top: 8px;
        margin-bottom: 0;
        font-size: 1.1rem;
    }
    
    /* Glassmorphism Cards */
    .glass-card {
        background: rgba(255, 255, 255, 0.04);
        border: 1px solid rgba(255, 255, 255, 0.08);
        border-radius: 16px;
        padding: 20px;
        margin-bottom: 20px;
        backdrop-filter: blur(12px);
        box-shadow: 0 4px 30px rgba(0, 0, 0, 0.2);
        transition: transform 0.3s ease, border-color 0.3s ease;
    }
    .glass-card:hover {
        transform: translateY(-4px);
        border-color: rgba(108, 92, 231, 0.4);
    }
    
    /* Notification Badge */
    .badge {
        padding: 6px 12px;
        border-radius: 20px;
        font-size: 0.8rem;
        font-weight: 600;
        text-transform: uppercase;
        display: inline-block;
        margin-bottom: 8px;
    }
    .badge-notices { background: rgba(255, 118, 117, 0.2); color: #ff7675; }
    .badge-calendar { background: rgba(0, 206, 201, 0.2); color: #00cec9; }
    .badge-fee { background: rgba(253, 203, 110, 0.2); color: #fdcb6e; }
    .badge-events { background: rgba(108, 92, 231, 0.2); color: #a29bfe; }
    
    /* Custom Chat System */
    .chat-bubble {
        padding: 15px;
        border-radius: 16px;
        margin-bottom: 15px;
        max-width: 85%;
        line-height: 1.5;
        animation: slideIn 0.3s ease-out;
    }
    .chat-user {
        background: linear-gradient(135deg, #6c5ce7, #8e7bf3);
        color: white;
        margin-left: auto;
        border-bottom-right-radius: 4px;
        box-shadow: 0 4px 15px rgba(108, 92, 231, 0.3);
    }
    .chat-agent {
        background: rgba(255, 255, 255, 0.05);
        color: #f0f2f6;
        margin-right: auto;
        border-bottom-left-radius: 4px;
        border: 1px solid rgba(255, 255, 255, 0.08);
    }
    
    /* Animations */
    @keyframes fadeIn {
        from { opacity: 0; transform: translateY(10px); }
        to { opacity: 1; transform: translateY(0); }
    }
    @keyframes slideIn {
        from { opacity: 0; transform: translateY(15px); }
        to { opacity: 1; transform: translateY(0); }
    }
    
    /* Form fields */
    input, select, textarea {
        background-color: rgba(255, 255, 255, 0.05) !important;
        border: 1px solid rgba(255, 255, 255, 0.1) !important;
        color: white !important;
        border-radius: 8px !important;
    }
    
    /* Style override for Streamlit buttons */
    .stButton>button {
        background: linear-gradient(135deg, #6c5ce7, #a29bfe) !important;
        color: white !important;
        font-weight: 600 !important;
        border-radius: 8px !important;
        border: none !important;
        padding: 10px 24px !important;
        box-shadow: 0 4px 15px rgba(108, 92, 231, 0.2) !important;
        transition: all 0.3s ease !important;
    }
    .stButton>button:hover {
        transform: translateY(-2px) !important;
        box-shadow: 0 6px 20px rgba(108, 92, 231, 0.4) !important;
    }
</style>
""", unsafe_allow_html=True)

# --- Session State Initialization ---
if "token" not in st.session_state:
    st.session_state.token = ""
if "role" not in st.session_state:
    st.session_state.role = ""
if "username" not in st.session_state:
    st.session_state.username = ""
if "chat_history" not in st.session_state:
    st.session_state.chat_history = []
if "private_chat_history" not in st.session_state:
    st.session_state.private_chat_history = []

# --- Header Banner ---
st.markdown("""
<div class="header-container">
    <h1 class="header-title">Campus Intelligence AI System</h1>
    <p class="header-subtitle">Your agentic companion for academic resources, placement rubrics, calendars, and personalized notices.</p>
</div>
""", unsafe_allow_html=True)

def render_student_view(user):
    headers = user["headers"]
    
    tabs = st.tabs([
        "🤖 Q&A Agent", 
        "📢 Alerts Dashboard", 
        "📁 Personal PDF Q&A", 
        "📂 Browse University Documents"
    ])
    
    # --- Tab 1: Q&A Agent ---
    with tabs[0]:
        st.markdown("### Interactive Campus OS Agent")
        
        # Checkbox for private PDF mode
        private_mode = st.checkbox("🔍 Private Q&A mode (Queries only your uploaded PDFs)")
        history_key = "private_chat_history" if private_mode else "chat_history"
        
        # Display chat history
        for msg in st.session_state[history_key]:
            bubble_class = "chat-user" if msg["sender"] == "user" else "chat-agent"
            st.markdown(f"<div class='chat-bubble {bubble_class}'>{msg['text']}</div>", unsafe_allow_html=True)
            
            # Show citations if present
            if msg["sender"] == "agent" and msg.get("sources"):
                with st.expander("📚 View Retrieval Citations"):
                    for src in msg["sources"]:
                        src_name = src.get("metadata", {}).get("source", "unknown")
                        doc_type = src.get("metadata", {}).get("doc_type", "general")
                        st.markdown(f"**[{doc_type.upper()}] {src_name}**")
                        st.markdown(f"_{src.get('content', '')[:300]}..._")
                        if "confidence" in src:
                            st.caption(f"Relevance Confidence: {src.get('confidence', 0.0):.2f}")
                            
        # Input form
        chat_form_key = "chat_form_private" if private_mode else "chat_form_public"
        with st.form(chat_form_key, clear_on_submit=True):
            user_query = st.text_input("Ask a question (e.g., 'When are exams starting?', 'Am I eligible for placement?', 'Summarize spring hackathon notice')")
            chat_submitted = st.form_submit_button("Send Query")
            
            if chat_submitted and user_query:
                # Add user message
                st.session_state[history_key].append({"sender": "user", "text": user_query})
                
                # Fetch agent response
                with st.spinner("Agent compiling response..."):
                    try:
                        res = requests.post(f"{BACKEND_URL}/chat", json={
                            "query": user_query,
                            "private_qa": private_mode
                        }, headers=headers)
                        
                        if res.status_code == 200:
                            data = res.json()
                            st.session_state[history_key].append({
                                "sender": "agent",
                                "text": data["answer"],
                                "sources": data.get("sources", [])
                            })
                            st.rerun()
                        else:
                            st.error(res.json().get("detail", "Error contacting agent"))
                    except Exception as e:
                        st.error(f"Error executing request: {e}")
                        
        if st.button("Clear Chat Window", key="clear_chat_student"):
            st.session_state[history_key] = []
            st.rerun()

    # --- Tab 2: Alerts Dashboard ---
    with tabs[1]:
        st.markdown("### Personalized Campus Announcements & Alerts")
        
        # Load Alerts Feed
        try:
            with st.spinner("Fetching latest updates..."):
                res = requests.get(f"{BACKEND_URL}/notifications", headers=headers)
                if res.status_code == 200:
                    data = res.json()
                    
                    # Personalized AI Briefing
                    st.markdown("#### ✨ Your Personalized Daily AI Briefing")
                    st.markdown(f"<div class='glass-card' style='border-left: 5px solid #6c5ce7; font-style: italic;'>{data.get('summary')}</div>", unsafe_allow_html=True)
                    
                    # Alerts Feed List
                    st.markdown("#### 📢 Recent Notices & Event Feeds")
                    
                    alerts = data.get("alerts", [])
                    if not alerts:
                        st.info("No announcements matching your branch/semester profile are active at this moment.")
                    else:
                        for a in alerts:
                            cat = a["category"]
                            badge_map = {
                                "notices": "badge-notices",
                                "calendar": "badge-calendar",
                                "fee_structure": "badge-fee",
                                "club_events": "badge-events"
                            }
                            badge_cls = badge_map.get(cat, "badge-notices")
                            
                            st.markdown(f"""
                            <div class="glass-card">
                                <span class="badge {badge_cls}">{cat}</span>
                                <span style="float: right; font-size: 0.85rem; color: #a29bfe;">🕒 Date: {a['date']}</span>
                                <h4 style="margin-top: 10px; margin-bottom: 8px; color: white;">{a['source']}</h4>
                                <p style="font-size: 0.95rem; line-height: 1.5; color: #cbd5e1;">{a['content']}</p>
                            </div>
                            """, unsafe_allow_html=True)
                else:
                    st.error("Failed to retrieve notifications.")
        except Exception as e:
            st.error(f"Error fetching notifications: {e}")

    # --- Tab 3: Personal PDF Q&A ---
    with tabs[2]:
        st.markdown("### Student Personal File Storage")
        st.markdown("Upload your private syllabus documents, class notes, or assignments to carry out immediate secure Q&A sessions on them.")
        
        uploaded_file = st.file_uploader("Select a PDF file", type=["pdf"])
        if uploaded_file:
            if st.button("Index Document & Prepare QA"):
                with st.spinner("Extracting and vectorizing PDF document..."):
                    try:
                        # Post file
                        files = {"file": (uploaded_file.name, uploaded_file.getvalue(), "application/pdf")}
                        res = requests.post(f"{BACKEND_URL}/documents/upload", files=files, headers=headers)
                        
                        if res.status_code == 200:
                            st.success(res.json().get("message", "Document indexed! You can now ask questions about this file by checking 'Private Q&A mode' in the Q&A Agent tab."))
                        else:
                            st.error(res.json().get("detail", "Failed to upload document"))
                    except Exception as e:
                        st.error(f"Error: {e}")

    # --- Tab 4: Browse University Documents ---
    with tabs[3]:
        st.markdown("### Browse University Documents")
        st.markdown("Access reference templates, academic notices, placement reports, and calendar directories.")
        
        # 1. Fetch categories
        try:
            cat_res = requests.get(f"{BACKEND_URL}/documents/categories", headers=headers)
            if cat_res.status_code == 200:
                categories = cat_res.json()
            else:
                categories = ["notices", "placement", "faculty", "calendar", "fee_structure", "club_events"]
        except Exception:
            categories = ["notices", "placement", "faculty", "calendar", "fee_structure", "club_events"]
            
        category_filter = st.selectbox("Filter by Category", ["All Categories"] + categories)
        
        # 2. Fetch documents list
        try:
            docs_res = requests.get(f"{BACKEND_URL}/documents", headers=headers)
            if docs_res.status_code == 200:
                docs = docs_res.json()
            else:
                docs = []
                st.error("Failed to load documents.")
        except Exception as e:
            docs = []
            st.error(f"Error loading documents: {e}")
            
        # Filter documents
        if category_filter != "All Categories":
            filtered_docs = [d for d in docs if d["category"] == category_filter]
        else:
            filtered_docs = docs
            
        if not filtered_docs:
            st.info("No documents found matching this filter.")
        else:
            col_hdr = st.columns([2, 3, 2, 2])
            col_hdr[0].markdown("**Category**")
            col_hdr[1].markdown("**Filename**")
            col_hdr[2].markdown("**Upload Date**")
            col_hdr[3].markdown("**Action**")
            st.markdown("<hr style='margin: 8px 0; border-color: rgba(255,255,255,0.1);'>", unsafe_allow_html=True)
            
            for doc in filtered_docs:
                c1, c2, c3, c4 = st.columns([2, 3, 2, 2])
                c1.write(doc["category"])
                c2.write(doc["name"])
                c3.write(doc["upload_date"])
                with c4:
                    doc_key = f"dl_btn_{doc['category']}_{doc['name'].replace('.', '_')}"
                    if st.button("Prepare Download", key=doc_key, use_container_width=True):
                        try:
                            dl_res = requests.get(
                                f"{BACKEND_URL}/documents/download/{doc['category']}/{doc['name']}",
                                headers=headers
                            )
                            if dl_res.status_code == 200:
                                st.download_button(
                                    label="📥 Save to Device",
                                    data=dl_res.content,
                                    file_name=doc["name"],
                                    mime="application/octet-stream",
                                    key=f"save_{doc_key}",
                                    use_container_width=True
                                )
                            else:
                                st.error("Error downloading file.")
                        except Exception as ex:
                            st.error(f"Error: {ex}")
                st.markdown("<hr style='margin: 4px 0; border-color: rgba(255,255,255,0.05);'>", unsafe_allow_html=True)

def render_admin_view(user):
    headers = user["headers"]
    
    tabs = st.tabs([
        "📥 Ingest Document", 
        "📊 System Analytics",
        "📂 All Uploaded Files"
    ])
    
    # --- Tab 1: Ingest Document ---
    with tabs[0]:
        st.markdown("### Administrative Resource Control")
        st.markdown("#### Upload Academic Notice or Document")
        
        # Fetch existing categories
        try:
            cat_res = requests.get(f"{BACKEND_URL}/documents/categories", headers=headers)
            if cat_res.status_code == 200:
                categories = cat_res.json()
            else:
                categories = ["notices", "placement", "faculty", "calendar", "fee_structure", "club_events"]
        except Exception:
            categories = ["notices", "placement", "faculty", "calendar", "fee_structure", "club_events"]
            
        with st.form("admin_upload_form_restructured"):
            selected_category = st.selectbox(
                "Resource Directory Category",
                categories + ["+ New category"]
            )
            
            custom_category = st.text_input("Enter New Category Name (if chosen above)")
            admin_file = st.file_uploader("Select PDF or Text File", type=["pdf", "txt", "md"])
            admin_submit = st.form_submit_button("Index to Global Store")
            
            if admin_submit:
                if not admin_file:
                    st.error("Please upload a file first.")
                else:
                    category_to_submit = selected_category
                    if selected_category == "+ New category":
                        if not custom_category.strip():
                            st.error("Please specify the custom category name.")
                            category_to_submit = None
                        else:
                            category_to_submit = custom_category.strip()
                            
                    if category_to_submit:
                        with st.spinner("Parsing, chunking, and embedding file into vector store and BM25 indices..."):
                            try:
                                # Use form-data
                                files = {"file": (admin_file.name, admin_file.getvalue(), "application/octet-stream")}
                                data = {"category": category_to_submit}
                                res = requests.post(
                                    f"{BACKEND_URL}/documents/admin/upload",
                                    data=data,
                                    files=files,
                                    headers=headers
                                )
                                
                                if res.status_code == 200:
                                    st.success(res.json().get("message"))
                                    st.rerun()
                                else:
                                    st.error(res.json().get("detail", "Error uploading file"))
                            except Exception as e:
                                st.error(f"Failed: {e}")
                                
    # --- Tab 2: System Analytics ---
    with tabs[1]:
        st.markdown("### System Settings & Statistics")
        st.write("This panel tracks cache performance, database chunk size, and model loading profiles.")
        
        # Display config params
        import config
        st.json({
            "Model Embedding": config.EMBEDDING_MODEL_NAME,
            "Reranker CrossEncoder": config.CROSS_ENCODER_MODEL_NAME,
            "Chunk Size / Overlap": f"{config.CHUNK_SIZE} / {config.CHUNK_OVERLAP}",
            "RRF Weight / BM25 Weight": f"{config.VECTOR_WEIGHT} / {config.BM25_WEIGHT}",
            "CRAG Threshold": config.CRAG_CONFIDENCE_THRESHOLD,
            "Redis Caching": f"Host={config.REDIS_HOST}, Port={config.REDIS_PORT}"
        })
        
    # --- Tab 3: All Uploaded Files ---
    with tabs[2]:
        st.markdown("### All Uploaded Files")
        st.markdown("List of all documents indexed in the system across all categories.")
        
        # Fetch documents
        try:
            docs_res = requests.get(f"{BACKEND_URL}/documents", headers=headers)
            if docs_res.status_code == 200:
                docs = docs_res.json()
            else:
                docs = []
                st.error("Failed to load documents.")
        except Exception as e:
            docs = []
            st.error(f"Error loading documents: {e}")
            
        if not docs:
            st.info("No documents found in database.")
        else:
            col_hdr = st.columns([2, 3, 2, 2])
            col_hdr[0].markdown("**Category**")
            col_hdr[1].markdown("**Filename**")
            col_hdr[2].markdown("**Upload Date**")
            col_hdr[3].markdown("**Size (bytes)**")
            st.markdown("<hr style='margin: 8px 0; border-color: rgba(255,255,255,0.1);'>", unsafe_allow_html=True)
            
            for doc in docs:
                c1, c2, c3, c4 = st.columns([2, 3, 2, 2])
                c1.write(doc["category"])
                c2.write(doc["name"])
                c3.write(doc["upload_date"])
                c4.write(f"{doc['size']:,}")
                st.markdown("<hr style='margin: 4px 0; border-color: rgba(255,255,255,0.05);'>", unsafe_allow_html=True)

# --- Authentication Screen ---
if not st.session_state.token:
    st.markdown("<h3 style='margin-bottom: 24px;'>Secure Portal Access</h3>", unsafe_allow_html=True)
    
    tab1, tab2 = st.tabs(["🔐 Login", "📝 Register New Account"])
    
    with tab1:
        with st.form("login_form"):
            username = st.text_input("Username")
            password = st.text_input("Password", type="password")
            submitted = st.form_submit_button("Sign In")
            
            if submitted:
                if not username or not password:
                    st.error("Please fill in all fields.")
                else:
                    try:
                        res = requests.post(f"{BACKEND_URL}/auth/login", json={
                            "username": username,
                            "password": password
                        })
                        if res.status_code == 200:
                            data = res.json()
                            st.session_state.token = data["access_token"]
                            st.session_state.role = data["role"]
                            st.session_state.username = data["username"]
                            st.success("Successfully logged in!")
                            st.rerun()
                        else:
                            st.error(res.json().get("detail", "Invalid credentials"))
                    except Exception as e:
                        st.error(f"Backend Server Unreachable: {e}")
                        
    with tab2:
        with st.form("register_form"):
            new_user = st.text_input("Choose Username")
            new_pass = st.text_input("Choose Password", type="password")
            role = st.selectbox("Role", ["student", "faculty", "admin"])
            
            st.markdown("<p style='font-size:0.9rem; color: #a29bfe; margin-top:15px; margin-bottom:5px;'>Profile Parameters (For Students/Faculty):</p>", unsafe_allow_html=True)
            col1, col2 = st.columns(2)
            with col1:
                branch = st.selectbox("Branch", ["CSE", "ECE", "ME", "CE", "all"])
                semester = st.selectbox("Current Semester", ["1", "2", "3", "4", "5", "6", "7", "8", "all"])
            with col2:
                cgpa = st.number_input("Current CGPA (Scale of 10.0)", min_value=0.0, max_value=10.0, value=7.5, step=0.1)
                backlogs = st.number_input("Active Backlogs Count", min_value=0, max_value=10, value=0, step=1)
                
            interests_raw = st.text_input("Interests/Skills (Comma separated, e.g. coding, hackathon, cyber security)")
            
            register_btn = st.form_submit_button("Create Account")
            
            if register_btn:
                if not new_user or not new_pass:
                    st.error("Username and Password are required.")
                else:
                    interests = [i.strip() for i in interests_raw.split(",") if i.strip()]
                    try:
                        res = requests.post(f"{BACKEND_URL}/auth/register", json={
                            "username": new_user,
                            "password": new_pass,
                            "role": role,
                            "branch": branch,
                            "semester": semester,
                            "interests": interests,
                            "cgpa": cgpa,
                            "backlogs": backlogs
                        })
                        if res.status_code == 201:
                            st.success("Registration successful! Please login above.")
                        else:
                            st.error(res.json().get("detail", "Registration failed"))
                    except Exception as e:
                        st.error(f"Backend Server Unreachable: {e}")

# --- Dashboard Screen (After Authentication) ---
else:
    # --- Sidebar ---
    st.sidebar.markdown(f"### Welcome, **{st.session_state.username}**")
    st.sidebar.markdown(f"🏷️ Role: `<span style='background:rgba(108,92,231,0.2); padding: 4px 8px; border-radius: 4px;'>{st.session_state.role.upper()}</span>`", unsafe_allow_html=True)
    
    # Show profile metrics if role is Student
    if st.session_state.role == "student":
        st.sidebar.markdown("---")
        st.sidebar.markdown("#### Student Profile")
        st.sidebar.markdown(f"🏫 Branch: **{st.session_state.get('user_branch', 'CSE')}**")
        st.sidebar.markdown(f"📚 Semester: **{st.session_state.get('user_sem', 'all')}**")
        st.sidebar.markdown(f"📈 CGPA: **{st.session_state.get('user_cgpa', 7.5)}**")
        st.sidebar.markdown(f"⚠️ Backlogs: **{st.session_state.get('user_backlogs', 0)}**")
        
    st.sidebar.markdown("---")
    if st.sidebar.button("Logout", use_container_width=True):
        st.session_state.token = ""
        st.session_state.role = ""
        st.session_state.username = ""
        st.session_state.chat_history = []
        st.session_state.private_chat_history = []
        st.rerun()

    # Load User details to sidebar
    headers = {"Authorization": f"Bearer {st.session_state.token}"}
    
    # Try fetching notifications initially to load profile data to session state
    try:
        notif_res = requests.get(f"{BACKEND_URL}/notifications", headers=headers)
        if notif_res.status_code == 200:
            user_prof = notif_res.json().get("user_profile", {})
            st.session_state.user_branch = user_prof.get("branch", "all")
            st.session_state.user_sem = user_prof.get("semester", "all")
            st.session_state.user_interests = user_prof.get("interests", [])
            st.session_state.user_cgpa = user_prof.get("cgpa", 7.5)
            st.session_state.user_backlogs = user_prof.get("backlogs", 0)
    excep    # --- Navigation Tabs & Branching ---
    user = {
        "username": st.session_state.username,
        "role": st.session_state.role,
        "token": st.session_state.token,
        "headers": headers,
        "branch": st.session_state.get('user_branch', 'all'),
        "semester": st.session_state.get('user_sem', 'all'),
        "interests": st.session_state.get('user_interests', []),
        "cgpa": st.session_state.get('user_cgpa', 7.5),
        "backlogs": st.session_state.get('user_backlogs', 0)
    }
    
    if st.session_state.role == "student":
        render_student_view(user)
    elif st.session_state.role == "admin":
        render_admin_view(user)
    else:
        # Fallback to the original tabs layout for faculty or other roles
        tabs_list = ["🤖 Q&A Agent", "📢 Alerts Dashboard"]
        tab_choices = st.tabs(tabs_list)
        
        # TAB 1: Chat interface
        with tab_choices[0]:
            st.markdown("### Interactive Campus OS Agent")
            private_mode = False
            history_key = "chat_history"
            
            # Display chat history
            for msg in st.session_state[history_key]:
                bubble_class = "chat-user" if msg["sender"] == "user" else "chat-agent"
                st.markdown(f"<div class='chat-bubble {bubble_class}'>{msg['text']}</div>", unsafe_allow_html=True)
                
                # Show citations if present
                if msg["sender"] == "agent" and msg.get("sources"):
                    with st.expander("📚 View Retrieval Citations"):
                        for src in msg["sources"]:
                            src_name = src.get("metadata", {}).get("source", "unknown")
                            doc_type = src.get("metadata", {}).get("doc_type", "general")
                            st.markdown(f"**[{doc_type.upper()}] {src_name}**")
                            st.markdown(f"_{src.get('content', '')[:300]}..._")
                            if "confidence" in src:
                                st.caption(f"Relevance Confidence: {src.get('confidence', 0.0):.2f}")
                                
            # Input form
            chat_form_key = "chat_form_faculty"
            with st.form(chat_form_key, clear_on_submit=True):
                user_query = st.text_input("Ask a question (e.g., 'When are exams starting?', 'Am I eligible for placement?')")
                chat_submitted = st.form_submit_button("Send Query")
                
                if chat_submitted and user_query:
                    # Add user message
                    st.session_state[history_key].append({"sender": "user", "text": user_query})
                    
                    # Fetch agent response
                    with st.spinner("Agent compiling response..."):
                        try:
                            res = requests.post(f"{BACKEND_URL}/chat", json={
                                "query": user_query,
                                "private_qa": private_mode
                            }, headers=headers)
                            
                            if res.status_code == 200:
                                data = res.json()
                                st.session_state[history_key].append({
                                    "sender": "agent",
                                    "text": data["answer"],
                                    "sources": data.get("sources", [])
                                })
                                st.rerun()
                            else:
                                st.error(res.json().get("detail", "Error contacting agent"))
                        except Exception as e:
                            st.error(f"Error executing request: {e}")
                            
            if st.button("Clear Chat Window", key="clear_chat_faculty"):
                st.session_state[history_key] = []
                st.rerun()
    
        # TAB 2: Alerts Dashboard
        with tab_choices[1]:
            st.markdown("### Personalized Campus Announcements & Alerts")
            
            # Load Alerts Feed
            try:
                with st.spinner("Fetching latest updates..."):
                    res = requests.get(f"{BACKEND_URL}/notifications", headers=headers)
                    if res.status_code == 200:
                        data = res.json()
                        
                        # Personalized AI Briefing
                        st.markdown("#### ✨ Your Personalized Daily AI Briefing")
                        st.markdown(f"<div class='glass-card' style='border-left: 5px solid #6c5ce7; font-style: italic;'>{data.get('summary')}</div>", unsafe_allow_html=True)
                        
                        # Alerts Feed List
                        st.markdown("#### 📢 Recent Notices & Event Feeds")
                        
                        alerts = data.get("alerts", [])
                        if not alerts:
                            st.info("No announcements matching your branch/semester profile are active at this moment.")
                        else:
                            for a in alerts:
                                cat = a["category"]
                                badge_map = {
                                    "notices": "badge-notices",
                                    "calendar": "badge-calendar",
                                    "fee_structure": "badge-fee",
                                    "club_events": "badge-events"
                                }
                                badge_cls = badge_map.get(cat, "badge-notices")
                                
                                st.markdown(f"""
                                <div class="glass-card">
                                    <span class="badge {badge_cls}">{cat}</span>
                                    <span style="float: right; font-size: 0.85rem; color: #a29bfe;">🕒 Date: {a['date']}</span>
                                    <h4 style="margin-top: 10px; margin-bottom: 8px; color: white;">{a['source']}</h4>
                                    <p style="font-size: 0.95rem; line-height: 1.5; color: #cbd5e1;">{a['content']}</p>
                                </div>
                                """, unsafe_allow_html=True)
                    else:
                        st.error("Failed to retrieve notifications.")
            except Exception as e:
                st.error(f"Error fetching notifications: {e}")
