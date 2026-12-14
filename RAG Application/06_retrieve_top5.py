"""Save up to five lecture passages and the question to prompt.txt."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "library"))
from qa import prompt, retrieve
from store import DATA, LocalIndexUnavailable


def main():
    question = input("Ask a question: ").strip()
    if not question:
        sys.exit("Enter a question to retrieve lecture passages.")
    try:
        sources, latency, videos = retrieve(question, with_videos=True)
    except LocalIndexUnavailable as exc:
        sys.exit(str(exc))
    for item in sources:
        print(item["title"], item["professor"], item["time"], item["url"], item["text"], sep="\n")
    (DATA / "prompt.txt").write_text(prompt(question, sources, videos), encoding="utf-8")
    print(f"Saved prompt.txt. Retrieval: {latency / 1000:.2f} s")


if __name__ == "__main__":
    main()
