"""Keep one title-named JSON per submitted video and expose indexed transcripts."""
import json
import os
import re
import unicodedata

from store import DATA, PUBLIC, atomic, encode

def title_filename(title, video_id):
    safe = re.sub(r'[<>:"/\\|?*\x00-\x1f]+', ' ', unicodedata.normalize('NFC', title))
    safe = ' '.join(safe.split()).strip(' .')
    safe = safe.encode('utf-8')[:212].decode('utf-8', 'ignore').rstrip(' .')
    return f"{safe or 'Video'} [{video_id}].json"

def sync_files(db):
    directory = DATA / 'json'
    references = directory / 'references'
    downloads = PUBLIC / 'transcripts'
    downloads.mkdir(exist_ok=True)
    manifest_path = PUBLIC / 'recommendations.json'
    videos = json.loads(manifest_path.read_text())
    for video in videos:
        ident = video['id']
        name = title_filename(video['title'], ident)
        row = db.execute('SELECT file,ready FROM lectures WHERE id=?', (ident,)).fetchone()
        legacy = references / (ident + '.json')
        ref = references / name
        if row:
            old = directory / row['file']
            target = directory / name
            body = old.read_bytes()
            if old != target:
                if target.exists() and target.read_bytes() != body:
                    raise ValueError(f'Conflicting transcript for {ident}')
                atomic(target, body)
                with db:
                    db.execute('UPDATE lectures SET file=? WHERE id=?', (name,ident))
                old.unlink(missing_ok=True)
            if row['ready']:
                atomic(downloads / (ident+'.json'), body)
                video['download'] = 'data/transcripts/' + ident + '.json'
                video['filename'] = name
            for candidate in (legacy, ref):
                if candidate.exists() and not json.loads(candidate.read_text())['chunks']:
                    candidate.unlink()
        elif legacy.exists() and legacy != ref:
            if ref.exists() and ref.read_bytes() != legacy.read_bytes():
                raise ValueError(f'Conflicting catalog record for {ident}')
            os.replace(legacy, ref)
    atomic(manifest_path, encode(videos,pretty=True))
    return videos
