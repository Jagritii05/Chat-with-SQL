# Chat with SQL

A Streamlit app that lets you talk to a SQL database in plain English. Built with LangChain and Groq.

## What it does

You type a question or instruction in natural language, and the app figures out what SQL to run. It supports two modes:

- **Read Mode** — runs SELECT queries and returns results. The agent won't touch your data.
- **Write Mode** — when you ask it to insert, update, or delete something, it generates the SQL first and shows it to you. You decide whether to run it or not.

If you're in Write Mode but ask a read question, it handles that too without complaining.

## Setup

1. Clone the repo and install dependencies:

```bash
pip install -r requirements.txt
```

2. Create a `.env` file in the root with your Groq API key:

```
GROQ_API_KEY=your_key_here
```

3. The app comes with a sample SQLite database (`student.db`). If you want to recreate it from scratch, run:

```bash
python sqlite.py
```

4. Start the app:

```bash
streamlit run app.py
```

## Usage

- Pick your database (SQLite or MySQL) from the sidebar
- Choose Read or Write mode
- Start typing

For MySQL, fill in the host, user, password, and database name in the sidebar.

## Stack

- [Streamlit](https://streamlit.io/) — UI
- [LangChain](https://www.langchain.com/) — SQL agent and LLM orchestration
- [Groq](https://groq.com/) — LLM inference (llama-3.3-70b)
- SQLite / MySQL — databases
