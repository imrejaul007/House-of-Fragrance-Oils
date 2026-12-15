"""Create the display sizes on import, or backfill pre-existing photos in batches."""
import io
from PIL import Image
import psycopg

WIDTHS=(96,320,640,1200)

def generate(c,iid,content):
    with Image.open(io.BytesIO(content)) as image:
        for w in WIDTHS:
            crop=image.copy()
            crop.thumbnail((w,w),Image.Resampling.LANCZOS)
            out=io.BytesIO()
            crop.save(out,format='JPEG',quality=83,optimize=True)
            c.execute('INSERT INTO image_sizes(image_id,width,content) VALUES(%s,%s,%s) ON CONFLICT DO NOTHING',
                      (iid,w,out.getvalue()))

def backfill():
    cursor=0
    while True:
        with psycopg.connect() as c:
            batch=c.execute("""SELECT id,content FROM product_images i
                WHERE id>%s AND (SELECT count(*) FROM image_sizes s WHERE s.image_id=i.id)<4
                ORDER BY id LIMIT 8""",(cursor,)).fetchall()
            if not batch:break
            for cursor,data in batch:generate(c,cursor,bytes(data))
