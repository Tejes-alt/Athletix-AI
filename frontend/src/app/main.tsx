import { lazy } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { MotionConfig } from "framer-motion";
import { AuthProvider } from "../context/AuthContext";
import { Shell } from "../layouts/Shell";
import { Soon } from "../pages/Soon";
import { routes } from "./routes";
import "../styles/index.css";

const Dashboard = lazy(() => import("../pages/Dashboard").then((m) => ({ default: m.Dashboard })));
const Coach = lazy(() => import("../pages/Coach").then((m) => ({ default: m.Coach })));
const Lab = lazy(() => import("../pages/Lab").then((m) => ({ default: m.Lab })));
const Compare = lazy(() => import("../pages/Compare").then((m) => ({ default: m.Compare })));
const Usage = lazy(() => import("../pages/Usage").then((m) => ({ default: m.Usage })));
const Knowledge = lazy(() => import("../pages/Knowledge").then((m) => ({ default: m.Knowledge })));
const Login = lazy(() => import("../pages/Login").then((m) => ({ default: m.Login })));
const Register = lazy(() => import("../pages/Register").then((m) => ({ default: m.Register })));
const VerifyEmail = lazy(() => import("../pages/AuthRecovery").then((m) => ({ default: m.VerifyEmail })));
const ForgotPassword = lazy(() => import("../pages/AuthRecovery").then((m) => ({ default: m.ForgotPassword })));
const ResetPassword = lazy(() => import("../pages/AuthRecovery").then((m) => ({ default: m.ResetPassword })));
const Profile = lazy(() => import("../pages/Profile").then((m) => ({ default: m.Profile })));
const CoachDashboard = lazy(() => import("../pages/CoachDashboard").then((m) => ({ default: m.CoachDashboard })));
const Admin = lazy(() => import("../pages/Admin").then((m) => ({ default: m.Admin })));

// Stage 3 — Training Arena
const TrainingArena = lazy(() => import("../pages/TrainingArena").then((m) => ({ default: m.TrainingArena })));
const ExerciseLibrary = lazy(() => import("../pages/ExerciseLibrary").then((m) => ({ default: m.ExerciseLibrary })));
const WorkoutBuilder = lazy(() => import("../pages/WorkoutBuilder").then((m) => ({ default: m.WorkoutBuilder })));
const TrainingPlans = lazy(() => import("../pages/TrainingPlans").then((m) => ({ default: m.TrainingPlans })));
const PlanCreate = lazy(() => import("../pages/PlanCreate").then((m) => ({ default: m.PlanCreate })));
const ActiveWorkout = lazy(() => import("../pages/ActiveWorkout").then((m) => ({ default: m.ActiveWorkout })));
const AdaptiveRecommendations = lazy(() => import("../pages/AdaptiveRecommendations").then((m) => ({ default: m.AdaptiveRecommendations })));
const TrainingAnalytics = lazy(() => import("../pages/TrainingAnalytics").then((m) => ({ default: m.TrainingAnalytics })));
const CoachTraining = lazy(() => import("../pages/CoachTraining").then((m) => ({ default: m.CoachTraining })));

// Stage 4 — Athlete Evolution & Digital Twin
const AthleteEvolution = lazy(() => import("../pages/AthleteEvolution").then((m) => ({ default: m.AthleteEvolution })));
const DigitalTwin = lazy(() => import("../pages/DigitalTwin").then((m) => ({ default: m.DigitalTwin })));
const PerformanceIntelligence = lazy(() => import("../pages/PerformanceIntelligence").then((m) => ({ default: m.PerformanceIntelligence })));
const Forecasts = lazy(() => import("../pages/Forecasts").then((m) => ({ default: m.Forecasts })));
const Goals = lazy(() => import("../pages/Goals").then((m) => ({ default: m.Goals })));
const Recovery = lazy(() => import("../pages/Recovery").then((m) => ({ default: m.Recovery })));
const Reports = lazy(() => import("../pages/Reports").then((m) => ({ default: m.Reports })));

// Stage 5 — Video Analysis, Biomechanics & Multi-Sport Intelligence
const VideoAnalysis = lazy(() => import("../pages/VideoAnalysis").then((m) => ({ default: m.VideoAnalysis })));
const BiomechanicsDashboard = lazy(() => import("../pages/BiomechanicsDashboard").then((m) => ({ default: m.BiomechanicsDashboard })));
const SportIntelligence = lazy(() => import("../pages/SportIntelligence").then((m) => ({ default: m.SportIntelligence })));
const AssessmentComparison = lazy(() => import("../pages/AssessmentComparison").then((m) => ({ default: m.AssessmentComparison })));

// Stage 6 — Research Lab
const ResearchLab = lazy(() => import("../pages/ResearchLab").then((m) => ({ default: m.ResearchLab })));

const pages: Record<string, JSX.Element> = {
  "/lab": <Lab />,
  "/lab/new": <Lab />,
  "/lab/history": <Lab />,
  "/lab/compare": <Compare />,
  "/coach": <Coach />,
  "/usage": <Usage />,
  "/knowledge": <Knowledge />,
  "/profile": <Profile />,
  "/coach-dashboard": <CoachDashboard />,
  "/coach/training": <CoachTraining />,
  "/admin": <Admin />,
  "/training": <TrainingArena />,
  "/training/exercises": <ExerciseLibrary />,
  "/training/workouts/new": <WorkoutBuilder />,
  "/training/plans": <TrainingPlans />,
  "/training/plans/create": <PlanCreate />,
  "/training/recommendations": <AdaptiveRecommendations />,
  "/training/analytics": <TrainingAnalytics />,
  "/athlete": <AthleteEvolution />,
  "/athlete/twin": <DigitalTwin />,
  "/athlete/intelligence": <PerformanceIntelligence />,
  "/athlete/forecasts": <Forecasts />,
  "/athlete/goals": <Goals />,
  "/athlete/recovery": <Recovery />,
  "/athlete/reports": <Reports />,
  "/video-analysis": <VideoAnalysis />,
  "/biomechanics": <BiomechanicsDashboard />,
  "/biomechanics/compare": <AssessmentComparison />,
  "/sports": <SportIntelligence />,
  "/research": <ResearchLab />,
};

createRoot(document.getElementById("root")!).render(
  <MotionConfig reducedMotion="user">
    <AuthProvider>
      <BrowserRouter>
        <Routes>
          <Route element={<Shell />}>
            <Route index element={<Dashboard />} />
            <Route path="/login" element={<Login />} />
            <Route path="/register" element={<Register />} />
            <Route path="/verify-email" element={<VerifyEmail />} />
            <Route path="/forgot-password" element={<ForgotPassword />} />
            <Route path="/reset-password" element={<ResetPassword />} />
            <Route path="/settings" element={<Profile />} />
            <Route path="/training/plan" element={<Navigate to="/training/plans" replace />} />
            <Route path="/training/session/:sessionId" element={<ActiveWorkout />} />
            {routes.slice(1).map((r) => (
              <Route key={r.path} path={r.path} element={pages[r.path] ?? <Soon key={r.path} title={r.label} />} />
            ))}
            <Route path="*" element={<Soon title="Page not found" />} />
          </Route>
        </Routes>
      </BrowserRouter>
    </AuthProvider>
  </MotionConfig>,
);
