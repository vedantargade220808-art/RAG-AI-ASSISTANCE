"""Add an authorized full-length SRT or WebVTT transcript for a submitted video."""
import argparse
import fcntl
import json
from pathlib import Path
from urllib.parse import urlsplit

from ocw import caption_record
from store import DATA, PUBLIC, atomic, database, encode, index_lecture, ledger, publish, take
from submitted import sync_files, title_filename

def import_video(args):
    videos=json.loads((PUBLIC/'recommendations.json').read_text())
    video=next((v for v in videos if v['id']==args.video_id), None)
    if not video:
        raise ValueError('The video ID must match an entry in the submitted video list.')
    for url in (args.source_url, args.license_url):
        if urlsplit(url).scheme != 'https' or not urlsplit(url).hostname:
            raise ValueError('Provide HTTPS links for attribution and reuse terms.')
    db=ledger()
    folder=DATA/'json'
    name=title_filename(video['title'],video['id'])
    existing=db.execute('SELECT * FROM lectures WHERE id=?',(video['id'],)).fetchone()
    file=folder/existing['file'] if existing else folder/'references'/name
    if not file.is_file():
        raise SystemExit("Refresh submitted video metadata first with python3 library/references.py --metadata-only.")
    facts=json.loads(file.read_text())
    duration=facts['duration_seconds']
    meta=dict(lecture_id=video['id'],lecture_title=video['title'],lecture_no=facts['lecture_number'],
              subject=video['subject'],university=args.university,professor=args.professor or facts['lecturer'],
              course_name=video['course'],lecture_link=video['video'],publisher=video['author'],
              source_url=args.source_url,source_license=args.license,license_url=args.license_url,captions=args.source_url)
    if args.media:
        from media_transcript import media_record
        payload=media_record(args.media,args.whisper_weights,args.language,facts)
        payload.update(lecturer=meta['professor'],license=args.license,source_url=args.source_url)
    else:
        payload=caption_record(args.captions.read_bytes(),meta,duration,args.captions.name,args.language)
    cues=payload['segments']
    if args.captions and duration and (max(c['end'] for c in cues)>duration+2 or duration-cues[-1]['end']>args.trailing_silence+60):
        raise ValueError('Caption end does not match the video duration. Check the file or specify verified trailing silence.')
    if existing:
        current=json.loads(file.read_text())
        if current['chunks'] != payload['chunks'] or current['source_sha256'] != payload['source_sha256']:
            raise ValueError('A different transcript is already registered for this video.')
    else:
        atomic(folder/name,encode(payload,pretty=True))
    row=take(db,meta,payload,name)
    if row is None:
        raise ValueError('This recording or transcript has already been registered under a different ID.')
    if not row['ready']:
        index_lecture(db,database(create=True),row)
    sync_files(db)
    publish(db)
    if (DATA/'vector_database.parquet').exists():
        from export_vectors import export
        export()
    print(video['title'],len(payload['chunks']),'indexed passages',flush=True)

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--video-id',required=True)
    source=p.add_mutually_exclusive_group(required=True)
    source.add_argument('--captions',type=Path)
    source.add_argument('--media',type=Path,help='Local video or audio recording with redistribution rights')
    p.add_argument('--whisper-weights',type=Path,help='Installed Whisper .pt file for local audio transcription')
    p.add_argument('--source-url',required=True,help='Publisher or authorized transcript source')
    p.add_argument('--license',required=True,help='Actual permission or license covering redistribution')
    p.add_argument('--license-url',required=True,help='Public notice for the license or permission')
    p.add_argument('--language',required=True)
    p.add_argument('--university')
    p.add_argument('--professor')
    p.add_argument('--trailing-silence',type=float,default=0,help='Verified silent or uncaptioned closing credits in seconds')
    args=p.parse_args()
    if args.media and not args.whisper_weights: p.error('--media requires --whisper-weights')
    if args.trailing_silence<0: p.error('Trailing silence must be nonnegative.')
    with (DATA/'.ingest.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        import_video(args)
