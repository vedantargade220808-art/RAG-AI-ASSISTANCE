"""Print the BGE-M3 embedding for a question using local Ollama."""

import ollama


def main():
    question = input("Enter your question: ").strip()
    if not question:
        raise SystemExit("Enter a question to generate an embedding.")

    client = ollama.Client(host="http://127.0.0.1:11434", timeout=180)
    result = client.embed(model="bge-m3:latest", input=question)
    vector = result.embeddings[0]
    print(vector)
    print("Dimensions:", len(vector))


if __name__ == "__main__":
    main()
