# VEDANTIX AI

**RAG-Based AI Intelligence** · Created by Vedant Argade

VEDANTIX AI is an educational lecture assistant. Ask a question in English, Hindi, or Marathi, receive an AI explanation with timestamped citations, and open the original lecture at the relevant moment.

[Public website](#public-website) · [Run on your laptop](#run-locally) · [How it works](#how-it-works) · [Cloud deployment](deploy/README.md)

## Public website

**[Open VEDANTIX AI](https://vedantix-ai.onrender.com/)** · [Start a chat](https://vedantix-ai.onrender.com/assistant.html) · [Browse lectures](https://vedantix-ai.onrender.com/library.html)

The free public deployment was verified over HTTPS on December 14, 2026. Open the website on a computer or phone and ask questions using the server's AI. No model downloads or local installation are needed for the public website. The public deployment and independent local installation share the same cream-and-blue website, lecture library, and source citations.

## Choose how to use VEDANTIX AI

| | Public website | Independent local installation |
| --- | --- | --- |
| Website and backend | Render Free (Python / Flask / Gunicorn) | Python / Flask on your computer |
| Query embedding | Cloudflare Workers AI BGE-M3 | Ollama `bge-m3:latest` |
| Answer generation | Cloudflare Workers AI Gemma 4 26B A4B IT | Ollama `qwen3.5:4b-q4_K_M` |
| Lecture retrieval | Versioned compact vector snapshot, retrieved on the server | Persistent ChromaDB and SQLite ledger |
| Question allowance | Up to 10 per client network/day and currently 95 shared daily reservations under the default free quota budget | Unlimited daily and per-minute questions, with simultaneous work bounded by available computer resources |
| Setup | Browser access | Python, Ollama, both downloaded models, and a local index |

The Render free service may take about a minute to wake after 15 minutes of inactivity. Cloudflare's daily inference allowance is shared across the account and resets at 00:00 UTC. The public assistant has been designed for an educational hobby project within the free service limits. [Render free limits](https://render.com/docs/free) · [Cloudflare Workers AI pricing](https://developers.cloudflare.com/workers-ai/platform/pricing/)

## Knowledge base

| Dataset metric | Verified value |
| --- | ---: |
| Indexed lectures and talks | 2,000 |
| Courses | 153 |
| Searchable timestamped passages | 62,541 |
| Embedding dimensions | 1,024 |
| Total indexed transcript span | 1,009.1 hours |
| Known full-video duration | 85.0 hours across 99 lectures |

The full-video duration field is unavailable for the other 1,901 lectures. The transcript span sums the interval from the first to the last indexed passage for each lecture. Statistics come from the bundled catalog and duration metadata.

## Run locally

The local launcher explicitly selects `VEDANTIX_MODE=local`. It requires no Cloudflare account or credentials. Local questions have no daily or per-minute limit; available memory determines how many requests can run simultaneously.

A local copy runs independently using Python, Chroma and Ollama on your own computer. This option also gives you the source code to edit or extend the project.

### Requirements

- Python 3.12 with virtual environment support
- [Ollama for your operating system](https://ollama.com/download)
- Enough free disk space for the two model downloads (about 4.5 GB in total), the bundled lecture files and the local index
- Sufficient RAM for inference and the Chroma index (16 GB is a practical starting point for a development computer)

### Installation

1. Clone the current release branch.

   ```sh
   git clone --branch render-cloud https://github.com/vedantargade220808-art/RAG-AI-ASSISTANCE.git "RAG AI Application"
   cd "RAG AI Application"
   ```

2. On macOS or Linux, create a virtual environment and install the website dependencies.

   ```sh
   python3.12 -m venv .venv
   source .venv/bin/activate
   python -m pip install -r requirements-web.txt
   ```

   On Windows, from PowerShell:

   ```powershell
   py -3.12 -m venv .venv
   .\.venv\Scripts\python.exe -m pip install -r requirements-web.txt
   ```

3. Install and start Ollama on this computer, then download both models.

   ```sh
   ollama pull bge-m3:latest
   ollama pull qwen3.5:4b-q4_K_M
   ```

4. A fresh clone includes the compact lecture snapshot. Restore the Chroma collection and lecture ledger if they are absent.

   ```sh
   python library/restore_snapshot.py
   ```

   On Windows, use `.\.venv\Scripts\python.exe` in place of `python` in this and subsequent commands. Existing owners of a working `RAG Application/vector_db/` and matching `RAG Application/library.sqlite3` can keep their original index and skip snapshot restoration. The rebuilt index uses the bundled quantized vectors and preserves the lecture passages, metadata, IDs and timestamps. The original full transcript archive and unquantized vectors are available only from an original index and its corresponding source files. Keep those files if you intend to reprocess existing transcripts.

5. On macOS, double-click the existing `Start Web.command` launcher. Alternatively, run:

   ```sh
   python website/preview.py
   ```

   Open the local address printed in the terminal if the browser is closed. Keep the terminal open while using the site. Press `Ctrl+C` to stop it.

6. Try `What is the difference between classification and clustering?` Open a citation to see the relevant video timestamp. Use the subject and course filters to narrow sources, or open **Lecture Library** to search by title, speaker, or course.

## How it works

### From lecture recordings to the live website

1. **Collect teaching material.** The project began with four MIT lectures and expanded through configured, attributed lecture sources, including MIT OpenCourseWare, Harvard CS50, and FOSDEM. The importers retain the source address, course, speaker and available licensing information.
2. **Prepare transcripts.** Publisher captions or authorized recordings are processed as text; for local video input the numbered Python scripts extract audio and transcribe it. Each passage records its start/end times so citations can lead back into the teaching material.
3. **Build embeddings and the local index.** Ollama BGE-M3 represents each passage as a 1,024-dimensional vector. The local workflow stores vectors in ChromaDB and records lecture metadata and import progress in SQLite.
4. **Implement retrieval and generation.** A question is embedded with BGE-M3, compared against relevant passages and reranked. The top five passages and the question are provided to the language model, which prepares a cited educational explanation. Local generation uses Qwen 3.5 4B.
5. **Build the browser application.** The cream-and-blue site includes the assistant, chat history, lecture library, knowledge base, source links and the pipeline explanation. Flask serves both the site and the same-origin API. Each question has its own context and streamed answer.
6. **Package the existing knowledge base.** Export the catalog, timestamped passages and compact int8 embeddings into a versioned snapshot. A fresh local clone can restore ChromaDB from the snapshot; the public server searches those same vectors directly using lightweight NumPy retrieval.
7. **Configure the free cloud services.** Connect the GitHub release branch to Render's free Python web service. Configure Cloudflare Workers AI for hosted BGE-M3 and Gemma 4, and Cloudflare D1 for persistent daily allowance counters. Render holds service credentials in environment configuration and terminates HTTPS.
8. **Verify and publish.** Compare the provider's embeddings with stored passage vectors during the build, start Gunicorn, verify health and usage endpoints, test actual citations and answer streaming, then publish the verified public URL. The live site includes a sitemap and robots file for search-engine discovery.


### Public cloud architecture

```mermaid
flowchart LR
    A[Visitor browser] --> B[Render Python API]
    B --> C[Cloudflare D1 daily allowance]
    B --> D[Cloudflare BGE-M3 embedding]
    D --> E[Compact lecture index on Render]
    E --> F[Five relevant passages and citations]
    F --> G[Cloudflare Gemma 4]
    G --> B
    B --> A
```

1. The visitor sends a question to the same-origin Flask API hosted on Render.
2. Cloudflare D1 checks and reserves the daily question and inference allowance using anonymized network-based counts.
3. Cloudflare Workers AI runs [BGE-M3](https://developers.cloudflare.com/workers-ai/models/bge-m3/) to convert the question into a 1,024-dimensional embedding.
4. The Render backend searches the existing quantized lecture vectors, reranks candidates, and retrieves up to five relevant passages. Each passage retains its lecture title, professor, timestamp, and source URL.
5. The backend sends the question and bounded lecture context to [Gemma 4](https://developers.cloudflare.com/workers-ai/models/gemma-4-26b-a4b-it/). The answer streams back through Render and includes numbered citations to retrieved sources.

Cloudflare supplies the hosted AI and persistent usage counters. Render serves the public website and Python backend. The compact lecture index is bundled with each deployment, while daily usage survives Render restarts in D1. Recent conversation context accompanies each question, and saved chat history stays in the browser.

### Independent local architecture

The same interface calls the local Python API. Ollama runs both BGE-M3 and Qwen 3.5 4B on the user's computer, and ChromaDB retrieves the five source passages. The `Start Web.command` launcher explicitly selects local mode. This allows development and use independently of the public Render service.

| Path | Purpose |
| --- | --- |
| `docs/` | Website, lecture catalog, compact search snapshot, and source notices |
| `website/` | Flask website API, local preview, and Parquet viewer |
| `library/` | Importers, retrieval, snapshot restoration, and index export |
| `RAG Application/` | Numbered scripts for the video-to-answer pipeline and default local data directory |
| `requirements-web.txt` | Dependencies for the local website, API and snapshot restoration |
| `requirements-cloud.txt` · `render.yaml` | Lightweight Render cloud runtime and free deployment Blueprint |
| `library/cloudflare_ai.py` · `library/cloud_retrieval.py` · `library/cloud_quota.py` | Cloud model API, compact retrieval, persistent daily quotas |
| `requirements.txt` | Dependencies for the full local tools |
| `deploy/` | Free cloud deployment guide and optional dedicated-server configuration |

### Where to edit

| Website file | What it does |
| --- | --- |
| `docs/index.html` | Home page and entry point for the website |
| `docs/assistant.html` · `docs/chat.js` | Chat screen, question form, answers, citations, and browser history |
| `docs/local-ai.js` · `docs/device.js` | Same-origin chat and health API client and assistant connection status |
| `docs/library.html` · `docs/knowledge.html` | Searchable lecture library and knowledge-base views |
| `docs/library.js` · `docs/site-pages.js` | Lecture catalog, watchlist, and page-level browsing and filtering |
| `docs/how-it-works.html` · `docs/about.html` | Pipeline guide and project information |
| `docs/site.css` | Shared navigation, layout and public page styles |
| `docs/assistant.css` | Chat layout and source cards |
| `docs/data/catalog.json` · `docs/data/lectures/` | Lecture metadata and the passage and embedding files used to restore the search index |
| `docs/data/recommendations.json` · `docs/data/reference-index.json` | Course and chapter metadata and the recommendation vector index |
| `docs/data/topic-aliases.json` · `docs/data/transcripts/` | Multilingual topic synonyms and downloadable publisher-transcript adaptations |

| Python file | What it does |
| --- | --- |
| `website/preview.py` · `Start Web.command` | Serve and open the local Flask website |
| `website/app.py` | Flask API for health, chat and the lecture website |
| `website/export_index.py` | Publish the lecture catalog and search index from completed imports |
| `library/restore_snapshot.py` | Restore the bundled lecture snapshot as a Chroma index and ledger on a fresh installation |
| `library/export_vectors.py` · `website/vector_viewer.py` · `View Vector Database.command` | Export local Chroma rows to Parquet and open the viewer from a terminal or macOS Finder |
| `library/ingest.py` · `library/import_captions.py` | Import lectures in batches or add authorized captions for an individual video |
| `library/store.py` · `library/qa.py` | Manage local index files and retrieve passages for Python-based chat |
| `library/{discover,universities,ocw,secourses,references,submitted}.py` | Find, read and normalize source-specific lecture and recommendation records |
| `library/media_transcript.py` · `library/sources.json` | Transcribe authorized recordings locally and define the configured lecture sources |

The numbered scripts in `RAG Application/` show the individual stages of the learning pipeline.

| Script | What it does |
| --- | --- |
| `01_video_to_audio.py` | Extracts MP3 audio from the MP4 files in the legacy `vedios/` input folder |
| `02_transcribe_and_chunk.py` | Transcribes the original four MIT recordings and groups text into timestamped passages |
| `03_embed_chunks_dataframe.py` | Turns transcript passages into vectors and writes `embeddings.joblib` in the standalone pipeline |
| `04_vector_database.py` | Loads the standalone embeddings into Chroma and verifies the index |
| `05_embed_question.py` | Prints the BGE-M3 vector for a question |
| `06_retrieve_top5.py` | Retrieves up to five passages and saves the prompt for step 08 in the standalone local pipeline |
| `07_export_lecture_index.py` | Refreshes the website index and writes the master CSV |
| `08_llm_response.py` | Uses the saved prompt to generate an answer with local Qwen in the standalone local pipeline |
| `09_ask_question.py` | Runs retrieval and generation in a terminal chat |

The `.gitignore` file lists local-only working data and generated files. The `.i8` files in `docs/data/` contain compact embeddings used to restore the included snapshot. The catalog and recommendation index reference the matching files by name. Per-lecture `.centers` files help regenerate the site index after an import.

## Host your own public deployment

The [Render deployment guide](deploy/README.md) covers the free Python/Gunicorn service, Cloudflare model API and quota database, model validation, managed HTTPS, resource limits and public verification. The original [dedicated server configuration](deploy/SELF_HOSTED.md) also remains available.

To share changes to your own repository, use the normal Git workflow. The `.gitignore` excludes local writable databases, raw recordings, full exports and generated model data. Commit only the files you intend to publish.

## Testing and deployment checks

Run the repository checks using `python -m unittest discover -s tests -v` in the local environment.

- Eight automated tests passed for payload validation, compact retrieval, persistent quota SQL, network identity, unlimited local questions, simulated Cloudflare API responses, and public sitemap configuration.
- Real local Ollama and Chroma responses with timestamped source cards passed on macOS.
- The cloud reader returned five passages with approximately 58 MiB peak process memory in a local test.
- The deployed Render build successfully compared ten actual Cloudflare embeddings against the stored vectors; mean and minimum cosine similarity rounded to 0.9998.
- Public HTTPS, health, usage, sitemap, an actual streamed Gemma answer, and five timestamped MIT/Harvard source cards were verified on the live site. The example classification/clustering answer took 12.15 seconds, and the same network's available questions decreased from 10 to 9.
- The final live release also returned a Marathi answer and a Hindi follow-up with five source cards each (about 19 and 10 seconds respectively). A second simultaneous request received a retryable busy response while the first completed. The network and shared daily counters persisted across deployments and decreased on accepted questions.
- The public interface was tested at a 390-pixel mobile viewport and on a desktop. The final mobile stylesheet gives tables enough width to scroll within the answer.
- Secret and backend-source paths returned HTTP 404. A request with fabricated forwarding headers was blocked at the public ingress (HTTP 403).
- Render showed the free compute service with a 512 MB memory limit. Live CPU/memory charts require a paid plan, so the local memory measurement above is the available resource benchmark. The Cloudflare dashboard showed 150.14/10,000 neurons used at the time of the release check. Hosted response times depend on network, model load and Render cold starts.

## Optional local tools

For additional ingestion and vector-viewer tools, install the full Python dependencies in the same virtual environment. These commands use a macOS or Linux shell.

```sh
source .venv/bin/activate
python -m pip install -r requirements.txt
```

- **Ask in the terminal.** Run `python "RAG Application/09_ask_question.py"` with the local Chroma database and lecture catalog database in place.
- **Inspect the vectors.** With the local database in place, run `python library/export_vectors.py` to export it to Parquet and `python website/vector_viewer.py` to open the viewer. On macOS, `View Vector Database.command` opens the viewer and generates the export if needed.
- **Update the index.** Run `python library/ingest.py --help` to see the available sources and options. Run `python library/import_captions.py --help` to add a video from the submitted list using publisher-authorized SRT or WebVTT captions. On a machine with a populated local catalog, `python website/export_index.py` refreshes the packaged website data. To transcribe local media, install FFmpeg and the optional `openai-whisper` and `torch` packages, then see the importer's `--media` and `--whisper-weights` options.

## Lecture credits and licenses

Each catalog entry records the original source, speaker or presenter, and available license details. Captions or locally generated transcripts were grouped into timestamped passages for retrieval. Course recommendations use public titles and publisher chapter markers.

- MIT OpenCourseWare materials and their transcript adaptations use CC BY-NC-SA 4.0. The original 6.0002 materials are by Eric Grimson, John Guttag, and MIT OpenCourseWare. [6.0002 course](https://ocw.mit.edu/courses/6-0002-introduction-to-computational-thinking-and-data-science-fall-2016/) · [MIT OCW terms](https://ocw.mit.edu/pages/privacy-and-terms-of-use/)
- Harvard CS50 materials follow each catalog entry's course license. [Example CS50 license](https://cs50.harvard.edu/ai/license/)
- FOSDEM recordings and transcript adaptations are credited to the session presenters under the recording policy for each edition. [FOSDEM 2025](https://archive.fosdem.org/2025/manuals/program/speaker/#after-your-talk-after-fosdem) · [FOSDEM 2026](https://archive.fosdem.org/2026/manuals/program/speaker/#after-your-talk-after-fosdem)
- Two SECourses transcripts and their adaptations retain the publisher's GPL-3.0 terms. The bundled source Markdown and license are in [`docs/data/sources/secourses/`](docs/data/sources/secourses/).
