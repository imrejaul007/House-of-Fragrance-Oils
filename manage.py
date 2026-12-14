import argparse
from pathlib import Path
import psycopg
from taxonomy import GROUPS, slug

def migrate():
    with psycopg.connect() as c:
        c.execute(Path('db/001_initial.sql').read_text())
        for group, items in GROUPS.items():
            row=c.execute("INSERT INTO departments(slug,name) VALUES(%s,%s) ON CONFLICT(slug) DO UPDATE SET name=excluded.name RETURNING id",(slug(group),group)).fetchone()
            for item in items:
                c.execute("INSERT INTO collections(department_id,slug,name) VALUES(%s,%s,%s) ON CONFLICT(department_id,slug) DO UPDATE SET name=excluded.name",(row[0],slug(item),item))
    print("Migration and taxonomy applied")

def enquiries():
    with psycopg.connect() as c:
        for row in c.execute("SELECT id,created_at,status,country FROM enquiries ORDER BY created_at DESC LIMIT 100"):
            print(*row,sep=" | ")

if __name__ == "__main__":
    p=argparse.ArgumentParser()
    p.add_argument('command',choices=['migrate','enquiries'])
    args=p.parse_args()
    {'migrate':migrate,'enquiries':enquiries}[args.command]()
