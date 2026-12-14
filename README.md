# RAG AI Assistance

**Vedantix AI** is a lecture assistant by Vedant Argade. Ask a question in English, Hindi, or Marathi, get an explanation with timestamped citations, and jump straight to the relevant part of a lecture. The included library has **2,000 indexed lectures and talks** and **62,541 searchable passages**.

[Public website](#public-website) · [Run locally](#run-locally) · [How it works](#how-it-works) · [Cloud deployment](deploy/README.md)

## Public website

The Render Free / Cloudflare Workers AI public deployment is awaiting authorized cloud setup and public HTTPS verification. The live website link will appear here once verified.

Once deployed, the hosted website will use the same Vedantix AI pages, lecture library and citations as the local application. Visitors will be able to use the assistant from a desktop or phone browser. Cloud mode will generate BGE-M3 embeddings with Cloudflare Workers AI, search the same lecture snapshot in the Render Python service, and stream an answer from the configured Cloudflare Gemma model. The local launcher continues to use the original Ollama and Chroma models.

## Run locally

The local launcher explicitly selects `VEDANTIX_MODE=local`. It requires no Cloudflare account or credentials. Local questions have no daily or per-minute limit; available memory determines how many requests can run simultaneously.

A local copy runs independently using Python, Chroma and Ollama on your own computer. This option also gives you the source code to edit or extend the project.

### Requirements

- Python 3.12 with virtual environment support
- [Ollama for your operating system](https://ollama.com/download)
- Enough free disk space for the two model downloads (about 4.5 GB in total), the bundled lecture files and the local index
- Sufficient RAM for inference and the Chroma index (16 GB is a practical starting point for a development computer)

### Installation

1. Clone the repository.

   ```sh
   git clone https://github.com/vedantargade220808-art/RAG-AI-ASSISTANCE.git "RAG AI Application"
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

1. **Embed.** BGE-M3 turns the question into a vector through the application's configured Ollama client.
2. **Retrieve.** Python applies the selected filters, queries the persistent Chroma index, and selects relevant passages with their original source and timestamp.
3. **Answer.** Qwen 3.5 4B receives the question and selected passages through the same Ollama client. It streams the answer back to the browser, where numbered citations link to the sources. Chat history stays in browser storage on that device and recent context accompanies each new question.

The same Python API powers local and cloud execution. In cloud mode, Workers AI handles embedding and generation, the memory-bounded Python snapshot reader retrieves passages, and Cloudflare D1 persists daily usage limits. In local mode, Ollama and Chroma run independently on the computer. The project uses HTML, CSS, and JavaScript for the website, Python for ingestion, retrieval, and API handling, and Chroma for the persistent vector index.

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
| `deploy/` | Production service, reverse proxy, HTTPS and backup configuration |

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
