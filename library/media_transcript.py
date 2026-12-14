"""Transcribe a local recording in bounded audio windows, preserving absolute time."""
import hashlib
import json
import math
import subprocess

from store import DATA, atomic, encode

def file_hash(path):
    with path.open('rb') as src:
        return hashlib.file_digest(src, 'sha256').hexdigest()

def media_record(path, weights, language, facts):
    import numpy as np
    import torch
    import whisper

    if not weights.is_file():
        raise ValueError('Choose an installed Whisper model weight file.')
    duration=float(subprocess.check_output(['ffprobe','-v','error','-show_entries','format=duration',
                    '-of','default=noprint_wrappers=1:nokey=1',str(path)], text=True).strip())
    if not math.isfinite(duration) or duration<=0:
        raise ValueError('Invalid recording duration')
    if facts['duration_seconds'] and abs(facts['duration_seconds']-duration)>3:
        raise ValueError('The recording duration does not match the submitted video.')
    if weights.name.endswith('.en.pt') and language!='en':
        raise ValueError('Choose a multilingual Whisper model for this language.')
    digest=file_hash(path)
    key='-'.join((digest,file_hash(weights)[:16],hashlib.sha256(language.encode()).hexdigest()[:8]))
    cache=DATA/'whisper'/'windows-v1'/key
    cache.mkdir(parents=True,exist_ok=True)
    torch.set_num_threads(2)
    model=None
    window=240
    segments=[]
    for start in range(0,math.ceil(duration),window):
        part=cache/f'{start}.json'
        end=min(duration,start+window)
        if not part.exists():
            if model is None:
                model=whisper.load_model(str(weights.resolve()),device='cpu')
            audio=subprocess.check_output(['ffmpeg','-nostdin','-v','error','-ss',str(start),'-i',str(path),
                '-map','0:a:0','-t',str(end-start),'-ac','1','-ar','16000','-f','s16le','pipe:1'])
            samples=np.frombuffer(audio,dtype='<i2').astype(np.float32)/32768
            if not samples.size: raise ValueError(f'No decoded audio at {start} seconds.')
            result=model.transcribe(samples,language=language,fp16=False,verbose=None,temperature=0)
            timed=[]
            for cue in result['segments']:
                a=max(start,round(start+float(cue['start']),3))
                b=min(end,round(start+float(cue['end']),3))
                text=cue['text'].strip()
                if a<b and text:
                    timed.append(dict(start=a,end=b,text=text))
            atomic(part,encode(timed))
            print(f'Transcribed through {end:.1f} of {duration:.1f} seconds',flush=True)
        segments.extend(json.loads(part.read_text()))
    if not segments:
        raise ValueError('No speech was detected in this recording.')
    from ocw import group_cues
    return {**facts,'source_filename':path.name,'duration_seconds':duration,'source_sha256':digest,
        'transcription':dict(model=weights.stem,device='cpu',fp16=False,language=language),
        'segments':segments,'chunks':group_cues(segments),'text':' '.join(s['text'] for s in segments)}
