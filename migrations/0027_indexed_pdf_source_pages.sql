ALTER TABLE chunk_vectors
    ADD COLUMN source_page INTEGER CHECK (source_page > 0);
