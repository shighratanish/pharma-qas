# Pharma QAS

Pharma QAS combines batch measurements, manufacturing narratives, and assigned product photographs in a Streamlit quality review workspace. It is a decision-support prototype for quality staff.

## Launch

From the project folder, run with the existing environment.

```sh
venv/bin/python -m streamlit run app.py
```

For a fresh environment, install `requirements.txt` and run `python -m streamlit run app.py`. The existing local environment uses Python 3.9.6 and Streamlit 1.50.0. Use Python 3.11 for a new deployment. Keep `GROQ_API_KEY`, `TAVILY_API_KEY`, `GROQ_TEXT_MODEL`, and `GROQ_VISION_MODEL` in the existing project environment. Keys and models can also be loaded from a project-local `.env`.

## Deploy to Streamlit Community Cloud

1. Open [Streamlit Community Cloud](https://share.streamlit.io/) and choose **Create app** from an existing GitHub repository.
2. Select this repository, the branch containing the app, and `app.py` as the main file. If Streamlit cannot see a private repository, grant the integration access to that repository.
3. In **Advanced settings**, select Python **3.11**. The root `requirements.txt` pins the runtime and installs CPU PyTorch on Linux.
4. In **Secrets**, add the following as top-level TOML entries. Fill in your own Groq key. Set Tavily only if you want external research.

```toml
GROQ_API_KEY = ""
GROQ_TEXT_MODEL = "openai/gpt-oss-120b"
GROQ_VISION_MODEL = "qwen/qwen3.8-27b"
TAVILY_API_KEY = ""
PHARMA_QAS_DOWNLOAD_EMBEDDINGS = "1"
```

5. Deploy. The upload screen works without external API keys. Groq enables AI assessments and vision. With embedding downloads enabled, the first SOP lookup can download the public MiniLM model. Local keyword retrieval is available if the model is unavailable.

See the [Streamlit deployment guide](https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/deploy) and [Community Cloud secrets guide](https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/secrets-management).

## Upload and review

1. Upload a UTF-8 batch CSV, a text-based manufacturing PDF, and at least one JPEG or PNG. The dashboard opens automatically after validation. **Bundled demonstration** explicitly loads the existing CSV and PDF and still asks for an image.
2. Open **Visual Quality Inspection** to select the product specification for each image or enter custom expectations. Assign an image to a batch if you have verified its provenance. The application tries the first image automatically when Groq is configured. Inspect additional images one at a time, and rerun after changing a product specification when a cached result is unavailable.
3. Use **Batch Investigation** for recorded and computed status, process deviations, the original PDF narrative, linked image findings, and an optional AI recommendation. **Manufacturing Logs** has searchable incident evidence and on-demand incident summaries.
4. Ask the **AI Quality Assistant** for a specific batch, comparison, PDF incident, dataset count, image finding, or SOP recommendation. The assistant uses session data for batch and statistical questions. Enable Tavily in the sidebar to retrieve public guidance for a fixed generic research topic.
5. Change uploads in **Dataset uploads** or use **Start a new analysis** in **Data Management and Configuration**.

## File formats

The CSV requires `Batch No`, `Temperature (C)`, `Humidity (%)`, `Pressure (bar)`, `Mixing Time (min)`, and `Result`. Result values are Pass or Fail. Batch identifiers are preserved, and duplicates are detected without regard to capitalization. Additional fields are carried in the original record. CSV and PDF files may each be up to 25 MB. Images must be single-frame PNG or JPEG files of up to 15 MB and 24 megapixels.

PDFs need extractable text and batch headings such as `Batch B043 — Pass`, `Batch LOT-532: Fail`, or `Batch ID: LOT-532`. Missing and unmatched entries appear in the logs page. Scanned PDFs require OCR before upload. Charts use the current CSV's row order for trends.

| Parameter | Configured range |
| --- | --- |
| Temperature | 70–80 °C |
| Humidity | 20–35% |
| Pressure | 2.5–4.0 bar |
| Mixing time | 85–105 min |

## Implementation

- `app.py` gates navigation and orchestrates the upload workflow. `src/workspace.py` contains the six pages.
- `src/pipeline.py` validates files, manages Streamlit session evidence, and caches visual results by image content, model, and product specification.
- `src/evidence.py` joins CSV records to extracted PDF entries and explicitly linked images. `src/assistant.py` routes questions to this store, deterministic analytics, SOP evidence, and optional public sources.
- `src/ai_client.py` caps completion and request size, tracks a per-model rolling request/token allowance within the application process, and reports retryable failures. The API account can have additional limits or traffic from other processes.
- `src/rag_engine.py` reuses the FAISS index when it matches the corpus. Detected mismatches or broken index files trigger an in-memory rebuild. Keyword retrieval remains available when the embedding model is unavailable. To pre-cache the embeddings, run `python -c "from sentence_transformers import SentenceTransformer; SentenceTransformer('sentence-transformers/all-MiniLM-L6-v2', device='cpu')"` with network access.
- Stored images, conversations, and AI results have the lifetime of the Streamlit session. Tavily receives fixed public topics. Groq receives the selected image or compact evidence required for a requested analysis.

## Regression tests

```sh
venv/bin/python -m unittest discover -s tests -v
```

Install `requirements-dev.txt` for the regression suite and synthetic PDF generator. The tests use bundled data and generated fixtures and simulate AI/network responses. Re-run with the Streamlit version above for the same AppTest coverage.
