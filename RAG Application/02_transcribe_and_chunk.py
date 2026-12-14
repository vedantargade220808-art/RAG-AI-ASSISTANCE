import argparse
import hashlib
import json
import math
import os
import shutil
import subprocess
import sys
import tempfile
import traceback
from pathlib import Path

import torch
import whisper


MODEL = "base.en"
COURSE = "MIT OCW 6.0002 Introduction to Computational Thinking and Data Science (Fall 2016)"
SOURCE_URL = (
    "https://ocw.mit.edu/courses/"
    "6-0002-introduction-to-computational-thinking-and-data-science-fall-2016/"
    "video_galleries/lecture-videos/"
)
LICENSE = "Creative Commons Attribution-NonCommercial-ShareAlike 4.0"


def audio_metadata(source, lecture):
    probe = subprocess.check_output(
        [
            "ffprobe", "-v", "error", "-show_entries", "format=duration:format_tags=title,artist",
            "-of", "json", str(source),
        ],
        text=True,
    )
    info = json.loads(probe)["format"]
    tags = info["tags"]
    prefix = f"Lecture {lecture}: "
    title = tags["title"]
    if not title.startswith(prefix):
        raise ValueError(f"Unexpected title in {source.name}: {title}")
    with source.open("rb") as audio:
        digest = hashlib.file_digest(audio, "sha256").hexdigest()
    return {
        "lecture_number": lecture,
        "source_filename": source.name,
        "title": title.removeprefix(prefix),
        "lecturer": tags["artist"],
        "course": COURSE,
        "source_url": SOURCE_URL,
        "license": LICENSE,
        "duration_seconds": round(float(info["duration"]), 3),
        "source_sha256": digest,
        "transcription": {"model": MODEL, "device": "cpu", "fp16": False, "language": "en"},
    }


def merge_segments(segments):
    return {
        "start": segments[0]["start"],
        "end": max(segment["end"] for segment in segments),
        "text": " ".join(segment["text"] for segment in segments),
    }


def group_segments(segments):
    chunks, pending = [], []
    for segment in segments:
        if pending and segment["start"] - pending[-1]["end"] >= 3:
            chunks.append(merge_segments(pending))
            pending = []
        pending.append(segment)
        span = segment["end"] - pending[0]["start"]
        if span >= 45 or (span >= 25 and segment["text"].endswith((".", "?", "!"))):
            chunks.append(merge_segments(pending))
            pending = []
    if pending:
        chunks.append(merge_segments(pending))
    return chunks


def verify(payload, metadata):
    if any(payload.get(key) != value for key, value in metadata.items()):
        raise ValueError("Lecture metadata does not match the source")
    duration = metadata["duration_seconds"]
    for key in ("segments", "chunks"):
        entries = payload[key]
        if not isinstance(entries, list) or not entries:
            raise ValueError(f"Missing or empty {key}")
        previous_start = 0
        for entry in entries:
            start, end = entry["start"], entry["end"]
            if not (math.isfinite(start) and math.isfinite(end) and previous_start <= start < end <= duration):
                raise ValueError(f"Invalid timestamps in {key}")
            if not entry["text"].strip():
                raise ValueError(f"Empty text in {key}")
            previous_start = start
    if payload["chunks"] != group_segments(payload["segments"]):
        raise ValueError("Grouped chunks do not match the original Whisper segments")
    if payload["segments"][0]["start"] > 120 or payload["segments"][-1]["end"] < duration - 120:
        raise ValueError("Transcript does not cover the expected range of the lecture")


def save_atomic(destination, payload):
    with tempfile.NamedTemporaryFile(
        mode="w", encoding="utf-8", prefix=f".{destination.stem}-", suffix=".tmp",
        dir=destination.parent, delete=False,
    ) as output:
        scratch = Path(output.name)
        try:
            json.dump(payload, output, ensure_ascii=False, indent=2, allow_nan=False)
            output.write("\n")
            output.flush()
            os.fsync(output.fileno())
            os.replace(scratch, destination)
        finally:
            scratch.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("project", type=Path)
    parser.add_argument("cache", type=Path)
    parser.add_argument("--verify-only", action="store_true")
    options = parser.parse_args()
    output_dir = options.project / "json"
    if not options.verify_only:
        output_dir.mkdir(exist_ok=True)
    sources = {
        source.stem.strip(): source
        for source in (options.project / "audios").glob("*.mp3")
    }
    if not options.verify_only:
        torch.set_num_threads(2)
        torch.set_num_interop_threads(1)
    model = None
    failed = []
    for lecture in range(11, 15):
        stem = f"lec{lecture}"
        destination = output_dir / f"{stem}.json"
        try:
            source = sources[stem]
            metadata = audio_metadata(source, lecture)
            if destination.exists():
                try:
                    existing = json.loads(destination.read_text(encoding="utf-8"))
                    verify(existing, metadata)
                except (AttributeError, KeyError, TypeError, ValueError) as exc:
                    if options.verify_only:
                        raise
                    print(f"REPROCESS {stem}: {exc}", flush=True)
                else:
                    print(f"VERIFIED {stem}: {len(existing['chunks'])} chunks, "
                          f"{len(existing['segments'])} segments", flush=True)
                    continue
            if options.verify_only:
                raise FileNotFoundError(destination)
            if model is None:
                print(f"LOADING {MODEL} on CPU", flush=True)
                model = whisper.load_model(MODEL, device="cpu", download_root=str(options.cache))
            print(f"START {stem}: {source.name!r}, {metadata['duration_seconds']} seconds", flush=True)
            result = model.transcribe(str(source), language="en", fp16=False, verbose=False)
            segments = []
            for item in result["segments"]:
                text = item["text"].strip()
                start = round(item["start"], 3)
                end = min(round(item["end"], 3), metadata["duration_seconds"])
                if text and start < end:
                    segments.append({"start": start, "end": end, "text": text})
            chunks = group_segments(segments)
            payload = {**metadata, "chunks": chunks, "segments": segments,
                       "text": " ".join(segment["text"] for segment in segments)}
            verify(payload, metadata)
            if destination.exists():
                with tempfile.NamedTemporaryFile(
                    prefix=f"{stem}-previous-", suffix=".json", dir=options.cache.parent, delete=False,
                ) as backup:
                    with destination.open("rb") as previous:
                        shutil.copyfileobj(previous, backup)
                print(f"BACKUP {stem}: {backup.name}", flush=True)
            save_atomic(destination, payload)
            verify(json.loads(destination.read_text(encoding="utf-8")), metadata)
            print(f"SAVED {stem}: {len(chunks)} chunks, {len(segments)} segments, "
                  f"last timestamp {segments[-1]['end']:.2f}s", flush=True)
        except Exception:
            failed.append(stem)
            print(f"FAILED {stem}", flush=True)
            traceback.print_exc()
    return bool(failed)


if __name__ == "__main__":
    sys.exit(main())
