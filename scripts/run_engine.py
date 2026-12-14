"""Start the local LanguageTool server. Keep this terminal open; Ctrl+C stops it."""
import argparse
import os
from pathlib import Path
import shutil
import subprocess

ROOT = Path(__file__).resolve().parents[1]

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--runtime-dir',type=Path,default=ROOT/'.runtime')
    parser.add_argument('--port',type=int,default=8081)
    args=parser.parse_args()
    java_home=os.environ.get('JAVA_HOME')
    java=str(Path(java_home)/'bin'/'java') if java_home else shutil.which('java')
    if not java:
        raise SystemExit('Java 17 or later is required. Install a JDK and put java on PATH.')
    engine=args.runtime_dir.resolve()/'LanguageTool-6.6'
    jar=engine/'languagetool-server.jar'
    if not jar.is_file():
        raise SystemExit('Run python scripts/bootstrap_engine.py first.')
    # No --public option: the engine remains local. Browser never contacts it directly.
    cmd=[java,'-Xmx1024m','-cp',str(jar),'org.languagetool.server.HTTPServer',
         '--config',str(ROOT/'server.properties'),'--port',str(args.port)]
    print('Starting local LanguageTool on port',args.port,flush=True)
    try:
        subprocess.run(cmd,cwd=engine,check=True)
    except KeyboardInterrupt:
        pass

if __name__=='__main__':
    main()
