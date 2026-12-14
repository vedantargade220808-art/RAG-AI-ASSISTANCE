 # 🚀 VEDANTIX AI
### RAG-Based AI Intelligence | End-to-End Generative AI Application

![Python](https://img.shields.io/badge/Python-3776AB?style=for-the-badge&logo=python&logoColor=white)
![RAG](https://img.shields.io/badge/RAG-Artificial_Intelligence-blue?style=for-the-badge)
![Cloudflare](https://img.shields.io/badge/Cloudflare-Workers_AI-orange?style=for-the-badge)
![Render](https://img.shields.io/badge/Render-Deployed-green?style=for-the-badge)
![ChromaDB](https://img.shields.io/badge/ChromaDB-Vector_Database-purple?style=for-the-badge)

## 🌐 Live Application

**Website:** https://vedantix-ai.onrender.com/

Access the AI assistant directly from a desktop or mobile browser without installing AI models.

## 📌 Project Overview

VEDANTIX AI is an end-to-end educational AI platform powered by Retrieval-Augmented Generation (RAG), Large Language Models, semantic search, vector embeddings, and cloud computing.

The platform retrieves relevant information from an extensive educational knowledge base and generates contextual answers with original lecture references and timestamps.

The project demonstrates the complete AI application lifecycle, from data ingestion and processing to inference, deployment, and public accessibility.

## 📊 Knowledge Base

| Metric | Value |
|---|---:|
| Indexed Lectures and Talks | 2,000 |
| Courses | 153 |
| Searchable Passages | 62,541 |
| Indexed Transcript Span | 1,009.1 Hours |
| Embedding Dimensions | 1,024 |
| Supported Languages | English, Hindi, Marathi |

## ✨ Key Features

- Retrieval-Augmented Generation
- Multilingual AI assistant
- Semantic vector search
- Timestamped source citations
- Lecture and course discovery
- Context-aware conversations
- Relevant passage reranking
- Streaming AI responses
- Searchable knowledge base
- Local and cloud execution modes
- Mobile-friendly web interface
- Cloud-based inference
- Persistent API usage management

## 🧠 System Architecture

```mermaid
flowchart TD
    A[Educational Lectures] --> B[Transcript Processing]
    B --> C[Text Chunking]
    C --> D[BGE-M3 Embeddings]
    D --> E[Vector Knowledge Base]
    F[User Question] --> G[Query Embedding]
    G --> E
    E --> H[Semantic Retrieval]
    H --> I[Reranking and Top 5 Passages]
    I --> J[Large Language Model]
    J --> K[AI Answer with Citations]
```

## 🛠️ Technology Stack

| Technology | Purpose |
|---|---|
| Python | Backend and AI pipeline |
| NLP | Text and transcript processing |
| Whisper | Optional speech transcription |
| FFmpeg | Audio extraction |
| BGE-M3 | Semantic embeddings |
| ChromaDB | Local vector storage |
| SQLite | Local metadata management |
| NumPy | Lightweight cloud retrieval |
| Qwen 3.5 4B | Local language model |
| Gemma 4 | Hosted language model |
| Ollama | Local inference |
| Flask | Backend API |
| Gunicorn | Web application server |
| Cloudflare Workers AI | Cloud inference |
| Cloudflare D1 | Persistent usage counters |
| HTML, CSS, JavaScript | Frontend |
| Git and GitHub | Version control |
| Render | Cloud deployment |

## ⚙️ How It Works

1. Educational content is collected from configured lecture sources.
2. Transcripts are processed and divided into timestamped passages.
3. BGE-M3 converts passages into numerical vectors.
4. Embeddings and metadata are organized into a searchable knowledge base.
5. User questions are converted into query embeddings.
6. Semantic retrieval and reranking select relevant passages.
7. The retrieved context is supplied to the language model.
8. The AI generates an answer with educational source citations.

## ☁️ Cloud Infrastructure

The public application uses Render for hosting the Python backend and website. Cloudflare Workers AI provides hosted embeddings and language-model inference. Cloudflare D1 maintains persistent usage counters.

The cloud implementation searches a compact vector snapshot, reducing the resources required on the hosting server.

## 📂 Project Structure

```text
RAG-AI-ASSISTANCE/
├── RAG Application/
├── deploy/
├── docs/
├── library/
├── tests/
├── website/
├── .env.example
├── .gitignore
├── README.md
├── Start Web.command
├── View Vector Database.command
├── render.yaml
├── requirements.txt
├── requirements-web.txt
└── requirements-cloud.txt
```

## 💻 Local Installation

Requirements: Python 3.12, Ollama, sufficient RAM and disk space.

```bash
git clone --branch render-cloud https://github.com/vedantargade220808-art/RAG-AI-ASSISTANCE.git
cd RAG-AI-ASSISTANCE

python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-web.txt

ollama pull bge-m3:latest
ollama pull qwen3.5:4b-q4_K_M

python library/restore_snapshot.py
python website/preview.py
```

On macOS, the application can also be launched using `Start Web.command` after setup.

## 🧪 Testing

```bash
python -m unittest discover -s tests -v
```

The project includes automated checks for retrieval, request validation, usage management and cloud integration.

## 🎯 Real-World Applications

- AI-powered education
- Intelligent lecture search
- Student learning assistance
- Knowledge management
- Semantic information retrieval
- Educational research assistance
- Multilingual learning platforms

## 🌿 Repository Branches

- [main](https://github.com/vedantargade220808-art/RAG-AI-ASSISTANCE/tree/main) — Original local architecture.
- [cloud-ready](https://github.com/vedantargade220808-art/RAG-AI-ASSISTANCE/tree/cloud-ready) — Server-oriented architecture.
- [render-cloud](https://github.com/vedantargade220808-art/RAG-AI-ASSISTANCE/tree/render-cloud) — Final public deployment.

## ⚠️ Limitations

The public deployment operates within free cloud service quotas and may experience cold starts. AI-generated answers can contain errors and should be checked against the original educational sources.

## 📚 Acknowledgements

Educational materials are attributed to their respective creators, including MIT OpenCourseWare, Harvard CS50, FOSDEM and other catalogued sources. Original source-specific licensing conditions apply.

## 👨‍💻 Developer

**Vedant Argade**

Interests: Artificial Intelligence, Machine Learning, Data Science, Generative AI, NLP and AI Application Development.

**GitHub:** https://github.com/vedantargade220808-art

**Live Project:** https://vedantix-ai.onrender.com/

---

*Connecting Artificial Intelligence with accessible education.*
