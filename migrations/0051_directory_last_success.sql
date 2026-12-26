ALTER TABLE integration_directories ADD COLUMN last_success timestamptz;
UPDATE integration_directories SET last_success=last_scan
WHERE last_scan IS NOT NULL AND issue='' AND NOT EXISTS (
    SELECT 1 FROM integration_directory_files f
    WHERE f.source_id=integration_directories.source_id AND f.state IN ('changed','blocked')
);
