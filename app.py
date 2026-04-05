import os
import streamlit as st
from pathlib import Path
from langchain_community.agent_toolkits import create_sql_agent, SQLDatabaseToolkit
from langchain_community.utilities import SQLDatabase
from langchain_community.callbacks import StreamlitCallbackHandler
from langchain_core.prompts import ChatPromptTemplate
from sqlalchemy import create_engine, text
import sqlite3
from langchain_groq import ChatGroq

from dotenv import load_dotenv
load_dotenv()

st.set_page_config(page_title="Chat with SQL", page_icon="🗄️", layout="wide")

st.markdown("<h1 style='text-align: center; color: #2E86C1;'>Chat with your SQL Database</h1>", unsafe_allow_html=True)
st.markdown("<p style='text-align: center; color: #666; font-size: 1.1em;'>Ask questions about your database in plain English</p>", unsafe_allow_html=True)
st.divider()

LOCALDB = "USE_LOCALDB"
MYSQL = "USE_MYSQL"

with st.sidebar:
    st.header("Groq API Key")
    groq_key_input = st.text_input("Enter your Groq API key", type="password", placeholder="gsk_...")
    GROQ_API_KEY = groq_key_input or os.getenv("GROQ_API_KEY", "")
    if not GROQ_API_KEY:
        st.warning("Please enter your Groq API key to get started.")

    st.divider()
    st.header("Configuration")
    radio_opt = ["Use SQLite 3 Database - Student.db", "Connect to your SQL Database"]
    selected_opt = st.radio("Select Database Type:", options=radio_opt)

    st.divider()
    st.header("Access Control")
    db_mode = st.radio("Database Access Mode:", ["Read Mode", "Write Mode"], help="Choose whether the AI can modify the database.")

    st.divider()
    if radio_opt.index(selected_opt) == 1:
        st.subheader("Remote Database Credentials")
        db_uri = MYSQL
        mysql_host = st.text_input("MySQL Host", placeholder="localhost")
        mysql_user = st.text_input("MySQL User", placeholder="root")
        mysql_password = st.text_input("MySQL Password", type="password")
        mysql_db = st.text_input("MySQL Database", placeholder="my_database")
    else:
        db_uri = LOCALDB

if not GROQ_API_KEY:
    st.stop()


llm = ChatGroq(groq_api_key=GROQ_API_KEY, model_name="llama-3.3-70b-versatile", streaming=False)

@st.cache_resource(ttl="2h")
def configure_db(db_uri, mode, mysql_host=None, mysql_user=None, mysql_password=None, mysql_db=None):
    if db_uri == LOCALDB:
        dbfilepath = (Path(__file__).parent / "student.db").absolute()
        if mode == "Read Mode":
            creator = lambda: sqlite3.connect(f"file:{dbfilepath}?mode=ro", uri=True)
        else:
            creator = lambda: sqlite3.connect(f"file:{dbfilepath}", uri=True)
        return SQLDatabase(create_engine("sqlite:///", creator=creator))
    elif db_uri == MYSQL:
        if not (mysql_host and mysql_user and mysql_password and mysql_db):
            st.sidebar.error("Error: Please provide all MySQL details.")
            st.stop()
        return SQLDatabase(create_engine(f"mysql+mysqlconnector://{mysql_user}:{mysql_password}@{mysql_host}/{mysql_db}"))

if db_uri == MYSQL:
    db = configure_db(db_uri, db_mode, mysql_host, mysql_user, mysql_password, mysql_db)
else:
    db = configure_db(db_uri, db_mode)

def get_engine_for_db(db_uri, mysql_host=None, mysql_user=None, mysql_password=None, mysql_db=None):
    """Returns a raw SQLAlchemy engine for executing write queries directly."""
    if db_uri == LOCALDB:
        dbfilepath = (Path(__file__).parent / "student.db").absolute()
        return create_engine(f"sqlite:///{dbfilepath}")
    elif db_uri == MYSQL:
        return create_engine(f"mysql+mysqlconnector://{mysql_user}:{mysql_password}@{mysql_host}/{mysql_db}")

def classify_query_intent(user_request: str) -> str:
    """Returns 'READ' if the request is a read/select operation, 'WRITE' if it's a modification."""
    prompt = ChatPromptTemplate.from_messages([
        ("system", """You are a SQL intent classifier. Categorize the user's request as either READ or WRITE.
- READ: fetching, viewing, listing, showing, counting, summarizing data (SELECT queries)
- WRITE: inserting, adding, updating, modifying, deleting, removing data (INSERT/UPDATE/DELETE)

Respond with exactly one word: READ or WRITE"""),
        ("human", "{request}")
    ])
    chain = prompt | llm
    result = chain.invoke({"request": user_request})
    return result.content.strip().upper()

def generate_write_sql(user_request: str, schema: str) -> str:
    """Uses the LLM to generate a SQL write query from the user's request."""
    prompt = ChatPromptTemplate.from_messages([
        ("system", """You are a SQL expert. Given the database schema and a user request, generate ONLY the SQL query (no explanation, no markdown, no code blocks).
The query must be a single valid SQL statement: INSERT, UPDATE, or DELETE.
If the request cannot be fulfilled as a write operation, respond with exactly: CANNOT_WRITE

Database Schema:
{schema}"""),
        ("human", "{request}")
    ])
    chain = prompt | llm
    result = chain.invoke({"schema": schema, "request": user_request})
    return result.content.strip()

# Initialize session state
if "messages" not in st.session_state:
    st.session_state["messages"] = [{"role": "assistant", "content": "Hello! How can I help you with your database?"}]
if "pending_query" not in st.session_state:
    st.session_state["pending_query"] = None

if st.sidebar.button("Clear message history"):
    st.session_state["messages"] = [{"role": "assistant", "content": "Hello! How can I help you with your database?"}]
    st.session_state["pending_query"] = None
    st.rerun()

# Render chat history
for msg in st.session_state.messages:
    st.chat_message(msg["role"]).write(msg["content"])

# --- Pending query approval UI (Write Mode) ---
if st.session_state["pending_query"] and db_mode == "Write Mode":
    pending = st.session_state["pending_query"]
    with st.container():
        st.info("The assistant has generated the following SQL query. Please review it before it runs:")
        st.code(pending["sql"], language="sql")
        col1, col2 = st.columns([1, 5])
        with col1:
            if st.button("Accept", type="primary"):
                try:
                    engine = get_engine_for_db(db_uri, mysql_host, mysql_user, mysql_password, mysql_db)
                    with engine.connect() as conn:
                        conn.execute(text(pending["sql"]))
                        conn.commit()
                    success_msg = "Done. The query ran successfully and the database has been updated."
                    st.session_state.messages.append({"role": "assistant", "content": success_msg})
                    st.session_state["pending_query"] = None
                    st.rerun()
                except Exception as e:
                    st.error(f"Query execution failed: {e}")
                    st.session_state["pending_query"] = None
        with col2:
            if st.button("Reject"):
                reject_msg = "Understood. The query was not executed. Let me know if you'd like to try something different."
                st.session_state.messages.append({"role": "assistant", "content": reject_msg})
                st.session_state["pending_query"] = None
                st.rerun()

# --- Chat input ---
user_query = st.chat_input(placeholder="Ask anything from the database")

if user_query and not st.session_state["pending_query"]:
    st.session_state.messages.append({"role": "user", "content": user_query})
    st.chat_message("user").write(user_query)

    if db_mode == "Read Mode":
        with st.chat_message("assistant"):
            st_cb = StreamlitCallbackHandler(st.container())
            toolkit = SQLDatabaseToolkit(db=db, llm=llm)
            agent = create_sql_agent(
                llm=llm,
                toolkit=toolkit,
                verbose=True,
                handle_parsing_errors=True,
                max_iterations=6,
            )
            try:
                mode_instruction = "\n(Note: You are in Read Mode. Only execute SELECT queries. If the user asks to insert/update/delete, politely refuse.)"
                response = agent.invoke({"input": user_query + mode_instruction}, {"callbacks": [st_cb]})
                st.session_state.messages.append({"role": "assistant", "content": response["output"]})
                st.write(response["output"])
            except Exception as e:
                st.error(f"An error occurred: {e}")

    elif db_mode == "Write Mode":
        with st.chat_message("assistant"):
            with st.spinner("Analyzing your request..."):
                try:
                    intent = classify_query_intent(user_query)
                except Exception:
                    intent = "WRITE"

            if intent == "READ":
                # User is in Write Mode but asked a read question — handle it normally
                st.info("This looks like a read query. Fetching data for you...")
                st_cb = StreamlitCallbackHandler(st.container())
                toolkit = SQLDatabaseToolkit(db=db, llm=llm)
                agent = create_sql_agent(
                    llm=llm,
                    toolkit=toolkit,
                    verbose=True,
                    handle_parsing_errors=True,
                    max_iterations=6,
                )
                try:
                    response = agent.invoke({"input": user_query}, {"callbacks": [st_cb]})
                    st.session_state.messages.append({"role": "assistant", "content": response["output"]})
                    st.write(response["output"])
                except Exception as e:
                    st.error(f"An error occurred: {e}")
            else:
                with st.spinner("Generating SQL query..."):
                    try:
                        schema = db.get_table_info()
                        generated_sql = generate_write_sql(user_query, schema)

                        if generated_sql == "CANNOT_WRITE":
                            reply = "I wasn't able to generate a valid write query for that request. Could you rephrase it?"
                            st.session_state.messages.append({"role": "assistant", "content": reply})
                            st.write(reply)
                        else:
                            reply = "I've generated the following SQL query based on your request. Please review it and choose to accept or reject."
                            st.session_state.messages.append({"role": "assistant", "content": reply})
                            st.write(reply)
                            st.session_state["pending_query"] = {"sql": generated_sql}
                            st.rerun()
                    except Exception as e:
                        st.error(f"An error occurred while generating the query: {e}")
