CREATE TABLE product_images (
    product_id INTEGER PRIMARY KEY REFERENCES products(id) ON DELETE CASCADE,
    thumbnail BLOB NOT NULL CHECK(length(thumbnail) BETWEEN 1 AND 524288)
) STRICT;
