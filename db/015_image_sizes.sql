CREATE TABLE image_sizes (
    image_id bigint NOT NULL REFERENCES product_images(id) ON DELETE CASCADE,
    width integer NOT NULL CHECK(width IN (96,320,640,1200)),
    content bytea NOT NULL,
    PRIMARY KEY(image_id,width)
);
INSERT INTO schema_migrations(version) VALUES(15);
