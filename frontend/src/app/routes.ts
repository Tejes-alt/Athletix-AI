import {
  Activity,
  BarChart3,
  Bot,
  Box,
  ClipboardList,
  Dumbbell,
  FileText,
  FlaskConical,
  GitCompare,
  HeartPulse,
  History,
  LayoutDashboard,
  Settings,
  Shield,
  Sparkles,
  Target,
  TrendingUp,
  Upload,
  Users,
  Video,
  Zap,
  type LucideIcon,
} from "lucide-react";

export type NavItem = {
  group: string;
  path: string;
  label: string;
  icon: LucideIcon;
  eyebrow?: string;
  primary?: boolean;
  roles?: ("athlete" | "coach" | "admin")[];
};

/**
 * Primary navigation mirrors the approved Obsidian Performance Figma sidebar
 * while keeping every engineering route accessible and grouped cleanly.
 */
export const routes: NavItem[] = [
  // Primary Workspace — mirrors Figma order & hierarchy
  { group: "Workspace", path: "/", label: "Overview", icon: LayoutDashboard, eyebrow: "Performance Overview", primary: true },
  { group: "Workspace", path: "/coach", label: "AI Coach", icon: Bot, eyebrow: "Coaching Intelligence", primary: true },
  { group: "Workspace", path: "/training", label: "Training Arena", icon: Dumbbell, eyebrow: "Training Block / 01", primary: true },
  { group: "Workspace", path: "/athlete", label: "Athlete Evolution", icon: TrendingUp, eyebrow: "Longitudinal Analysis", primary: true },
  { group: "Workspace", path: "/athlete/twin", label: "Digital Twin", icon: Box, eyebrow: "Performance Model", primary: true },
  { group: "Workspace", path: "/biomechanics", label: "Biomechanics", icon: Activity, eyebrow: "Motion Intelligence", primary: true },
  { group: "Workspace", path: "/video-analysis", label: "Video Analysis", icon: Video, eyebrow: "Motion Capture", primary: true },
  { group: "Workspace", path: "/athlete/intelligence", label: "Performance Intelligence", icon: Sparkles, eyebrow: "Analytical Engine", primary: true },
  { group: "Workspace", path: "/athlete/recovery", label: "Recovery", icon: HeartPulse, eyebrow: "Readiness Context", primary: true },
  { group: "Workspace", path: "/research", label: "Research Lab", icon: FlaskConical, eyebrow: "Performance Research", primary: true },
  { group: "Workspace", path: "/athlete/goals", label: "Goals", icon: Target, eyebrow: "Target Tracking", primary: true },
  { group: "Workspace", path: "/athlete/reports", label: "Reports", icon: FileText, eyebrow: "Export Studio", primary: true },
  { group: "Workspace", path: "/profile", label: "Settings", icon: Settings, eyebrow: "Account & Security", primary: true },

  // Performance Lab sub-workflows
  { group: "Performance Lab", path: "/lab", label: "Performance Lab", icon: Activity, eyebrow: "Photo Analysis" },
  { group: "Performance Lab", path: "/lab/new", label: "New Assessment", icon: Upload, eyebrow: "Squat Analysis" },
  { group: "Performance Lab", path: "/lab/history", label: "Assessment History", icon: History, eyebrow: "Saved Assessments" },
  { group: "Performance Lab", path: "/lab/compare", label: "Technique Comparison", icon: GitCompare, eyebrow: "Angle Delta" },
  { group: "Performance Lab", path: "/biomechanics/compare", label: "Assessment Compare", icon: GitCompare, eyebrow: "Compatibility Check" },
  { group: "Performance Lab", path: "/sports", label: "Sport Intelligence", icon: Activity, eyebrow: "Analyzer Registry" },

  // Training Arena sub-workflows
  { group: "Training Tools", path: "/training/exercises", label: "Exercise Library", icon: Dumbbell, eyebrow: "Movement Catalog" },
  { group: "Training Tools", path: "/training/workouts/new", label: "Workout Builder", icon: ClipboardList, eyebrow: "Template Designer" },
  { group: "Training Tools", path: "/training/plans", label: "Training Plans", icon: ClipboardList, eyebrow: "Periodization" },
  { group: "Training Tools", path: "/training/plans/create", label: "Generate Plan", icon: Sparkles, eyebrow: "AI Planner" },
  { group: "Training Tools", path: "/training/recommendations", label: "Adaptive Engine", icon: Zap, eyebrow: "Progression Logic" },
  { group: "Training Tools", path: "/training/analytics", label: "Training Analytics", icon: BarChart3, eyebrow: "Volume & Load" },
  { group: "Training Tools", path: "/athlete/forecasts", label: "Forecasts", icon: BarChart3, eyebrow: "Statistical Projection" },

  // Coaching & System (role-aware)
  { group: "System", path: "/coach-dashboard", label: "Coach Dashboard", icon: Users, eyebrow: "Roster Management", roles: ["coach", "admin"] },
  { group: "System", path: "/coach/training", label: "Coach Training", icon: Users, eyebrow: "Athlete Plans", roles: ["coach", "admin"] },
  { group: "System", path: "/usage", label: "Usage Analytics", icon: BarChart3, eyebrow: "Telemetry & AI Logs" },
  { group: "System", path: "/knowledge", label: "Knowledge Base", icon: FlaskConical, eyebrow: "RAG Sources", roles: ["admin"] },
  { group: "System", path: "/admin", label: "Admin", icon: Shield, eyebrow: "Platform Control", roles: ["admin"] },
];

export const live = [
  "/", "/lab", "/lab/new", "/lab/history", "/lab/compare", "/coach", "/usage", "/knowledge",
  "/profile", "/settings", "/coach-dashboard", "/coach/training", "/admin",
  "/training", "/training/exercises", "/training/workouts/new", "/training/plans", "/training/plan",
  "/training/plans/create", "/training/recommendations", "/training/analytics",
  "/athlete", "/athlete/twin", "/athlete/intelligence", "/athlete/forecasts",
  "/athlete/goals", "/athlete/recovery", "/athlete/reports",
  "/video-analysis", "/biomechanics", "/biomechanics/compare", "/sports",
  "/research",
  "/login", "/register", "/verify-email", "/forgot-password", "/reset-password",
];

export const primaryNav = routes.filter((r) => r.primary);
export const secondaryGroups = ["Performance Lab", "Training Tools", "System"] as const;
