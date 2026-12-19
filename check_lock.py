from pathlib import Path
import subprocess,sys,tempfile
sys.path.insert(0,str(Path(__file__).resolve().parent))
from extensions._locking import windows_lock
def worker(root):
 for i in range(50):
  with windows_lock(root):
   f=root/'count'
   f.write_text(str(int(f.read_text())+1))
if len(sys.argv)>1:worker(Path(sys.argv[1]))
else:
 with tempfile.TemporaryDirectory() as d:
  root=Path(d)
  (root/'count').write_text('0')
  ps=[subprocess.Popen([sys.executable,__file__,d]) for _ in range(2)]
  assert all(p.wait(timeout=40)==0 for p in ps)
  assert (root/'count').read_text()=='100'
  print('PASS 100/100')
