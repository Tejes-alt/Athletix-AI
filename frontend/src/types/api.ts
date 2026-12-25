export interface Sport { slug: string; name: string; analysis_available: boolean }
export interface Athlete { id: string; display_name: string; mode: "development" }
export interface Health { status: "ok" | "degraded"; services: Record<string, boolean>; llm_providers_configured: string[] }
