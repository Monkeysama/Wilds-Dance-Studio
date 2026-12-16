"""Check exactly what Git will commit, including on an initial push."""
import argparse
import re
import subprocess

parser=argparse.ArgumentParser()
parser.add_argument('--staged',action='store_true',help='Check the entire Git index, including staged files')
args=parser.parse_args()
blocked=re.compile(
    r'(^|/)(memory\.md|\.env(?:\..*)?|\.learnings|node_modules|__pycache__|fixtures|output|release|natives|'
    r'dist|build|cache|songs|test model|\.venv|\.deps|\.git-credentials|settings\.json|library\.json)(/|$)'
    r'|\.(mesh|tex|mdf2)\.\d+$|\.(exe|dll|pdb|dmp|zip|7z|rar|log|ogg|mp3|wav|vmd|anim|pmx|vrcw|pem|key|pfx|pyc)$',re.I)
credentials=re.compile(rb'-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----|gh[pousr]_[a-zA-Z0-9]{30,}|github_pat_[\w]{60,}')
tree=subprocess.check_output(['git','write-tree']).strip().decode() if args.staged else 'HEAD'
entries=subprocess.check_output(['git','ls-tree','-rlz',tree]).split(b'\0')
errors=[]
for entry in filter(None,entries):
    fields,path=entry.decode().split('\t',1)
    _,kind,oid,size=fields.split()
    if blocked.search(path) or kind!='blob' or int(size)>5*1024*1024:
        errors.append(path)
    elif not path.endswith('.png') and credentials.search(subprocess.check_output(['git','cat-file','blob',oid])):
        errors.append(path)
if errors:
    raise SystemExit('Review private or unsupported files\n'+'\n'.join(errors))
print('Repository audit passed')
