# ATHLETIX AI — Stage 6 Final Audit & Acceptance Report

Date: 2026-12-25  
Version: `6.0.0`

## Critical Corrections Completed
1. **Real Multiple-Comparison Correction (`app/services/research_service.py`)**:
   - `execute_analysis` now applies `bonferroni`, `holm`, or `fdr_bh` across the project's family of valid p-values and persists `raw_p_value`, `adjusted_p_value`, `multiple_comparison_family_size`, and `significant_after_correction` separately.
2. **Project-Safe Hypothesis Validation (`app/services/research_service.py`)**:
   - Marking a hypothesis `supported` or `not_supported` verifies the referenced `linked_analysis_id` exists (`404`), belongs to the exact same `project_id` (`403`), and completed with `result.status == "ok"` (`400`).
3. **Participant Consent Revocation Enforcement (`app/services/research_service.py`, `app/api/research.py`)**:
   - Added `POST /api/v1/research/participants/{participant_id}/revoke-consent`.
   - Future statistical analyses automatically exclude rows whose `pseudonym_id` belongs to a withdrawn / non-consented participant and report `excluded_revoked_participants`.
4. **Reproducible Provenance (`app/services/research_service.py`)**:
   - Every dataset records an immutable SHA-256 `dataset_checksum_sha256`, propagated onto every analysis result alongside `dataset_version` and library versions (`numpy`, `scipy`, `pandas`).
