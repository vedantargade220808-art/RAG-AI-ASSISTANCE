# The expanded library checkpoints embeddings and database writes together.
from pathlib import Path
import subprocess
import sys
project_root = Path(__file__).resolve().parents[1]
if (project_root / "RAG Application" / "library.sqlite3").exists():
    raise SystemExit(subprocess.call([sys.executable, str(project_root/"library"/"ingest.py")]))

import requests
import os
import json
import pandas as pd
import joblib

# Generate embeddings for a list of texts.
def create_embedding(text_list):

    r = requests.post(
        "http://localhost:11434/api/embed",
        json={
            "model": "bge-m3",
            "input": text_list
        }
    )

    r.raise_for_status()
    return r.json()["embeddings"]


# List all JSON transcript files.
jsons = sorted(os.listdir("json"))

my_dicts = []
chunk_id = 0

for json_file in jsons:

    if not json_file.endswith(".json"):
        continue

    with open(f"json/{json_file}", encoding="utf-8") as f:
        content = json.load(f)

    print(f"Creating Embeddings for {json_file}")

    # Generate embeddings for the chunk texts.
    texts = [c["text"] for c in content["chunks"]]
    embeddings = []
    for offset in range(0, len(texts), 8):
        embeddings.extend(create_embedding(texts[offset:offset + 8]))

    for i, chunk in enumerate(content["chunks"]):

        chunk["chunk_id"] = chunk_id
        chunk["embedding"] = embeddings[i]

        # Attach lecture metadata.
        chunk["lecture_number"] = content["lecture_number"]
        chunk["title"] = content["title"]
        chunk["lecturer"] = content["lecturer"]
        chunk["source_url"] = content["source_url"]
        chunk["license"] = content["license"]
        chunk["duration_seconds"] = content["duration_seconds"]

        my_dicts.append(chunk)
        chunk_id += 1

# Create a pandas DataFrame.
df = pd.DataFrame.from_records(my_dicts)

# Display all DataFrame columns.
pd.set_option("display.max_columns", None)
pd.set_option("display.width", 200)

print(df)
print("\nDataFrame Shape:", df.shape)
print("Total Chunks:", len(df))
print("Embedding Dimensions:", len(df["embedding"].iloc[0]))

# Save the DataFrame.
joblib.dump(df, "embeddings.joblib")

print("Embeddings Saved Successfully!")
