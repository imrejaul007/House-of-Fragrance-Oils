"""Read-only review register. No inferred approvals and no database access."""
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

if __name__=='__main__':
    writer=csv.writer(sys.stdout)
    writer.writerow(['kind','path','state','sha256','seller fields to complete'])
    writer.writerows(inventory())
