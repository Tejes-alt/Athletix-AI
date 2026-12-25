export interface Sport { slug: string; name: string; analysis_available: boolean }
export interface Athlete { id: string; display_name: string; mode: "development" }
export interface Health {
  status: "ok" | "degraded";
  overall?: "healthy" | "degraded" | "unavailable";
  version?: string;
  services: Record<string, boolean>;
  llm_providers_configured: string[];
  dependencies?: Record<string, { status: string; embedding_model_ready?: boolean }>;
  knowledge_base?: {
    worker_status: string;
    worker_running: boolean;
    processed_count?: number;
    current_job?: string | null;
    queue?: Record<string, number | null>;
    embedding_ready?: boolean;
    retrieval_ready?: boolean;
  };
}
