// Export adds a date and ID. A cached copy also has an eight-character suffix.
// Keep the original filename for downloads and provenance.
export const generatedReportSuffix = /-\d{8}-[a-f0-9]{6}(?:-[a-z0-9_]{8})?\.pdf$/i
