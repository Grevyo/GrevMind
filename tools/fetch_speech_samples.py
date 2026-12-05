"""Fetch a tiny attributed VCTK benchmark subset through ZIP byte ranges."""
import hashlib,io,json,os,pathlib,re,urllib.request,zipfile

URL='https://datashare.ed.ac.uk/bitstream/handle/10283/3443/VCTK-Corpus-0.92.zip'
ROOT=pathlib.Path('/media/SSD-SanDisk/GrevMind')

class RemoteZip(io.RawIOBase):
    def __init__(self):
        with urllib.request.urlopen(urllib.request.Request(URL,headers={'Range':'bytes=-128'}),timeout=40) as response:
            if response.status!=206:raise RuntimeError('Range downloads required; refusing full archive')
            self.size=int(response.headers['Content-Range'].split('/')[-1])
        self.position=0
    def seekable(self):return True
    def readable(self):return True
    def tell(self):return self.position
    def seek(self,offset,whence=0):
        self.position=offset if whence==0 else self.position+offset if whence==1 else self.size+offset
        return self.position
    def read(self,size=-1):
        if size<0:size=self.size-self.position
        size=min(size,self.size-self.position)
        if size<=0:return b''
        if size>64*1024*1024:raise RuntimeError('Refusing an oversized archive range')
        start=self.position;end=start+size-1
        with urllib.request.urlopen(urllib.request.Request(URL,headers={'Range':f'bytes={start}-{end}'}),timeout=60) as response:
            if response.status!=206:raise RuntimeError('Server ignored range')
            if response.headers.get('Content-Range')!=f'bytes {start}-{end}/{self.size}':raise RuntimeError('Unexpected archive range')
            data=response.read(size+1)
        if len(data)!=size:raise RuntimeError('Short archive range')
        self.position+=len(data);return data

def main():
    if not os.path.ismount(ROOT.parent):raise SystemExit('SSD missing')
    os.umask(0o077);dest=ROOT/'research/stt-test-input';dest.mkdir(parents=True,exist_ok=True)
    with zipfile.ZipFile(RemoteZip()) as archive:
        names=archive.namelist();info_name=next(n for n in names if n.endswith('speaker-info.txt'))
        info=archive.read(info_name).decode();selected=[]
        for accent in ('English','Scottish','Welsh'):
            row=next((row for row in info.splitlines() if re.search(r'\b'+accent+r'\b',row) and re.match(r'p\d+',row)),None)
            if row:selected.append((row.split()[0],row))
        if len(selected)<2:raise RuntimeError('Speaker metadata selection failed')
        samples=[]
        for speaker,metadata in selected:
            for number in ('001','004','010'):
                stem=speaker+'_'+number
                audio=next((n for n in names if n.endswith('/'+stem+'_mic1.flac')),None)
                text=next((n for n in names if n.endswith('/'+stem+'.txt')),None)
                if not audio or not text:continue
                data=archive.read(audio);transcript=archive.read(text).decode().strip()
                path=dest/(stem+'.flac');path.write_bytes(data)
                samples.append({'speaker':speaker,'speaker_metadata':metadata,'text':transcript,'path':str(path),'sha256':hashlib.sha256(data).hexdigest()})
                print(json.dumps({'sample':stem,'bytes':len(data),'speaker_metadata':metadata}),flush=True)
    manifest={'source':URL,'citation':'Yamagishi, Veaux and MacDonald (2019), CSTR VCTK Corpus 0.92, University of Edinburgh, doi:10.7488/ds/2645',
      'license':'CC BY 4.0','conditions':'studio read speech, not a Discord microphone/noise test','samples':samples}
    (dest/'manifest.json').write_text(json.dumps(manifest,indent=2))
    print('Public benchmark inputs prepared. Delete temporary FLAC inputs after transcription tests.',flush=True)

if __name__=='__main__':main()
