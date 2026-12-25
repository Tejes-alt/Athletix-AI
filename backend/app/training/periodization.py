"""Configurable periodization engine supporting Linear, Undulating, and Block strategies."""
from app.schemas.training_arena import (
    DifficultyLevel,
    PeriodizationStrategy,
    TrainingGoal,
    TrainingPhase,
)


def select_periodization_strategy(
    experience_level: DifficultyLevel,
    goal: TrainingGoal,
    duration_weeks: int,
    requested: PeriodizationStrategy | None = None,
) -> PeriodizationStrategy:
    """Select an appropriate periodization strategy based on experience, goal, and plan length."""
    if requested:
        # Safety/appropriateness guard: avoid advanced block periodization for beginners on short plans
        if requested == "block" and experience_level == "beginner" and duration_weeks < 6:
            return "linear"
        return requested

    if experience_level == "beginner":
        return "linear"
    if duration_weeks >= 8 and goal in ("strength", "power", "sport_specific", "speed") and experience_level == "advanced":
        return "block"
    if goal in ("hypertrophy", "athletic_conditioning", "gpp", "general_fitness") or duration_weeks >= 6:
        return "undulating"
    return "linear"


def build_phases(
    strategy: PeriodizationStrategy,
    duration_weeks: int,
    goal: TrainingGoal,
    experience_level: DifficultyLevel,
) -> list[TrainingPhase]:
    """Build explicit periodized phases across the configured plan duration."""
    if duration_weeks <= 2:
        return [
            TrainingPhase(
                phase_number=1,
                name="Foundation & Adaptation",
                phase_type="foundation",
                start_week=1,
                end_week=duration_weeks,
                intensity_guidance="Focus on crisp technique, controlled tempo, and leaving 2-3 reps in reserve (RPE 6.5-7.5).",
                volume_multiplier=0.9,
                target_rpe_range="6.5-7.5",
                focus_notes=f"Initial {goal.replace('_', ' ')} ramp-in for {experience_level} athlete.",
            )
        ]

    if duration_weeks <= 4:
        deload_week = duration_weeks
        return [
            TrainingPhase(
                phase_number=1,
                name="Foundation",
                phase_type="foundation",
                start_week=1,
                end_week=max(1, duration_weeks - 2),
                intensity_guidance="Establish baseline loads and clean movement patterns (RPE 6.5-7.5).",
                volume_multiplier=0.95,
                target_rpe_range="6.5-7.5",
                focus_notes="Movement quality and consistent session execution.",
            ),
            TrainingPhase(
                phase_number=2,
                name="Accumulation",
                phase_type="accumulation",
                start_week=max(2, duration_weeks - 1),
                end_week=max(2, duration_weeks - 1),
                intensity_guidance="Gradually progress volume or load within conservative limits (RPE 7.5-8).",
                volume_multiplier=1.05,
                target_rpe_range="7.5-8",
                focus_notes="Build productive workload while monitoring recovery.",
            ),
            TrainingPhase(
                phase_number=3,
                name="Deload & Consolidate",
                phase_type="deload",
                start_week=deload_week,
                end_week=deload_week,
                intensity_guidance="Reduce total sets by ~25-35% and keep RPE 5.5-6.5 to shed fatigue.",
                volume_multiplier=0.7,
                target_rpe_range="5.5-6.5",
                focus_notes="Recovery consolidation prior to next training block.",
            ),
        ]

    # 5+ weeks
    if strategy == "block":
        acc_end = max(2, int(round(duration_weeks * 0.45)))
        int_end = max(acc_end + 1, int(round(duration_weeks * 0.78)))
        deload_start = int_end + 1
        phases = [
            TrainingPhase(
                phase_number=1,
                name="Accumulation Block",
                phase_type="accumulation",
                start_week=1,
                end_week=acc_end,
                intensity_guidance="Higher volume, moderate intensity (RPE 7-8) to build work capacity.",
                volume_multiplier=1.05,
                target_rpe_range="7-8",
                focus_notes="Volume emphasis and structural preparation.",
            ),
            TrainingPhase(
                phase_number=2,
                name="Intensification Block",
                phase_type="intensification",
                start_week=acc_end + 1,
                end_week=int_end,
                intensity_guidance="Moderate volume, higher intensity (RPE 8-8.5) with longer rest periods.",
                volume_multiplier=0.9,
                target_rpe_range="8-8.5",
                focus_notes="Load/power expression with tight technical standards.",
            ),
        ]
        if deload_start < duration_weeks:
            phases.append(
                TrainingPhase(
                    phase_number=3,
                    name="Performance Realization",
                    phase_type="performance",
                    start_week=deload_start,
                    end_week=duration_weeks - 1,
                    intensity_guidance="Peak quality, crisp speed, reduced junk volume (RPE 7.5-8.5).",
                    volume_multiplier=0.8,
                    target_rpe_range="7.5-8.5",
                    focus_notes="Realize adaptations gained across earlier blocks.",
                )
            )
            phases.append(
                TrainingPhase(
                    phase_number=4,
                    name="Recovery Deload",
                    phase_type="deload",
                    start_week=duration_weeks,
                    end_week=duration_weeks,
                    intensity_guidance="Lower volume and intensity (RPE 5-6) to restore readiness.",
                    volume_multiplier=0.65,
                    target_rpe_range="5-6",
                    focus_notes="Active recovery before the next cycle.",
                )
            )
        else:
            phases.append(
                TrainingPhase(
                    phase_number=3,
                    name="Deload",
                    phase_type="deload",
                    start_week=duration_weeks,
                    end_week=duration_weeks,
                    intensity_guidance="Lower volume and intensity (RPE 5-6) to restore readiness.",
                    volume_multiplier=0.65,
                    target_rpe_range="5-6",
                    focus_notes="Active recovery before the next cycle.",
                )
            )
        return phases

    # Linear or Undulating for 5+ weeks
    f_end = max(1, duration_weeks // 4)
    a_end = max(f_end + 1, int(round(duration_weeks * 0.6)))
    i_end = max(a_end + 1, duration_weeks - 1)
    desc_style = (
        "Alternate light, moderate, and heavy emphasis days weekly."
        if strategy == "undulating"
        else "Progress loads or reps steadily from week to week."
    )
    return [
        TrainingPhase(
            phase_number=1,
            name="Foundation",
            phase_type="foundation",
            start_week=1,
            end_week=f_end,
            intensity_guidance=f"Technique and baseline conditioning (RPE 6.5-7.5). {desc_style}",
            volume_multiplier=0.95,
            target_rpe_range="6.5-7.5",
            focus_notes="Build consistent habits and sound movement patterns.",
        ),
        TrainingPhase(
            phase_number=2,
            name="Accumulation",
            phase_type="accumulation",
            start_week=f_end + 1,
            end_week=a_end,
            intensity_guidance=f"Productive volume progression (RPE 7-8). {desc_style}",
            volume_multiplier=1.05,
            target_rpe_range="7-8",
            focus_notes="Increase capacity and muscular endurance.",
        ),
        TrainingPhase(
            phase_number=3,
            name="Intensification",
            phase_type="intensification",
            start_week=a_end + 1,
            end_week=i_end,
            intensity_guidance=f"Higher intensity and sharper execution (RPE 8-8.5). {desc_style}",
            volume_multiplier=0.95,
            target_rpe_range="8-8.5",
            focus_notes="Convert volume base into measurable performance gains.",
        ),
        TrainingPhase(
            phase_number=4,
            name="Deload",
            phase_type="deload",
            start_week=duration_weeks,
            end_week=duration_weeks,
            intensity_guidance="Reduce training volume by ~30% and stay submaximal (RPE 5.5-6.5).",
            volume_multiplier=0.68,
            target_rpe_range="5.5-6.5",
            focus_notes="Consolidate gains and prepare for the next cycle.",
        ),
    ]
