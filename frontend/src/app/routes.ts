import { Activity, BarChart3, Bot, Box, ClipboardList, Dumbbell, FlaskConical, GitCompare, History, LayoutDashboard, Settings, Upload } from "lucide-react";

export const routes = [
  { group: "Overview", path: "/", label: "Dashboard", icon: LayoutDashboard },
  { group: "Performance Lab", path: "/lab", label: "Performance Lab", icon: Activity },
  { group: "Performance Lab", path: "/lab/new", label: "New Assessment", icon: Upload },
  { group: "Performance Lab", path: "/lab/history", label: "Assessment History", icon: History },
  { group: "Performance Lab", path: "/lab/compare", label: "Technique Comparison", icon: GitCompare },
  { group: "AI Coach", path: "/coach", label: "AI Coach", icon: Bot },
  { group: "Training Arena", path: "/training", label: "Training Arena", icon: Dumbbell },
  { group: "Training Arena", path: "/training/plan", label: "Training Plan", icon: ClipboardList },
  { group: "Athlete OS", path: "/athlete", label: "Athlete Evolution", icon: BarChart3 },
  { group: "Athlete OS", path: "/athlete/twin", label: "Digital Twin", icon: Box },
  { group: "Research Lab", path: "/research", label: "Research Lab", icon: FlaskConical },
  { group: "System", path: "/knowledge", label: "Knowledge Base", icon: FlaskConical },
  { group: "System", path: "/usage", label: "Usage Analytics", icon: BarChart3 },
  { group: "System", path: "/settings", label: "Settings", icon: Settings },
];
export const live = ["/", "/lab", "/lab/new", "/lab/history", "/lab/compare", "/coach", "/usage", "/knowledge"];
