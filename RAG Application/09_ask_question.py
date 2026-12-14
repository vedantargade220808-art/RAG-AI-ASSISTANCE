"""Chat with the local lecture index from a terminal."""

import sys
from pathlib import Path

import httpx
import ollama

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "library"))
from qa import generate, prompt, retrieve
from store import DATA, LocalIndexUnavailable


def ask(question):
    passages, latency = retrieve(question)
    (DATA / "prompt.txt").write_text(prompt(question, passages), encoding="utf-8")
    answer = generate(question, passages)
    (DATA / "ans.txt").write_text(answer, encoding="utf-8")
    print(f"Retrieval: {latency / 1000:.2f} s")
    sources = [f"{item['title']} · {item['professor']} · {item['time']} · {item['url']}" for item in passages]
    return answer, sources


def main():
    while True:
        try:
            question = input("\nAsk a question (type exit to close): ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return

        if not question:
            continue
        if question.casefold() in {"exit", "quit", "q"}:
            return

        try:
            answer, sources = ask(question)
        except LocalIndexUnavailable as exc:
            sys.exit(str(exc))
        except (ConnectionError, TimeoutError, httpx.RequestError, ollama.ResponseError):
            print("Open Ollama and check that BGE-M3 and Qwen 3.5 4B are installed.")
            continue

        print(f"\n{answer or 'The model returned an empty answer.'}")
        if sources:
            print("\nSources")
            for source in sources:
                print(f"- {source}")


if __name__ == "__main__":
    main()
