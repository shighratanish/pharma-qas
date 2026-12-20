"""Pharma QAS Streamlit entry point."""

import os
from pathlib import Path

import streamlit as st
from dotenv import load_dotenv

from src.ai_client import AIClient
from src.image_analyzer import VisionAnalyzer, load_product_specs
from src.pipeline import Session
from src.web_scraper import research_guidance
from src.workspace import (
    PAGES, assistant_page, batch_page, images_page, logs_page, overview, render_image_settings,
)

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
load_dotenv(ROOT / ".env")
st.set_page_config(page_title="Pharma QAS", layout="wide", initial_sidebar_state="expanded")

st.markdown("""
<style>
:root { --qas-accent: #237b85; }
.block-container { padding-top: 2.5rem; max-width: 1440px; }
[data-testid="stSidebar"] { border-right: 1px solid color-mix(in srgb, currentColor 13%, transparent); }
[data-testid="stMetric"] { padding: 1rem 1.15rem; border-radius: 0.65rem;
  border: 1px solid color-mix(in srgb, currentColor 14%, transparent);
  border-top: 3px solid var(--qas-accent); min-height: 111px; }
[data-testid="stMetricValue"] { font-size: 1.65rem; letter-spacing: -0.04em; }
[data-testid="stHeading"] h1 { letter-spacing: -0.045em; }
[data-testid="stFileUploaderDropzone"] { min-height: 90px; }
</style>
""", unsafe_allow_html=True)


class LocalFile:
    def __init__(self, path):
        self.name = path.name
        self.path = path

    def getvalue(self):
        return self.path.read_bytes()


@st.cache_resource(show_spinner=False)
def sop_index(signature):
    from src.rag_engine import SOPRetriever
    return SOPRetriever(ROOT / "rag_docs", ROOT / "faiss_index")


def retrieve_sop(query):
    if not use_sop:
        return [], "Internal SOP retrieval is disabled."
    try:
        paths = sorted((ROOT / "rag_docs").glob("*")) + sorted((ROOT / "faiss_index").glob("*"))
        signature = tuple((p.name, p.stat().st_mtime_ns, p.stat().st_size) for p in paths if p.is_file())
        engine = sop_index(signature)
        return engine.retrieve(query, top_k=2), engine.notice
    except Exception:
        return [], "Internal SOP evidence is unavailable. Check the SOP files and retrieval dependencies."


def cached_research(topic):
    if topic not in session.research_cache:
        session.research_cache[topic] = research_guidance(topic)
    return session.research_cache[topic]


def reset_uploads():
    st.session_state.upload_version += 1
    st.session_state.quality_session = Session()


def upload_panel():
    suffix = st.session_state.upload_version
    upload_mode = st.radio("Data source", ["Upload files", "Bundled demonstration"],
                           horizontal=True, key=f"mode_{suffix}")
    demo = upload_mode == "Bundled demonstration"
    if demo:
        st.info("The demonstration loads the bundled CSV and PDF. Upload a product image to complete the setup.")
    panes = st.columns(3)
    with panes[0]:
        csv = LocalFile(DATA / "batches.csv") if demo else st.file_uploader(
            "Manufacturing batch CSV", type=["csv"], key=f"csv_{suffix}"
        )
    with panes[1]:
        pdf = LocalFile(DATA / "manufacturing_logs.pdf") if demo else st.file_uploader(
            "Manufacturing logs PDF", type=["pdf"], key=f"pdf_{suffix}"
        )
    with panes[2]:
        images = st.file_uploader("Pharmaceutical product images", type=["jpg", "jpeg", "png"],
                                  accept_multiple_files=True, key=f"images_{suffix}")
    session.validate(csv, pdf, images, upload_mode)
    states = [session.csv.valid, session.pdf.valid, bool(session.images)]
    for col, item, label in ((panes[0], session.csv, "CSV"), (panes[1], session.pdf, "PDF")):
        with col:
            if item.valid:
                st.success(f"Validated · {item.name}")
            elif item.error:
                st.error(item.error)
            else:
                st.caption(f"{label} required")
    with panes[2]:
        for error in session.image_errors:
            st.error(error)
        if session.images:
            st.success(f"{len(session.images)} validated")
        elif not session.image_errors:
            st.caption("At least one image required")
    st.progress(sum(states) / len(states), text=f"{sum(states)} of {len(states)} required modalities validated")
    if not session.ready and session.images:
        with st.expander("Product specifications and batch associations"):
            batch_ids = list(session.csv.value["Batch No"]) if session.csv.valid else []
            for key, image in session.images.items():
                render_image_settings(session, image, batch_ids, specs, f"setup_{suffix}_{session.workspace}_{key}")
    if not session.ready and any((csv, pdf, images)):
        st.button("Clear uploads", on_click=reset_uploads)


if "quality_session" not in st.session_state:
    st.session_state.quality_session = Session()
    st.session_state.upload_version = 0
session = st.session_state.quality_session
groq_enabled = bool(os.getenv("GROQ_API_KEY"))
tavily_enabled = bool(os.getenv("TAVILY_API_KEY"))
client = AIClient()
vision = VisionAnalyzer(client=client)

try:
    spec_records = load_product_specs(DATA / "product_specs.csv").to_dict("records")
    specs = {record["Product Type"]: record for record in spec_records}
except (OSError, KeyError, ValueError):
    specs = {}
    st.warning("Reference product specifications could not be loaded. Custom specifications are available.")

with st.sidebar:
    st.markdown("**Pharma QAS**")
    nav = st.container()
    with st.expander("Configuration", expanded=session.store is None):
        use_sop = st.checkbox("Use internal SOPs", value=True)
        use_web = st.checkbox("Enable external regulatory research", value=False)
        st.caption("Groq available in environment" if groq_enabled else "Groq key missing · local analysis available")
        if use_web:
            st.caption("Tavily available in environment" if tavily_enabled else "Tavily key missing")
        if groq_enabled:
            st.caption("Groq processes selected batch evidence and images when AI analysis runs.")
    st.caption("Quality decision-support prototype")

was_ready = session.store is not None
if not was_ready:
    st.title("Pharma QAS")
    st.markdown("Upload batch measurements, manufacturing logs, and product images to start a quality review.")
    upload_panel()
else:
    current_page = st.session_state.get(f"page_{st.session_state.upload_version}_{session.workspace}", PAGES[0])
    with st.expander("Dataset uploads", expanded=current_page == PAGES[-1]):
        upload_panel()
if not session.ready:
    if was_ready:
        st.rerun()
    st.stop()

if session.store is None:
    with st.status("Preparing quality workspace", expanded=True) as status:
        st.write("Validating uploaded files")
        st.write("Extracting manufacturing logs")
        store = session.build(st.write)
        st.write("Analysing pharmaceutical images")
        if groq_enabled and not session.auto_inspected:
            for image in store.images[:1]:
                session.inspect(image, vision)
        session.auto_inspected = True
        st.write("Preparing the quality dashboard")
        st.write("Initialising the AI quality assistant")
        status.update(label="Quality workspace ready", state="complete", expanded=False)
    st.rerun()

store = session.store
with nav:
    page = st.radio("Workspace navigation", PAGES, key=f"page_{st.session_state.upload_version}_{session.workspace}",
                    label_visibility="collapsed")
research = cached_research if use_web and tavily_enabled else None
if page == PAGES[0]:
    overview(store)
elif page == PAGES[1]:
    batch_page(session, client, retrieve_sop, research, groq_enabled)
elif page == PAGES[2]:
    logs_page(session, client, retrieve_sop, groq_enabled)
elif page == PAGES[3]:
    images_page(session, vision, specs, groq_enabled)
elif page == PAGES[4]:
    assistant_page(session, client, retrieve_sop, research)
else:
    st.title(PAGES[-1])
    st.markdown("Use **Dataset uploads** above to replace individual files, or clear all uploads to start again.")
    st.write(f"Manufacturing CSV · {store.csv_name}")
    st.write(f"Manufacturing logs · {store.pdf_name}")
    st.write(f"Product images · {len(store.images)}")
    st.caption("Ranges are configured for this project.")
    st.table({parameter: {"Minimum": low, "Maximum": high}
              for parameter, (low, high) in store.ranges.items()})
    if not use_sop or (use_web and not tavily_enabled):
        st.caption("Check the sidebar for the current SOP and external research settings.")
    st.button("Start a new analysis", type="primary", on_click=reset_uploads)
