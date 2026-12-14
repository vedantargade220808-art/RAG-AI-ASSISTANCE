 # VEDANTIX AI — Cloud-Ready Architecture

### Scalable Architecture for a RAG-Based Educational AI Application

This branch represents the transition of VEDANTIX AI from a local educational assistant to a server-oriented AI application.

It integrates backend APIs, persistent vector storage, configurable model inference and production-oriented deployment components.

## 🌐 Live Website

https://vedantix-ai.onrender.com/

The final hosted implementation is maintained in the `render-cloud` branch.

## 📊 Knowledge Base

| Metric | Value |
|---|---:|
| Indexed Lectures and Talks | 2,000 |
| Searchable Passages | 62,541 |
| Embedding Dimensions | 1,024 |

## ⚡ Key Features

- Server-side RAG pipeline
- Flask REST API
- Persistent ChromaDB index
- SQLite metadata storage
- Configurable Ollama inference
- Multilingual question answering
- Timestamped citations
- Streaming responses
- Vector snapshot restoration
- Production-oriented deployment configuration

## 🧠 System Architecture

```mermaid
flowchart TD
    A[User Interface] --> B[Flask API]
    B --> C[BGE-M3 Embeddings]
    C --> D[ChromaDB]
    D --> E[Relevant Lecture Context]
    E --> F[Qwen 3.5 4B]
    F --> G[AI Generated Response]
    G --> A
```

## 🛠️ Technology Stack

| Technology | Purpose |
|---|---|
| Python | Backend processing |
| Flask | API development |
| Gunicorn | Application serving |
| Ollama | Model inference |
| BGE-M3 | Embeddings |
| ChromaDB | Vector database |
| SQLite | Metadata management |
| Qwen 3.5 4B | Answer generation |
| Nginx | Reverse proxy configuration |
| GitHub | Version control |

## 💻 Installation

```bash
git clone --branch cloud-ready https://github.com/vedantargade220808-art/RAG-AI-ASSISTANCE.git
cd RAG-AI-ASSISTANCE

python3.12 -m venv .venv
source .venv/bin/activate

python -m pip install -r requirements-web.txt

ollama pull bge-m3:latest
ollama pull qwen3.5:4b-q4_K_M

python library/restore_snapshot.py
python website/preview.py
```

Python 3.12, Ollama and sufficient system resources are required.

## ☁️ Deployment Architecture

This branch includes configuration and documentation for:

- Production application serving
- Reverse proxy and HTTPS
- Persistent storage
- Configurable model connections
- Request management
- Logs and backups

See the [deployment guide](deploy/README.md) for server setup.

## 🎯 Engineering Objectives

- Separate frontend and backend responsibilities.
- Centralize AI inference and retrieval.
- Support independent local installations.
- Prepare the AI system for server deployment.
- Maintain source attribution throughout the retrieval pipeline.

## 🌿 Project Evolution

```text
main
  ↓
Local AI Application
  ↓
cloud-ready
  ↓
Server-Oriented Architecture
  ↓
render-cloud
  ↓
Public AI Application
```

## 📚 Acknowledgements

All educational materials are attributed to their respective creators. Source-specific licenses and attribution requirements apply.

## 👨‍💻 Developer

**Vedant Argade**

GitHub: https://github.com/vedantargade220808-art

Final deployment: https://vedantix-ai.onrender.com/

---

*From local AI development to cloud-based intelligence.*
