# Purpose: Generate a grounded answer from the retrieved prompt.
# Input: RAG Application/prompt.txt, written by step 06.
# Process: Add the shared Vedantix AI system prompt and call local Ollama.
# Output: Save the answer in ans.txt; step 09 can print it to the terminal.

import sys
from pathlib import Path

import ollama

folder = Path(__file__).resolve().parent
sys.path.insert(0, str(folder.parent / "library"))
from qa import SYSTEM_PROMPT

client = ollama.Client(host="http://127.0.0.1:11434", timeout=180)
try:
    raw_prompt = (folder / "prompt.txt").read_text(encoding="utf-8")
except FileNotFoundError:
    sys.exit("Run 06_retrieve_top5.py to create prompt.txt first.")
marker = "\n\nReference material:\n"
user_prompt = raw_prompt.split(marker, 1)[1] if marker in raw_prompt else raw_prompt

response = client.chat(
    model="qwen3.5:4b-q4_K_M",
    messages=[
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": "Reference material:\n" + user_prompt},
    ],
    think=False,
    keep_alive=0,
    options={"num_ctx": 4096, "num_predict": 600, "temperature": 0.3},
)

answer = response.message.content.strip()
(folder / "ans.txt").write_text(answer, encoding="utf-8")

print(answer)
print("Answer saved successfully.")
