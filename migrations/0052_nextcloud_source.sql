ALTER TABLE integration_directories
    ADD COLUMN cloud_id text,
    ADD COLUMN cloud_cursor text,
    ADD COLUMN scan_mode text;

ALTER TABLE integration_directory_files ADD COLUMN remote_etag text;
CREATE UNIQUE INDEX directory_remote_identity ON integration_directory_files(source_id, inode)
    WHERE remote_etag IS NOT NULL;
