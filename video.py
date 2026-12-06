import os, json, math, re, hashlib, subprocess, tempfile, textwrap
from pathlib import Path
from collections import Counter
import requests

VERSION = '8.0 Cinematic Pro'
KEY = os.getenv('PIXABAY_API_KEY', '').strip()
MODE = os.getenv('UPLOAD_MODE', 'long').strip()
SHORT = MODE == 'short'
FPS = 30
OUT = Path('videos')
OUT.mkdir(exist_ok=True)
FONT = '/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf'
SESSION = requests.Session()
STOP = set('the a an and or of in on to for with from is are was were be been being this that it its as by at how what why when where can could would should will may might into about over under than more most your our their they them we you video footage image illustration process system concept technology future works explained new world modern science design background'.split())
PROFILES = {
 'cpu processor computer chip gpu ram ssd semiconductor': ['computer processor','cpu motherboard','microchip close up','semiconductor manufacturing','graphics card'],
 '3d printing printer': ['3d printer','3d printing nozzle','3d printer filament','additive manufacturing'],
 'aircraft airplane aviation jet helicopter': ['commercial aircraft','jet engine','airplane wing','aircraft cockpit'],
 'space rocket satellite astronaut': ['rocket launch','earth orbit','space satellite','space station'],
 'geothermal': ['geothermal power plant','geothermal drilling','geothermal steam','geyser'],
 'robot robotics robotic': ['industrial robot','robotic arm','automated factory'],
 'solar photovoltaic': ['solar panel','solar farm','photovoltaic panels'],
 'battery lithium batteries': ['lithium battery','battery cells','battery manufacturing'],
 'laser cnc': ['industrial laser cutting','cnc machine','metal manufacturing'],
 'fiber internet optical': ['fiber optic cable','optical fiber','network server']
}

def ff(args):
    subprocess.run(['ffmpeg','-y','-loglevel','error','-filter_threads','2']+args,check=True,timeout=900)

def duration(p):
    return float(subprocess.check_output(['ffprobe','-v','error','-show_entries','format=duration','-of','default=nw=1:nk=1',str(p)],timeout=30))

def words(s):
    return {w[:-1] if len(w)>4 and w.endswith('s') else w for w in re.findall(r'[a-z0-9]+',str(s).lower()) if (len(w)>2 or w=='3d') and w not in STOP}

def segments(item,n):
    s=item['short_script' if SHORT else 'script'].split()
    return [' '.join(s[round(i*len(s)/n):round((i+1)*len(s)/n)]) for i in range(n)]

def search(q,kind):
    url='https://pixabay.com/api/'+('videos/' if kind=='video' else '')
    params={'key':KEY,'q':q[:100],'per_page':40,'safesearch':'true'}
    if kind=='image': params.update(image_type='photo',min_width=1000)
    r=SESSION.get(url,params=params,timeout=25)
    r.raise_for_status()
    return r.json().get('hits',[])

def download(url,p):
    if not url.startswith('https://'): raise ValueError('Invalid URL')
    with SESSION.get(url,stream=True,timeout=45) as r:
        r.raise_for_status()
        size=0
        with p.open('wb') as f:
            for chunk in r.iter_content(65536):
                size+=len(chunk)
                if size>80*1024*1024: raise ValueError('Asset too large')
                f.write(chunk)

def fingerprint(p):
    cmd=['ffmpeg','-v','error']+(['-ss','1'] if p.suffix=='.mp4' else [])
    b=subprocess.check_output(cmd+['-i',str(p),'-vf','scale=9:8,format=gray','-frames:v','1','-f','rawvideo','pipe:1'],timeout=30)
    if len(b)<72: raise ValueError('Invalid frame')
    return sum(int(b[y*9+x]>b[y*9+x+1])<<(y*8+x) for y in range(8) for x in range(8))

def collect(item,folder,count,total):
    topic=str(item.get('topic',''))+' '+str(item.get('title',''))
    anchors=words(topic)
    keys=item.get('visual_keywords',[])
    if isinstance(keys,str): keys=[keys]
    queries=[q for q in keys if isinstance(q,str) and q.strip()]
    for triggers,extra in PROFILES.items():
        if words(triggers)&anchors:
            queries+=extra
            break
    queries += [str(item.get('topic','')),str(item.get('title',''))]
    queries=list(dict.fromkeys(q.strip() for q in queries if q.strip()))[:20]
    pool={}
    for kind in ('video','image'):
        for q in queries:
            try: hits=search(q,kind)
            except requests.HTTPError as e:
                if e.response is not None and e.response.status_code in (401,403,429): raise RuntimeError('Pixabay access or rate limit') from None
                continue
            except requests.RequestException: continue
            for h in hits:
                tags=str(h.get('tags','')).lower(); tw=words(tags)
                if re.search(r'wallpaper|cartoon|casino|gambling|abstract background',tags): continue
                overlap=len(tw&words(q)); match=len(tw&anchors)
                if not overlap or (not match and overlap<2): continue
                if kind=='video' and h.get('duration',0)<4: continue
                score=match*15+overlap*12+(35 if kind=='video' else 0)
                ident=(kind,h.get('id'))
                if ident not in pool or score>pool[ident][0]: pool[ident]=(score,kind,h,q)
    pool=list(pool.values()); assets=[]; hashes=set(); fingerprints=[]; authors=Counter(); attempts=0
    for segment in segments(item,count):
        sw=words(segment)
        pool.sort(key=lambda c:c[0]+45*len(sw&words(c[2].get('tags','')))-15*authors[c[2].get('user','')],reverse=True)
        while pool and attempts<160:
            score,kind,h,q=pool.pop(0)
            if kind=='video':
                versions=h.get('videos',{}); url=next((versions.get(k,{}).get('url') for k in ('medium','small','large') if versions.get(k,{}).get('url')),None)
            else: url=h.get('largeImageURL')
            if not url: continue
            p=folder/f"media_{len(assets)}{'.mp4' if kind=='video' else '.jpg'}"; attempts+=1
            try:
                download(url,p); digest=hashlib.sha256(p.read_bytes()).hexdigest(); fp=fingerprint(p)
                length=duration(p) if kind=='video' else None
                if digest in hashes or any((fp^old).bit_count()<=6 for old in fingerprints) or (length is not None and length<4): raise ValueError('Duplicate or short asset')
                hashes.add(digest); fingerprints.append(fp); authors[h.get('user','')]+=1
                assets.append((p,{'provider':'Pixabay','author':h.get('user',''),'page':h.get('pageURL',''),'license':'Pixabay Content License','license_url':'https://pixabay.com/service/license-summary/','query':q,'tags':h.get('tags',''),'kind':kind,'duration':length,'sha256':digest,'relevance_score':score}))
                print('Accepted',len(assets),'/',count,kind,flush=True); break
            except Exception as e:
                p.unlink(missing_ok=True); print('Rejected',type(e).__name__,flush=True)
        if not pool or attempts>=160: break
    if len(assets)<math.ceil(total/(6 if SHORT else 9)): raise RuntimeError('Not enough relevant unique media')
    ordered=[]
    for segment in segments(item,len(assets)):
        n=max(range(len(assets)),key=lambda i:assets[i][1]['relevance_score']+50*len(words(segment)&words(assets[i][1]['tags'])))
        p,c=assets.pop(n); c['narration_segment']=segment; ordered.append((p,c))
    return ordered

def scene(p,target,frames,w,h):
    seconds=frames/FPS
    base=f'scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},setsar=1'
    if p.suffix=='.jpg':
        filt=f"scale={w*2}:{h*2}:force_original_aspect_ratio=increase,crop={w*2}:{h*2},zoompan=z='min(1.02+on*0.0007,1.14)':x='iw/2-iw/zoom/2':y='ih/2-ih/zoom/2':d={frames}:s={w}x{h}:fps={FPS},setsar=1"
    else:
        length=duration(p); slow=min(1.5,max(1,seconds/length)); pad=max(.3,seconds-length*slow+.3)
        filt=base+f',setpts={slow}*PTS,fps={FPS},tpad=stop_mode=clone:stop_duration={pad}'
    ff(['-i',str(p),'-vf',filt+',eq=contrast=1.04:saturation=1.06','-frames:v',str(frames),'-an','-c:v','libx264','-threads','2','-preset','veryfast','-crf','19','-pix_fmt','yuv420p',str(target)])
    if duration(target)+.12<seconds: raise RuntimeError('Incomplete scene')

def thumbnail(item,p,folder,index):
    headline=' '.join(str(item.get('thumbnail_text') or item.get('title') or 'DISCOVER THE SCIENCE').upper().split()[:4])[:42]
    headline=textwrap.fill(headline,width=16); t=folder/'title.txt'; t.write_text(headline,encoding='utf-8')
    size=min(88,1000//max(map(len,headline.splitlines())))
    filt=f'scale=1280:720:force_original_aspect_ratio=increase,crop=1280:720,eq=contrast=1.1:saturation=1.12,drawbox=x=0:y=350:w=iw:h=370:color=black@0.45:t=fill,drawtext=fontfile={FONT}:textfile={t}:expansion=none:fontsize={size}:fontcolor=white:borderw=4:x=65:y=390:line_spacing=8'
    ff((['-ss','1'] if p.suffix=='.mp4' else [])+['-i',str(p),'-vf',filt,'-frames:v','1','-q:v','2',str(OUT/f'thumbnail_{index}.jpg')])

def render(index,item):
    prefix='short' if SHORT else 'video'; w,h=(1080,1920) if SHORT else (1920,1080)
    audio=Path(f'audio/{prefix}_{index}.mp3'); total=duration(audio)
    if total<=0 or (SHORT and total>180): raise RuntimeError('Invalid audio duration')
    count=math.ceil(total/(3.8 if SHORT else 6))
    if count>100: raise RuntimeError('Too many scenes')
    with tempfile.TemporaryDirectory() as tmp:
        folder=Path(tmp); assets=collect(item,folder,count,total); actual=len(assets); frames=math.ceil(total*FPS); paths=[]; credits=[]
        for i,(p,c) in enumerate(assets):
            start=round(i*frames/actual); end=round((i+1)*frames/actual); target=folder/f'scene_{i}.mp4'
            scene(p,target,end-start,w,h); paths.append(target); c.update(start_seconds=start/FPS,end_seconds=end/FPS); credits.append(c)
        concat=folder/'concat.txt'; concat.write_text('\n'.join(f"file '{p.as_posix()}'" for p in paths)); combined=folder/'combined.mp4'
        ff(['-f','concat','-safe','0','-i',str(concat),'-c','copy',str(combined)])
        filt=f"drawtext=fontfile={FONT}:text='TRENDPULSE GLOBAL':fontsize=28:fontcolor=white:box=1:boxcolor=black@0.45:boxborderw=8:x=30:y=30,drawtext=fontfile={FONT}:text='Illustrative footage':fontsize=18:fontcolor=white:box=1:boxcolor=black@0.4:x=30:y=80"
        captions=False
        for directory in ('audio','subtitles','captions'):
            srt=Path(f'{directory}/{prefix}_{index}.srt')
            if srt.exists() and srt.stat().st_size:
                local=folder/'captions.srt'; local.write_bytes(srt.read_bytes()); filt+=f",subtitles={local}:force_style='FontSize=18,Outline=2,Bold=1,Alignment=2,MarginV={65 if SHORT else 22}'"; captions=True; break
        target=OUT/f'{prefix}_{index}.mp4'
        ff(['-i',str(combined),'-i',str(audio),'-map','0:v:0','-map','1:a:0','-vf',filt,'-c:v','libx264','-threads','2','-preset','veryfast','-crf','19','-pix_fmt','yuv420p','-c:a','aac','-b:a','192k','-af','loudnorm=I=-16:TP=-1.5:LRA=11','-t',str(total),'-movflags','+faststart',str(target)])
        if duration(target)+.15<total: raise RuntimeError('Incomplete video')
        thumbnail(item,max(assets,key=lambda a:a[1]['relevance_score'])[0],folder,index)
        credit_text='\n\n'.join(f"Author: {c['author']}\nSource: {c['page']}\nLicense: {c['license']}\n{c['license_url']}\nChanges: cropped, resized, timing and color adjusted." for c in credits)
        vc=sum(c['kind']=='video' for c in credits)
        details=dict(item,version=VERSION,media_credits=credit_text,review_required=True,unique_scenes=actual,requested_scenes=count,adaptive_scene_duration=round(total/actual,2),duration_seconds=round(total,2),video_scenes=vc,image_scenes=actual-vc,video_percentage=round(vc/actual*100,1),resolution=f'{w}x{h}',fps=FPS,captions_added=captions,visual_verification='keyword_and_hash_filtered',timing_method='estimated_narration_segments')
        for name,data in [('details',details),('sources',credits)]: (OUT/f'{name}_{index}.json').write_text(json.dumps(data,indent=2,ensure_ascii=False),encoding='utf-8')
        (OUT/f'credits_{index}.txt').write_text(credit_text,encoding='utf-8')
        print('SUCCESS:',target,flush=True)

def main():
    if not KEY: raise RuntimeError('Missing PIXABAY_API_KEY')
    if MODE not in ('long','short'): raise RuntimeError('Invalid UPLOAD_MODE')
    data=json.loads(Path('scripts.json').read_text(encoding='utf-8'))
    print(VERSION,MODE,flush=True)
    for index,item in enumerate(data['selected_topics'],1):
        try:
            render(index,item)
            print('PRODUCTION SUCCESS',flush=True)
            return
        except Exception as e:
            for prefix,suffix in [('video','mp4'),('short','mp4'),('thumbnail','jpg'),('details','json'),('sources','json'),('credits','txt')]: (OUT/f'{prefix}_{index}.{suffix}').unlink(missing_ok=True)
            print('Production failed:',type(e).__name__,str(e) if not isinstance(e,requests.RequestException) else 'Network error',flush=True)
    raise RuntimeError('No suitable video produced')

if __name__ == '__main__':
    main()
