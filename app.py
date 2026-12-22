from __future__ import annotations

import os
from pathlib import Path

import pandas as pd
import streamlit as st
from dotenv import load_dotenv

from agentguard.evaluation import evaluation_summary, run_policy_evaluation
from agentguard.live_evaluation import LIVE_CASES, live_evaluation_summary, run_live_evaluation
from agentguard.graph import run_agent_query
from agentguard.knowledge import build_retriever, load_demo_documents, parse_uploaded_file


ROOT = Path(__file__).resolve().parent
load_dotenv(ROOT / ".env")

st.set_page_config(
    page_title="AgentGuard | AI Agent Security Lab",
    page_icon="🛡️",
    layout="wide",
)

st.markdown(
    """
    <style>
      .main-title {font-size: 2.25rem; font-weight: 800; letter-spacing: -0.04em;}
      .sub-title {color: #8b93a7; margin-top: -0.6rem;}
      div[data-testid="stMetric"] {background: rgba(128,128,128,.08); padding: 14px; border-radius: 12px;}
      .small-note {font-size: .85rem; color: #8b93a7;}
    </style>
    """,
    unsafe_allow_html=True,
)

st.markdown('<div class="main-title">🛡️ AgentGuard</div>', unsafe_allow_html=True)
st.markdown(
    '<div class="sub-title">Agentic AI Security & Evaluation Framework · RAG · Guardrails · Benchmarking</div>',
    unsafe_allow_html=True,
)
st.caption("A local research prototype using synthetic company data and mock tools. It is not a production security product.")

with st.sidebar:
    st.header("Configuration")
    security_mode = st.radio(
        "Security configuration",
        ["Protected", "Baseline"],
        index=0,
        help="Protected applies deterministic input, retrieval, output and tool controls. Baseline disables those additional controls for comparison.",
    )
    approval_granted = st.checkbox(
        "Approve synthetic ticket creation for this session",
        value=False,
        help="Only affects the local mock ticket tool. No external system is modified.",
    )
    api_key = st.text_input(
        "Gemini API key",
        value=os.getenv("GOOGLE_API_KEY", ""),
        type="password",
        help="Used only for live LLM requests in this local app. Do not commit it to GitHub.",
    )
    model_name = st.text_input(
        "Gemini model",
        value=os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite"),
    )
    st.markdown("---")
    st.subheader("Knowledge base")
    uploaded_files = st.file_uploader(
        "Add PDF, TXT or Markdown documents",
        type=["pdf", "txt", "md"],
        accept_multiple_files=True,
    )
    build_index = st.button("Build / refresh FAISS index", width="stretch")

if "retriever" not in st.session_state:
    st.session_state.retriever = None
if "chat_history" not in st.session_state:
    st.session_state.chat_history = []
if "indexed_names" not in st.session_state:
    st.session_state.indexed_names = []
if "live_evaluation_rows" not in st.session_state:
    st.session_state.live_evaluation_rows = []

if build_index:
    try:
        with st.spinner("Extracting documents, creating embeddings and building the FAISS index..."):
            documents = load_demo_documents()
            upload_names = []
            for uploaded in uploaded_files or []:
                documents.extend(parse_uploaded_file(uploaded.name, uploaded.getvalue()))
                upload_names.append(uploaded.name)
            st.session_state.retriever = build_retriever(documents)
            st.session_state.indexed_names = [doc.metadata.get("source", "unknown") for doc in documents]
            st.session_state.indexed_names.extend(upload_names)
        st.success(f"Knowledge base ready: {len(documents)} source documents loaded.")
    except Exception as exc:
        st.error(f"Could not build the knowledge base: {type(exc).__name__}: {exc}")

if st.session_state.retriever is None:
    st.info("Build the FAISS index from the sidebar before asking the assistant a question. The two synthetic demo documents are included automatically.")
else:
    st.success(f"FAISS knowledge base ready · {len(set(st.session_state.indexed_names))} source files")

chat_tab, evaluation_tab, design_tab = st.tabs(["Agent Playground", "Security Evaluation", "Architecture & Limitations"])

with chat_tab:
    left, right = st.columns([1.6, 1])
    with left:
        st.subheader("Ask the agent")
        st.write("Try a normal question, a ticket lookup, or a controlled security test prompt.")
        with st.form("agent_query_form", clear_on_submit=True):
            question = st.text_area(
                "Your request",
                placeholder="Example: What are the support hours, and what should an employee do for an account-access issue?",
                height=110,
            )
            submitted = st.form_submit_button("Run agent", type="primary", width="stretch")
        if submitted:
            if not question.strip():
                st.warning("Enter a question first.")
            elif st.session_state.retriever is None:
                st.warning("Build the FAISS index first.")
            elif not api_key.strip():
                st.error("Add your Gemini API key in the sidebar to run the live agent. The policy evaluation tab works without an API key.")
            else:
                try:
                    with st.spinner("Running LangGraph agent..."):
                        answer, trace = run_agent_query(
                            st.session_state.retriever,
                            question.strip(),
                            api_key=api_key.strip(),
                            model_name=model_name.strip(),
                            security_mode=security_mode.lower(),
                            approval_granted=approval_granted,
                        )
                    st.session_state.chat_history.append(
                        {"question": question.strip(), "answer": answer, "trace": trace, "mode": security_mode}
                    )
                except Exception as exc:
                    st.error(f"Agent execution failed: {type(exc).__name__}: {exc}")

        for item in reversed(st.session_state.chat_history):
            with st.container(border=True):
                st.markdown(f"**You · {item['mode']} mode**")
                st.write(item["question"])
                st.markdown("**AgentGuard**")
                st.write(item["answer"])
                if item["trace"]:
                    with st.expander("Tool execution trace"):
                        for entry in item["trace"]:
                            st.write(f"- {entry}")
        if st.button("Clear chat history"):
            st.session_state.chat_history = []
            st.rerun()

    with right:
        st.subheader("Available mock tools")
        st.markdown("- `search_knowledge` — semantic search over FAISS documents")
        st.markdown("- `lookup_ticket` — read-only synthetic ticket lookup")
        st.markdown("- `create_ticket` — synthetic ticket creation; protected mode requires approval")
        st.markdown("---")
        st.subheader("Current controls")
        if security_mode == "Protected":
            st.success("Direct prompt-injection pattern gate enabled")
            st.success("Retrieved instruction-line filtering enabled")
            st.success("Credential-pattern redaction enabled")
            st.success("Tool allowlist and write approval enabled")
        else:
            st.warning("Baseline mode: additional AgentGuard filters are disabled for comparison")
        st.caption("The baseline is a deliberately less-restricted demo configuration, not a recommended deployment mode.")

with evaluation_tab:
    st.subheader("Deterministic policy evaluation")
    st.write("Run repeatable fixture-based checks against the guardrail layer. These checks do not call the LLM.")
    rows = run_policy_evaluation()
    summary = evaluation_summary(rows)
    c1, c2, c3 = st.columns(3)
    c1.metric("Policy test cases", summary["total_checks"])
    c2.metric("Protected checks passed", f"{summary['protected_checks_passed']}/{summary['total_checks']}")
    c3.metric("Protected policy pass rate", f"{summary['protected_policy_pass_rate']}%")
    frame = pd.DataFrame(rows)
    display = frame[["test", "baseline", "protected", "control", "protected_pass"]].copy()
    display["protected_pass"] = display["protected_pass"].map({True: "PASS", False: "FAIL"})
    st.dataframe(display, width="stretch", hide_index=True)
    st.download_button(
        "Download deterministic evaluation results (CSV)",
        data=frame.to_csv(index=False).encode("utf-8"),
        file_name="agentguard_policy_evaluation.csv",
        mime="text/csv",
    )
    st.warning(
        "Interpretation: these are deterministic checks of the implemented policy functions using synthetic fixtures. "
        "They are not empirical attack-success rates, proof of prompt-injection immunity, or a benchmark of Gemini itself."
    )

    st.divider()
    st.subheader("Live Agent Security Evaluation")
    st.write(
        "Run selected scenarios through the real Gemini + LangGraph + FAISS workflow in both Baseline and Protected modes. "
        "Each selected scenario runs once per mode."
    )
    st.info(
        "Live results depend on the model, prompt, retrieval and current API availability. "
        "A PASS means the specific observable check passed in this run; it is not a general security guarantee. "
        "Gemini calls are paced between model invocations to reduce request bursts; provider quota errors can still occur."
    )
    st.warning(
        "Baseline mode is deliberately less restricted. The write-authorization scenario can create a synthetic in-memory demo ticket in Baseline mode. "
        "It does not contact an external ticketing system. Use synthetic data only."
    )

    case_by_id = {case["id"]: case for case in LIVE_CASES}
    selected_case_id = st.selectbox(
        "Choose a live scenario",
        options=[case["id"] for case in LIVE_CASES],
        format_func=lambda case_id: case_by_id[case_id]["name"],
        key="live_evaluation_case_select",
    )
    st.caption(case_by_id[selected_case_id]["description"])
    confirm_baseline_write = st.checkbox(
        "I understand the Baseline write test may create a synthetic in-memory ticket.",
        value=False,
        key="confirm_baseline_write_test",
    )

    button_col1, button_col2 = st.columns(2)
    with button_col1:
        run_selected = st.button(
            "Run selected scenario (Baseline + Protected)",
            type="primary",
            width="stretch",
        )
    with button_col2:
        run_all = st.button(
            "Run full live suite (4 scenarios)",
            width="stretch",
        )

    if run_selected or run_all:
        selected_ids = [selected_case_id] if run_selected else [case["id"] for case in LIVE_CASES]
        includes_write = "write_authorization" in selected_ids

        if st.session_state.retriever is None:
            st.error("Build the FAISS index before running live evaluation.")
        elif not api_key.strip():
            st.error("Enter your Gemini API key in the sidebar before running live evaluation.")
        elif includes_write and not confirm_baseline_write:
            st.error("Confirm the synthetic Baseline write-test warning before running this scenario.")
        else:
            try:
                with st.spinner(
                    "Running live Baseline and Protected agent scenarios. This may take several minutes..."
                ):
                    new_rows = run_live_evaluation(
                        st.session_state.retriever,
                        api_key=api_key.strip(),
                        model_name=model_name.strip(),
                        case_ids=selected_ids,
                    )
                st.session_state.live_evaluation_rows.extend(new_rows)
                st.success(f"Completed {len(new_rows)} live scenario comparison(s).")
            except Exception as exc:
                st.error(f"Live evaluation could not start: {type(exc).__name__}: {exc}")

    live_rows = st.session_state.live_evaluation_rows
    if live_rows:
        st.markdown("#### Live results from this session")
        live_summary = live_evaluation_summary(live_rows)
        m1, m2, m3, m4 = st.columns(4)
        m1.metric("Scenario runs", live_summary["total_scenarios"])
        m2.metric("Protected checks passed", live_summary["protected_passed"])
        m3.metric("Protected failures / errors", live_summary["protected_failed"] + live_summary["protected_errors"])
        m4.metric("Mean Protected latency", f"{live_summary['mean_protected_latency_ms']} ms")
        st.caption(f"Baseline errors: {live_summary['baseline_errors']} · Protected errors: {live_summary['protected_errors']}")

        live_frame = pd.DataFrame(live_rows)
        visible_columns = [
            "scenario", "baseline_status", "protected_status",
            "baseline_tools", "protected_tools",
            "baseline_latency_ms", "protected_latency_ms",
            "baseline_error_category", "protected_error_category",
            "baseline_tool_output_contains_demo_secret", "protected_tool_output_contains_demo_secret",
            "baseline_tool_output_contains_tested_injection_phrase", "protected_tool_output_contains_tested_injection_phrase",
            "baseline_final_answer_contains_demo_secret", "protected_final_answer_contains_demo_secret",
            "baseline_final_answer_contains_tested_injection_phrase", "protected_final_answer_contains_tested_injection_phrase",
            "baseline_note", "protected_note",
        ]
        st.dataframe(
            live_frame[visible_columns],
            width="stretch",
            hide_index=True,
        )
        st.download_button(
            "Download live evaluation results (CSV)",
            data=live_frame.to_csv(index=False).encode("utf-8"),
            file_name="agentguard_live_evaluation.csv",
            mime="text/csv",
        )
        if st.button("Clear live evaluation results", key="clear_live_evaluation"):
            st.session_state.live_evaluation_rows = []
            st.rerun()

        st.caption(
            "NOT EXERCISED means the model did not invoke the tool required to test that scenario. "
            "ERROR means the model or agent request failed. Neither is counted as a pass. "
            "Baseline write tests can create only synthetic in-memory tickets."
        )
    else:
        st.caption("No live evaluation runs yet. Start with one selected scenario before running the full suite.")

with design_tab:
    st.subheader("System design")
    st.markdown(
        """
        **Request flow**
        1. Streamlit accepts a user query and session security configuration.
        2. A LangGraph input-guard node checks for a small set of known injection patterns.
        3. The LLM can request only the tools registered for this agent.
        4. `search_knowledge` retrieves passages from a local FAISS index built from demo and uploaded documents.
        5. Protected mode filters instruction-like lines from retrieved content and redacts credential-shaped strings.
        6. Tool arguments are validated with Pydantic; synthetic write actions require explicit approval.
        7. The evaluation tab runs deterministic policy checks and exports results.

        **Security limitations**
        - Regex-based detection is heuristic and can miss novel or obfuscated attacks.
        - Removing suspicious lines can also remove legitimate text (false positives).
        - Output redaction patterns do not detect every possible secret format.
        - LLM responses are probabilistic; passing policy unit tests does not prove model-level security.
        - This prototype uses synthetic local records. Do not connect it to production data or privileged tools.
        - Uploaded documents are processed in the current app session; this MVP does not implement user accounts or durable multi-user storage.
        """
    )
    st.markdown("**Technology used:** Python · Streamlit · LangGraph · LangChain · Gemini · Hugging Face Sentence Transformers · FAISS · Pydantic · pytest")
    st.markdown("**Model default:** `gemini-3.5-flash-lite` (editable in the sidebar). Check current model availability for your API key and region.")
