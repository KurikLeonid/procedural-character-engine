import argparse,json,sys
from pathlib import Path
from .compiler import compile_character

def main():
    p=argparse.ArgumentParser(description='Build a game-ready low-poly character from agent-authored JSON.')
    p.add_argument('spec',type=Path);p.add_argument('--out',type=Path,required=True);args=p.parse_args()
    report,files=compile_character(json.loads(args.spec.read_text()))
    args.out.mkdir(parents=True,exist_ok=True)
    for name in ['character.glb','basecolor.png','orm.png']:
        if name not in files:(args.out/name).unlink(missing_ok=True)
    for name,data in files.items():
        if name=='character.glb' and not report['ok']:continue
        (args.out/name).write_bytes(data)
    print(json.dumps({k:v for k,v in report.items() if k!='asset'},ensure_ascii=False,indent=2))
    return 0 if report['ok'] else 2

if __name__=='__main__':sys.exit(main())
