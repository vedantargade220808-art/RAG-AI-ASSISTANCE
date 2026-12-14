 # VEDANTIX AI — Local RAG Architecture

### Intelligent Educational Assistant Powered by Local AI

VEDANTIX AI is an educational Retrieval-Augmented Generation application designed to retrieve knowledge from lectures and generate contextual answers using locally executed AI models.

## 🌐 Public Application

https://vedantix-ai.onrender.com/

The latest public release is available in the `render-cloud` branch.

## 📊 Knowledge Base

- 2,000 indexed lectures and talks
- 62,541 searchable passages
- 1,024-dimensional embeddings
- English, Hindi and Marathi support
- Timestamped lecture references

## 🚀 Features

- Local language-model inference
- Semantic search
- Educational knowledge retrieval
- Vector embeddings
- Multilingual AI responses
- Searchable lecture library
- Streaming answers
- Browser-based conversation history

## 🧠 Local RAG Pipeline

```text
Lecture Videos
     ↓
Audio Extraction
     ↓
Transcription
     ↓
Text Chunking
     ↓
BGE-M3 Embeddings
     ↓
Vector Index
     ↓
Semantic Retrieval
     ↓
Qwen 3.5 4B
     ↓
AI Answer with Sources
```

## 🛠️ Technologies

Python, NLP, RAG, Ollama, BGE-M3, Qwen 3.5 4B, ChromaDB, JavaScript, HTML and CSS.

The local website searches the packaged lecture index. ChromaDB supports the writable local indexing workflow.

## 💻 Installation

```bash
git clone --branch main https://github.com/vedantargade220808-art/RAG-AI-ASSISTANCE.git
cd RAG-AI-ASSISTANCE

ollama pull bge-m3:latest
ollama pull qwen3.5:4b-q4_K_M

python3 website/preview.py
```

Install and start Ollama before using the AI assistant.

macOS users can alternatively launch `Start Web.command`.

## 📁 Project Components

| Directory | Purpose |
|---|---|
| RAG Application | AI processing pipeline |
| library | Data ingestion and retrieval |
| website | Local application tools |
| docs | Web interface and knowledge index |

## 🎯 Project Objective

To demonstrate how existing language models can be combined with educational knowledge, semantic search and retrieval pipelines without training a language model from scratch.

## 📚 Source Credits

Educational content belongs to its respective publishers and creators. Refer to the lecture catalog and source notices for attribution and licensing.

## 🔗 Other Versions

- [Cloud-ready architecture](https://github.com/vedantargade220808-art/RAG-AI-ASSISTANCE/tree/cloud-ready)
- [Final cloud deployment](https://github.com/vedantargade220808-art/RAG-AI-ASSISTANCE/tree/render-cloud)

## 👨‍💻 Developed by

**Vedant Argade**

GitHub: https://github.com/vedantargade220808-art

---

*Local intelligence. Accessible knowledge.*
