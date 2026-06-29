export type HealthStatus = {
  service: "bank-statement-analyzer";
  status: "ok" | "unknown";
  database?: "configured";
};

export type UploadFileResult = {
  original_filename: string;
  status: "accepted" | "duplicate" | "rejected";
  error_code: string | null;
  error_message: string | null;
  uploaded_file_id: string | null;
  processing_job_id: string | null;
  duplicate: boolean;
};

export type UploadResponse = {
  files: UploadFileResult[];
};
