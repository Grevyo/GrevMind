"""Launch optional speech benchmarks with all CUDA/cache paths scoped to GrevMind."""
import os,pathlib,sys

root=pathlib.Path('/media/SSD-SanDisk/GrevMind')
venv=root/'runtime/speech-venv';python=venv/'bin/python'
if not python.exists():raise SystemExit('Prepare the speech environment first')
libraries={str(path) for path in venv.glob('lib/python*/site-packages/nvidia/*/lib')}
libraries.update(str(path.parent) for path in (root/'runtime/b11905').rglob('*.so*'))
env=dict(os.environ,CUDA_VISIBLE_DEVICES='GPU-f3c3308a-1edd-83b1-01f9-ad0692c5ea4b',
 LD_LIBRARY_PATH=':'.join(sorted(libraries)),HF_HOME=str(root/'models/speech/huggingface'),XDG_CACHE_HOME=str(root/'models/speech/cache'))
tool=pathlib.Path(__file__).with_name('benchmark_speech.py')
os.execve(str(python),[str(python),str(tool),*sys.argv[1:]],env)
