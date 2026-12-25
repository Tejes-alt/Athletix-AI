export type Exercise = {
  exercise_id: string;
  slug: string;
  name: string;
  description: string;
  instructions: string[];
  category: string;
  primary_muscle_groups: string[];
  secondary_muscle_groups: string[];
  equipment: string[];
  difficulty: string;
  movement_pattern: string;
  exercise_type: string;
  supported_sports: string[];
  training_goals: string[];
  safety_considerations: string[];
  contraindication_notes: string[];
  training_recommendations?: string;
  media_url?: string | null;
  visibility?: string;
  is_active: boolean;
  related_exercises?: { exercise_id: string; name: string; category?: string; difficulty?: string; equipment?: string[] }[];
};

export type ExercisePrescription = {
  exercise_id: string;
  exercise_name?: string;
  order: number;
  sets?: number | null;
  reps?: number | null;
  weight_kg?: number | null;
  duration_seconds?: number | null;
  distance_meters?: number | null;
  rest_seconds: number;
  tempo?: string | null;
  target_rpe?: number | null;
  notes?: string | null;
};

export type WorkoutTemplate = {
  workout_id: string;
  name: string;
  description: string;
  objective: string;
  sport: string;
  exercises: ExercisePrescription[];
  estimated_duration_minutes: number;
  visibility: string;
  updated_at: string;
};

export type PlanWorkoutDay = {
  day_of_week: number;
  day_label: string;
  title: string;
  focus: string;
  is_recovery_day: boolean;
  estimated_minutes: number;
  exercises: ExercisePrescription[];
  notes?: string | null;
};

export type TrainingPhase = {
  phase_number: number;
  name: string;
  phase_type: string;
  start_week: number;
  end_week: number;
  intensity_guidance: string;
  volume_multiplier: number;
  target_rpe_range: string;
  focus_notes: string;
};

export type TrainingPlan = {
  plan_id: string;
  athlete_id: string;
  coach_id?: string | null;
  title: string;
  goal: string;
  sport: string;
  experience_level: string;
  duration_weeks: number;
  days_per_week: number;
  periodization_strategy: string;
  phases: TrainingPhase[];
  weekly_schedule: PlanWorkoutDay[];
  progression_strategy: string;
  completion_criteria: string;
  safety_notes: string[];
  status: string;
  version: number;
  generation_mode?: string;
  versions?: { version_number: number; change_summary: string; created_at: string; changed_by: string }[];
  created_at: string;
  updated_at: string;
};

export type SessionSet = {
  session_id: string;
  exercise_id: string;
  set_number: number;
  planned_reps?: number | null;
  actual_reps?: number | null;
  planned_weight_kg?: number | null;
  actual_weight_kg?: number | null;
  actual_duration_seconds?: number | null;
  actual_distance_meters?: number | null;
  rpe?: number | null;
  notes?: string | null;
  completed: boolean;
  skipped: boolean;
};

export type TrainingSession = {
  session_id: string;
  athlete_id: string;
  plan_id?: string | null;
  title: string;
  status: string;
  exercises: ExercisePrescription[];
  exercise_states: Record<string, string>;
  current_exercise_index: number;
  estimated_minutes: number;
  elapsed_seconds: number;
  notes: string;
  sets?: SessionSet[];
  summary?: {
    duration_seconds: number;
    exercises_completed: number;
    exercises_planned: number;
    sets_completed: number;
    sets_planned: number;
    total_volume_kg: number;
    previous_volume_kg?: number | null;
    volume_delta_kg?: number | null;
    completion_percentage: number;
    personal_records_count: number;
    personal_records?: PersonalRecord[];
  } | null;
  scheduled_at: string;
  completed_at?: string | null;
};

export type AdaptiveRecommendation = {
  recommendation_id: string;
  plan_id?: string | null;
  session_id?: string | null;
  exercise_id?: string | null;
  exercise_name?: string | null;
  recommendation_type: string;
  title: string;
  reason: string;
  original_prescription: Record<string, unknown>;
  proposed_prescription: Record<string, unknown>;
  supporting_data: Record<string, unknown>;
  confidence: number;
  medical_diagnosis: boolean;
  status: string;
  decision_reason?: string | null;
  created_at: string;
};

export type PersonalRecord = {
  exercise_id: string;
  exercise_name: string;
  record_type: string;
  value: number;
  achieved_at: string;
};
