# The expanded library checkpoints embeddings and database writes together.
from pathlib import Path
import subprocess
import sys
project_root = Path(__file__).resolve().parents[1]
if (project_root / "RAG Application" / "library.sqlite3").exists():
    raise SystemExit(subprocess.call([sys.executable, str(project_root/"library"/"ingest.py")]))

import chromadb
import joblib
import numpy as np
import os

# Load the saved DataFrame.
df = joblib.load("embeddings.joblib")

# Open or create the vector database.
client = chromadb.PersistentClient(path="./vector_db")

collection = client.get_or_create_collection(
    name="lecture_chunks",
    configuration={"hnsw": {"space": "cosine"}},
    embedding_function=None
)

# Prepare the data.
ids = df["chunk_id"].astype(str).tolist()
vectors = np.stack(df["embedding"]).astype("float32")
documents = df["text"].tolist()

metadata = df.drop(
    columns=["chunk_id", "embedding", "text"]
).to_dict("records")

# Store all chunks in the vector database.
collection.upsert(
    ids=ids,
    embeddings=vectors.tolist(),
    documents=documents,
    metadatas=metadata
)

# Retrieve the stored data.
saved = collection.get(
    include=["embeddings", "documents", "metadatas"]
)

# Verify all stored records.
positions = {id_: i for i, id_ in enumerate(saved["ids"])}

verified = (
    collection.count() == len(df)
    and set(saved["ids"]) == set(ids)
    and all(
        saved["documents"][positions[id_]] == documents[i]
        and saved["metadatas"][positions[id_]] == metadata[i]
        and np.allclose(
            saved["embeddings"][positions[id_]], vectors[i]
        )
        for i, id_ in enumerate(ids)
    )
)

# Verify the import and retain the learning DataFrame.
if verified:
    print("Vector Database Created Successfully!")
    print("Total Chunks:", collection.count())

    print("Verified. DataFrame retained in embeddings.joblib.")

else:
    print("Verification Failed! Old File Retained.")