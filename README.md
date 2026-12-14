# RAG AI Assistance

**Vedantix AI** is a local lecture assistant by Vedant Argade. Ask a question in English, Hindi, or Marathi, get an explanation with timestamped citations, and jump straight to the relevant part of a lecture. The included library has **2,000 indexed lectures and talks** and **62,541 searchable passages**.

[Open the website](https://vedantargade220808-art.github.io/RAG-AI-ASSISTANCE/) · [Run locally](#run-locally) · [How it works](#how-it-works) · [Push to GitHub](#push-to-github) · [Deploy to GitHub Pages](#deploy-to-github-pages)

## Run locally

To start from a fresh copy, clone the repository into `RAG AI Application`.

```sh
git clone https://github.com/vedantargade220808-art/RAG-AI-ASSISTANCE.git "RAG AI Application"
cd "RAG AI Application"
```

1. **Start the website.** From the `RAG AI Application` folder, run the command below or double-click `Start Web.command` on macOS. Open the address printed in the terminal if the browser is closed. Windows users can substitute `py -3` for `python3`.

   ```sh
   python3 website/preview.py
   ```

   Python 3 is enough to browse the lecture library. Leave this terminal open while using the site. Press `Ctrl+C` to stop it.

2. **Set up chat.** Install and open Ollama on the same computer as your browser. Open **AI Assistant → Device setup** to check and download the two models, or run the following commands. The downloads use about 4.5 GB in total. [Download Ollama](https://ollama.com/download)

   ```sh
   ollama pull bge-m3:latest
   ollama pull qwen3.5:4b-q4_K_M
   ```

3. **Try a question.** Ask `What is the difference between classification and clustering?` Open a citation to see the relevant video timestamp. Use the subject and course filters to narrow the sources, or open **Lecture Library** to search by title, speaker, or course.

## How it works

1. **Embed.** BGE-M3 turns the question into a vector on your device.
2. **Retrieve.** The browser applies your filters, finds relevant passages in the bundled lecture index, and selects up to five passages with their source and timestamp.
3. **Answer.** Qwen 3.5 4B receives the question and the passages through local Ollama. It streams the answer back to the browser, where each numbered citation links to the source. Chat history stays in browser storage on that device.

The project uses HTML, CSS, and JavaScript for the website, Python for ingestion and local tools, and Chroma for the writable local vector index. The website runs from the packaged index in `docs/data/`.

| Path | Purpose |
| --- | --- |
| `docs/` | Website, lecture catalog, compact search index, and source notices |
| `website/` | Local website preview, optional Flask API, and Parquet viewer |
| `library/` | Importers, retrieval, and index export |
| `RAG Application/` | Numbered scripts for the video-to-answer pipeline and working data on the computer that built it |
| `requirements.txt` | Dependencies for the optional Python tools |

### Where to edit

| Website file | What it does |
| --- | --- |
| `docs/index.html` | Home page and entry point for the website |
| `docs/assistant.html` · `docs/chat.js` | Chat screen, question form, answers, citations, and browser history |
| `docs/local-ai.js` · `docs/device.js` | Ollama connection, answer streaming, and model download controls |
| `docs/library.html` · `docs/knowledge.html` | Searchable lecture library and knowledge-base views |
| `docs/library.js` · `docs/site-pages.js` | Browser retrieval and recommendations, plus page-level browsing and filtering |
| `docs/how-it-works.html` · `docs/about.html` | Pipeline guide and project information |
| `docs/site.css` | Shared navigation, layout and public page styles |
| `docs/assistant.css` | Chat layout, source cards and device setup styles |
| `docs/data/catalog.json` · `docs/data/lectures/` | Lecture metadata and the passage and embedding files used by search |
| `docs/data/recommendations.json` · `docs/data/reference-index.json` | Course and chapter metadata and the recommendation vector index |
| `docs/data/topic-aliases.json` · `docs/data/transcripts/` | Multilingual topic synonyms and downloadable publisher-transcript adaptations |
| `docs/.nojekyll` | Empty marker that tells GitHub Pages to serve the files as written |

| Python file | What it does |
| --- | --- |
| `website/preview.py` · `Start Web.command` | Serve and open the static website locally |
| `website/app.py` | Optional Flask API for querying the local Chroma database |
| `website/export_index.py` | Publish the lecture catalog and search index from completed imports |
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
| `06_retrieve_top5.py` | Retrieves up to five passages and saves the prompt for step 08 |
| `07_export_lecture_index.py` | Refreshes the website index and writes the master CSV |
| `08_llm_response.py` | Uses the saved prompt to generate an answer with local Qwen |
| `09_ask_question.py` | Runs retrieval and generation in a terminal chat |

The `.gitignore` file lists local-only working data and generated files. The `.i8` files in `docs/data/` contain compact embeddings. The catalog and recommendation index reference the matching files by name. Per-lecture `.centers` files help regenerate the site index after an import.

## Push to GitHub

To publish your own copy for the first time, follow these steps. Once `main` tracks `origin/main`, use `git push` to publish later commits.

1. Create an **empty** GitHub repository and copy its HTTPS URL. [GitHub's push guide](https://docs.github.com/en/migrations/importing-source-code/using-the-command-line-to-import-source-code/adding-locally-hosted-code-to-github)
2. In `RAG AI Application`, run `git status` and review the files. The repository excludes the writable databases, raw transcript archive, full CSV and Parquet exports, and model weights. It includes the website data used by the browser.
3. If you have uncommitted changes, stage them and commit them before pushing.

   ```sh
   git add .
   git diff --cached --stat
   git commit -m "Prepare Vedantix AI for GitHub"
   ```

4. Set `origin` to the URL from step 1 and push `main`. If `origin` is already set, check it with `git remote -v` and skip the `git remote add` command.

   ```sh
   git remote add origin https://github.com/YOUR-USERNAME/RAG-AI-ASSISTANCE.git
   git push -u origin main
   ```

## Deploy to GitHub Pages

1. On GitHub open **Settings → Pages** and choose **Deploy from a branch**. Select **`main`** and **`/docs`**, then save. [Publishing source settings](https://docs.github.com/en/pages/getting-started-with-github-pages/configuring-a-publishing-source-for-your-github-pages-site)
2. Open the link GitHub shows after deployment on a computer or phone. The lecture library, search, and recordings work on both. Chat requires Ollama on the same device as the browser.
3. To use chat on the hosted page, open Ollama and use **Device setup → Check again**. Allow local-network access if the browser asks. If the hosted origin needs to be allowed in Ollama, follow the exact instructions under **Connect a hosted site on macOS** or use Ollama's platform-specific settings. If the browser still blocks the connection, start the local preview. [Ollama origin settings](https://docs.ollama.com/faq#how-can-i-allow-additional-web-origins-to-access-ollama)

## Optional local tools

Install the Python dependencies in a virtual environment. These commands use a macOS or Linux shell.

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

- **Ask in the terminal.** Run `python "RAG Application/09_ask_question.py"` on the machine with the local Chroma database and lecture catalog database.
- **Inspect the vectors.** With the local database in place, run `python library/export_vectors.py` to export it to Parquet and `python website/vector_viewer.py` to open the viewer. On macOS, `View Vector Database.command` opens the viewer and generates the export if needed.
- **Update the index.** Run `python library/ingest.py --help` to see the available sources and options. Run `python library/import_captions.py --help` to add a video from the submitted list using publisher-authorized SRT or WebVTT captions. On a machine with a populated local catalog, `python website/export_index.py` refreshes the packaged website data. To transcribe local media, install FFmpeg and the optional `openai-whisper` and `torch` packages, then see the importer's `--media` and `--whisper-weights` options.

## Lecture credits and licenses

Each catalog entry records the original source, speaker or presenter, and available license details. Captions or locally generated transcripts were grouped into timestamped passages for retrieval. Course recommendations use public titles and publisher chapter markers.

- MIT OpenCourseWare materials and their transcript adaptations use CC BY-NC-SA 4.0. The original 6.0002 materials are by Eric Grimson, John Guttag, and MIT OpenCourseWare. [6.0002 course](https://ocw.mit.edu/courses/6-0002-introduction-to-computational-thinking-and-data-science-fall-2016/) · [MIT OCW terms](https://ocw.mit.edu/pages/privacy-and-terms-of-use/)
- Harvard CS50 materials follow each catalog entry's course license. [Example CS50 license](https://cs50.harvard.edu/ai/license/)
- FOSDEM recordings and transcript adaptations are credited to the session presenters under the recording policy for each edition. [FOSDEM 2025](https://archive.fosdem.org/2025/manuals/program/speaker/#after-your-talk-after-fosdem) · [FOSDEM 2026](https://archive.fosdem.org/2026/manuals/program/speaker/#after-your-talk-after-fosdem)
- Two SECourses transcripts and their adaptations retain the publisher's GPL-3.0 terms. The bundled source Markdown and license are in [`docs/data/sources/secourses/`](docs/data/sources/secourses/).
