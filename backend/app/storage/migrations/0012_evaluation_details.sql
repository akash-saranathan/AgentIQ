-- Phase 15 (eval-2.0): each metric result keeps its evidence in a structured form: the evaluation method
-- (rules, LLM or hybrid), the expected and actual behaviour, and every claim or step that was checked.
-- Results stored by eval-1.0 have no details (NULL); they are shown with their one-line reason, as before.
ALTER TABLE evaluation_metrics ADD COLUMN details_json TEXT;
