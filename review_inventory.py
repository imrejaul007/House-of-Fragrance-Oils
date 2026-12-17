"""Export the approval register or validate explicit editorial decisions."""
import csv
import sys
import release

def inventory():
    for kind,items in [('seller',{'seller':release.SELLER}),('editorial',release.COPY),
                       ('collection',release.COLLECTIONS)]:
        for path,content in sorted(items.items()):
            approval=release.review(path)
            issues=release.seller_issues() if kind=='seller' else []
            if issues:state='incomplete'
            elif approval:state='reviewed'
            elif isinstance(release.MANIFEST.get('reviews'),dict) and path in release.MANIFEST['reviews']:
                state='changed or invalid'
            else:state='pending'
            yield kind,path,state,release.digest(content),', '.join(issues)

COLUMNS=('kind','path','status','sha256','missing_fields','manifest_sha256','decision','reviewer','date')


def export(stream):
    writer=csv.writer(stream)
    writer.writerow(COLUMNS)
    version=release.digest(release.MANIFEST)
    for row in inventory():
        writer.writerow((*row,version,'','',''))


def proposed(stream):
    """Build a new manifest without changing the running application."""
    from datetime import date
    reader=csv.DictReader(stream)
    if reader.fieldnames!=list(COLUMNS):
        raise ValueError('Use the current staff editorial CSV with its original headers')
    version=release.digest(release.MANIFEST)
    known={row[1]:row for row in inventory()}
    reviews=dict(release.MANIFEST['reviews'])
    changes=[]
    seen=set()
    for row in reader:
        if None in row or None in row.values():
            raise ValueError(f'Incorrect column count at line {reader.line_num}')
        path=row['path']
        if path not in known or path in seen:
            raise ValueError(f'Unknown or repeated path at line {reader.line_num}')
        seen.add(path)
        decision=row['decision'].strip().lower()
        reviewer=row['reviewer'].strip()
        stamp=row['date'].strip()
        if not (decision or reviewer or stamp):
            continue
        kind,_,state,sha,missing=known[path]
        if row['manifest_sha256']!=version or row['kind']!=kind or row['sha256']!=sha:
            raise ValueError(f'Outdated register for {path}. Export again and review the current copy')
        if decision not in ('approve','withdraw') or not reviewer or len(reviewer)>100 or not reviewer.isprintable():
            raise ValueError(f'Enter approve or withdraw and a reviewer for {path}')
        try:
            when=date.fromisoformat(stamp)
            if when.isoformat()!=stamp or when>date.today():
                raise ValueError
        except ValueError:
            raise ValueError(f'Invalid or future review date for {path}') from None
        previous=release.review(path)
        if previous and stamp<previous['date']:
            raise ValueError(f'Decision predates current review for {path}')
        if decision=='approve':
            if missing:
                raise ValueError(f'Complete seller fields before review: {missing}')
            reviews[path]=dict(sha256=sha,reviewer=reviewer,date=stamp)
        else:
            if path not in reviews:
                raise ValueError(f'No approval to withdraw for {path}')
            del reviews[path]
        changes.append((decision,path))
    if not changes:
        raise ValueError('The register has no decisions')
    return {**release.MANIFEST,'reviews':reviews},changes


def save(target,manifest):
    import json,os,tempfile
    with tempfile.NamedTemporaryFile('w',encoding='utf-8',dir=target.parent,delete=False) as temp:
        try:
            json.dump(manifest,temp,indent=2,ensure_ascii=False)
            temp.write('\n')
            temp.flush()
            os.fsync(temp.fileno())
            if target.is_symlink() or json.loads(target.read_text(encoding='utf-8'))!=release.MANIFEST:
                raise ValueError('Manifest changed during review')
            os.chmod(temp.name,target.stat().st_mode & 0o777)
            os.replace(temp.name,target)
        finally:
            if os.path.exists(temp.name):
                os.unlink(temp.name)


def main():
    import argparse
    from pathlib import Path
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('register',nargs='?',type=Path)
    parser.add_argument('--apply',action='store_true')
    args=parser.parse_args()
    if not args.register:
        if args.apply:
            parser.error('Specify the reviewed CSV')
        return export(sys.stdout)
    try:
        with args.register.open(encoding='utf-8-sig',newline='') as stream:
            manifest,changes=proposed(stream)
        for decision,path in changes:
            print(decision,path)
        if args.apply:
            import fcntl
            parent=Path(__file__).resolve().parent/'content'
            import os
            fd=os.open(parent,os.O_RDONLY)
            try:
                fcntl.flock(fd,fcntl.LOCK_EX)
                save(parent/'release.json',manifest)
            finally:
                os.close(fd)
            print('Updated local release.json. Review the diff before deployment.')
        else:
            print('Preview only. No changes written.')
    except (OSError,ValueError,csv.Error) as exc:
        parser.error(str(exc))


if __name__=='__main__':
    main()
